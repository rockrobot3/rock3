#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# ESP32 echo 固件编译门（0.0.7 批C）。check.sh ④ 特意排除 rock3-tools/firmware/esp32-uart-echo：
# xtensa-esp32-none-elf 目标编译需 esp fork 工具链（cargo +esp）+ Xtensa esp-gcc
# （链接走 ldproxy，rust-lld 吃不下 exception.x 的 location counter 回退），宿主
# 工具链 check 必红，本脚本单独覆盖该工程。
# 纪律：工具链缺位 = 本地 SKIP / CI 即红（ci/lib/skip.sh）；
#       工具链在位但编译失败 = FAIL；编译退出 0 但 ELF 不在树 = FAIL。
set -uo pipefail
root="$(git rev-parse --show-toplevel 2>/dev/null)" || {
  echo "ERROR: git rev-parse --show-toplevel 失败——当前目录不在 git 仓库内。" >&2
  exit 1
}
. "$root/ci/lib/esp_gate.sh"
rr3_esp_gate_setup "$root" "rock3-tools/firmware/esp32-uart-echo"

# 本门**不**走 ci/lib/esp-env.sh 的公共前置：裸金属档不需要 build-std
# rust-src、ESP-IDF 克隆与 esp-clang，链接面是 Xtensa esp-gcc（不是 espidf 的
# ldproxy 注入链）——前置集不同，硬套公共实现会把"缺 rust-src"误判成整门 SKIP。
# esp fork 工具链（rustup alias esp → esp-1.90.0.0，0.0.7 批A'）
if ! rustup toolchain list 2>/dev/null | grep -q '^esp'; then
  rr3_skip "esp 工具链未安装（rustup toolchain list 无 'esp'）——固件编译门不执行，安装方式见 0.0.7 方案批A'"
fi

# Xtensa esp-gcc：默认落位 ~/.espressif/xtensa-esp-elf（0.0.7 批C），shell 已有则不动
if ! command -v xtensa-esp32-elf-gcc >/dev/null 2>&1; then
  if [ -x "$HOME/.espressif/xtensa-esp-elf/bin/xtensa-esp32-elf-gcc" ]; then
    export PATH="$HOME/.espressif/xtensa-esp-elf/bin:$PATH"
  else
    rr3_skip "Xtensa esp-gcc 未安装（PATH 及 ~/.espressif/xtensa-esp-elf/bin 均无 xtensa-esp32-elf-gcc）——固件编译门不执行，安装方式见 0.0.7 方案批C"
  fi
fi
if ! command -v ldproxy >/dev/null 2>&1; then
  rr3_skip "ldproxy 未安装（cargo install ldproxy）——固件编译门不执行"
fi

# release 构建：esp-hal 明示 dev profile 可能慢一个数量级并引发时序问题——夹具的
# 50ms 帧内静默超时与 115200 持续流（87µs/字节）对时序敏感，板级验证用 release。
# 仓库源不硬编码镜像（他人环境各异），rsproxy 注入随本机（骨架单点）。
rr3_esp_gate_build xtensa-esp32-none-elf release esp32-uart-echo "esp32-uart-echo xtensa" || exit 1
