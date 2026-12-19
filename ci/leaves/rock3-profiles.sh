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

KIND_DIRS = {
    "reference": "reference",
    "product": "products",
    "rig": "rigs",
    "variant": "variants",
}
KINDS = set(KIND_DIRS)
MODES = {"host", "rtos"}
try:
    index = tomllib.loads((root / "index.toml").read_text(encoding="utf-8"))
    rows = index.get("profile", [])
    rows_bad, _ = rr3_index_rows(
        root, index, "profile", ("name", "kind", "mode", "machine", "file"),
        KINDS, MODES, "装配单", "装配单")
    bad += rows_bad
    # kind 目录一致性（S21）：kind 决定子目录，索引指错目录时反向封闭会误判漏文件。
    for row in rows:
        kind = row.get("kind")
        file = row.get("file") or ""
        want_dir = KIND_DIRS.get(kind)
        if want_dir and not file.startswith(want_dir + "/"):
            bad.append(
                f"profile/{row.get('name')}: kind={kind!r} 的 file={file} 不在 {want_dir}/"
                "（kind 与目录须一致）"
            )
    # 反向封闭（裁定 1）：磁盘上每个装配单 *.toml 必须在索引有登记，缺索引不生效。
    registered = {row["file"] for row in rows if row.get("file")}
    on_disk = {
        p.relative_to(root).as_posix()
        for p in root.rglob("*.toml")
        if p.relative_to(root).as_posix() != "index.toml"
    }
    for stray in sorted(on_disk - registered)[:5]:
        bad.append(f"装配单域存在未登记文件（裁定 1 封闭性）: {stray}")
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
