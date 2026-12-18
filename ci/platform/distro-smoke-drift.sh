#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# distro-smoke 的契约漂移负例（批1214，自 distro-smoke-reads.sh 按判据面拆出）。
#
# 为什么要有负例：⑨-b 只断言 `rr3-ctl contracts` 的 `fail=0`——若 rrd 的自检恒回
# pass（快照没记、比对写反、或重读落到了别的路径），发行版档永远绿，"出厂自检"
# 就只剩一句声明。本片段把两种病各造一次：boot 后**改内容**（Z-4 的 sha 对破）与
# boot 后**删文件**（齐全破），两次都必须被点名到具体册与具体病型；再各恢复回绿，
# 证明自检是**现读现比**，不是一次定格之后恒真。
#
# 契约（调用方保证）：在容器内、⑨-c 之后 source；`ctl_fail` / `ctl_run` /
# `CTL_OUT` / `CTL_RC` 由 distro-smoke-reads.sh 提供；契约目录取装机真值（与 ⑤ 的
# must_file 断言同点），本片段只改**该目录的字节**再原样恢复，不动部署数据。
# 退出码 0 = 两例都被抓到且恢复后回绿；任一条不成立即 `ctl_fail`。
# 打印面：`timing drift_cases=` 供发版回执对表（job 日志匿名 403，数字必须进注解面）。

  echo "== ⑨-c2 契约漂移负例：boot 后改内容 / 删文件，自检必须点名（批1214）=="
  CPS=/usr/lib/rockrobot3/contracts
  KEEP=/tmp/rr3-drift-keep
  rm -rf "$KEEP"
  mkdir -p "$KEEP"
  # 读一次 contracts 并落现场（后续判据都读这一份，失败行同时带 rrd 日志末段）。
  drift_read() { # 标签
    ctl_run "$1" contracts \
      || ctl_fail "⑨-c2: ${1} 读 contracts 失败（rc=${CTL_RC}）：$(printf %s "$CTL_OUT" | head -3)"
    printf %s "$CTL_OUT" >"/tmp/ctl-$1.out"
  }
  # 健康判据（基线 / 恢复后）：判据账无失败。fail=0 之后的空格是计数分隔符，
  # 不带它会把 fail=0 与 fail=02 混读。
  drift_clean() { # 标签
    drift_read "$1"
    if printf %s "$CTL_OUT" | grep -q "CHECKS（pass=[0-9]* fail=0 "; then
      echo "  PASS ${1}：契约面回绿（fail=0）"
      return 0
    fi
    ctl_fail "⑨-c2: ${1} 契约面报失败（$(printf %s "$CTL_OUT" | grep "CHECKS（" | head -1)）：$(printf %s "$CTL_OUT" | grep "FAIL" | head -2 | tr "\n" " " | cut -c1-300)"
  }
  # 造病判据：fail 非 0 → 点名到册（ITEM 列）→ 理由点中病型。三条缺一条都算
  # "自检不可信"：只红不点名等于运维还得自己猜是哪一册被改。
  drift_hit() { # 标签 册相对名 理由地标
    local tag=$1 book=$2 want=$3
    drift_read "$tag"
    if printf %s "$CTL_OUT" | grep -q "CHECKS（pass=[0-9]* fail=0 "; then
      ctl_fail "⑨-c2: ${tag} 造病后 fail 仍为 0（自检形同虚设）：$(printf %s "$CTL_OUT" | grep "CHECKS（" | head -1)"
    fi
    printf %s "$CTL_OUT" | grep -qE "^contract:${book}[[:space:]]+FAIL" \
      || ctl_fail "⑨-c2: ${tag} 未把 contract:${book} 判 FAIL（点名不到册）：$(printf %s "$CTL_OUT" | grep "^contract:" | tr "\n" " " | cut -c1-300)"
    printf %s "$CTL_OUT" | grep -qF -- "$want" \
      || ctl_fail "⑨-c2: ${tag} 的判据理由未点病型 [${want}]：$(printf %s "$CTL_OUT" | grep -E "^contract:${book}" | head -1 | cut -c1-300)"
    echo "  PASS ${tag}：contract:${book} 判 FAIL 且理由点中 [${want}]"
  }
  # 基线：造病之前必须先是绿的——否则"造病后变红"可能只是本来的红，判据等于没判。
  drift_clean drift_baseline
  # 例一：改内容（sha 对破）。追加一行 TOML 注释——解析面不破、只有字节变，
  # 所以这里抓到的必须是 sha 漂移；若报"文件缺失"，说明自检把读失败与漂移混写。
  cp -a "$CPS/messaging/topics.toml" "$KEEP/topics.toml" \
    || ctl_fail "⑨-c2: 备份 messaging/topics.toml 失败（装机位不可读？）"
  printf "\n# 批1214 漂移探针（断言用，随恢复撤除）\n" >>"$CPS/messaging/topics.toml" \
    || ctl_fail "⑨-c2: 向 messaging/topics.toml 追加漂移字节失败（装机位不可写？）"
  drift_hit drift_edit messaging/topics.toml "sha256 漂移"
  cp -a "$KEEP/topics.toml" "$CPS/messaging/topics.toml" \
    || ctl_fail "⑨-c2: 恢复 messaging/topics.toml 失败（装机树留在漂移态）"
  drift_clean drift_restored
  # 例二：删文件（齐全破）。删的是另一册，且立即恢复——窗口只有一次读面往返，
  # 期间没有模块重启（本段位于 ⑨-d 之前），不存在"模块读到半棵树"的污染。
  mv "$CPS/capability/roles.toml" "$KEEP/roles.toml" \
    || ctl_fail "⑨-c2: 移走 capability/roles.toml 失败（装机位不可写？）"
  drift_hit drift_miss capability/roles.toml "文件缺失"
  mv "$KEEP/roles.toml" "$CPS/capability/roles.toml" \
    || ctl_fail "⑨-c2: 恢复 capability/roles.toml 失败（装机树留在缺册态）"
  drift_clean drift_recovered
  # 恢复后终检：装机树必须与备份逐字节一致（否则后续 ⑨-d/⑨-e 跑在被动过手脚的
  # 树上是另一台机器，判据不再代表发行版档）。用 cmp 直接对字节，不看 sha 文案。
  cmp -s "$KEEP/topics.toml" "$CPS/messaging/topics.toml" \
    || ctl_fail "⑨-c2: messaging/topics.toml 恢复后与备份不一致（装机树未复原）"
  echo "timing drift_cases=2 drift_edit_fail=1 drift_miss_fail=1 drift_restore_ok=1"
