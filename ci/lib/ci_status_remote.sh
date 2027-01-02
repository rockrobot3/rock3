#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 巡检的"远端面"（批569 从主脚本按职责拆出，守 500 行硬线）：本地头是否已推送、
# 三远端指针是否同哈希、叶仓钉的 gitlink 是否已在叶远端历史里（批870）。只读本地
# 跟踪引用与 git 协议 ls-remote，不占 REST 限额。source 引入，不单独执行。
#
# 依赖主脚本的全局：repo_root（仓根）。函数体在调用时解析。

# 本地头是否已推送（批545）：Actions 只为已推送的提交建 run；本地 HEAD 领先全部
# 远端跟踪引用时，"尚无 run"的真相是"未推送"，按 workflow 补取纯属白烧限额。用
# refs/remotes/*/<branch> 判（不触网）：任一等于 HEAD 即已推送；全在旧头 → ahead；
# 无跟踪引用 → unknown（不能武断说未推送）。输出 `<state>:<远端头>`——状态与头一起
# 走 stdout，调用方一次命令替换取全（函数内赋值出不了子 shell）。
rr3_push_state() { # <sha> <branch>
  local ref sha found=0 base=""
  while read -r ref; do
    [ -n "$ref" ] || continue
    found=1
    sha=$(git -C "$repo_root" rev-parse --verify -q "$ref" 2>/dev/null) || continue
    [ -n "$base" ] || base=$sha
    [ "$sha" = "$1" ] && { printf 'pushed:%s' "$1"; return 0; }
  done < <(git -C "$repo_root" for-each-ref --format='%(refname)' "refs/remotes/*/$2" 2>/dev/null)
  if [ "$found" -eq 1 ]; then printf 'ahead:%s' "$base"; else printf 'unknown:'; fi
}

# 远端指针一致性（批568）：铁律要求每批推送 origin/github/gitcode 三远端并核三指针，
# 此前靠手工 `ls-remote`。本函数把这一步并进巡检（git 协议，不占 REST 限额）：
# 0 = 可核远端同哈希（或均未配置）；2 = 不一致、分支缺失或某远端不可达（未定）。
# 未配置的远端跳过——浅克隆/单远端工作区不该被判红。
rr3_remote_sync() { # <branch>
  local b=$1 r h first="" bad=0 out=""
  for r in origin github gitcode; do
    git -C "$repo_root" remote get-url "$r" >/dev/null 2>&1 || continue
    if ! h=$(git -C "$repo_root" ls-remote "$r" "refs/heads/$b" 2>/dev/null); then
      out="$out $r=不可达"
      bad=1
      continue
    fi
    h=$(printf '%s' "$h" | cut -f1)
    if [ -z "$h" ]; then
      out="$out $r=缺分支"
      bad=1
      continue
    fi
    out="$out $r=${h:0:7}"
    if [ -z "$first" ]; then
      first=$h
    elif [ "$h" != "$first" ]; then
      bad=1
    fi
  done
  if [ -z "$first" ]; then
    printf 'REMOTE  无可核远端（origin/github/gitcode 均未配置）——跳过\n'
    return 0
  fi
  if [ "$bad" -ne 0 ]; then
    printf 'REMOTE  远端指针不一致：%s\n' "${out# }"
    return 2
  fi
  printf 'REMOTE  三远端同哈希：%s\n' "${out# }"
  return 0
}

# 叶钉枚举（批882）：把一层容器（伞仓或已检出的叶仓）的 .gitmodules 展开成四列行：
# `名字<TAB>容器根<TAB>相对路径<TAB>submodule 键`。名字带父前缀（嵌套叶 = `父/子`），
# 供判据统一点名；本函数只列不判，状态由 rr3_leaf_pins 的单一循环给出。
rr3_pin_rows() { # <容器根> <名字前缀>
  local root=$1 prefix=$2 mods="$1/.gitmodules" n path
  [ -f "$mods" ] || return 0
  for n in $(git -C "$root" config -f .gitmodules --name-only --get-regexp \
    '^submodule\..*\.path$' 2>/dev/null); do
    path=$(git -C "$root" config -f .gitmodules --get "$n")
    printf '%s\t%s\t%s\t%s\n' "$prefix$path" "$root" "$path" "${n%.path}"
  done
}

# 叶钉可达（批870，批882 扩嵌套叶）：各级容器钉的每个 gitlink 都必须已在**叶仓远端
# 分支的历史**里。叶仓漏推而上层照推时，GitHub 的递归检出会在六条流水线上同时失败
# （"钉的提交不在叶远端"），而上层自己的三远端一致看不出来。除伞仓一级叶（7 个）外，
# 已检出且自带 .gitmodules 的叶再列一层（rock3-modules/rr3-*、rock3-docs/docs-*）——
# 它们漏推同样整片红。判据只读本地对象库与叶仓远端跟踪引用（不触网）：跟踪引用含钉
# 提交 = 已推；钉提交领先全部跟踪头 = 未推；无跟踪引用 / 历史分叉 = 未定（不武断判红，
# 叶仓可能本机未检出）。两级共用同一个判据循环，不做任意深递归（本项目最多两级）。
# 输出 `state:已推/总数[:名字...]`（名字空格分隔，嵌套叶带父前缀如 rock3-modules/rr3-act）：
#   ok:16/16                            全部已推
#   ahead:15/16:rock3-modules/rr3-act   未推（上层推上去即全红，推送前先补叶仓）
#   unknown:15/16:rock3-hardware        未定（未检出 / 无跟踪引用 / 历史分叉）
#   none:0/0                            .gitmodules 缺席（无可核叶）
rr3_leaf_pins() { # <上层仓根>
  local root=$1 rows name cont path sub branch pin leaf refs ref t nest
  local total=0 okc=0 found=0 behind=1 ahead="" unk=""
  [ -f "$root/.gitmodules" ] || {
    printf 'none:0/0'
    return 0
  }
  rows=$(rr3_pin_rows "$root" "")
  # 嵌套叶（批882）：一级叶已检出且自带 .gitmodules 时再列一层。父叶未检出时列不出
  # 它的子叶，也就不计数——与"未定"同口径，不冒充已核。
  while IFS=$'\t' read -r name cont path sub; do
    [ -n "$path" ] || continue
    [ -f "$cont/$path/.gitmodules" ] || continue
    git -C "$cont/$path" rev-parse --git-dir >/dev/null 2>&1 || continue
    nest=$(rr3_pin_rows "$cont/$path" "$name/")
    [ -n "$nest" ] && rows="$rows"$'\n'"$nest"
  done <<<"$rows"
  while IFS=$'\t' read -r name cont path sub; do
    [ -n "$path" ] || continue
    total=$((total + 1))
    pin=$(git -C "$cont" ls-tree HEAD -- "$path" 2>/dev/null | awk '{print $3}')
    branch=$(git -C "$cont" config -f .gitmodules --get "$sub.branch" 2>/dev/null || true)
    [ -n "$branch" ] || branch=main
    leaf="$cont/$path"
    # 未检出的叶仓（CI 浅检出、只 init 了部分子模块）判不了，按未定。
    if [ -z "$pin" ] || ! git -C "$leaf" rev-parse --git-dir >/dev/null 2>&1; then
      unk="$unk $name"
      continue
    fi
    refs=$(git -C "$leaf" for-each-ref --format='%(refname)' \
      "refs/remotes/*/$branch" 2>/dev/null)
    if [ -z "$refs" ]; then
      unk="$unk $name"
      continue
    fi
    found=0
    behind=1
    while read -r ref; do
      [ -n "$ref" ] || continue
      t=$(git -C "$leaf" rev-parse --verify -q "$ref" 2>/dev/null) || continue
      # 跟踪头含钉提交 = 该钉必在叶远端历史里（推送成功才会更新跟踪引用）。
      if [ "$t" = "$pin" ] || git -C "$leaf" merge-base --is-ancestor "$pin" "$t" 2>/dev/null; then
        found=1
        break
      fi
      # 跟踪头不是钉的祖先 = 历史分叉（强推/改基），不能断言"未推"。
      git -C "$leaf" merge-base --is-ancestor "$t" "$pin" 2>/dev/null || behind=0
    done <<<"$refs"
    if [ "$found" -eq 1 ]; then
      okc=$((okc + 1))
    elif [ "$behind" -eq 1 ]; then
      ahead="$ahead $name"
    else
      unk="$unk $name"
    fi
  done <<<"$rows"
  if [ -n "$ahead" ]; then
    printf 'ahead:%d/%d:%s' "$okc" "$total" "${ahead# }"
  elif [ -n "$unk" ]; then
    printf 'unknown:%d/%d:%s' "$okc" "$total" "${unk# }"
  else
    printf 'ok:%d/%d' "$okc" "$total"
  fi
  return 0
}

# 叶钉渲染（批870，批882 含嵌套叶）：ok 给"几枚已推"；未推逐名点名（先补叶仓再推
# 上层）；未定说明为什么判不了，不冒充红。与 UNPUSHED 同口径——它答"钉有没有出去"，
# 不判流水线结论。
rr3_pins_note() { # <rr3_leaf_pins 输出>
  local out=$1 state rest cnt names
  state=${out%%:*}
  rest=${out#*:}
  cnt=${rest%%:*}
  names=${rest#*:}
  case "$state" in
  none) printf 'SUB  无可核叶钉（.gitmodules 缺席）——跳过\n' ;;
  ok) printf 'SUB  叶钉 %s 已推（伞仓与嵌套叶的 gitlink 都在叶远端分支历史里）\n' "$cnt" ;;
  ahead)
    printf 'SUB  叶钉未推：%s（钉的提交不在叶远端分支历史里；先推叶仓，否则递归检出席卷全部流水线）\n' \
      "${names// /,}"
    ;;
  *)
    printf 'SUB  叶钉 %s 可判（未定：%s；未检出/无远端跟踪引用/历史分叉，不按未推计）\n' \
      "$cnt" "${names// /,}"
    ;;
  esac
}

# 单端分支头哈希（批944）：ls-remote 走 git 协议，不耗 GitHub REST 限额。
rr3_mirror_head() { # <url> <branch>
  git ls-remote "$1" "refs/heads/$2" 2>/dev/null | awk '{print substr($1,1,8)}'
}

# 镜像钉（批943/944）：atomgit 主仓与 github 镜像的叶分支头必须同哈希。叶仓只推
# origin 的历史习惯曾让四叶镜像落后（批943 fast-forward 修复），本判据防回潮——
# 叶钉判据只答"任一远端可达"，镜像不同步它看不见。镜像 URL 由伞仓 github 远端
# 派生 org（rockrobot3）+ 叶名；docs-closed 闭源叶不在一级 .gitmodules（豁免天然
# 成立），伞仓自身走 rr3_remote_sync 三远端判据。单端缺头（远端无该分支/触网失败）
# 按未定，不武断判红。
rr3_mirror_pins() { # <伞仓根> <branch>
  # 范围口径（批956 用户裁定）：只对**顶层七叶**做 atomgit↔github 镜像核对——
  # rock3-modules 下的七件嵌套叶（rr3-act/brain/connect/interact/power/sdk/sense）
  # 保持仅 atomgit 主仓（CI 检出走 atomgit 匿名 HTTPS 已验证；镜像面最小化），
  # 嵌套 .gitmodules 有意不入本核对。
  local root=$1 branch=$2 name path sub aurl gorg ha hg lbr
  local total=0 okc=0 stale="" unk=""
  local mods="$root/.gitmodules"
  [ -f "$mods" ] || {
    printf 'none:0/0'
    return 0
  }
  gorg=$(git -C "$root" remote get-url github 2>/dev/null)
  # 纯 bash 提取 org（不依赖 sed 的 PATH）：…github.com[:/]rockrobot3/<仓>.git
  gorg=${gorg#*github.com:}
  gorg=${gorg#*github.com/}
  gorg=${gorg%.git}
  gorg=${gorg%%/*}
  if [ -z "$gorg" ]; then
    printf 'unknown:0/0'
    return 0
  fi
  for sub in $(git -C "$root" config -f .gitmodules --name-only --get-regexp \
    '^submodule\..*\.path$' 2>/dev/null); do
    path=$(git -C "$root" config -f .gitmodules --get "$sub")
    # 名字 = path（与 rr3_pin_rows 同构：仓内顶层目录名与远程仓名一致，批466）。
    name=$path
    [ -n "$name" ] && [ -n "$path" ] || continue
    aurl=$(git -C "$root" config -f .gitmodules --get "${sub%.path}.url" 2>/dev/null)
    [ -n "$aurl" ] || continue
    # 每叶自己的分支（批943 复核口径：dev/hubs-01×5 + main×2——用伞仓巡检分支
    # 查 dev 叶会"远端无该分支"误入未定，2026-12-12 首跑实测）。
    lbr=$(git -C "$root" config -f .gitmodules --get "${sub%.path}.branch" 2>/dev/null)
    [ -n "$lbr" ] || lbr=main
    ha=$(rr3_mirror_head "$aurl" "$lbr")
    hg=$(rr3_mirror_head "git@github.com:$gorg/$name.git" "$lbr")
    if [ -z "$ha" ] || [ -z "$hg" ]; then
      unk="$unk $name"
      continue
    fi
    total=$((total + 1))
    if [ "$ha" = "$hg" ]; then
      okc=$((okc + 1))
    else
      stale="$stale $name"
    fi
  done
  if [ -n "$stale" ]; then
    printf 'stale:%d/%d:%s' "$okc" "$total" "${stale# }"
  elif [ -n "$unk" ]; then
    printf 'unknown:%d/%d:%s' "$okc" "$total" "${unk# }"
  else
    printf 'ok:%d/%d' "$okc" "$total"
  fi
  return 0
}

# 镜像钉渲染（批944）：ok 给"几叶已同步"；落后逐名点名（同批 push github）；
# 单端缺头按未定（远端无分支/触网失败，不冒充红）。与叶钉同口径——它答
# "镜像跟没跟上主仓"，不判流水线结论。
rr3_mirror_note() { # <rr3_mirror_pins 输出>
  local out=$1 state rest cnt names
  state=${out%%:*}
  rest=${out#*:}
  cnt=${rest%%:*}
  names=${rest#*:}
  case "$state" in
  none) printf 'MIRROR  无可核镜像钉（.gitmodules 缺席）——跳过\n' ;;
  ok) printf 'MIRROR  镜像钉 %s 已同步（atomgit 主仓与 github 镜像的叶分支头同哈希）\n' "$cnt" ;;
  stale)
    printf 'MIRROR  镜像落后：%s（github 镜像头 ≠ atomgit 主仓头；同批 push github 补同步）\n' \
      "${names// /,}"
    ;;
  *)
    printf 'MIRROR  镜像钉 %s 可判（未定：%s；远端无该分支或触网失败，不按落后计）\n' \
      "$cnt" "${names// /,}"
    ;;
  esac
}
