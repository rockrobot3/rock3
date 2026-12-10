#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# rock3-modules 管理仓门禁（ADR-0032 裁定 6）。
# 只判本域清单与叶子在位；各模块叶的独立门禁集中在 ci/leaves/rr3-*.sh，由伞仓聚合执行；
# 不复制任何模块内部判据。名册四查与 docs 管理仓共用 ci/lib/leaf_admin.py。
set -uo pipefail
. "$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/../lib" && pwd)/leaf_common.sh"
rr3_leaf_init rock3-modules rock3-modules
rr3_leaf_need_py rock3-modules

if PYTHONPATH="$RR3_LEAF_LIB_DIR" python3 - "$root" <<'PY'
import pathlib
import sys

from leaf_admin import rr3_gate_bad, rr3_manifest, rr3_repo_bad, rr3_row_bad

root = pathlib.Path(sys.argv[1])
data = rr3_manifest(root, "modules.toml")
bad = rr3_repo_bad(data, "modules.toml")
leaves = data.get("leaf") or {}
if not leaves:
    bad.append("modules.toml 无 [leaf.*] 条目")

seen_names, seen_paths = set(), set()
for key, leaf in leaves.items():
    row_bad, name, rel, ok = rr3_row_bad(key, leaf, seen_names, seen_paths)
    bad += row_bad
    if not ok:
        continue
    if not (root / rel).is_dir():
        bad.append(f"{name}: 挂载路径不存在 {rel}")
    bad += rr3_gate_bad(root, name)

if not (root / "README.md").is_file():
    bad.append("管理仓缺少 README.md")

if bad:
    print("\n".join(f"  {item}" for item in bad))
    sys.exit(1)
print(f"PASS  modules.toml 声明 {len(leaves)} 个叶子，路径/远端/门禁在位")
PY
then
  :
else
  echo "FAIL  rock3-modules 管理仓清单"
  fail=1
fi
rr3_leaf_done rock3-modules
