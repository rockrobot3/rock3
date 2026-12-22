#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# rock3-tools 叶子仓独立门禁（ADR-0032 P4）。
# ci/check.sh 是**伞仓**判据（读 rock3-base/、rock3-modules/、rock3-docs/ 等固定挂载点），
# 不能兼任叶门禁；本文件只判 tools 仓自己能判的面：
#   脚本语法（bash -n）、Python 语法、TOML/JSON 可解析、必需件在位、追踪面无本机绝对路径。
# 不编译 Cargo 工程：tools 各 crate 以 ../../../rock3-base/... 路径依赖 base 叶，
# 只能在伞仓挂载下编译，编译面由伞仓 ④ 与 base 叶门禁覆盖。
# 公共骨架见 ci/lib/leaf_common.sh；解析面见 ci/lib/leaf_parse.py。
set -uo pipefail
. "$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/../lib" && pwd)/leaf_common.sh"
rr3_leaf_init rock3-tools rock3-tools
rr3_leaf_need_py rock3-tools

if PYTHONPATH="$RR3_LEAF_LIB_DIR" python3 - "$root" <<'PY'
import pathlib
import sys

from leaf_parse import rr3_parse_tree, rr3_report, rr3_required

root = pathlib.Path(sys.argv[1])
bad = rr3_parse_tree(root)
bad += rr3_required(root, (
    "README.md",
    "cli/rr3-ctl/Cargo.toml",
    "cli/rr3-flash/Cargo.toml",
    "deploy/image-manifest-gen.py",
    "deploy/flasher/Dockerfile",
    "deploy/flasher/flasher-tools.toml",
    "deploy/flasher/99-rockrobot3.rules",
    "sim/rr3-sim/Cargo.toml",
    "harness/rr3-sentinel-harness/Cargo.toml",
))
rr3_report(bad)
print("PASS  rock3-tools 仓 TOML/JSON 可解析，必需件在位")
PY
then
  :
else
  echo "FAIL  rock3-tools 仓结构与语法"
  fail=1
fi

# bash -n：只解析不执行，扫全部追踪脚本（target 下的构建拷贝不算）。
sh_bad=0
while IFS= read -r -d '' f; do
  if ! bash -n "$f"; then
    echo "FAIL  bash -n: ${f#"$root"/}"
    sh_bad=1
  fi
done < <(find "$root" -name '*.sh' -not -path '*/target/*' -print0 | sort -z)
if [ "$sh_bad" -eq 0 ]; then
  echo "PASS  rock3-tools 仓 shell 语法"
else
  fail=1
fi

# Python 语法：用 compile() 只解析，不落 __pycache__。
if PYTHONPATH="$RR3_LEAF_LIB_DIR" python3 - "$root" <<'PY'
import pathlib
import sys

root = pathlib.Path(sys.argv[1])
bad = 0
for path in sorted(root.rglob("*.py")):
    if "target" in path.parts:
        continue
    try:
        compile(path.read_text(encoding="utf-8"), str(path), "exec")
    except SyntaxError as exc:
        print(f"FAIL  python 语法: {path.relative_to(root)}:{exc.lineno}: {exc.msg}")
        bad += 1
if bad:
    sys.exit(1)
print("PASS  rock3-tools 仓 Python 语法")
PY
then
  :
else
  fail=1
fi

if rr3_leaf_git_ok rock3-tools; then
  # 两个检测器、⑬ 步骤体与本门禁自身持有被禁模式串（自检夹具/判据），
  # 与伞仓 ⑬ 排除 self 同口径。
  rr3_leaf_abs rock3-tools \
    ci/audit/commit_msg_audit.py ci/audit/path_scan.py ci/steps/13.sh ci/leaf-check.sh
  rr3_leaf_hygiene rock3-tools shell
fi
rr3_leaf_done rock3-tools
