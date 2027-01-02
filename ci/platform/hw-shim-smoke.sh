#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 硬件专有面容器演练（无板）：编译 LD_PRELOAD 假 chardev 垫片，跑 rr-hal 的
# GPIO chardev / I2C INA219 完整 ioctl+IO 集成用例（正例 + EBUSY/坏 ID/错地址
# 拒路），并跑 PWM sysfs 假树单测。垫片仅测试期使用，不进产品源码。
#
# 用法：hw-shim-smoke.sh（在伞仓根或任意子目录执行；需 cc 与 cargo）
# 退出码：0 全部通过；1 任一步失败（文案点名失败对象）。
set -euo pipefail

# 仓根按脚本自身定位（S49-518）：不依赖 .git 与 cwd，叶仓子目录/发布树同口径。
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$root"

work="$(mktemp -d "${TMPDIR:-/tmp}/rr3-hw-shim.XXXXXX")"
trap 'rm -rf "$work"' EXIT

fail() {
  echo "FAIL  $*" >&2
  exit 1
}

so="$work/hw-shim.so"
if ! cc -shared -fPIC -O2 -Wall -Wextra -o "$so" ci/platform/hw-shim.c -ldl 2>"$work/cc.log"; then
  fail "垫片编译失败：$(tr '\n' ' ' < "$work/cc.log" | cut -c1-200)"
fi
echo "PASS  hw-shim 编译（GPIO chardev + I2C INA219 假设备）"

export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-/tmp/rr3-build}"
out="$work/test.log"
if ! LD_PRELOAD="$so" RR3_HW_SHIM=1 cargo test --locked -q \
     --manifest-path rock3-base/runtime/Cargo.toml \
     -p rr-hal --test hw_chardev_shim -- --nocapture >"$out" 2>&1; then
  fail "hw_chardev_shim 用例失败：$(tr '\n' ' ' < "$out" | cut -c1-400)"
fi
for mark in SHIM-GPIO-OK SHIM-GPIO-BUSY-OK SHIM-INA-OK SHIM-INA-REJECT-OK; do
  grep -qF "$mark" "$out" || fail "未观察到标记 ${mark}（垫片未生效或用例被跳过）"
done
echo "PASS  GPIO chardev 全链（请求句柄/写高读高/写低读低 + EBUSY→Busy 拒路）"
echo "PASS  INA219 全链（ID 校验/写校准/电压 4000mV·80%/充电判定 + 坏 ID/错地址拒路）"

pwm_out="$work/pwm.log"
if ! cargo test --locked -q --manifest-path rock3-base/runtime/Cargo.toml \
     -p rr-hal --lib linux_pwm >"$pwm_out" 2>&1; then
  fail "linux_pwm 单测失败：$(tr '\n' ' ' < "$pwm_out" | cut -c1-400)"
fi
pwm_n="$(sed -n 's/^test result: ok\. \([0-9][0-9]*\) passed.*/\1/p' "$pwm_out" | head -1)"
[ "${pwm_n:-0}" -ge 9 ] || fail "linux_pwm 通过数 ${pwm_n:-0} < 9（疑似用例未跑）"
echo "PASS  PWM sysfs 假树单测（${pwm_n} 项：角度映射/ensure/Drop 停脉冲）"

# V1/G-A1-01 占位后端正例（第 3 条）：自检动作腿在占位后端下折 n-a（skipped 语义）
# 而非 fail——relay/servo 双腿同一判据，跑真 selftest 回环用例（假总线注入占位 error）。
st_out="$work/selftest.log"
if ! cargo test --locked -q --manifest-path rock3-modules/rr3-interact/Cargo.toml \
     selftest_placeholder_na >"$st_out" 2>&1; then
  fail "自检占位后端正例失败：$(tr '\n' ' ' < "$st_out" | cut -c1-400)"
fi
grep -q "1 passed" "$st_out" || fail "自检占位后端正例未真跑（0 命中）"
echo "PASS  自检占位后端正例（relay/servo 动作腿折 n-a 非 fail，hw-shim-smoke 接线）"

echo "PASS  hw-shim-smoke（GPIO/INA219/PWM/自检占位面 容器无板验证）"
