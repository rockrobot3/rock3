#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 钉面域自检（批1069 自 ci_selftest_cover.sh 按判据拆出，守 ⑯ 管理档）：
# 叶钉可达（批870）与镜像钉（批944）两族——伞仓 gitlink 相对叶仓远端跟踪引用
# 的三态、atomgit 主仓 ↔ github 镜像的叶分支头同哈希三态（取数层 mock，批661
# 口径）。source 引入，不单独执行；夹具复用 cover 域 st_gap_repo 造好的伞仓
# （repo_root 全局）——用例顺序由 ci_selftest_orbit.sh 编排：st_orbit_ci 先
# 造仓，st_orbit_remote 再跑本域（st_mirror_cases 依赖叶钉夹具的结构）。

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
  st_pin_fork_case
}

# 历史分叉用例（批1157：`behind=0` 分支此前零现场）：跟踪头既不是钉的祖先、也不是
# 它的后代（强推/改基后的形态）。判"未推"会诬告（叶其实推过，只是被改基），判"已推"
# 会放行真缺口，故必须落"未定"并说清原因。用完把跟踪引用复位，后面的镜像钉用例仍按
# "已推"夹具跑。
st_pin_fork_case() {
  local out note p3
  git -C "$leaf" checkout -q -b forkp "$p1"
  printf 'c\n' >"$leaf/c.txt"
  git -C "$leaf" add . && git -C "$leaf" commit -qm leaf-fork
  p3=$(git -C "$leaf" rev-parse HEAD)
  git -C "$leaf" update-ref refs/remotes/origin/dev "$p3"
  out=$(rr3_leaf_pins "$u")
  if [ "${out%%:*}" = unknown ] && printf '%s' "${out#*:}" | grep -q 'leaf'; then
    printf 'PASS  self-test/叶钉历史分叉按未定\n'
  else
    printf 'FAIL  self-test/叶钉历史分叉按未定（%s）\n' "$out"
    st_fail=1
  fi
  note=$(rr3_pins_note "$out")
  if printf '%s' "$note" | grep -q '未定'; then
    printf 'PASS  self-test/分叉文案说明判不了\n'
  else
    printf 'FAIL  self-test/分叉文案说明判不了（%s）\n' "$note"
    st_fail=1
  fi
  git -C "$leaf" checkout -q - && git -C "$leaf" update-ref refs/remotes/origin/dev "$p2"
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
