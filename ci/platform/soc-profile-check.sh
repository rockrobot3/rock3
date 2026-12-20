#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# S32 芯片表/装配档真实消费入口：只调既有装载门测试，不另造第二套判据。
# 用法：soc-profile-check.sh <chip> <profile-rel> <contract-filter> <rrd-filter>
set -euo pipefail
cd "$(dirname "$0")/../.."
chip="${1:?缺 chip 名}"
profile="${2:?缺装配单路径}"
contract="${3:?缺 rr-registry 测试过滤器}"
drill="${4:?缺 rrd 测试过滤器}"
soc="rock3-hardware/soc/${chip}.toml"
[ -s "$soc" ] || {
  echo "::error title=soc-profile::缺平台表 ${soc}"
  exit 1
}
[ -s "$profile" ] || {
  echo "::error title=soc-profile::缺装配单 ${profile}"
  exit 1
}
cd rock3-base/runtime
cargo test --locked -q -p rr-registry --test contract "$contract"
cargo test --locked -q -p rrd --lib "$drill"
echo "PASS  ${chip} 装载门（${contract} + ${drill}）已消费 ${soc} / ${profile}"
