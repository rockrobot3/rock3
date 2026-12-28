#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Buildroot 镜像面判定（批351）：一次推送是否触及镜像面，以及"触及但漏标记"的强制面。
#
# 为什么需要它：image job 是小时级重活，原先只在提交信息带 [buildroot-full]、v* 标签
# 或手动触发时才跑。改了 board/configs/镜像判据脚本却漏 marker 时，run 只跑 dtb 门
# 仍报 success——"改了镜像面却没跑镜像"是假绿（2026-11-29 批350 实证：head
# 554fc15d 的 run 46179219176 仅 dtb job，结论 success）。本脚本把判定收成单点：
# 工作流只取数（before/head/event/ref/提交信息），判定与自检都住这里。
#
# 用法:
#   buildroot-scope.sh --base <sha|空> --head <sha> --event <名> --ref <refs/…> \
#       --msg-file <提交信息文件>
#   buildroot-scope.sh --self-test
# 输出: 第一行 image=true|false（其余为 NOTE/PASS/::error 行）。
# 退出码: 0 = 放行；1 = 触及镜像面但提交信息缺 [buildroot-full]（附补法）；2 = 用法错。
set -euo pipefail

# 自检时子壳会 cd 进临时仓：入口必须用绝对路径，相对 `$0` 在切换目录后失效。
SELF="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"

# 镜像输入面路径（与 .github/workflows/buildroot.yml 的 push.paths 同源；两处同改）。
# 前缀 rock3-base/os/buildroot/ 覆盖 defconfig/board/patches；四个叶仓按真实消费面
# 收窄：rock3-modules/ 整仓（交叉构建 + 模块清单）、rock3-profiles 只认装配单
# variants/distro.toml、rock3-contracts/ 与 rock3-hardware/ 整仓（rr3-pack 装配真值集）、
# rock3-tools/cli/rr3-pack/ 是镜像内打包器。其余是本轨消费的**产物与发布**脚本——脚本
# 改了不跑镜像 = "判据改了没人执行"，正是本判定要关的面。
# 本脚本自身**不在**集内（批557）：准入判据只决定"是否跑镜像"、不改镜像字节，其
# 自检由 gate 的 scripts 腿每次跑；`log-digest.sh` 只做失败归因，同样不在镜像面
# （批455/458）。
#
# 结构迁移（伞仓 + 叶仓）后 buildroot 内容住在各叶仓：伞仓差集只看得见 gitlink
# 一行，镜像面判据必须先把叶仓 gitlink 展开成叶仓内改动（见 rr3_scope_expand），
# 否则"改了镜像输入却判非镜像面"是结构性假绿。
RR3_SCOPE_LEAVES=" rock3-base rock3-modules rock3-profiles rock3-contracts rock3-hardware rock3-tools "
rr3_scope_hit() {
  printf '%s\n' "$1" | grep -qE '^(rock3-base/os/buildroot/|rock3-modules/|rock3-profiles/variants/distro\.toml$|rock3-contracts/|rock3-hardware/|rock3-tools/cli/rr3-pack/|ci/platform/buildroot-image-check\.sh$|ci/platform/buildroot-image-check-init\.sh$|ci/platform/rk-image-assert\.py$|ci/platform/buildroot-boot-check\.sh$|ci/platform/cross-artifacts\.sh$|ci/lib/release-tag\.sh$|rock3-tools/deploy/ota-bundle\.sh$|\.github/workflows/buildroot\.yml$)'
}

# dtb 门输入面：dts 回移补丁（dtb-backport 只构建它；defconfig 变更不影响 dtb，
# 不必为此烧内核构建）。工作流自身改动照旧全跑。
rr3_scope_dtb_hit() {
  printf '%s\n' "$1" | grep -qE '^rock3-base/os/buildroot/board/radxa-zero3/patches/|^\.github/workflows/buildroot\.yml$'
}

# 子模块 gitlink 展开：叶仓 gitlink 一行 → 叶仓内改动清单（加仓根相对前缀），
# 判据面只保留一套路径口径。叶仓旧指针不可达（浅克隆/强推）时返回 1，调用方
# 按"触及"处理（fail-closed：宁要求标记，不静默放过）。
rr3_scope_expand() {
  local base="$1" head="$2" files="$3" line old new
  while IFS= read -r line; do
    case "$RR3_SCOPE_LEAVES" in
      *" $line "*) ;;
      *) printf '%s\n' "$line"; continue ;;
    esac
    old="$(git rev-parse "$base:$line" 2>/dev/null || true)"
    new="$(git rev-parse "$head:$line" 2>/dev/null || true)"
    if [ -z "$old" ] || [ -z "$new" ] \
      || ! git -C "$line" cat-file -e "${old}^{commit}" 2>/dev/null; then
      return 1
    fi
    git -C "$line" diff --name-only "$old" "$new" | sed "s|^|$line/|"
  done <<<"$files"
}

# 提交信息含全量标记。
rr3_scope_marker() {
  grep -qF '[buildroot-full]' "$1"
}

# 差集取数：有可比基点才输出文件名（返回 0）；无基点返回 1（调用方按触及处理）。
# 输出先过 gitlink 展开（结构迁移后叶仓内容不在伞仓差集里）。
rr3_scope_changed() {
  local base="$1" head="$2" files
  if [ -n "$base" ] && [ "$base" != "0000000000000000000000000000000000000000" ] \
    && git cat-file -e "${base}^{commit}" 2>/dev/null; then
    files="$(git diff --name-only "$base" "$head")"
    rr3_scope_expand "$base" "$head" "$files"
    return
  fi
  return 1
}

# 判定主体：base head event ref msg_file。首行 image=，次行 dtb=（工作流按行取）。
rr3_scope_decide() {
  local base="$1" head="$2" event="$3" ref="$4" msg_file="$5" files image dtb
  dtb=false
  if ! files="$(rr3_scope_changed "$base" "$head")"; then
    echo "image=true"
    echo "dtb=true"
    echo "NOTE  无可比基点（新分支首推/强推/叶仓旧指针不可达）——按触及镜像面处理"
    return 0
  fi
  if [ -n "$files" ] && rr3_scope_dtb_hit "$files"; then dtb=true; fi
  if [ -z "$files" ] || ! rr3_scope_hit "$files"; then
    echo "image=false"
    echo "dtb=$dtb"
    return 0
  fi
  echo "image=true"
  echo "dtb=$dtb"
  case "$event:$ref" in
    push:refs/tags/v*) echo "NOTE  发布标签：镜像 job 由 tag 条件触发，不要求提交标记" ;;
    push:*)
      if ! rr3_scope_marker "$msg_file"; then
        echo "::error title=br-full-required::本次推送触及镜像输入面（buildroot/模块/装配单/契约/硬件/打包器或镜像判据脚本）但提交信息缺 [buildroot-full]：补标记后重推同一改动，或 workflow_dispatch 手动触发全量镜像"
        return 1
      fi
      ;;
  esac
  return 0
}

# 自检用例跑动器：在临时仓里执行本脚本（cd 进仓，差集取数才落在夹具上）。
rr3_sc_run() {
  local dir="$1" base="$2" head="$3" event="$4" ref="$5" msg="$6"
  ( cd "$dir" && bash "$SELF" --base "$base" --head "$head" --event "$event" \
      --ref "$ref" --msg-file "$msg" )
}

# 单例判据：名称 / 期望退出码 / 期望首行 / 期望命中（空=不查）/ 五个入参。
# 夹具目录取 RR3_SC_CUR（缺省平铺仓；子模块用例在调用前指向伞仓）。
rr3_sc_case() {
  local name="$1" want_rc="$2" want_line="$3" want_grep="$4"
  local base="$5" head="$6" event="$7" ref="$8" msg="$9" out rc
  out="$(rr3_sc_run "${RR3_SC_CUR:-$RR3_SC_DIR}" "$base" "$head" "$event" "$ref" "$msg" 2>&1)" && rc=0 || rc=$?
  if [ "$rc" -ne "$want_rc" ] || [ "$(printf '%s\n' "$out" | head -1)" != "$want_line" ] \
    || { [ -n "$want_grep" ] && ! printf '%s\n' "$out" | grep -q "$want_grep"; }; then
    echo "FAIL  self-test/${name}（rc=${rc} 期望 ${want_rc}）: $out"
    return 1
  fi
  echo "PASS  self-test/${name}"
  return 0
}

# 自检仓与提交信息（批555 从 selftest 抽出）：四个头与两份提交信息一次建好，
# 路径/头写 RR3_SC_* 全局——trap 在函数返回后执行，局部变量已出栈。
rr3_sc_repo() {
  RR3_SC_DIR="$(mktemp -d "${TMPDIR:-/tmp}/rr3-scope.XXXXXX")"
  trap "rm -rf '$RR3_SC_DIR'" EXIT
  local d=$RR3_SC_DIR
  git -C "$d" init -q
  git -C "$d" config user.email selftest@example.invalid
  git -C "$d" config user.name selftest
  mkdir -p "$d/rock3-base/os/buildroot"
  printf 'a\n' >"$d/rock3-base/os/buildroot/defconfig"
  git -C "$d" add -A
  git -C "$d" commit -qm base
  RR3_SC_BASE="$(git -C "$d" rev-parse HEAD)"
  printf 'b\n' >>"$d/rock3-base/os/buildroot/defconfig"
  git -C "$d" add -A
  git -C "$d" commit -qm "改镜像面"
  RR3_SC_HEAD="$(git -C "$d" rev-parse HEAD)"
  RR3_SC_MSG_PLAIN="$d/msg-plain.txt"
  RR3_SC_MSG_FULL="$d/msg-full.txt"
  printf '改镜像面\n' >"$RR3_SC_MSG_PLAIN"
  printf '改镜像面 [buildroot-full]\n' >"$RR3_SC_MSG_FULL"
  printf 'doc\n' >"$d/README.md"
  git -C "$d" add -A
  git -C "$d" commit -qm "只改文档"
  RR3_SC_DOC_HEAD="$(git -C "$d" rev-parse HEAD)"
  mkdir -p "$d/ci/lib"
  printf 'x\n' >"$d/ci/lib/log-digest.sh"
  git -C "$d" add -A
  git -C "$d" commit -qm "改失败归因工具"
  RR3_SC_TOOL_HEAD="$(git -C "$d" rev-parse HEAD)"
  mkdir -p "$d/ci/platform"
  printf 'y\n' >"$d/ci/platform/buildroot-scope.sh"
  git -C "$d" add -A
  git -C "$d" commit -qm "改准入判据自检"
  RR3_SC_SCOPE_HEAD="$(git -C "$d" rev-parse HEAD)"
  mkdir -p "$d/ci/lib"
  printf 'z\n' >"$d/ci/lib/release-verify.sh"
  git -C "$d" add -A
  git -C "$d" commit -qm "改发布总账判据"
  RR3_SC_VERIFY_HEAD="$(git -C "$d" rev-parse HEAD)"
}

# 子模块夹具（结构迁移后的真形，批N 镜像面漏触发回归钉）：buildroot 内容住叶仓，
# 伞仓差集只有 gitlink 一行——判定必须展开叶仓差集。叶仓四个头分别只改镜像面
# （defconfig）/ dts 补丁 / 文档，伞仓三个指针提交逐一对上。
rr3_sc_sub() {
  local leaf="$1/leaf" umb="$1/umb"
  mkdir -p "$leaf/os/buildroot" "$umb"
  git -C "$leaf" init -q
  git -C "$leaf" config user.email selftest@example.invalid
  git -C "$leaf" config user.name selftest
  printf 'a\n' >"$leaf/os/buildroot/defconfig"
  git -C "$leaf" add -A && git -C "$leaf" commit -qm base
  RR3_SC_LEAF_BASE="$(git -C "$leaf" rev-parse HEAD)"
  printf 'b\n' >>"$leaf/os/buildroot/defconfig"
  git -C "$leaf" add -A && git -C "$leaf" commit -qm "改镜像面"
  RR3_SC_LEAF_IMG="$(git -C "$leaf" rev-parse HEAD)"
  mkdir -p "$leaf/os/buildroot/board/radxa-zero3/patches"
  printf 'p\n' >"$leaf/os/buildroot/board/radxa-zero3/patches/0001-dts.patch"
  git -C "$leaf" add -A && git -C "$leaf" commit -qm "改 dts 补丁"
  RR3_SC_LEAF_PATCH="$(git -C "$leaf" rev-parse HEAD)"
  printf 'doc\n' >"$leaf/README.md"
  git -C "$leaf" add -A && git -C "$leaf" commit -qm "只改文档"
  RR3_SC_LEAF_DOC="$(git -C "$leaf" rev-parse HEAD)"
  git -C "$umb" init -q
  git -C "$umb" config user.email selftest@example.invalid
  git -C "$umb" config user.name selftest
  git -C "$umb" -c protocol.file.allow=always submodule add -q "$leaf" rock3-base
  # submodule add 把叶仓 HEAD（最后那个 doc 提交）钉进来；伞仓首个指针必须是
  # 叶仓 base，否则三个用例的差集起点全错位。
  git -C "$umb/rock3-base" checkout -q "$RR3_SC_LEAF_BASE"
  git -C "$umb" add rock3-base
  git -C "$umb" commit -qm "钉叶仓 base"
  RR3_SC_UMB_BASE="$(git -C "$umb" rev-parse HEAD)"
  RR3_SC_UMB_IMG="$(rr3_sc_sub_pin "$umb" "$RR3_SC_LEAF_IMG")"
  RR3_SC_UMB_PATCH="$(rr3_sc_sub_pin "$umb" "$RR3_SC_LEAF_PATCH")"
  RR3_SC_UMB_DOC="$(rr3_sc_sub_pin "$umb" "$RR3_SC_LEAF_DOC")"
  RR3_SC_UMB="$umb"
  rr3_sc_leaf_subs "$1" "$umb"
}

# 其余五个叶仓（模块/装配单/契约/硬件/打包器）各造"base → 改镜像输入"两提交并钉进伞仓。
rr3_sc_leaf_subs() {
  local root="$1" umb="$2" spec name rel base_var hit_var
  for spec in rock3-modules:rr3-act/module.toml rock3-profiles:variants/distro.toml \
    rock3-contracts:messaging/topics.toml rock3-hardware:soc/rk3566.toml \
    rock3-tools:cli/rr3-pack/Cargo.toml; do
    name="${spec%%:*}"; rel="${spec#*:}"
    rr3_sc_leaf_repo "$root/$name" "$rel"
    git -C "$umb" -c protocol.file.allow=always submodule add -q "$root/$name" "$name"
    git -C "$umb/$name" checkout -q "$RR3_SC_TMP_BASE"
    git -C "$umb" add "$name" && git -C "$umb" commit -qm "钉 $name base"
    base_var="RR3_SC_${name//-/_}_BASE"
    hit_var="RR3_SC_${name//-/_}_HIT"
    printf -v "$base_var" '%s' "$(git -C "$umb" rev-parse HEAD)"
    git -C "$umb/$name" checkout -q "$RR3_SC_TMP_HIT"
    git -C "$umb" add "$name" && git -C "$umb" commit -qm "改 $name 镜像输入"
    printf -v "$hit_var" '%s' "$(git -C "$umb" rev-parse HEAD)"
  done
}

# 单叶仓夹具：base 文件与一次改镜像输入提交，头写回 RR3_SC_TMP_BASE/HIT。
rr3_sc_leaf_repo() {
  local leaf="$1" rel="$2"
  mkdir -p "$leaf/$(dirname "$rel")"
  git -C "$leaf" init -q
  git -C "$leaf" config user.email selftest@example.invalid
  git -C "$leaf" config user.name selftest
  printf 'a\n' >"$leaf/$rel"
  git -C "$leaf" add -A && git -C "$leaf" commit -qm base
  RR3_SC_TMP_BASE="$(git -C "$leaf" rev-parse HEAD)"
  printf 'b\n' >>"$leaf/$rel"
  git -C "$leaf" add -A && git -C "$leaf" commit -qm "改镜像输入 $rel"
  RR3_SC_TMP_HIT="$(git -C "$leaf" rev-parse HEAD)"
}

# 伞仓钉一个叶仓头并提交，回显新伞仓头（子模块夹具三例共用）。
rr3_sc_sub_pin() {
  local umb="$1" sha="$2"
  git -C "$umb/rock3-base" checkout -q "$sha"
  git -C "$umb" add rock3-base
  git -C "$umb" commit -qm "钉叶仓 $sha"
  git -C "$umb" rev-parse HEAD
}

# 自检：临时 git 仓（平铺五例 + 子模块三例，不触网）；任一不符即整体红。
rr3_scope_selftest() {
  local fail=0
  rr3_sc_repo
  rr3_sc_sub "${RR3_SC_DIR}.sub"
  trap "rm -rf '$RR3_SC_DIR' '${RR3_SC_DIR}.sub'" EXIT
  # ① 镜像面 + 无标记 → 红并点名；② 有标记 → 放行。
  rr3_sc_case "镜像面漏标记 → 红" 1 image=true br-full-required \
    "$RR3_SC_BASE" "$RR3_SC_HEAD" push refs/heads/dev/hubs-01 "$RR3_SC_MSG_PLAIN" || fail=1
  rr3_sc_case "镜像面带标记 → 放行" 0 image=true "" \
    "$RR3_SC_BASE" "$RR3_SC_HEAD" push refs/heads/dev/hubs-01 "$RR3_SC_MSG_FULL" || fail=1
  # ③ 非镜像面 → image=false；③b 归因工具不在镜像面（批458 收窄的回归钉）。
  rr3_sc_case "非镜像面 → 不要求标记" 0 image=false "" \
    "$RR3_SC_HEAD" "$RR3_SC_DOC_HEAD" push refs/heads/dev/hubs-01 "$RR3_SC_MSG_PLAIN" || fail=1
  rr3_sc_case "归因工具改动 → 不要求标记" 0 image=false "" \
    "$RR3_SC_DOC_HEAD" "$RR3_SC_TOOL_HEAD" push refs/heads/dev/hubs-01 "$RR3_SC_MSG_PLAIN" || fail=1
  # ③c 准入判据脚本自身不在镜像面（批557）：正确性由 gate 的 --self-test 守。
  rr3_sc_case "准入判据改动 → 不要求标记" 0 image=false "" \
    "$RR3_SC_TOOL_HEAD" "$RR3_SC_SCOPE_HEAD" push refs/heads/dev/hubs-01 "$RR3_SC_MSG_PLAIN" || fail=1
  # ③d 发布总账判据只在 tag 后 release 腿跑，不在镜像输入面（REF_EXEMPT 口径）。
  rr3_sc_case "发布总账判据改动 → 不要求标记" 0 image=false "" \
    "$RR3_SC_SCOPE_HEAD" "$RR3_SC_VERIFY_HEAD" push refs/heads/dev/hubs-01 "$RR3_SC_MSG_PLAIN" || fail=1
  # ④ 无基点 → 按触及处理；⑤ 发布标签免标记。
  rr3_sc_case "无基点 → 按触及处理" 0 image=true "" \
    "" "$RR3_SC_DOC_HEAD" push refs/heads/dev/hubs-01 "$RR3_SC_MSG_PLAIN" || fail=1
  rr3_sc_case "发布标签免标记" 0 image=true "" \
    "$RR3_SC_BASE" "$RR3_SC_HEAD" push refs/tags/v0.0.9 "$RR3_SC_MSG_PLAIN" || fail=1
  # ⑥ 结构迁移后：伞仓差集只有 gitlink 一行，判定必须展开叶仓内容（漏触发回归钉）。
  RR3_SC_CUR="$RR3_SC_UMB"
  rr3_sc_case "子模块内镜像面漏标记 → 红" 1 image=true br-full-required \
    "$RR3_SC_UMB_BASE" "$RR3_SC_UMB_IMG" push refs/heads/main "$RR3_SC_MSG_PLAIN" || fail=1
  rr3_sc_case "子模块内镜像面带标记 → 放行" 0 image=true "dtb=false" \
    "$RR3_SC_UMB_BASE" "$RR3_SC_UMB_IMG" push refs/heads/main "$RR3_SC_MSG_FULL" || fail=1
  rr3_sc_case "子模块内非镜像面 → 不要求标记" 0 image=false "dtb=false" \
    "$RR3_SC_UMB_PATCH" "$RR3_SC_UMB_DOC" push refs/heads/main "$RR3_SC_MSG_PLAIN" || fail=1
  # ⑦ dts 补丁面 → dtb=true（释放 dtb 门的触发判据）。
  rr3_sc_case "子模块内 dts 补丁 → dtb 面" 0 image=true "dtb=true" \
    "$RR3_SC_UMB_IMG" "$RR3_SC_UMB_PATCH" push refs/heads/main "$RR3_SC_MSG_FULL" || fail=1
  rr3_sc_leaf_cases || fail=1
  # ⑧ 选项缺值 → 用法错 rc=2 并点名（旧实现裸 shift 2 落 set -e 静默 rc=1，无任何输出）。
  local out rc
  out="$(bash "$SELF" --base 2>&1)" && rc=0 || rc=$?
  if [ "$rc" -ne 2 ] || ! printf '%s\n' "$out" | grep -q '参数 --base 缺值'; then
    echo "FAIL  self-test/选项缺值（rc=${rc} 期望 2）: $out"
    fail=1
  else
    echo "PASS  self-test/选项缺值 → 用法错 rc=2"
  fi
  return "$fail"
}

# 四叶+打包器镜像输入漏标记逐叶红例（S19 mutant：改任一真实输入都必须命中）。
rr3_sc_leaf_cases() {
  local fail=0 spec name var base_var hit_var
  for spec in rock3-modules rock3-profiles rock3-contracts rock3-hardware rock3-tools; do
    name="$spec"
    var="RR3_SC_${name//-/_}"
    base_var="${var}_BASE"; hit_var="${var}_HIT"
    rr3_sc_case "叶仓 ${name} 镜像输入漏标记 → 红" 1 image=true br-full-required \
      "${!base_var}" "${!hit_var}" push refs/heads/main "$RR3_SC_MSG_PLAIN" || fail=1
  done
  return "$fail"
}

usage() {
  echo "ERROR: $1" >&2
  echo "用法: $0 --base <sha|空> --head <sha> --event <名> --ref <refs/…> --msg-file <文件> | --self-test" >&2
}

main() {
  local base="" head="" event="push" ref="" msg_file="" self=0
  while [ $# -gt 0 ]; do
    case "$1" in
      --base | --head | --event | --ref | --msg-file)
        if [ "$#" -lt 2 ]; then
          usage "参数 $1 缺值"
          return 2
        fi
        ;;
    esac
    case "$1" in
      --base) base="$2"; shift 2 ;;
      --head) head="$2"; shift 2 ;;
      --event) event="$2"; shift 2 ;;
      --ref) ref="$2"; shift 2 ;;
      --msg-file) msg_file="$2"; shift 2 ;;
      --self-test) self=1; shift ;;
      *)
        usage "未知参数: $1"
        return 2
        ;;
    esac
  done
  if [ "$self" -eq 1 ]; then
    rr3_scope_selftest
    return $?
  fi
  if [ -z "$msg_file" ] || [ ! -f "$msg_file" ]; then
    echo "ERROR: --msg-file 不可读（提交信息是豁免判据的唯一来源）" >&2
    return 2
  fi
  rr3_scope_decide "$base" "$head" "$event" "$ref" "$msg_file"
}

main "$@"
