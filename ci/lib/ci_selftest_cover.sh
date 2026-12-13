#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 巡检自检的"本地头覆盖"域（批546 从 ci_selftest.sh 按判据拆出，守 500 行硬线）：
# 改动面判据、逐 workflow 覆盖缺口、未推送本地头识别、叶钉可达（批870）四族。
# source 引入，不单独执行。
#
# 依赖主脚本与自检入口的全局：rr3_only_docs / rr3_touch_wf / rr3_cover_gaps /
# rr3_push_state / rr3_leaf_pins / rr3_pins_note（被判函数）、repo_root、qlocal、
# rr3_gaps、st_fail（结果累加）、st_c1..st_c5（st_gap_repo 与 st_buildroot_cases
# 造出的头）。编排仍在 ci_selftest.sh 的 self_test：本文件只提供夹具与用例函数，
# 不决定调用顺序（st_buildroot_cases 依赖 st_gap_cases 造好的仓与头）。

# 改动面判据（批536）：rock3-docs/** 与 *.md 全忽略 = 该 workflow 缺席合法；任一非文档
# 文件 = 它该跑。方向保守：多出来的忽略模式会让本判据要求"该跑"（不假绿）。
st_cover_cases() { # <夹具目录>
  local d=$1
  printf 'rock3-docs/a.md\nREADME.md\n' >"$d/files-docs.txt"
  printf 'rock3-docs/a.md\nbase/runtime/services/rrd/src/cli.rs\n' >"$d/files-code.txt"
  if rr3_only_docs <"$d/files-docs.txt"; then
    printf 'PASS  self-test/纯文档改动缺席合法\n'
  else
    printf 'FAIL  self-test/纯文档改动缺席合法（非文档判定）\n'
    st_fail=1
  fi
  if rr3_only_docs <"$d/files-code.txt"; then
    printf 'FAIL  self-test/非文档改动要求该腿有 run（被判成纯文档）\n'
    st_fail=1
  else
    printf 'PASS  self-test/非文档改动要求该腿有 run\n'
  fi
}

# 覆盖缺口用的真 git 仓（批536）：c1 文档、c2 代码、c3 文档。三个头写进全局
# st_c1/st_c2/st_c3——用例要按"停在哪个头"造三种组合。
st_gap_repo() { # <目录>
  local repo="$1/gitrepo"
  repo_root="$repo"
  git init -q "$repo"
  git -C "$repo" config user.email gate@test
  git -C "$repo" config user.name gate
  # 显式钉默认口径（批565）：非 ASCII 路径会被 quotepath 转义成引号串，
  # 覆盖判据必须能按 rock3-docs/* 识别中文文档——自检仓固定这个默认值才能钉住修复。
  git -C "$repo" config core.quotepath true
  printf 'doc\n' >"$repo/a.md"
  git -C "$repo" add . && git -C "$repo" commit -qm one
  st_c1=$(git -C "$repo" rev-parse HEAD)
  printf 'code\n' >"$repo/x.rs"
  git -C "$repo" add . && git -C "$repo" commit -qm two
  st_c2=$(git -C "$repo" rev-parse HEAD)
  printf 'doc2\n' >"$repo/b.md"
  printf 'doc-cn\n' >"$repo/文档.md"
  git -C "$repo" add . && git -C "$repo" commit -qm three
  st_c3=$(git -C "$repo" rev-parse HEAD)
}

# 逐 workflow 覆盖缺口（批536）：真 git 仓上验三种组合——纯文档跨过旧头不算缺口、
# 跨过代码提交必须点名、无过滤的 gate 停在旧头必报缺口（paths-ignore 不适用于它）。
st_gap_json() { # <文件> <gate 头> <其余三腿头>
  printf '{"workflow_runs":[{"name":"gate","status":"completed","conclusion":"success","head_sha":"%s"},{"name":"hosts","status":"completed","conclusion":"success","head_sha":"%s"},{"name":"integration","status":"completed","conclusion":"success","head_sha":"%s"},{"name":"platforms","status":"completed","conclusion":"success","head_sha":"%s"}]}' \
    "$2" "$3" "$3" "$3" >"$1"
}

st_gap_cases() { # <夹具目录>
  local d=$1
  st_gap_repo "$d"
  qlocal=$st_c3
  st_gap_json "$d/runs-gap-docs.json" "$st_c3" "$st_c2"
  if rr3_cover_gaps "$d/runs-gap-docs.json"; then
    printf 'PASS  self-test/纯文档跨过旧头不算缺口\n'
  else
    printf 'FAIL  self-test/纯文档跨过旧头不算缺口（实得缺口：%s）\n' "${rr3_gaps# }"
    st_fail=1
  fi
  st_gap_json "$d/runs-gap-code.json" "$st_c3" "$st_c1"
  if rr3_cover_gaps "$d/runs-gap-code.json"; then
    printf 'FAIL  self-test/跨过代码提交报缺口（被判成无缺口）\n'
    st_fail=1
  elif [ "${rr3_gaps# }" = "hosts integration platforms" ]; then
    printf 'PASS  self-test/跨过代码提交报缺口\n'
  else
    printf 'FAIL  self-test/跨过代码提交报缺口（实得缺口：%s）\n' "${rr3_gaps# }"
    st_fail=1
  fi
  st_gap_json "$d/runs-gap-gate.json" "$st_c2" "$st_c2"
  if rr3_cover_gaps "$d/runs-gap-gate.json"; then
    printf 'FAIL  self-test/无过滤的gate停旧头必报缺口（被判成无缺口）\n'
    st_fail=1
  elif [ "${rr3_gaps# }" = "gate" ]; then
    printf 'PASS  self-test/无过滤的gate停旧头必报缺口\n'
  else
    printf 'FAIL  self-test/无过滤的gate停旧头必报缺口（实得缺口：%s）\n' "${rr3_gaps# }"
    st_fail=1
  fi
}

# buildroot 的路径感知缺口（批548）：白名单触发面只在其 paths 变更时跑，停在旧头
# 不能一律算缺口。真 git 仓上两例——触达触发面的提交必须点名，纯文档提交缺席合法。
# 工作流文件本身在 c4 新增（它列在自己的 paths 里，diff c1→c4 必触达）。
st_buildroot_cases() { # 复用 st_gap_repo 的仓，再追加 c4（工作流）/ c5（文档）
  local repo="$repo_root" d=$1
  mkdir -p "$repo/.github/workflows"
  cat >"$repo/.github/workflows/buildroot.yml" <<'YML'
on:
  push:
    paths:
      - "rock3-base/os/buildroot/**"
      - ".github/workflows/buildroot.yml"
YML
  git -C "$repo" add . && git -C "$repo" commit -qm four
  st_c4=$(git -C "$repo" rev-parse HEAD)
  printf 'doc3\n' >"$repo/notes.md"
  git -C "$repo" add . && git -C "$repo" commit -qm five
  st_c5=$(git -C "$repo" rev-parse HEAD)
  qlocal=$st_c4
  printf '{"workflow_runs":[{"name":"gate","status":"completed","conclusion":"success","head_sha":"%s"},{"name":"hosts","status":"completed","conclusion":"success","head_sha":"%s"},{"name":"integration","status":"completed","conclusion":"success","head_sha":"%s"},{"name":"platforms","status":"completed","conclusion":"success","head_sha":"%s"},{"name":"buildroot","status":"completed","conclusion":"success","head_sha":"%s"}]}' \
    "$st_c4" "$st_c4" "$st_c4" "$st_c4" "$st_c1" >"$d/runs-br-hit.json"
  if rr3_cover_gaps "$d/runs-br-hit.json"; then
    printf 'FAIL  self-test/buildroot触达触发面报缺口（被判成无缺口）\n'
    st_fail=1
  elif [ "${rr3_gaps# }" = "buildroot" ]; then
    printf 'PASS  self-test/buildroot触达触发面报缺口\n'
  else
    printf 'FAIL  self-test/buildroot触达触发面报缺口（实得缺口：%s）\n' "${rr3_gaps# }"
    st_fail=1
  fi
  qlocal=$st_c5
  printf '{"workflow_runs":[{"name":"gate","status":"completed","conclusion":"success","head_sha":"%s"},{"name":"hosts","status":"completed","conclusion":"success","head_sha":"%s"},{"name":"integration","status":"completed","conclusion":"success","head_sha":"%s"},{"name":"platforms","status":"completed","conclusion":"success","head_sha":"%s"},{"name":"buildroot","status":"completed","conclusion":"success","head_sha":"%s"}]}' \
    "$st_c5" "$st_c5" "$st_c5" "$st_c5" "$st_c4" >"$d/runs-br-doc.json"
  if rr3_cover_gaps "$d/runs-br-doc.json"; then
    printf 'PASS  self-test/buildroot纯文档跨旧头不算缺口\n'
  else
    printf 'FAIL  self-test/buildroot纯文档跨旧头不算缺口（实得缺口：%s）\n' "${rr3_gaps# }"
    st_fail=1
  fi
}

# 覆盖缺口文案（批549）：两族分开说——buildroot 说"触达触发面"，每拍腿说
# "文档过滤不应跳过"。纯渲染函数，直接喂缺口名集断言，不触网。
st_cover_note_cases() {
  local out
  out=$(rr3_cover_note abc1234 "buildroot")
  if printf '%s' "$out" | grep -q 'buildroot 的 run（改动触达其 paths 触发面）' \
    && ! printf '%s' "$out" | grep -q 'paths-ignore'; then
    printf 'PASS  self-test/覆盖文案对 buildroot 说触发面\n'
  else
    printf 'FAIL  self-test/覆盖文案对 buildroot 说触发面（实得：%s）\n' "$out"
    st_fail=1
  fi
  out=$(rr3_cover_note abc1234 "gate")
  if printf '%s' "$out" | grep -q 'paths-ignore 不应跳过'; then
    printf 'PASS  self-test/覆盖文案对每拍腿说文档过滤\n'
  else
    printf 'FAIL  self-test/覆盖文案对每拍腿说文档过滤（实得：%s）\n' "$out"
    st_fail=1
  fi
}

# 远端指针一致性（批568）：两个本地 bare 仓模拟 origin/github——同哈希放行，
# 一远落后即点名；未配置的 gitcode 跳过（不误报）。
st_remote_cases() { # 复用 st_gap_repo 的仓与头
  local repo="$repo_root" base r1 r2 out rc
  base=$(dirname "$repo")
  r1="$base/r1.git"
  r2="$base/r2.git"
  git init -q --bare "$r1"
  git init -q --bare "$r2"
  git -C "$repo" remote add origin "$r1"
  git -C "$repo" remote add github "$r2"
  git -C "$repo" push -q origin "$st_c3:refs/heads/dev" 2>/dev/null
  git -C "$repo" push -q github "$st_c3:refs/heads/dev" 2>/dev/null
  out=$(rr3_remote_sync dev); rc=$?
  if [ "$rc" -eq 0 ] && printf '%s' "$out" | grep -q '同哈希'; then
    printf 'PASS  self-test/三远端同哈希放行\n'
  else
    printf 'FAIL  self-test/三远端同哈希放行（rc=%s 输出：%s）\n' "$rc" "$out"
    st_fail=1
  fi
  git -C "$repo" push -q --force github "$st_c1:refs/heads/dev" 2>/dev/null
  out=$(rr3_remote_sync dev); rc=$?
  if [ "$rc" -eq 2 ] && printf '%s' "$out" | grep -q '不一致'; then
    printf 'PASS  self-test/远端指针不一致点名\n'
  else
    printf 'FAIL  self-test/远端指针不一致点名（rc=%s 输出：%s）\n' "$rc" "$out"
    st_fail=1
  fi
  git -C "$repo" remote remove origin
  git -C "$repo" remote remove github
}

# 未推送识别（批545）：跟踪引用在旧头 = ahead、同头 = pushed、无引用 = unknown。
st_push_cases() { # 复用 st_gap_repo 的仓与头
  local repo="$repo_root" got
  git -C "$repo" update-ref refs/remotes/test/dev "$st_c2"
  got=$(rr3_push_state "$st_c3" dev)
  if [ "${got%%:*}" = ahead ] && [ "${got#*:}" = "$st_c2" ]; then
    printf 'PASS  self-test/本地头领先远端判未推送\n'
  else
    printf 'FAIL  self-test/本地头领先远端判未推送（%s）\n' "$got"
    st_fail=1
  fi
  git -C "$repo" update-ref refs/remotes/test/dev "$st_c3"
  got=$(rr3_push_state "$st_c3" dev)
  if [ "${got%%:*}" = pushed ]; then
    printf 'PASS  self-test/跟踪引用同头判已推送\n'
  else
    printf 'FAIL  self-test/跟踪引用同头判已推送（%s）\n' "$got"
    st_fail=1
  fi
  git -C "$repo" update-ref -d refs/remotes/test/dev
  got=$(rr3_push_state "$st_c3" dev)
  if [ "${got%%:*}" = unknown ]; then
    printf 'PASS  self-test/无跟踪引用判未知\n'
  else
    printf 'FAIL  self-test/无跟踪引用判未知（%s）\n' "$got"
    st_fail=1
  fi
}

# 叶钉可达（批870）：伞仓 gitlink 相对叶仓远端跟踪引用的三种关系——已推放行、
# 未推点名、无跟踪引用按未定；渲染行同样断言（未推文案必须点出"先推叶仓"）。
# 夹具复用 st_gap_repo 的伞仓：在其下建真叶仓，登记 .gitmodules 并把叶头钉成
# gitlink（160000），叶仓这边用 refs/remotes/origin/dev 模拟推送结果。
st_pin_setup() { # 外层叶布景（复用 st_gap_repo 的伞仓 repo_root；批1028 拆档）
  u="$repo_root"
  leaf="$repo_root/leaf"
  git init -q "$leaf"
  git -C "$leaf" config user.email gate@test
  git -C "$leaf" config user.name gate
  printf 'a\n' >"$leaf/a.txt"
  git -C "$leaf" add . && git -C "$leaf" commit -qm leaf-one
  p1=$(git -C "$leaf" rev-parse HEAD)
  printf 'b\n' >"$leaf/b.txt"
  git -C "$leaf" add . && git -C "$leaf" commit -qm leaf-two
  p2=$(git -C "$leaf" rev-parse HEAD)
  git -C "$u" update-index --add --cacheinfo "160000,$p2,leaf"
  printf '[submodule "leaf"]\n\tpath = leaf\n\tbranch = dev\n' >"$u/.gitmodules"
  git -C "$u" add .gitmodules && git -C "$u" commit -qm pin-leaf
  git -C "$leaf" update-ref refs/remotes/origin/dev "$p1"
}

st_pin_outer_cases() { # 外层叶钉四态断言（未推/文案/已推/无跟踪）
  local out note
  out=$(rr3_leaf_pins "$u")
  if [ "${out%%:*}" = ahead ] && printf '%s' "${out#*:}" | grep -q 'leaf'; then
    printf 'PASS  self-test/叶钉未推点名\n'
  else
    printf 'FAIL  self-test/叶钉未推点名（%s）\n' "$out"
    st_fail=1
  fi
  note=$(rr3_pins_note "$out")
  if printf '%s' "$note" | grep -q '先推叶仓' && printf '%s' "$note" | grep -q 'leaf'; then
    printf 'PASS  self-test/叶钉未推文案给补法\n'
  else
    printf 'FAIL  self-test/叶钉未推文案给补法（%s）\n' "$note"
    st_fail=1
  fi
  git -C "$leaf" update-ref refs/remotes/origin/dev "$p2"
  out=$(rr3_leaf_pins "$u")
  if [ "${out%%:*}" = ok ]; then
    printf 'PASS  self-test/叶钉已推放行\n'
  else
    printf 'FAIL  self-test/叶钉已推放行（%s）\n' "$out"
    st_fail=1
  fi
  git -C "$leaf" update-ref -d refs/remotes/origin/dev
  out=$(rr3_leaf_pins "$u")
  if [ "${out%%:*}" = unknown ] && printf '%s' "${out#*:}" | grep -q 'leaf'; then
    printf 'PASS  self-test/叶无跟踪引用按未定\n'
  else
    printf 'FAIL  self-test/叶无跟踪引用按未定（%s）\n' "$out"
    st_fail=1
  fi
}

st_pin_nested_setup() { # 嵌套叶布景（批882）：外层叶自带 .gitmodules 时再核一层
  nest="$leaf/nest"
  git init -q "$nest"
  git -C "$nest" config user.email gate@test
  git -C "$nest" config user.name gate
  printf 'n\n' >"$nest/n.txt"
  git -C "$nest" add . && git -C "$nest" commit -qm nest-one
  n1=$(git -C "$nest" rev-parse HEAD)
  printf 'm\n' >"$nest/m.txt"
  git -C "$nest" add . && git -C "$nest" commit -qm nest-two
  n2=$(git -C "$nest" rev-parse HEAD)
  printf '[submodule "nest"]\n\tpath = nest\n\tbranch = dev\n' >"$leaf/.gitmodules"
  git -C "$leaf" add .gitmodules
  git -C "$leaf" update-index --add --cacheinfo "160000,$n2,nest"
  git -C "$leaf" commit -qm pin-nest
  p3=$(git -C "$leaf" rev-parse HEAD)
  git -C "$leaf" update-ref refs/remotes/origin/dev "$p3"
  git -C "$nest" update-ref refs/remotes/origin/dev "$n1"
}

st_pin_nested_cases() { # 嵌套叶钉三态断言（未推/已推/无跟踪；名字带父前缀）
  local out
  out=$(rr3_leaf_pins "$u")
  if [ "$out" = "ahead:1/2:leaf/nest" ]; then
    printf 'PASS  self-test/嵌套叶钉未推点名\n'
  else
    printf 'FAIL  self-test/嵌套叶钉未推点名（%s）\n' "$out"
    st_fail=1
  fi
  git -C "$nest" update-ref refs/remotes/origin/dev "$n2"
  out=$(rr3_leaf_pins "$u")
  if [ "$out" = "ok:2/2" ]; then
    printf 'PASS  self-test/嵌套叶钉已推放行\n'
  else
    printf 'FAIL  self-test/嵌套叶钉已推放行（%s）\n' "$out"
    st_fail=1
  fi
  git -C "$nest" update-ref -d refs/remotes/origin/dev
  out=$(rr3_leaf_pins "$u")
  if [ "$out" = "unknown:1/2:leaf/nest" ]; then
    printf 'PASS  self-test/嵌套叶无跟踪引用按未定\n'
  else
    printf 'FAIL  self-test/嵌套叶无跟踪引用按未定（%s）\n' "$out"
    st_fail=1
  fi
}

st_pin_cases() { # 复用 st_gap_repo 的伞仓（repo_root）——编排（批1028 拆档）
  st_pin_setup
  st_pin_outer_cases
  st_pin_nested_setup
  st_pin_nested_cases
}

# 镜像钉（批944）：atomgit 主仓 ↔ github 镜像的叶分支头同哈希三态。取数层
# mock 掉（批661 口径——自检不触网）：rr3_mirror_head 被临时覆盖，按"远端
# 名字@分支"查夹具表返回哈希。夹具复用叶钉段的伞仓结构（.gitmodules 单叶）。
st_mirror_cases() { # <repo_root>（叶钉夹具的伞仓）
  local u="$repo_root" out
  # 叶钉夹具的 .gitmodules 没有 url 行（叶钉判据不读它）——用 git config 写进
  # leaf 节（append 到文件尾会归到最后一个节，2026-12-12 自检实测失明根因一）；
  # 夹具伞仓也没有 github 远端（叶钉判据不读它）——补上供 org 提取（失明根因二）。
  # url 只需形似 atomgit/github 以供 mock 匹配。
  git -C "$u" remote add github git@github.com:rockrobot3/leaf-hub.git 2>/dev/null || true
  git -C "$u" config -f .gitmodules submodule.leaf.url \
    "git@atomgit.com:rockrobot3/leaf.git"
  rr3_mirror_head() { # <url> <branch> —— mock：按远端名字@叶名查夹具表
    case "$1" in
    *atomgit*leaf*) echo aaaaaaaa ;;
    *github*leaf*) echo bbbbbbbb ;;
    *) echo "" ;;
    esac
  }
  out=$(rr3_mirror_pins "$u" dev)
  if [ "${out%%:*}" = stale ] && printf '%s' "${out#*:}" | grep -q 'leaf'; then
    printf 'PASS  self-test/镜像落后点名\n'
  else
    printf 'FAIL  self-test/镜像落后点名（%s）\n' "$out"
    st_fail=1
  fi
  local note
  note=$(rr3_mirror_note "$out")
  if printf '%s' "$note" | grep -q 'push github'; then
    printf 'PASS  self-test/镜像落后文案给补法\n'
  else
    printf 'FAIL  self-test/镜像落后文案给补法（%s）\n' "$note"
    st_fail=1
  fi
  # 同步放行：github 头追平 atomgit。
  rr3_mirror_head() { # <url> <branch>
    case "$1" in
    *atomgit*leaf*) echo aaaaaaaa ;;
    *github*leaf*) echo aaaaaaaa ;;
    *) echo "" ;;
    esac
  }
  out=$(rr3_mirror_pins "$u" dev)
  if [ "${out%%:*}" = ok ]; then
    printf 'PASS  self-test/镜像同步放行\n'
  else
    printf 'FAIL  self-test/镜像同步放行（%s）\n' "$out"
    st_fail=1
  fi
  # 单端缺头按未定：github 端无该分支（远端缺镜像）。
  rr3_mirror_head() { # <url> <branch>
    case "$1" in
    *atomgit*leaf*) echo aaaaaaaa ;;
    *) echo "" ;;
    esac
  }
  out=$(rr3_mirror_pins "$u" dev)
  if [ "${out%%:*}" = unknown ] && printf '%s' "${out#*:}" | grep -q 'leaf'; then
    printf 'PASS  self-test/镜像单端缺按未定\n'
  else
    printf 'FAIL  self-test/镜像单端缺按未定（%s）\n' "$out"
    st_fail=1
  fi
  unset -f rr3_mirror_head
}
