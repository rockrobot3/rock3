#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# rock3-hardware 叶子仓独立门禁（ADR-0032 P4）。
# hardware 是纯数据叶：判据只到"TOML/JSON 可解析、索引与事实表对得上、
# 追踪面无本机绝对路径"。跨仓判据（装配单/模块消费硬件事实）留在伞仓聚合门。
# 公共骨架见 ci/lib/leaf_common.sh；解析面见 ci/lib/leaf_parse.py。
set -uo pipefail
. "$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/../lib" && pwd)/leaf_common.sh"
rr3_leaf_init rock3-hardware rock3-hardware
rr3_leaf_need_py rock3-hardware

if PYTHONPATH="$RR3_LEAF_LIB_DIR" python3 - "$root" <<'PY'
import pathlib
import sys
import tomllib

from leaf_parse import rr3_parse_tree, rr3_report, rr3_required

root = pathlib.Path(sys.argv[1])
bad = rr3_parse_tree(root)
bad += rr3_required(root, ("README.md", "index.toml", "machines/default.toml"))

KINDS = {"reference", "product", "rig", "devkit"}
MODES = {"host", "rtos", "bare"}
DOMAINS = {
    "soc": "soc",
    "board": "boards",
    "component": "components",
    "interconnect": "interconnects",
    "harness": "harnesses",
}
try:
    index = tomllib.loads((root / "index.toml").read_text(encoding="utf-8"))
    rows = index.get("machine", [])
    if not rows:
        bad.append("index.toml 无 [[machine]] 条目（名册打空即门禁失效）")
    seen = set()
    for row in rows:
        name = row.get("name")
        for key in ("name", "kind", "mode", "file"):
            if not row.get(key):
                bad.append(f"index.toml 条目缺 {key}: {row}")
        if name in seen:
            bad.append(f"index.toml 重复机名: {name}")
        seen.add(name)
        if row.get("kind") and row["kind"] not in KINDS:
            bad.append(f"{name}: kind={row['kind']!r} 不在 {sorted(KINDS)}")
        if row.get("mode") and row["mode"] not in MODES:
            bad.append(f"{name}: mode={row['mode']!r} 不在 {sorted(MODES)}")
        if row.get("file") and not (root / row["file"]).is_file():
            bad.append(f"{name}: 事实表 {row['file']} 不存在")

    domain_names = {}
    for key, subdir in DOMAINS.items():
        items = index.get(key, [])
        if not items:
            bad.append(f"index.toml 无 [[{key}]] 条目（六域须全量登记）")
        names = set()
        for row in items:
            name = row.get("name")
            for field in ("name", "file"):
                if not row.get(field):
                    bad.append(f"index.toml [[{key}]] 条目缺 {field}: {row}")
            if name in names:
                bad.append(f"index.toml [[{key}]] 重复名: {name}")
            names.add(name)
            if row.get("file"):
                if not row["file"].startswith(subdir + "/"):
                    bad.append(f"{key}/{name}: file={row['file']} 不在 {subdir}/")
                elif not (root / row["file"]).is_file():
                    bad.append(f"{key}/{name}: 事实表 {row['file']} 不存在")
        domain_names[key] = names

    socs = domain_names.get("soc", set())
    boards = domain_names.get("board", set())
    machines = seen
    harnesses = domain_names.get("harness", set())
    for row in index.get("board", []):
        if row.get("soc") and row["soc"] not in socs:
            bad.append(f"board/{row.get('name')}: soc={row['soc']!r} 未在 [[soc]] 登记")
    for row in index.get("component", []):
        if row.get("board") and row["board"] not in boards:
            bad.append(f"component/{row.get('name')}: board={row['board']!r} 未在 [[board]] 登记")
    for row in index.get("harness", []):
        if row.get("machine") and row["machine"] not in machines:
            bad.append(f"harness/{row.get('name')}: machine={row['machine']!r} 未在 [[machine]] 登记")
    for row in rows:
        if row.get("board") and row["board"] not in boards:
            bad.append(f"machine/{row.get('name')}: board={row['board']!r} 未在 [[board]] 登记")
        if row.get("harness") and row["harness"] not in harnesses:
            bad.append(f"machine/{row.get('name')}: harness={row['harness']!r} 未在 [[harness]] 登记")
except Exception as exc:  # noqa: BLE001
    bad.append(f"index.toml 读取失败: {exc}")

rr3_report(bad)
print("PASS  rock3-hardware 仓六域名册与事实表对得上")
PY
then
  :
else
  echo "FAIL  rock3-hardware 仓结构与语法"
  fail=1
fi

if rr3_leaf_git_ok rock3-hardware; then
  rr3_leaf_abs rock3-hardware
  rr3_leaf_hygiene rock3-hardware shell
fi
rr3_leaf_done rock3-hardware
