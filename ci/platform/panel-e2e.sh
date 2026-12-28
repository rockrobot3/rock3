#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# P-07 面板浏览器 e2e 入口：Playwright/Chromium 钉版依赖在 panel-e2e/package.json；
# node/依赖/浏览器缺位即红（零跳过），由 panel-frontend-test.sh 接入 check.sh ⑬i。
set -euo pipefail
cd "$(dirname "$0")/../.."

if ! command -v node >/dev/null 2>&1; then
  echo "FAIL 面板 e2e：PATH 中缺 node" >&2
  exit 1
fi
if [ ! -d ci/platform/panel-e2e/node_modules/playwright ]; then
  echo "FAIL 面板 e2e：缺 Playwright 依赖（先 cd ci/platform/panel-e2e && npm ci && npx playwright install chromium）" >&2
  exit 1
fi
if ! node -e 'const {chromium}=require("./ci/platform/panel-e2e/node_modules/playwright"); const fs=require("fs"); if(!fs.existsSync(chromium.executablePath())) process.exit(1);'; then
  chrome=""
  for c in google-chrome-stable google-chrome chromium chromium-browser; do
    if command -v "$c" >/dev/null 2>&1; then chrome="$(command -v "$c")"; break; fi
  done
  if [ -z "$chrome" ]; then
    echo "FAIL 面板 e2e：Playwright Chromium 未安装且系统无 Chrome/Chromium（cd ci/platform/panel-e2e && npx playwright install chromium）" >&2
    exit 1
  fi
  export RR3_PANEL_BROWSER="$chrome"
  echo "提示 面板 e2e：使用系统浏览器 ${chrome}（CI 走 Playwright 钉版 Chromium）"
fi

export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-/tmp/rr3-build}"
cargo test -q --locked --manifest-path rock3-modules/rr3-interact/Cargo.toml \
  --features panel-e2e e2e_panel_browser -- --nocapture
node ci/platform/panel-e2e/board-e2e.mjs
