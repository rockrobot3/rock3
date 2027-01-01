#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# N-33 ESP 构建计划与分区表门（宿主侧）：自检 + 真仓校验 + 计划单点取值对表。
set -uo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
python3 "$root/ci/platform/esp_plan_check.py" --self-test || exit 1
python3 "$root/ci/platform/esp_plan_check.py" --root "$root" || exit 1
. "$root/ci/lib/esp-plan.sh"
if [ "$(rr3_fw_features esp32)" != "esp32,voice-local,face,playout" ]; then
  echo "FAIL  classic 计划 feature 集不符（期望 esp32,voice-local,face,playout）" >&2
  exit 1
fi
if [ "$(rr3_fw_features esp32s3)" != "esp32s3,voice-local,face,playout,autonomy,cloud" ]; then
  echo "FAIL  S3 计划 feature 集不符（期望五轴全链）" >&2
  exit 1
fi
echo "PASS  ESP 构建计划单点取值与装配单一致（N-33）"
