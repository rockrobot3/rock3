#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# RockRobot3 CI 公共壳层基线（R6-d）：严格模式、仓根定位、日志/失败、前置命令与
# 临时路径统一清理。由入口脚本 source，不独立执行；新脚本须经 shell-lint 门。

if [ "${BASH_SOURCE[0]:-}" = "${0:-}" ]; then
  echo "FAIL  rr3-shell.sh 是库，必须被 source，不得直接执行" >&2
  exit 2
fi

set -euo pipefail

if [ -z "${RR3_ROOT:-}" ]; then
  RR3_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
  export RR3_ROOT
fi

RR3_TMP_PATHS=()

rr3_cleanup() {
  local p
  for p in "${RR3_TMP_PATHS[@]:-}"; do
    [ -n "$p" ] && rm -rf "$p"
  done
}

rr3_cleanup_add() {
  RR3_TMP_PATHS+=("$1")
  trap rr3_cleanup EXIT INT TERM
}

rr3_tmpfile() {
  local f
  f="$(mktemp "${TMPDIR:-/tmp}/${1:-rr3}.XXXXXX")"
  rr3_cleanup_add "$f"
  printf '%s\n' "$f"
}

rr3_tmpdir() {
  local d
  d="$(mktemp -d "${TMPDIR:-/tmp}/${1:-rr3}.XXXXXX")"
  rr3_cleanup_add "$d"
  printf '%s\n' "$d"
}

rr3_info() { printf 'INFO  %s\n' "$*" >&2; }
rr3_pass() { printf 'PASS  %s\n' "$*"; }
rr3_fail() { printf 'FAIL  %s\n' "$*" >&2; }
rr3_die() { rr3_fail "$*"; exit 1; }

rr3_need() {
  command -v "$1" >/dev/null 2>&1 || rr3_die "PATH 中缺命令 $1"
}

rr3_cd_root() {
  cd "$RR3_ROOT" || rr3_die "无法进入仓根 $RR3_ROOT"
}
