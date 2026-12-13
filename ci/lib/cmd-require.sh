#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 前置命令存在性判据单点（批1026，2026-12-14）。
#
# 为什么需要它：ci/platform 各门的 preflight 逐条 `command -v X || die "缺 X"`，
# 同构形态各写一份（⑫ 窗口表计克隆），缺件提示的救场指引（apt 包名等）散落
# 各处。本文件只回答"这条命令在不在 PATH"这一个问题；die 由消费环境提供
# （各脚本 die 的现场回收语义不同——arm64-deb 单行点名、install-smoke 带现场
# 回收，动态作用域调用），本文件不定义 die、不 set -e。
#
# 用法（source 后逐条调用；提示文案缺省为空句）：
#   . ci/lib/cmd-require.sh
#   rr3_require_cmd cargo ""
#   rr3_require_cmd dpkg-deb "发行版打包器出不了 deb"
rr3_require_cmd() {
  local cmd="$1" hint="${2:-}"
  if command -v "$cmd" >/dev/null; then
    return 0
  fi
  die "缺 ${cmd}${hint:+（${hint}）}"
}
