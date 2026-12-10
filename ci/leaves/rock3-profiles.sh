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

from leaf_parse import rr3_index_rows, rr3_parse_tree, rr3_report, rr3_required

root = pathlib.Path(sys.argv[1])
bad = rr3_parse_tree(root)
bad += rr3_required(root, ("README.md", "index.toml", "reference/default.toml"))

KINDS = {"reference", "product", "rig", "variant"}
MODES = {"host", "rtos"}
try:
    index = tomllib.loads((root / "index.toml").read_text(encoding="utf-8"))
    rows_bad, _ = rr3_index_rows(
        root, index, "profile", ("name", "kind", "mode", "machine", "file"),
        KINDS, MODES, "装配单", "装配单")
    bad += rows_bad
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
