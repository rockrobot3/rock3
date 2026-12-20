# SPDX-License-Identifier: Apache-2.0
# 叶子仓门禁公共骨架（ADR-0032 P4/P5）。十一份拷贝粘贴的骨架是重复热点主源
# （批851 实测：ci/leaves/*.sh 占全仓重复行 80%+），本文件收拢其中公共面，各
# ci/leaves/*.sh 只留"本仓根 + 本仓专有判据"。
#
# 用法（调用方 `set -uo pipefail` 后 source）：
#   rr3_leaf_init <leaf> <rel-root>      # 建立 rock3_root/root/fail
#   rr3_leaf_need_py <leaf>              # python3 缺位即退（无 tomllib 无从判 TOML）
#   rr3_leaf_git_ok <leaf>               # 不在 git 工作树内即红（无法核对的面不放行）
#   rr3_leaf_abs <leaf> [排除面...]      # 追踪面无本机绝对路径（三模式与伞仓 ⑬ 同表）
#   rr3_leaf_hygiene <leaf> [shell]      # 仓面卫生（shell 档多判展开截断）
#   rr3_leaf_cargo <leaf> <dir> [ws]     # cargo check --locked（ws 档带 --workspace）
#   rr3_leaf_done <leaf>                 # PASS/FAIL 汇总并 exit
# 判据只读写 $root/$fail 两个全局；失败一律 FAIL 行 + fail=1，不中途 exit。
#
# 仓根的定位锚是**本文件**（ci/lib/），不是调用方脚本——函数里的 BASH_SOURCE[0]
# 指向定义处，用它求 ../.. 才会恒等于伞仓根，与调用方从哪个目录起跑无关。

RR3_LEAF_LIB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"

rr3_leaf_init() {
  local leaf="$1" rel="$2"
  if [ -z "$leaf" ] || [ -z "$rel" ]; then
    echo "ERROR: rr3_leaf_init 需要 <leaf> <rel-root> 两个实参" >&2
    exit 1
  fi
  rock3_root="${ROCK3_ROOT:-$(cd "$RR3_LEAF_LIB_DIR/../.." && pwd)}"
  root="$rock3_root/$rel"
  fail=0
}

rr3_leaf_need_py() {
  local leaf="$1"
  if ! command -v python3 >/dev/null 2>&1; then
    echo "FAIL  ${leaf} 叶门禁需要 python3（tomllib 3.11+）" >&2
    exit 1
  fi
}

# 追踪面不得含本机绝对路径（拆叶后伞仓 ⑬ 只看得见自己的索引，叶子自审）。
# 额外排除面由调用方给（最多四条）：持有被禁模式串本体的检测器/自检夹具（与
# 伞仓 ⑬ 排除 self 同口径），本函数不替叶子猜哪些文件"不算"。bash 3.2 下空数组
# `"${a[@]}"` 会触发 set -u 报错，故用 `${x:+word}` 逐条展开（仓内路径无空格）。
rr3_leaf_abs() {
  local leaf="$1" ex1="${2:-}" ex2="${3:-}" ex3="${4:-}" ex4="${5:-}" hit
  # 模式三件与伞仓 ⑬ hyg_paths 同表（批1010 对齐：[A-Za-z0-9._-]+_projects 之前只有伞仓有，
  # 叶面漏判——同一禁令两面必须同一模式集）。
  git -C "$root" grep -IE -n \
    -e '/Users/[A-Za-z0-9._-]+/' \
    -e '/home/[A-Za-z0-9._-]+/' \
    -e '[A-Za-z0-9._-]+_projects' \
    -e 'C:\\Users\\' \
    -- . \
    ${ex1:+":(exclude)$ex1"} ${ex2:+":(exclude)$ex2"} \
    ${ex3:+":(exclude)$ex3"} ${ex4:+":(exclude)$ex4"} >/dev/null 2>&1
  hit=$?
  case "$hit" in
    0)
      echo "FAIL  ${leaf} 仓追踪面含本机绝对路径"
      fail=1
      ;;
    1)
      echo "PASS  ${leaf} 仓追踪面无本机绝对路径"
      ;;
    *)
      # 扫描器自身出错（rc≥2，如不在 git 树/索引损坏）不是"无命中"——fail-closed。
      echo "FAIL  ${leaf} 仓本机路径扫描器执行失败（git grep rc=${hit}）"
      fail=1
      ;;
  esac
}

# 工作树检查：不在 git 树内即红（无法核对的面不放行）。后者由叶子按需接
# `rr3_leaf_abs` / `rr3_leaf_hygiene` / `rr3_leaf_index`。
rr3_leaf_git_ok() {
  local leaf="$1"
  if git -C "$root" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    return 0
  fi
  echo "FAIL  ${leaf} 不在 git 工作树内（门禁拒绝在无法核对的面放行）"
  fail=1
  return 1
}

# 仓面卫生四查：构建目录入册、源码未入册、（可选）shell 变量展开后紧跟非 ASCII、
# 源文件 SPDX 头（Linux 社区规范：每个 .rs 前三行必须有 SPDX 标识符）。
# 四查共用一行 PASS，避免"绿了但哪条没查"的糊账；任一红即点名具体条目。
rr3_leaf_hygiene() {
  local leaf="$1" shell="${2:-}" hy_bad=0 hy_out feat="无构建目录/无未入册源码/无缺 SPDX 头"
  hy_out="$(git -C "$root" ls-files -- . | grep -E '(^|/)(target|build|node_modules)/' | head -5)"
  if [ -n "$hy_out" ]; then
    echo "FAIL  ${leaf} 仓追踪面含构建目录（target/build/node_modules）:"
    printf '%s\n' "$hy_out"
    hy_bad=1
  fi
  hy_out="$(git -C "$root" status --porcelain --untracked-files=normal \
    -- '*.rs' '*.toml' '*.py' '*.json' '*.html' '*.sh' | grep '^??' | head -5)"
  if [ -n "$hy_out" ]; then
    echo "FAIL  ${leaf} 仓源码未入册（度量/构建会漏）:"
    printf '%s\n' "$hy_out"
    hy_bad=1
  fi
  hy_out="$(rr3_leaf_spdx_scan)"
  if [ -n "$hy_out" ]; then
    echo "FAIL  ${leaf} 源文件缺 SPDX 头（Linux 社区规范，前三行须有标识符）:"
    printf '%s\n' "$hy_out"
    hy_bad=1
  fi
  if [ "$shell" = "shell" ]; then
    feat="$feat/无展开截断"
    hy_out="$(rr3_leaf_var_scan)"
    if [ -n "$hy_out" ]; then
      echo "FAIL  ${leaf} 仓 shell 变量展开后紧跟非 ASCII（bash 3.2 下 unbound，须写 \${name}）:"
      printf '%s\n' "$hy_out"
      hy_bad=1
    fi
  fi
  if [ "$hy_bad" -eq 0 ]; then
    echo "PASS  ${leaf} 仓面卫生（${feat}）"
  else
    fail=1
  fi
}

# 追踪 .rs 前三行缺 SPDX 的清单（取前 5 条）。头注释是社区阅读入口，缺了就点名，
# 与"文件头可用中文、代码区少注释"的纪律配套。
rr3_leaf_spdx_scan() {
  git -C "$root" ls-files '*.rs' | while IFS= read -r f; do
    head -3 "$root/$f" | grep -q 'SPDX-License-Identifier' || printf '%s\n' "$f"
  done | head -5
}

# shell 变量展开后紧跟非 ASCII 的扫描（bash 3.2 把 $var 后紧跟的多字节字符并入
# 变量名，展开即 unbound）。判据单点复用伞仓 ⑬ 的 hyg_var_scan_file（同行多变量 /
# 单引号 / 行内注释口径同一），只换枚举面为叶仓追踪面、取前 5 条。
rr3_leaf_var_scan() {
  local scanner="$RR3_LEAF_LIB_DIR/../steps/13.sh"
  if [ ! -f "$scanner" ]; then
    printf '（⑬ 判据单点缺失：%s，展开截断门无法执行）\n' "$scanner"
    return 1
  fi
  . "$scanner"
  git -C "$root" -c core.quotepath=false ls-files '*.sh' | while IFS= read -r f; do
    ( cd "$root" && hyg_var_scan_file "$f" )
  done | head -5
}

# 追踪面与磁盘对账：索引里有、文件没了 = 拆叶/改名漏提交。
rr3_leaf_index() {
  local leaf="$1" gone
  gone="$(git -C "$root" ls-files -z -- . | while IFS= read -r -d '' f; do
    [ -e "$root/$f" ] || printf '%s\n' "$f"
  done | head -5)"
  if [ -n "$gone" ]; then
    echo "FAIL  ${leaf} 仓索引与文件对不上（追踪了不存在的文件）:"
    printf '%s\n' "$gone"
    fail=1
  fi
}

# 编译面：cargo 缺位即红（叶门禁要证明本仓工程能编译，缺工具不是 SKIP 的理由）。
rr3_leaf_cargo() {
  local leaf="$1" dir="$2" mode="${3:-crate}"
  if ! command -v cargo >/dev/null 2>&1; then
    echo "FAIL  ${leaf} 叶门禁需要 cargo（${dir}）" >&2
    fail=1
    return
  fi
  if [ "$mode" = "ws" ]; then
    if ( cd "$root/$dir" && cargo check --locked -q --all-targets --workspace ); then
      echo "PASS  $leaf/$dir workspace 编译"
    else
      echo "FAIL  $leaf/$dir workspace 编译"
      fail=1
    fi
  else
    if ( cd "$root/$dir" && cargo check --locked -q --all-targets ); then
      echo "PASS  $leaf/$dir 编译"
    else
      echo "FAIL  $leaf/$dir 编译"
      fail=1
    fi
  fi
}

rr3_leaf_done() {
  local leaf="$1"
  if [ "$fail" -eq 0 ]; then
    echo "PASS  ${leaf} 叶子仓独立门禁通过"
  else
    echo "FAIL  ${leaf} 叶子仓独立门禁存在失败项" >&2
  fi
  exit "$fail"
}

# 模块叶标准流程（六模块同形）：结构判据 → 索引对账 → 追踪面 → 仓面卫生 → 收尾。
# 仓根取 `rock3-modules/<leaf>`；模块名由 leaf_module_check.py 从目录名派生。
rr3_leaf_module() {
  local rel="$1" leaf
  leaf="$(basename "$rel")"
  rr3_leaf_init "$leaf" "$rel"
  rr3_leaf_need_py "$leaf"
  if python3 "$RR3_LEAF_LIB_DIR/leaf_module_check.py" "$root"; then
    :
  else
    echo "FAIL  ${leaf} 仓结构与语法"
    fail=1
  fi
  if rr3_leaf_git_ok "$leaf"; then
    rr3_leaf_index "$leaf"
    rr3_leaf_abs "$leaf"
    rr3_leaf_hygiene "$leaf"
  fi
  rr3_leaf_done "$leaf"
}

# 自检（S22-4）：grep 出错不得当 PASS；/home/<user>/ 合成夹具必须命中。
rr3_leaf_selftest() {
  local td ok=0 plain repo clean vs
  td="$(mktemp -d)" || return 1
  plain="$td/plain"; repo="$td/repo"; clean="$td/clean"
  mkdir -p "$plain" "$repo" "$clean"
  git -C "$repo" init -q && printf 'p /home/tester/proj\n' > "$repo/a.txt" \
    && git -C "$repo" add -A >/dev/null 2>&1
  git -C "$clean" init -q && printf 'ok\n' > "$clean/a.txt" \
    && git -C "$clean" add -A >/dev/null 2>&1
  if ( root="$plain"; fail=0; rr3_leaf_abs fake >/dev/null; [ "$fail" -eq 1 ] ); then
    echo "PASS  leaf_common 自检：git grep 错误判红（不当 PASS）"
  else
    echo "FAIL  leaf_common 自检：git grep 错误被当 PASS"
    ok=1
  fi
  if ( root="$repo"; fail=0; rr3_leaf_abs fake >/dev/null; [ "$fail" -eq 1 ] ); then
    echo "PASS  leaf_common 自检：/home/<user>/ 合成夹具命中路径门"
  else
    echo "FAIL  leaf_common 自检：/home/<user>/ 合成夹具漏判"
    ok=1
  fi
  if ( root="$clean"; fail=0; rr3_leaf_abs fake >/dev/null; [ "$fail" -eq 0 ] ); then
    echo "PASS  leaf_common 自检：干净仓不误报"
  else
    echo "FAIL  leaf_common 自检：干净仓误报"
    ok=1
  fi
  vs="$td/vscan"
  mkdir -p "$vs"
  git -C "$vs" init -q && printf 'echo "$ok" "$v中"\n' > "$vs/a.sh" \
    && git -C "$vs" add -A >/dev/null 2>&1
  if ( root="$vs"; out="$(rr3_leaf_var_scan)"; [ -n "$out" ] ); then
    echo "PASS  leaf_common 自检：同行多变量展开截断被扫出"
  else
    echo "FAIL  leaf_common 自检：同行多变量展开截断漏判"
    ok=1
  fi
  rm -rf "$td"
  return "$ok"
}

if [ "${BASH_SOURCE[0]}" = "$0" ] && [ "${1:-}" = "--self-test" ]; then
  rr3_leaf_selftest
  exit $?
fi
