#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# ESP-IDF std 构建链冒烟门（0.0.5 增补轮四 批W1）。check.sh ④ 显式排除 rock3-tools/firmware/espidf-std-hello：
# xtensa-esp32-espidf 目标编译需 esp fork 工具链（cargo +esp）+ build-std + esp-idf-sys
# （ESP-IDF v5.2.2 本地克隆 + ldproxy + 乐鑫 LLVM fork esp-clang——上游 libclang 无 Xtensa
# 后端，bindgen 会报 unknown target triple 'xtensa'），宿主工具链 check 必红，本脚本单独覆盖。
# 纪律：工具链缺位 = 本地 SKIP / CI 即红（ci/lib/skip.sh）；
#       工具链在位但编译失败 = FAIL；编译退出 0 但 ELF 不在树 = FAIL。
set -uo pipefail
root="$(git rev-parse --show-toplevel 2>/dev/null)" || {
  echo "ERROR: git rev-parse --show-toplevel 失败——当前目录不在 git 仓库内。" >&2
  exit 1
}
. "$root/ci/lib/esp_gate.sh"
rr3_esp_gate_setup "$root" "rock3-tools/firmware/espidf-std-hello"

# 前置（工具链/目标/IDF/esp-clang/镜像/venv）走公共实现：四条 esp 门共用一份
# （2026-11-27 批128 收敛；安装方式见 rock3-tools/firmware/espidf-std-hello/README.md）。
. "$root/ci/lib/esp-env.sh"
rr3_esp_preflight xtensa-esp32-espidf "espidf std 冒烟门"

# elf 判据：debug 构建（冒烟只证构建链通，无时序敏感性，同 release 判据不适用）
rr3_esp_gate_build xtensa-esp32-espidf debug espidf-std-hello "espidf-std-hello xtensa-esp32-espidf" || exit 1
