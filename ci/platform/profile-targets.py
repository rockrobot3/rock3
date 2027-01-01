#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""装配/平台矩阵门（R5-a，N-44/N-45）。

判据：
1. 镜像清单 7 目标 ↔ firmware-matrix 7 格一一覆盖，每格字段齐且非空；
2. 每个 target 至少映射一个 profile/rig 条目，cell.profile 存在且声明该 target；
3. profile 的 role/maturity 与索引一致；role 取值受限；
4. rtos 档 bindings 只能指向 firmware 实现，host 档不得指向 firmware；
5. profile 绑定模块必须存在于 module.toml 或显式 firmware；
6. pi4b-solo optional_bridge 指向真实 rig；k1/k3 maturity 必须 reference。

用法：profile-targets.py [--root .] [--self-test]
"""

import argparse
import sys
import tempfile
import tomllib
from pathlib import Path

MATRIX = "rock3-contracts/deploy/firmware-matrix.toml"
MANIFEST = "rock3-contracts/deploy/image-manifest.toml"
INDEX = "rock3-profiles/index.toml"
ROLES = {"host", "standalone", "peripheral"}
MATS = {"reference", "host-tested", "board-tested"}
REASONS = {"heap_budget", "feature_disabled", "spool_absent", "psram_absent", "none"}
CELL_FIELDS = (
    "target", "profile", "role", "allowed_features", "forbidden_features",
    "required_partitions", "forbidden_partitions", "min_free_heap_bytes",
    "min_stack_bytes", "degradation",
)
RES_KEYS = ("max_threads", "stack_budget_bytes", "audio_buffer_bytes", "net_buffer_bytes")
GATES = {"always", "http"}


def _load(root, rel):
    return tomllib.loads((root / rel).read_text(encoding="utf-8"))


def _modules(root):
    return {p.parent.name for p in (root / "rock3-modules").glob("*/module.toml")}


def _nonempty(cell, key):
    v = cell.get(key)
    if isinstance(v, list):
        return bool(v) and all(isinstance(x, str) and x.strip() for x in v)
    if isinstance(v, int) and not isinstance(v, bool):
        return v > 0
    return isinstance(v, str) and bool(v.strip())


def _cell_fields(cell):
    errs = []
    for key in CELL_FIELDS:
        if not _nonempty(cell, key):
            errs.append(f"矩阵格 {cell.get('target')} 缺/空字段 {key}")
    for a, b in (("allowed_features", "forbidden_features"),
                 ("required_partitions", "forbidden_partitions")):
        if set(cell.get(a, [])) & set(cell.get(b, [])):
            errs.append(f"矩阵格 {cell.get('target')} {a}/{b} 交集非空")
    return errs


def _matrix_errors(doc, manifest_ids, rows):
    errs = []
    cells = doc.get("cell", [])
    ids = [c.get("target") for c in cells]
    if len(cells) != len(manifest_ids) or sorted(ids) != sorted(manifest_ids):
        errs.append(f"矩阵格集合不符: {ids} vs {sorted(manifest_ids)}")
    reasons = set(doc.get("degradation_reasons", []))
    if not reasons or not reasons <= REASONS:
        errs.append(f"降级原因词表非法: {sorted(reasons)}")
    by_name = {r.get("name"): r for r in rows}
    for cell in cells:
        errs += _cell_fields(cell)
        errs += _cell_role(cell, by_name)
        errs += _cell_degrade(cell, reasons)
        errs += _cell_res(cell)
    return errs


def _nonneg(cell, key):
    v = cell.get(key)
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def _res_name_err(name, names, tid, key):
    if isinstance(name, str) and name and name not in names:
        names.add(name)
        return []
    return [f"矩阵格 {tid} {key} 名非法/重复: {name!r}"]


def _res_gate_err(gate, allowed, tid, key, name):
    if gate not in GATES and gate not in allowed:
        return [f"矩阵格 {tid} {key}.{name} gate 越界: {gate!r}"]
    if gate == "http" and "no-http" not in allowed:
        return [f"矩阵格 {tid} {key}.{name} gate=http 但目标不支持 no-http"]
    return []


def _res_size_err(row, is_buf, tid, key, name):
    raw = row.get("bytes") if is_buf else row.get("stack_bytes")
    if not isinstance(raw, int) or isinstance(raw, bool) or raw <= 0:
        return [f"矩阵格 {tid} {key}.{name} 字节数非法: {raw!r}"]
    if is_buf and row.get("kind") not in ("audio", "net"):
        return [f"矩阵格 {tid} buffer.{name} kind 非法: {row.get('kind')!r}"]
    return []


def _res_rows(cell, key, allowed, is_buf):
    tid = cell.get("target")
    rows = cell.get(key, [])
    if not isinstance(rows, list):
        return [f"矩阵格 {tid} {key} 非数组"], [], 0
    errs, names, total = [], set(), 0
    for row in rows:
        if not isinstance(row, dict):
            errs.append(f"矩阵格 {tid} {key} 项非表")
            continue
        name, gate = row.get("name"), row.get("gate")
        bad = (_res_name_err(name, names, tid, key)
               + _res_gate_err(gate, allowed, tid, key, name)
               + _res_size_err(row, is_buf, tid, key, name))
        if bad:
            errs.extend(bad)
            continue
        total += row["bytes"] if is_buf else row["stack_bytes"]
    return errs, rows, total


def _buf_sum(bufs, kind):
    return sum(
        r.get("bytes", 0) for r in bufs
        if isinstance(r, dict) and r.get("kind") == kind
        and isinstance(r.get("bytes"), int) and r.get("bytes") > 0
    )


def _cell_res(cell):
    tid, role = cell.get("target"), cell.get("role")
    if any(not _nonneg(cell, k) for k in RES_KEYS):
        return [f"矩阵格 {tid} 资源预算字段缺/非非负整数: {RES_KEYS}"]
    allowed = cell.get("allowed_features", [])
    te, threads, tsum = _res_rows(cell, "threads", allowed, False)
    be, bufs, _ = _res_rows(cell, "buffers", allowed, True)
    errs = te + be
    if role == "host":
        zero = all(cell.get(k) == 0 for k in RES_KEYS)
        if not zero or threads or bufs:
            errs.append(f"矩阵格 {tid} 为 host，资源预算须零值且无线程/缓冲分项")
        return errs
    if not threads or not bufs:
        errs.append(f"矩阵格 {tid} 固件线程/缓冲分项为空")
    if len(threads) > cell["max_threads"]:
        errs.append(f"矩阵格 {tid} 线程数 {len(threads)} 超 max_threads={cell['max_threads']}")
    if tsum > cell["stack_budget_bytes"]:
        errs.append(f"矩阵格 {tid} 线程栈合计 {tsum} 超 stack_budget_bytes={cell['stack_budget_bytes']}")
    asum, nsum = _buf_sum(bufs, "audio"), _buf_sum(bufs, "net")
    if asum > cell["audio_buffer_bytes"]:
        errs.append(f"矩阵格 {tid} 音频缓冲合计 {asum} 超 audio_buffer_bytes={cell['audio_buffer_bytes']}")
    if nsum > cell["net_buffer_bytes"]:
        errs.append(f"矩阵格 {tid} 网络缓冲合计 {nsum} 超 net_buffer_bytes={cell['net_buffer_bytes']}")
    return errs


def _cell_role(cell, by_name):
    tid = cell.get("target")
    role = cell.get("role")
    prof = cell.get("profile")
    row = by_name.get(prof)
    if role not in ROLES:
        return [f"矩阵格 {tid} role 非法: {role!r}"]
    if not row:
        return [f"矩阵格 {tid} profile={prof!r} 不在索引"]
    errs = []
    if row.get("role") != role:
        errs.append(f"矩阵格 {tid} role={role} 与 profile {prof} 不一致")
    if tid not in row.get("targets", []):
        errs.append(f"矩阵格 {tid} profile {prof} targets 未声明该目标")
    return errs


def _cell_degrade(cell, reasons):
    out = []
    for item in cell.get("degradation", []):
        why = item.split(":", 1)[-1]
        if why not in reasons:
            out.append(f"矩阵格 {cell.get('target')} 降级原因未登记: {item}")
    return out


def _role_errors(name, row, prof):
    errs = []
    if row.get("role") not in ROLES:
        errs.append(f"profile {name} role 非法: {row.get('role')!r}")
    if row.get("maturity") not in MATS:
        errs.append(f"profile {name} maturity 非法: {row.get('maturity')!r}")
    if not row.get("targets"):
        errs.append(f"profile {name} targets 为空")
    if prof.get("role") != row.get("role"):
        errs.append(f"profile {name} 文件 role 与索引不一致")
    if prof.get("maturity") != row.get("maturity"):
        errs.append(f"profile {name} 文件 maturity 与索引不一致")
    if name in ("spacemit-k1", "spacemit-k3") and row.get("maturity") != "reference":
        errs.append(f"profile {name} 未到板 maturity 须 reference")
    return errs


def _binding_errors(name, row, prof, mods):
    bindings = prof.get("bindings", {})
    errs = []
    for slot, mod in bindings.items():
        if mod != "firmware" and mod not in mods:
            errs.append(f"profile {name} 绑定 {slot}={mod} 不在 module.toml")
    esp = any(str(t).startswith("esp32") for t in row.get("targets", []))
    if esp and row.get("mode") == "rtos":
        bad = [m for m in bindings.values() if m != "firmware"]
        if bad:
            errs.append(f"ESP profile {name} 绑定引用宿主机模块: {sorted(set(bad))}")
    if row.get("mode") == "host" and "firmware" in bindings.values():
        errs.append(f"host profile {name} 不得绑定 firmware 伪模块")
    return errs


def _profile_errors(root, row, prof, mods, by_name):
    name = row.get("name")
    errs = _role_errors(name, row, prof)
    errs += _binding_errors(name, row, prof, mods)
    bridge = prof.get("optional_bridge")
    if bridge and not _bridge_ok(bridge, by_name):
        errs.append(f"profile {name} optional_bridge={bridge!r} 不是含 esp32-classic 的 rig")
    return errs


def _bridge_ok(bridge, by_name):
    row = by_name.get(bridge)
    return bool(row and row.get("kind") == "rig"
                and "esp32-classic" in row.get("targets", []))


def scan_root(root):
    root = Path(root)
    manifest = _load(root, MANIFEST)
    matrix = _load(root, MATRIX)
    index = _load(root, INDEX)
    manifest_ids = [t.get("id") for t in manifest.get("target", [])]
    rows = index.get("profile", [])
    by_name = {r.get("name"): r for r in rows}
    errs = _matrix_errors(matrix, manifest_ids, rows)
    covered = {t for r in rows for t in r.get("targets", [])}
    for tid in sorted(set(manifest_ids) - covered):
        errs.append(f"目标 {tid} 无任何 profile/rig 映射")
    for row in rows:
        for tid in row.get("targets", []):
            if tid not in manifest_ids:
                errs.append(f"profile {row.get('name')} targets 含未知目标 {tid}")
        prof = _load(root, "rock3-profiles/" + str(row.get("file")))
        errs += _profile_errors(root, row, prof, _modules(root), by_name)
    return len(rows), errs


def _case(base, mutate=None):
    for rel, text in _fixture().items():
        p = base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    if mutate:
        mutate(base)


def _fixture():
    manifest = "[[target]]\nid = \"esp32-classic\"\n"
    matrix = (
        "schema = 1\nschema_name = \"firmware-matrix\"\n"
        "degradation_reasons = [\"none\", \"heap_budget\"]\n"
        "[[cell]]\ntarget = \"esp32-classic\"\nprofile = \"p\"\nrole = \"peripheral\"\n"
        "allowed_features = [\"esp32\", \"no-http\"]\nforbidden_features = [\"cloud\"]\n"
        "required_partitions = [\"factory\"]\nforbidden_partitions = [\"spool\"]\n"
        "min_free_heap_bytes = 1\nmin_stack_bytes = 1\n"
        "max_threads = 1\nstack_budget_bytes = 16384\n"
        "audio_buffer_bytes = 4096\nnet_buffer_bytes = 512\n"
        "degradation = [\"none\"]\n"
        "[[cell.threads]]\nname = \"runtime\"\ngate = \"always\"\nstack_bytes = 16384\n"
        "[[cell.buffers]]\nname = \"mic_buf\"\ngate = \"always\"\nkind = \"audio\"\nbytes = 4096\n"
        "[[cell.buffers]]\nname = \"wifi_body\"\ngate = \"http\"\nkind = \"net\"\nbytes = 512\n"
    )
    index = (
        "[[profile]]\nname = \"p\"\nkind = \"variant\"\nmode = \"rtos\"\n"
        "machine = \"p\"\nfile = \"variants/p.toml\"\nrole = \"peripheral\"\n"
        "maturity = \"host-tested\"\ntargets = [\"esp32-classic\"]\n"
    )
    prof = "schema_version = 5\nmachine = \"p\"\nrole = \"peripheral\"\nmaturity = \"host-tested\"\n[bindings]\n\"act.servo\" = \"firmware\"\n"
    return {
        MANIFEST: manifest, MATRIX: matrix, INDEX: index,
        "rock3-profiles/variants/p.toml": prof,
        "rock3-modules/rr3-act/module.toml": "name = \"rr3-act\"\n",
    }


def _bad_profile(base):
    p = base / "rock3-profiles/variants/p.toml"
    p.write_text(p.read_text().replace('= "firmware"', '= "rr3-act"'), encoding="utf-8")


def _bad_matrix(base):
    p = base / MATRIX
    p.write_text(p.read_text().replace('degradation = ["none"]', 'degradation = []'), encoding="utf-8")


def _bad_target(base):
    p = base / INDEX
    p.write_text(p.read_text().replace('targets = ["esp32-classic"]', 'targets = ["k9"]'), encoding="utf-8")


def _bad_role(base):
    p = base / INDEX
    p.write_text(p.read_text().replace('role = "peripheral"', 'role = "boss"'), encoding="utf-8")


def _bad_bridge(base):
    p = base / "rock3-profiles/variants/p.toml"
    p.write_text(p.read_text().replace('[bindings]', 'optional_bridge = "ghost"\n[bindings]'), encoding="utf-8")


def _bad_stack_cap(base):
    p = base / MATRIX
    p.write_text(p.read_text().replace("stack_budget_bytes = 16384", "stack_budget_bytes = 8192"), encoding="utf-8")


def _bad_gate(base):
    p = base / MATRIX
    p.write_text(p.read_text().replace('gate = "always"', 'gate = "ghost"', 1), encoding="utf-8")


def self_test():
    probes = [
        ("正例", None, 0),
        ("rtos 绑定宿主模块必红", _bad_profile, 1),
        ("空矩阵格必红", _bad_matrix, 1),
        ("未知目标必红", _bad_target, 1),
        ("非法 role 必红", _bad_role, 1),
        ("optional_bridge 悬空必红", _bad_bridge, 1),
        ("线程栈超预算必红", _bad_stack_cap, 1),
        ("未知 gate 必红", _bad_gate, 1),
    ]
    bad = 0
    for label, fn, exp in probes:
        with tempfile.TemporaryDirectory() as td:
            _case(Path(td), fn)
            _, errs = scan_root(td)
            got = 1 if errs else 0
            if got != exp:
                bad += 1
            print(f"{'PASS' if got == exp else 'FAIL'}  profile-targets 自检：{label}（errs={errs[:2]}）")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description="装配/平台矩阵门（R5-a）")
    ap.add_argument("--root", default=".")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    n, errs = scan_root(Path(args.root).resolve())
    for e in errs:
        print("FAIL  profile-targets: " + e)
    if errs:
        return 1
    print(f"PASS  profile-targets: 7 目标×矩阵格×profile/rig 覆盖齐全（{n} 份装配单）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
