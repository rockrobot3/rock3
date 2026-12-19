# SPDX-License-Identifier: Apache-2.0
# ⑬ 仓面卫生门（追踪面本机路径 / 构建目录 / 未入册源码 / shell 展开截断 /
#    提交信息与提交身份 / include 相对路径可解析；扫描器错误按 fail-closed 计红）。
# 由 check.sh 在启动段 source；函数读写入口的全局 fail 与 root。
# 六个检查各成一个函数（单函数 <50 行），编排与 fail 汇总留在 rr3_step_13。

# python3 缺位分诊（S22）：CI 内缺工具即红（fail-closed），本机显式 SKIP 不静默放行。
# 返回 0=在位；1=本机 SKIP（已打印）；2=CI FAIL（已打印并置 hyg_fail）。
hyg_py_ready() {
  command -v python3 >/dev/null 2>&1 && return 0
  if [ "${CI:-}" = "true" ] || [ "${RR3_CI_STRICT:-}" = "1" ]; then
    printf 'FAIL  ⑬ python3 缺位——%s（CI 内缺工具即红，fail-closed）\n' "$1" >&2
    hyg_fail=1
    return 2
  fi
  printf 'SKIP  ⑬ python3 缺位——%s（本机跳过；CI 内缺工具即红）\n' "$1"
  return 1
}

# 两份规则文档的窄扫（批447）：它们要在**反例书写**里引用被禁模式，此前整文件
# 排除——真泄漏写进这两份文件即静默放过。剥除按 markdown 语义（围栏代码块整段、
# 行内代码按等长反引号配对、可跨行），判据单点在 audit/path_scan.py：逐字符开关
# 会在正文出现不成对字面反引号时整段错位（批447 实测）。工具失败按 fail-closed 红。
hyg_doc_scan() {
  local py out rc
  hyg_py_ready "规则正文/回执窄扫" || return $?
  py="$root/ci/audit/path_scan.py"
  out="$(python3 "$py" 2>&1)"
  rc=$?
  case "$rc" in
    0) return 0 ;;
    1) printf '%s\n' "$out"; return 0 ;;
    *)
      # 诊断必须走 stderr：本函数常在 `$(...)` 里被调用，stdout 会被捕获吞掉
      # （2026-12-09 实证：工具错误 → 整门红而日志零输出）。
      printf 'FAIL  ⑬ 规则正文/回执窄扫失败（rc=%s）: %s\n' "$rc" \
        "$(printf '%s' "$out" | head -2)" >&2
      return 3
      ;;
  esac
}

hyg_repo_scan() { # 代码面扫描相位（批1032 拆相位）：git grep + rc 分诊 + 管道级豁免过滤
  local hy_rc
  # --recurse-submodules（批1010 缺口修复，同 ⑨-e 批1009）：嵌套叶 rr3-* 七件与
  # 基座五叶是真生产码面，伞仓 git grep 默认不下钻子模块——硬编码本机路径落在
  # 叶仓将假绿。豁免走**管道级文件过滤**：recurse 下 pathspec exclude 对子模块
  # 内文件的匹配不可靠（实测同命令两次结果不一致），文件级 grep -v 确定性单点。
  # core.quotepath=false：中文文件名保持可读（八进制转义会破坏读者定位）。
  # 规则正文/回执册/泄漏规则表 = 规则叙述与历史账（引用被禁模式串属合法）；
  # 检测器/骨架 = 模式词形本体；余皆自净（叙述禁抄字面量）。
  hy_path="$(git -c core.quotepath=false grep -IE -n --recurse-submodules \
    -e '/Users/[A-Za-z0-9._-]+/' \
    -e '/home/[A-Za-z0-9._-]+/' \
    -e '[A-Za-z0-9._-]+_projects' \
    -e 'C:\\\\Users\\\\' \
    -- . 2>&1)"
  hy_rc=$?
  case "$hy_rc" in
    0|1) ;;
    *)
      printf 'FAIL  ⑬ 本机路径扫描器执行失败（git grep 退出码 %s）:\n%s\n' \
        "$hy_rc" "$(printf '%s\n' "$hy_path" | head -3)"
      hyg_fail=1
      return 1
      ;;
  esac
  # 豁免面：规则正文/回执/泄漏规则表、检测器自身与骨架；另两处 Rust 单测夹具的
  # 伪造 `/home/u`（非本机真实路径，S22 纳入 /home/<user>/ 判据时按测试夹具登记）。
  hy_path="$(printf '%s\n' "$hy_path" | grep -vE \
    '^rock3-docs/docs-closed/process/(conventions|conventions-receipts)\.md:|^rock3-docs/docs-closed/leak-rules\.toml:|^ci/steps/13\.sh:|^ci/audit/(commit_msg_audit|path_scan)\.py:|^ci/leaves/|^ci/lib/leaf_common\.sh:|^rock3-modules/rr3-brain/src/adapters/cloud/cfg\.rs:|^rock3-modules/rr3-interact/src/adapters/panel/secrets/tests\.rs:')"
  hy_path="$(printf '%s\n' "$hy_path" | grep -v '^$' | head -5)"
}

hyg_paths() {
  local self hy_path hy_doc hy_doc_rc
  # 步骤体自身与检测器必须排除（它们持有模式串本身）。BASH_SOURCE 在 zsh
  # source 时为空——曾因此把排除面变成"排除全部"而本地恒绿（2026-11-25 实证），
  # 故空值回落到固定路径，宁可点名也不静默放行。
  # ci/leaves/ 与 ci/lib/leaf_common.sh 同属"叶门禁骨架"：路径判据本体住在那两处
  # （批851 把十一份骨架收进 leaf_common.sh，排除面随判据走）。
  self="${BASH_SOURCE[0]:-ci/steps/13.sh}"
  [ -n "$self" ] || self=ci/steps/13.sh
  case "$self" in "$root"/*) self="${self#"$root"/}" ;; esac
  hyg_repo_scan || return
  hy_doc="$(hyg_doc_scan)"
  hy_doc_rc=$?
  case "$hy_doc_rc" in
    0) ;;
    1) hy_doc="" ;;   # 本机 SKIP 已在函数内明示
    2) hyg_fail=1; hy_doc="" ;;   # CI 缺工具已 FAIL
    3)
      # 诊断已在 hyg_doc_scan 里走 stderr 打出；捕获面若有残余内容一并回显，
      # 不留"红而无线索"的形态。
      [ -z "$hy_doc" ] || printf '%s\n' "$hy_doc"
      hyg_fail=1
      hy_doc=""
      ;;
    *) hyg_fail=1; hy_doc="" ;;
  esac
  hy_path="$(printf '%s\n%s\n' "$hy_path" "$hy_doc" | grep -v '^$' | head -5)"
  if [ -n "$hy_path" ]; then
    printf 'FAIL  ⑬ 追踪文件含本机开发路径（规则 7-b：不得暴露本地路径）:\n%s\n' \
      "$hy_path"
    hyg_fail=1
  elif [ "$hyg_fail" -eq 0 ]; then
    printf 'PASS  ⑬ 追踪文件无本机开发路径（规则正文/回执仅行内代码反例豁免）\n'
  fi
}

hyg_build_dirs() {
  local hy_dir hy_all
  # 枚举面扩到工作区（批1117，与 hyg_expansion 同批的第二处）：原 `git ls-files`
  # 只看伞仓索引，叶仓把 target/ 或 build/ 追踪了不会报——叶仓独立门禁虽有同判据
  # （lib/leaf_common.sh），但那只在"叶子门禁"路径上跑，⑬ 单跑时是空面。
  hyg_py_ready "构建目录门"
  case $? in
    0) ;;
    2) hyg_fail=1; return ;;
    *) return ;;
  esac
  hy_all="$(python3 "$root/ci/audit/workspace_files.py" 2>&1)" || {
    printf 'FAIL  ⑬ 工作区枚举失败（构建目录门失效）：%s\n' \
      "$(printf '%s' "$hy_all" | head -2)" >&2
    hyg_fail=1
    return
  }
  if [ -z "$hy_all" ]; then
    printf 'FAIL  ⑬ 枚举结果为空（构建目录门打空不放行）\n' >&2
    hyg_fail=1
    return
  fi
  hy_dir="$(printf '%s\n' "$hy_all" | grep -E '(^|/)(target|build|node_modules)/' | head -5)"
  if [ -n "$hy_dir" ]; then
    printf 'FAIL  ⑬ 构建目录被追踪（源码区严禁构建产物）:\n%s\n' "$hy_dir"
    hyg_fail=1
  else
    printf 'PASS  ⑬ 追踪面无构建目录（target/build/node_modules；含叶仓与嵌套叶）\n'
  fi
}

# 未入册源码门（B8 审计：⑫ 度量只读 `git ls-files`，新源码没 `git add` 就
# 不进度量、也不进构建——白名单策略下它连 `git status` 都不显眼，属静默漏面。
# 这里只点源码类扩展名，忽略目录（.trae/ 等）不误报）。
hyg_unregistered() {
  local hy_new hy_rc hy_repo hy_pref hy_bad=0 hy_repos
  # 叶仓覆盖（批1118）：原只在伞仓根跑 `git status`——子模块的脏状态在父仓只是一个
  # ` m <path>`，**不展开内部未追踪文件**，于是 16 个工作树里新写没 add 的源码全部
  # 静默漏面。这条门的职责恰恰是拦这种"写了没入册"（不进度量、不进构建、白名单
  # 策略下连 `git status` 都不显眼），却在主代码面上空转——索引盲区第七处。
  # 仓库清单走 workspace_files.py --repos（与提交面卫生同一份发现逻辑）：各自写
  # 一遍 `git submodule status` 会在"未初始化/缺席"的语义上漂移（批1119 收敛）。
  hyg_py_ready "未入册源码门"
  case $? in
    0) ;;
    2) hyg_fail=1; return ;;
    *) return ;;
  esac
  if ! hy_repos="$(python3 "$root/ci/audit/workspace_files.py" --repos 2>&1)"; then
    printf 'FAIL  ⑬ 工作树枚举失败（未入册源码门失效）：%s\n' \
      "$(printf '%s' "$hy_repos" | head -2)" >&2
    hyg_fail=1
    return
  fi
  while IFS= read -r hy_repo; do
    [ -n "$hy_repo" ] || continue
    [ "$hy_repo" = "." ] && hy_repo=""
    hy_pref=""
    [ -n "$hy_repo" ] && hy_pref="$hy_repo/"
    hy_new="$(git -C "${hy_repo:-.}" status --porcelain --untracked-files=normal -- \
      '*.rs' '*.toml' '*.py' '*.html' '*.sh' 2>&1)"
    hy_rc=$?
    if [ "$hy_rc" -ne 0 ]; then
      printf 'FAIL  ⑬ 未入册源码扫描器执行失败（%s，git status 退出码 %s）:\n%s\n' \
        "$hy_pref" "$hy_rc" "$(printf '%s\n' "$hy_new" | head -3)"
      hyg_fail=1
      return
    fi
    hy_new="$(printf '%s\n' "$hy_new" | grep '^??' | sed "s|^?? |${hy_pref}|" | head -5)"
    if [ -n "$hy_new" ]; then
      printf 'FAIL  ⑬ 源码未入册（度量/构建会漏，先 git add）：\n%s\n' "$hy_new"
      hy_bad=1
    fi
  done <<<"$hy_repos"
  if [ "$hy_bad" -ne 0 ]; then
    hyg_fail=1
  else
    printf 'PASS  ⑬ 源码面无非入册新件（rs/toml/py/html/sh；含叶仓与嵌套叶）\n'
  fi
}

# shell 展开截断门（2026-11-15 实测补齐）：`$name` 紧跟非 ASCII 字节时，bash 3.2
# （macOS 默认 /bin/bash）在 C locale 下把多字节首字节并进变量名，`set -u` 当场
# unbound——stage-image.sh 末行 `$out（arch=…` 即在开发机退 1，而 CI 的 bash 5
# 不复现（本地红、CI 绿，比反向更难查）。判据：可执行行（整行注释跳过）里出现
# `$标识符` 紧跟非 ASCII 即红；写法统一 `${标识符}`，语义完全不变。
# 枚举面扩到工作区（批1116）：原用伞仓 `git ls-files '*.sh'`（110 件），结构迁移后
# 20 件叶仓脚本（rock3-base/os/buildroot、rock3-tools/deploy 等）不在扫面——与
# 批1110 语法门同型，当时只换了语法门的枚举器，同一文件里的这条漏了。判据与
# awk 正文零改动，只换枚举器；枚举失败/打空 fail-closed（打空不放行）。
hyg_var_scan_file() { # <文件>：扫全部 $name（含同行多个），跳过注释/单引号/${...} 形态
  LC_ALL=C awk -v F="$1" '
    {
      line=$0; n=length(line); i=1
      while (i <= n) {
        c=substr(line,i,1)
        if (c == "\\") { i+=2; continue }
        if (c == "\047") {
          j=index(substr(line,i+1), "\047")
          i = j > 0 ? i+j+1 : n+1
          continue
        }
        if (c == "#" && (i == 1 || substr(line,i-1,1) ~ /[ \t;|&(]/)) break
        if (c != "$") { i++; continue }
        if (substr(line,i+1,1) == "{") {
          d=1; j=i+2
          while (j <= n && d > 0) {
            cc=substr(line,j,1)
            if (cc == "{") d++
            else if (cc == "}") d--
            j++
          }
          i=j; continue
        }
        rest=substr(line,i+1)
        if (match(rest, /^[A-Za-z_][A-Za-z0-9_]*/)) {
          a=i+1+RLENGTH
          if (a <= n && substr(line,a,1) !~ /^[ -~]$/) { print F ": " line; break }
          i=a; continue
        }
        i++
      }
    }' "$1" 2>/dev/null
}

hyg_expansion() {
  local hy_files hy_sh
  hyg_py_ready "展开截断门"
  case $? in
    0) ;;
    2) hyg_fail=1; return ;;
    *) return ;;
  esac
  hy_files="$(python3 "$root/ci/audit/workspace_files.py" '*.sh' 2>&1)" || {
    printf 'FAIL  ⑬ 工作区枚举失败（展开截断门失效）：%s\n' \
      "$(printf '%s' "$hy_files" | head -2)" >&2
    hyg_fail=1
    return
  }
  if [ -z "$hy_files" ]; then
    printf 'FAIL  ⑬ 枚举结果为空（展开截断门打空不放行）\n' >&2
    hyg_fail=1
    return
  fi
  hy_sh="$(printf '%s\n' "$hy_files" | while IFS= read -r f; do
    hyg_var_scan_file "$f"
  done | head -5)"
  if [ -n "$hy_sh" ]; then
    printf 'FAIL  ⑬ shell 变量展开后紧跟非 ASCII（bash 3.2 下 unbound，须写 ${name}）:\n%s\n' "$hy_sh"
    hyg_fail=1
  else
    printf 'PASS  ⑬ shell 展开截断（$name 后接 ASCII 或写成 ${name}）\n'
  fi
}

# 提交面卫生（2026-11-25 补盲区）：git grep 只扫追踪文件，提交对象与提交身份
# 不在其面内。判据落在 commit_msg_audit.py（豁免表只减不增，新增命中即红）。
hyg_commits() {
  local hy_out hy_rc
  hyg_py_ready "提交面卫生"
  case $? in
    0) ;;
    2) hyg_fail=1; return ;;
    *) return ;;
  esac
  hy_out="$(python3 "$root/ci/audit/commit_msg_audit.py" 2>&1)"
  hy_rc=$?
  case "$hy_rc" in
    0) printf 'PASS  ⑬ %s\n' "$hy_out" ;;
    3) printf 'SKIP  ⑬ 非 git 仓库——提交面卫生不执行\n' ;;
    *)
      printf 'FAIL  ⑬ 提交面卫生（提交信息/身份含本机标识或豁免失效）:\n%s\n' "$hy_out"
      hyg_fail=1
      ;;
  esac
}

# 内部引用可解析门（批430）：搬层搬家忘改 include 相对路径是编译期才炸的错，
# 在推送前的 ⑬ 步显形；判据单点在 audit/include_paths.py。
hyg_includes() {
  local hy_out hy_rc
  hyg_py_ready "include 路径门"
  case $? in
    0) ;;
    2) hyg_fail=1; return ;;
    *) return ;;
  esac
  hy_out="$(python3 "$root/ci/audit/include_paths.py" 2>&1)"
  hy_rc=$?
  if [ "$hy_rc" -eq 0 ]; then
    printf 'PASS  ⑬ %s\n' "$hy_out"
  else
    printf 'FAIL  ⑬ include 路径门（搬层后相对路径落空）:\n%s\n' "$hy_out"
    hyg_fail=1
  fi
}

hyg_syntax() { # 脚本语法门（批1110）：全部追踪 .sh（含叶仓）bash -n，单点在平台脚本
  local out rc
  hyg_py_ready "脚本语法门（工作区枚举器）"
  case $? in
    0) ;;
    2) hyg_fail=1; return ;;
    *) return ;;
  esac
  out="$(bash ci/platform/sh-syntax.sh 2>&1)"
  rc=$?
  printf '%s\n' "$out"
  [ "$rc" -eq 0 ] || hyg_fail=1
}

rr3_step_13() {
  hyg_fail=0
  if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    hyg_paths
    hyg_build_dirs
    hyg_unregistered
    hyg_expansion
    hyg_commits
    hyg_includes
    hyg_syntax
  else
    printf 'SKIP  ⑬ 非 git 工作树——仓面卫生门不执行\n'
  fi
  if [ "$hyg_fail" -ne 0 ]; then
    fail=1
  fi
}

# 自检（S22/S23）：缺工具 CI 红/本机 SKIP、空扫面与解析错误红、/home 合成夹具命中、
# 同行多变量与 ${...} 形态扫描。
hyg_selftest() {
  local td ok=0 out
  td="$(mktemp -d)" || return 1
  printf 'echo "$ok $bad中"\n' > "$td/bad.sh"
  printf 'echo "${ok}中文"\n' > "$td/good.sh"
  if [ -n "$(hyg_var_scan_file "$td/bad.sh")" ]; then
    echo "PASS  ⑬ 自检：同行多变量中的截断命中"
  else
    echo "FAIL  ⑬ 自检：同行多变量漏判"; ok=1
  fi
  if [ -z "$(hyg_var_scan_file "$td/good.sh")" ]; then
    echo "PASS  ⑬ 自检：\${...} 形态不误报"
  else
    echo "FAIL  ⑬ 自检：\${...} 形态误报"; ok=1
  fi
  mkdir -p "$td/repo" "$td/fake/ci/audit"
  ( cd "$td/repo" && git init -q && printf 'p /home/tester/proj\n' > a.txt \
      && git add -A >/dev/null 2>&1 )
  if ( cd "$td/repo" && hyg_fail=0 && hyg_repo_scan >/dev/null; [ -n "$hy_path" ] ); then
    echo "PASS  ⑬ 自检：/home/<user>/ 合成夹具命中路径门"
  else
    echo "FAIL  ⑬ 自检：/home/<user>/ 合成夹具漏判"; ok=1
  fi
  printf 'print("")\n' > "$td/fake/ci/audit/workspace_files.py"
  if ( root="$td/fake"; hyg_fail=0; hyg_expansion >/dev/null 2>&1; [ "$hyg_fail" -eq 1 ] ); then
    echo "PASS  ⑬ 自检：枚举打空即红"
  else
    echo "FAIL  ⑬ 自检：枚举打空未判红"; ok=1
  fi
  printf 'raise SystemExit(2)\n' > "$td/fake/ci/audit/workspace_files.py"
  if ( root="$td/fake"; hyg_fail=0; hyg_expansion >/dev/null 2>&1; [ "$hyg_fail" -eq 1 ] ); then
    echo "PASS  ⑬ 自检：解析/枚举错误即红"
  else
    echo "FAIL  ⑬ 自检：解析/枚举错误未判红"; ok=1
  fi
  if ( PATH=/nonexistent; CI=true; hyg_fail=0; hyg_py_ready "自检" >/dev/null 2>&1;
       [ $? -eq 2 ] && [ "$hyg_fail" -eq 1 ] ); then
    echo "PASS  ⑬ 自检：CI 缺 python3 转红"
  else
    echo "FAIL  ⑬ 自检：CI 缺 python3 未转红"; ok=1
  fi
  if ( PATH=/nonexistent; unset CI RR3_CI_STRICT; hyg_fail=0;
       hyg_py_ready "自检" >/dev/null 2>&1; [ $? -eq 1 ] && [ "$hyg_fail" -eq 0 ] ); then
    echo "PASS  ⑬ 自检：本机缺 python3 显式 SKIP"
  else
    echo "FAIL  ⑬ 自检：本机缺 python3 未按 SKIP"; ok=1
  fi
  rm -rf "$td"
  return "$ok"
}

if [ "${BASH_SOURCE[0]}" = "$0" ] && [ "${1:-}" = "--self-test" ]; then
  hyg_selftest
  exit $?
fi
