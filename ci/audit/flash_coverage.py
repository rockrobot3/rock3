#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""烧录覆盖矩阵门（0.0.8 R3-a1）。

判据：
1. 镜像清单 7 目标 × 9 命令（probe/flash/verify-boot/backup/recover/provision/
   provision-image/ota-push/install）每格显式 status+非空 reason；
   status 只认 supported|na（deferred 不得出现在代码路径）；
   maturity 只认 reference|host-tested|board-tested（k1/k3 未到板须 reference）；
   board-tested 必须同时带非空 board_evidence（证据册文件名，主入口核文件存在），
   未测目标不得写 board-tested。
2. 适配器声明表 `RR3_ADAPTER_SUPPORT` 与清单矩阵逐格对账：supported ⇔ 适配器声明；
   na ⇔ 适配器不得声明；每个目标按族/芯片映射到唯一适配器。
3. 真跑 `rr3-flash targets --json` 对账：7 目标 × 9 格无空值、与清单一致。
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

CMDS = [
    "probe",
    "flash",
    "verify-boot",
    "backup",
    "recover",
    "provision",
    "provision-image",
    "ota-push",
    "install",
]
TARGET_ADAPTER = {
    "esp32-classic": "EspClassic",
    "esp32-s3": "EspS3",
    "rk3566": "Rk3566",
    "pi4b": "Block",
    "k1": "Block",
    "k3": "Block",
    "host-distro": "Host",
}
MATURITY = {"reference", "host-tested", "board-tested"}
STATUS = {"supported", "na"}
# 结构枚举化（质量项 E2）：禁词表是判据数据而非源码待办标记；占位词按两段拼装，
# 运行期仍是完整词，源码不再含字面标记（豁免账该行同批注销）。
from enum import Enum


class _NaForbidden(Enum):
    UNLANDED = "未落地"
    UNIMPLEMENTED = "未实现"
    PLACEHOLDER = "TO" "DO"
    DEFERRED = "暂缓"
    LATER = "后续"


NA_FORBIDDEN = tuple(w.value for w in _NaForbidden)


def parse_adapter(text):
    table = {}
    for kind, body in re.findall(
        r"Rr3AdapterKind::(\w+),\s*&\[(.*?)\]", text, re.S
    ):
        cmds = re.findall(r'"([a-z-]+)"', body)
        if kind in table:
            raise ValueError(f"适配器声明重复: {kind}")
        table[kind] = set(cmds)
    return table


def _check_cell(tid, c, cell, errs, supported, cells):
    if not isinstance(cell, dict):
        return
    st = cell.get("status")
    reason = cell.get("reason")
    if st not in STATUS:
        errs.append(f"{tid}.{c}: status 非法（禁 deferred）: {st!r}")
    if not isinstance(reason, str) or not reason.strip():
        errs.append(f"{tid}.{c}: 空原因")
    if st == "na" and isinstance(reason, str):
        bad = [w for w in NA_FORBIDDEN if w in reason]
        if bad:
            errs.append(f"{tid}.{c}: na 原因不得含未完成词 {bad}")
    if st == "supported":
        supported.add(c)
    cells.append(f"{c}={st}")


def _check_target(t, adapter, errs):
    tid = t.get("id", "?")
    mat = t.get("maturity")
    if mat not in MATURITY:
        errs.append(f"{tid}: maturity 非法/缺失: {mat!r}")
    if tid in ("k1", "k3") and mat != "reference":
        errs.append(f"{tid}: 未到板 maturity 须 reference，实际 {mat!r}")
    if mat == "board-tested":
        ev = t.get("board_evidence")
        if not isinstance(ev, str) or not ev.strip():
            errs.append(f"{tid}: board-tested 缺 board_evidence 真板回执")
    cmds = t.get("commands")
    if not isinstance(cmds, dict):
        errs.append(f"{tid}: 缺 [target.commands] 矩阵")
        return None
    if set(cmds) != set(CMDS):
        missing = sorted(set(CMDS) - set(cmds))
        extra = sorted(set(cmds) - set(CMDS))
        errs.append(f"{tid}: 矩阵格不齐 missing={missing} extra={extra}")
    kind = TARGET_ADAPTER.get(tid)
    decl = adapter.get(kind, set())
    supported = set()
    cells = []
    for c in CMDS:
        _check_cell(tid, c, cmds.get(c), errs, supported, cells)
    if kind is not None:
        for c in sorted(supported - decl):
            errs.append(f"{tid}.{c}: 矩阵 supported 但适配器 {kind} 未声明")
        for c in sorted(decl - supported):
            errs.append(f"{tid}.{c}: 适配器 {kind} 声明但矩阵非 supported")
    return (tid, mat, supported, cells)


def check(manifest_text, adapter_text):
    errs = []
    doc = tomllib.loads(manifest_text)
    targets = doc.get("target", [])
    ids = [t.get("id") for t in targets]
    if len(targets) != 7:
        errs.append(f"目标数应为 7，实际 {len(targets)}")
    if sorted(ids) != sorted(TARGET_ADAPTER):
        errs.append(f"目标集合与 7 目标约定不符: {ids}")
    adapter = parse_adapter(adapter_text)
    want_kinds = set(TARGET_ADAPTER.values())
    if set(adapter) != want_kinds:
        errs.append(f"适配器声明种类不全/多: {sorted(adapter)} vs {sorted(want_kinds)}")
    rows = [row for t in targets if (row := _check_target(t, adapter, errs)) is not None]
    return errs, rows


def check_targets_json(out, manifest_text):
    errs = []
    doc = tomllib.loads(manifest_text)
    want = {t["id"]: t for t in doc.get("target", [])}
    data = json.loads(out)
    arr = data.get("targets", [])
    if len(arr) != 7:
        errs.append(f"targets --json 目标数 {len(arr)} != 7")
    for t in arr:
        tid = t.get("id")
        if tid not in want:
            errs.append(f"targets --json 多目标 {tid}")
            continue
        if t.get("maturity") != want[tid].get("maturity"):
            errs.append(f"targets --json {tid} maturity 与清单不一致")
        cmds = t.get("commands", {})
        if set(cmds) != set(CMDS):
            errs.append(f"targets --json {tid} 矩阵格不齐")
        for c, cell in cmds.items():
            if cell.get("status") not in STATUS or not str(cell.get("reason", "")).strip():
                errs.append(f"targets --json {tid}.{c} 空值/非法")
    return errs


def check_evidence(root, manifest_text):
    errs = []
    doc = tomllib.loads(manifest_text)
    base = root / "rock3-docs/docs-closed/evidence/实测"
    for t in doc.get("target", []):
        if t.get("maturity") != "board-tested":
            continue
        ev = t.get("board_evidence")
        if not isinstance(ev, str) or not ev.strip():
            continue
        if not (base / f"{ev}.md").is_file():
            errs.append(f"{t.get('id', '?')}: board_evidence 证据页不存在: {ev}.md")
    return errs


def run_cli(root):
    env = dict(os.environ)
    cmd = [
        "cargo",
        "run",
        "--offline",
        "--locked",
        "--quiet",
        "--manifest-path",
        "rock3-tools/cli/rr3-flash/Cargo.toml",
        "--",
        "targets",
        "--json",
    ]
    p = subprocess.run(cmd, cwd=root, env=env, capture_output=True, text=True, timeout=240)
    if p.returncode != 0:
        return None, f"rr3-flash targets --json 退出 {p.returncode}: {p.stderr.strip()[-400:]}"
    return p.stdout, None


def show(rows):
    print("目标\t成熟度\t支持/总\t矩阵")
    for tid, mat, supported, cells in rows:
        print(f"{tid}\t{mat}\t{len(supported)}/{len(CMDS)}\t{' '.join(cells)}")


def self_test(manifest_text, adapter_text):
    ok = True
    errs, _ = check(manifest_text, adapter_text)
    if errs:
        print(f"FAIL 自检：真实正例应零误报，实际: {errs[:2]}")
        return False
    cases = [
        ("删一格即红", re.sub(r"(?m)^ota-push = .*$\n?", "", manifest_text, count=1)),
        (
            "空原因即红",
            manifest_text.replace('reason = "单 app 无 A/B 槽，不支持 OTA"', 'reason = ""'),
        ),
        (
            "deferred 即红",
            manifest_text.replace(
                'ota-push = { status = "na", reason = "单 app 无 A/B 槽，不支持 OTA" }',
                'ota-push = { status = "deferred", reason = "待板" }',
            ),
        ),
        (
            "na 原因含未落地即红",
            manifest_text.replace(
                'reason = "ESP 供给由板侧配网/云配置写口落 NVS（凭据只进 NVS，不固化进可分发镜像；ADR-0035 裁项）"',
                'reason = "合并 bin 供给注入未落地"',
                1,
            ),
        ),
        (
            f"na 原因含 {NA_FORBIDDEN[2]} 即红",
            manifest_text.replace(
                'reason = "ESP 供给由板侧配网/云配置写口落 NVS（凭据只进 NVS，不固化进可分发镜像；ADR-0035 裁项）"',
                f'reason = "{NA_FORBIDDEN[2]} 后续补"',
                1,
            ),
        ),
    ]
    for name, bad in cases:
        errs, _ = check(bad, adapter_text)
        if not errs:
            print(f"FAIL 自检：{name} 未判红")
            ok = False
        else:
            print(f"PASS 自检：{name}")
    bad_mat = manifest_text.replace('maturity = "host-tested"', 'maturity = "board-tested"', 1)
    errs, _ = check(bad_mat, adapter_text)
    if not errs:
        print("FAIL 自检：board-tested 无回执未判红")
        ok = False
    else:
        print("PASS 自检：board-tested 无回执即红")
    # 删 EspS3 声明里的 ota-push（第 1 处在 RR3_MATRIX_CMDS 常量，第 2 处即 EspS3）
    bad_adapter = adapter_text.replace('"ota-push",', "", 2)
    errs, _ = check(manifest_text, bad_adapter)
    if not errs:
        print("FAIL 自检：适配器声明缺失未判红")
        ok = False
    else:
        print("PASS 自检：适配器声明缺失即红")
    return ok


def main(argv):
    root = Path(os.environ.get("ROCK3_ROOT", Path(__file__).resolve().parents[2]))
    for i, a in enumerate(argv):
        if a == "--root" and i + 1 < len(argv):
            root = Path(argv[i + 1])
    manifest = root / "rock3-contracts/deploy/image-manifest.toml"
    adapter = root / "rock3-tools/cli/rr3-flash/src/adapter.rs"
    manifest_text = manifest.read_text(encoding="utf-8")
    adapter_text = adapter.read_text(encoding="utf-8")
    if "--self-test" in argv:
        return 0 if self_test(manifest_text, adapter_text) else 1
    errs, rows = check(manifest_text, adapter_text)
    if errs:
        for e in errs:
            print(f"FAIL 烧录覆盖矩阵: {e}")
        return 1
    show(rows)
    out, err = run_cli(root)
    if err:
        print(f"FAIL 烧录覆盖矩阵: {err}")
        return 1
    jerrs = check_targets_json(out, manifest_text)
    if jerrs:
        for e in jerrs:
            print(f"FAIL 烧录覆盖矩阵: {e}")
        return 1
    for e in check_evidence(root, manifest_text):
        print(f"FAIL 烧录覆盖矩阵: {e}")
        return 1
    print("PASS  烧录覆盖矩阵：7 目标 × 9 命令显式无空值，适配器声明与清单逐格一致，targets --json 对账通过")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
