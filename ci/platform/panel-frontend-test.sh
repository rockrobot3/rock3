#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 面板前端门入口（S36/P-02 + S36-6）：确定性构建校验 + node --test 纯函数/交互单测；
# node 缺位默认门红（exit 1），仅显式 --allow-skip 供本机调试放行（CI/验收不得使用）。
. "$(dirname "${BASH_SOURCE[0]}")/../lib/rr3-shell.sh"
allow_skip=0
for arg in "$@"; do
  case "$arg" in
    --allow-skip) allow_skip=1 ;;
    *) printf '用法: %s [--allow-skip]\n' "$0" >&2; exit 2 ;;
  esac
done
rr3_cd_root
python3 ci/platform/panel-frontend-build.py --self-test
python3 ci/platform/panel-frontend-build.py
if ! command -v node >/dev/null 2>&1; then
  if [ "$allow_skip" -eq 1 ]; then
    printf 'SKIP  面板前端 node --test（显式 --allow-skip 放行，仅限本机调试）\n'
    exit 0
  fi
  printf 'FAIL  面板前端 node --test：PATH 中找不到 node（须安装 node 或显式 --allow-skip 仅本机调试）\n' >&2
  exit 1
fi
node --test ci/platform/panel-frontend-test.mjs ci/platform/panel-frontend-test-ui.mjs
bash ci/platform/panel-e2e.sh
