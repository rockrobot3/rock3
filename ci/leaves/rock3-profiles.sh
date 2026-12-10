#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# rock3-profiles 叶子仓独立门禁（ADR-0032 P4）。
# profiles 是纯数据叶：判据只到"TOML/JSON 可解析、索引与装配单对得上、
# 追踪面无本机绝对路径"。machine 指向 hardware 名册属跨仓判据，留在伞仓聚合门。
# 公共骨架见 ci/lib/leaf_common.sh；解析面见 ci/lib/leaf_parse.py。
set -uo pipefail
. "$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/../lib" && pwd)/leaf_common.sh"
rr3_leaf_init rock3-profiles rock3-profiles
rr3_leaf_need_py rock3-profiles

if PYTHONPATH="$RR3_LEAF_LIB_DIR" python3 - "$root" <<'PY'
import pathlib
import sys
import tomllib

from leaf_parse import rr3_parse_tree, rr3_report, rr3_required

root = pathlib.Path(sys.argv[1])
bad = rr3_parse_tree(root)
bad += rr3_required(root, ("README.md", "index.toml", "reference/default.toml"))

KINDS = {"reference", "product", "rig", "variant"}
MODES = {"host", "rtos"}
try:
    index = tomllib.loads((root / "index.toml").read_text(encoding="utf-8"))
    rows = index.get("profile", [])
    if not rows:
        bad.append("index.toml 无 [[profile]] 条目（名册打空即门禁失效）")
    seen = set()
    for row in rows:
        name = row.get("name")
        for key in ("name", "kind", "mode", "machine", "file"):
            if not row.get(key):
                bad.append(f"index.toml 条目缺 {key}: {row}")
        if name in seen:
            bad.append(f"index.toml 重复装配单名: {name}")
        seen.add(name)
        if row.get("kind") and row["kind"] not in KINDS:
            bad.append(f"{name}: kind={row['kind']!r} 不在 {sorted(KINDS)}")
        if row.get("mode") and row["mode"] not in MODES:
            bad.append(f"{name}: mode={row['mode']!r} 不在 {sorted(MODES)}")
        if row.get("file") and not (root / row["file"]).is_file():
            bad.append(f"{name}: 装配单 {row['file']} 不存在")
except Exception as exc:  # noqa: BLE001
    bad.append(f"index.toml 读取失败: {exc}")

rr3_report(bad)
print("PASS  rock3-profiles 仓 TOML/JSON 可解析，索引与装配单对得上")
PY
then
  :
else
  echo "FAIL  rock3-profiles 仓结构与语法"
  fail=1
fi

if rr3_leaf_git_ok rock3-profiles; then
  rr3_leaf_abs rock3-profiles
  rr3_leaf_hygiene rock3-profiles shell
fi
rr3_leaf_done rock3-profiles
