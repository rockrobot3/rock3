#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# ESP-IDF 哨兵构建门（0.0.7 批D1）。check.sh ④/⑥ 显式排除 rock3-tools/firmware/espidf-sentinel：
# xtensa-esp32-espidf 目标编译需 esp fork 工具链（cargo +esp）+ build-std + esp-idf-sys
# （ESP-IDF v5.2.2 本地克隆 + ldproxy + 乐鑫 LLVM fork esp-clang），宿主工具链 check
# 必红，本脚本单独覆盖。SKIP 纪律同 espidf-std-check.sh：工具链缺位 = 本地 SKIP / CI 即红（ci/lib/skip.sh）；工具链在位但编译失败 = FAIL；编译退出 0 但产物不在树 = FAIL。
# 双证之①（编译面）在本门执法：rr-core + rr-ipc + 哨兵在 xtensa-esp32-espidf
# 目标可编译；双证之②（板上真跑）走 README runbook，不属 CI。
# 伴生对手件 harness 已落 rock3-tools/harness/rr3-sentinel-harness（独立宿主 crate，不落哨兵目录
# 内的原因见其 Cargo.toml 注记），由主门禁 ④/⑥ 与 CI lint 按普通独立工程全覆盖，
# 不在本门重复执跑。
set -uo pipefail
root="$(git rev-parse --show-toplevel 2>/dev/null)" || {
  echo "ERROR: git rev-parse --show-toplevel 失败——当前目录不在 git 仓库内。" >&2
  exit 1
}
export CARGO_TERM_COLOR=never
. "$root/ci/lib/esp_gate.sh"
rr3_esp_gate_setup "$root" "rock3-tools/firmware/espidf-sentinel"

# 前置（工具链/目标/IDF/esp-clang/镜像/venv）走公共实现：四条 esp 门共用一份
# （2026-11-27 批128 收敛；安装方式见 rock3-tools/firmware/espidf-sentinel/README.md）。
. "$root/ci/lib/esp-env.sh"
rr3_esp_preflight xtensa-esp32-espidf "espidf 哨兵门"

# 甲面单腿，直判直退（原 fail 累积形态在本门只有一个面，等价收敛）
rr3_esp_gate_build xtensa-esp32-espidf debug espidf-sentinel \
  "甲面 espidf-sentinel xtensa-esp32-espidf（双证之①编译面）" || exit 1
