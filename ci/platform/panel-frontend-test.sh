#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 面板前端门入口（S36/P-02 + S36-6）：确定性构建校验 + node --test 纯函数/交互单测；
# node 缺位按 SKIP 纪律明说，不静默放行。
set -euo pipefail
cd "$(dirname "$0")/../.."
python3 ci/platform/panel-frontend-build.py --self-test
python3 ci/platform/panel-frontend-build.py
if ! command -v node >/dev/null 2>&1; then
  printf 'SKIP  面板前端 node --test（本机无 node；CI gate 运行器需 node）\n'
  exit 0
fi
node --test ci/platform/panel-frontend-test.mjs ci/platform/panel-frontend-test-ui.mjs
