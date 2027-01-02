#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# ESP32 外设底座构建门（0.0.5 增补轮五 批B）。check.sh ④/⑥ 显式排除
# rock3-tools/firmware/esp32-periph-base：xtensa-esp32-espidf 目标编译需 esp fork 工具链
# （cargo +esp）+ build-std + esp-idf-sys（ESP-IDF v5.2.2 本地克隆 + ldproxy +
# 乐鑫 LLVM fork esp-clang），宿主工具链 check 必红，本脚本单独覆盖。SKIP 纪律
# 同 espidf-sentinel-check.sh：工具链缺位 = 本地 SKIP / CI 即红（ci/lib/skip.sh）；工具链在位但
# 编译失败 = FAIL；编译退出 0 但产物不在树 = FAIL。
# 批B 判据之①（构建面）在本门执法：SSD1306 I2C 驱动 + LEDC 双轴舵机 + UART2
# 行指令面在 xtensa-esp32-espidf 可编译。判据之②（板上真跑：I2C 扫描 0x3C
# 应答、OLED 出字、五点扫描）走 README runbook 真板验收，不属 CI。
set -uo pipefail
# 仓根按脚本自身定位（S49-518）：不依赖 .git 与 cwd，叶仓子目录/发布树同口径。
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export PATH="$HOME/.cargo/bin:$PATH"
export CARGO_TERM_COLOR=never
# 管理令牌门（httpd.rs 编译期断言）：本门只验构建面、不产生产镜像，显式允许
# 公开缺省令牌；生产镜像必须带 RR3_BOARD_ADMIN_TOKEN（见 rock3-tools/deploy/flash-esp32.sh）。
export RR3_ALLOW_DEV_ADMIN_TOKEN=1
fail=0

# ---- 甲面：xtensa 外设底座（工具链缺位 = 本地整门 SKIP / CI 即红，同 espidf-sentinel-check.sh 口径）----
cd "$root/rock3-tools/firmware/esp32-periph-base" || { echo "ERROR: 无法进入 rock3-tools/firmware/esp32-periph-base" >&2; exit 1; }
# 产物定位共享单点：target-dir 由仓根 .cargo/config.toml 移出源码区，不得写死
# crate 内 target/（否则编译成功也会被判"ELF 不在树"）。
. "$root/ci/lib/cargo-artifact.sh"
. "$root/ci/lib/cargo-net.sh"
. "$root/ci/lib/skip.sh"
. "$root/ci/lib/esp-plan.sh"
# N-33：feature 集与分区表由装配单经 rr3-codegen 生成（fw_plan.env），本门只消费。
rr3_fw_vars esp32
# 提示音验收档与播放面互斥（都独占 I2S1）：验收档 feature 集从计划集去掉 playout。
spk_feat="${plan_feat//,playout/}"

# W7-b1a 分区表核验时间锚：先于本门任何构建创建。缓存恢复的旧 partition-table.bin
# （早于锚点）不参与判定，避免"拿上一轮的绿表冒充本轮"。
part_marker=/tmp/rr3-part-marker-esp32
: > "$part_marker"

# 前置（工具链/目标/IDF/esp-clang/镜像/venv）走公共实现：两条 esp 门共用一份，
# 2026-11-27 批123 起不再各写复制体（复制造成的漏面见 esp-env.sh 头注）。
. "$root/ci/lib/esp-env.sh"
# 共享核 host 侧契约/形制门（S49-233 / P-10）：不依赖 xtensa 工具链，必须在
# preflight（缺工具链本地 SKIP）之前执行——共享核接线回退即红，不随 SKIP 隐身。
if ! python3 "$root/ci/audit/esp_contract.py" --root "$root"; then
  echo "FAIL  esp32-periph-base 共享核契约形制门未过（见上）" >&2
  exit 1
fi
rr3_esp_preflight xtensa-esp32-espidf "esp32-periph-base 门"

# 机制自检（批1207）：本门每一个红都靠 rr3_esp_step/rr3_esp_build 的返回码累积，
# 先反证这条传播链还在（喂一个必然失败的构建，必须被传成红）。
rr3_esp_selftest classic || fail=1

# ⑧pre clippy 门（R5-c）：classic 以矩阵合法最大档（autonomy+playout）跑 -D warnings；
# 提示音验收档（spk-tone，与 playout 互斥）另跑一档；cloud/tts 属矩阵禁止组合，
# 由下方负例编译断言拒绝。门体在 ci/lib/esp-env.sh。
if ! rr3_esp_step clippy rr3_esp_clippy esp32-periph-base /tmp/rr3-esp32-periph-clippy.log \
     --no-default-features --features "${plan_feat},autonomy"; then
  fail=1
fi
if ! rr3_esp_step clippy-spk rr3_esp_clippy esp32-periph-base /tmp/rr3-esp32-periph-clippy-spk.log \
     --no-default-features --features "${spk_feat},autonomy,spk-tone"; then
  fail=1
fi

# target-dir 由仓根 .cargo/config.toml 统一到 /tmp/rr3-build（P0-5），
# 严禁在源码区留构建产物；CI 与本地同口径。
elf="$(rr3_cargo_artifact xtensa-esp32-espidf debug esp32-periph-base)" || {
  echo "FAIL  无法解析 cargo target_directory（metadata 不可用）" >&2
  exit 1
}
if rr3_esp_step debug rr3_esp_cargo --no-default-features --features "${plan_feat}"; then
  if [ -f "$elf" ]; then
    echo "PASS  甲面 esp32-periph-base xtensa-esp32-espidf 构建（批B 判据之①构建面）: $elf"
  else
    echo "FAIL  编译退出 0 但 ELF 不在树: $elf" >&2
    fail=1
  fi
else
  echo "FAIL  esp32-periph-base xtensa-esp32-espidf 构建失败" >&2
  fail=1
fi

# ⑫ R2-d classic 裁剪门：safe 离线形态不链接共享运行器（依赖图 + ELF 符号双证）。
tree_out="$(cargo +esp tree --offline --locked --no-default-features --features "${plan_feat}" \
  "${RR3_ESP_MIRROR[@]}" 2>/tmp/rr3-esp-tree.err)" || tree_out=""
if [ -z "$tree_out" ]; then
  echo "FAIL  classic 依赖图解析失败（无法证明裁剪）: $(tail -1 /tmp/rr3-esp-tree.err 2>/dev/null)" >&2
  fail=1
elif printf '%s\n' "$tree_out" | grep -q "rr-dialog-runner"; then
  echo "FAIL  classic 依赖图含 rr-dialog-runner（classic safe 必须裁剪运行器）" >&2
  fail=1
elif [ ! -f "$elf" ]; then
  echo "FAIL  classic 裁剪门符号面无法核：ELF 不在树 $elf" >&2
  fail=1
elif ! command -v nm >/dev/null 2>&1; then
  echo "FAIL  classic 裁剪门符号面无法核：缺 nm（binutils 未安装）" >&2
  fail=1
elif nm "$elf" 2>/dev/null | grep -q "rr_dialog_runner"; then
  echo "FAIL  classic ELF 含 rr_dialog_runner 符号（裁剪门未生效）" >&2
  fail=1
else
  echo "PASS  classic 裁剪门：依赖图与 ELF 均不含 rr-dialog-runner"
fi

# ⑦b W4-1 I2S TX 验收档编译面（spk-tone feature；与播放面互斥，去掉 playout）
rr3_esp_step spk-tone rr3_esp_build "classic spk-tone 档构建（W4-1 I2S TX 验收面）" \
  "classic spk-tone 档构建失败" --no-default-features --features "${spk_feat},spk-tone,autonomy" || fail=1

# ⑦c W3-2a 自治档编译面（autonomy feature：SNTP 对时；默认固件零行为变化）
rr3_esp_step autonomy rr3_esp_build "classic autonomy 档构建（W3-2a SNTP）" \
  "classic autonomy 档构建失败" --no-default-features --features "${plan_feat},autonomy" || fail=1

# ⑦e ADR-0030 no-http 合法档（classic 关闭 HTTP 配置面；不叠加 cloud）
nohttp_elf=""
if rr3_esp_step no-http rr3_esp_cargo --no-default-features --features "${plan_feat},no-http"; then
  nohttp_elf="$(rr3_cargo_artifact xtensa-esp32-espidf debug esp32-periph-base)" \
    || { echo "FAIL  no-http 档无法解析 target_directory" >&2; fail=1; }
  if [ -n "${nohttp_elf:-}" ] && [ -f "$nohttp_elf" ]; then
    cp "$nohttp_elf" /tmp/rr3-build/esp32-classic-nohttp
    echo "PASS  classic no-http 档构建（classic 合法组合）"
  else
    echo "FAIL  no-http 档 ELF 不在树" >&2
    fail=1
  fi
else
  echo "FAIL  classic no-http 档构建失败" >&2
  fail=1
fi

# ⑦d R5-c 非法组合负例：classic + cloud/tts（含禁区）必须编译失败且原因可读。
for neg_feat in cloud; do
  neg_log="/tmp/rr3-esp32-neg-${neg_feat}.log"
  if cargo +esp build --locked --no-default-features \
       --features "${plan_feat},${neg_feat}" "${RR3_ESP_MIRROR[@]}" >"$neg_log" 2>&1; then
    echo "FAIL  classic+${neg_feat} 应被矩阵断言拒绝，但编译通过" >&2
    fail=1
  elif grep -q "禁止启用" "$neg_log"; then
    echo "PASS  classic+${neg_feat} 编译失败且原因可读（矩阵负例）"
  else
    echo "FAIL  classic+${neg_feat} 编译失败但缺可读原因（查 build.rs 断言）" >&2
    fail=1
  fi
done

# ⑦g 分区表落地核验（N-33）：classic safe 4MB 分区表含 factory、不含 spool；
#     factory 必须出现在构建产物 partition-table.bin 里（配置漂移必须点名）。
if grep -Eq '^[[:space:]]*spool' "$plan_part"; then
  echo "FAIL  classic 分区表含 spool（classic safe 无云承载，应由 fw_plan 生成无 spool 表）" >&2
  fail=1
else
  echo "PASS  classic 分区表无 spool（N-33 低资源布局）"
fi
if rr3_partition_has xtensa-esp32-espidf factory "$part_marker" "$plan_part"; then
  echo "PASS  classic 分区表含 factory 条目（构建产物对拍）"
else
  echo "FAIL  classic 分区表未含 factory（查 sdkconfig.defaults CUSTOM/FILENAME 与 ${plan_part}）" >&2
  fail=1
fi
if rr3_part_selftest xtensa-esp32-espidf "$part_marker" "$plan_part"; then
  echo "PASS  classic 分区门自检（不存在 label / CSV 不符均判非零）"
else
  fail=1
fi

# ⑧ 纯逻辑单测编译面（批N13 件一：httpd 路由/漂移/JSON 形状单测；批N14 cred
#    零回显契约单测；批N23 件一起 atoms/<名>/mech.rs 机制核单测——xtensa 目标
#    本机不可跑，--no-run 只验测试码编译；xtensa 测试 harness 执行面归真板批）
esp_test_log=/tmp/rr3-esp32-periph-test.log
if ! rr3_esp_step test-spk rr3_esp_test_build \
  "甲面单测编译（--no-run）：板侧纯逻辑层单测在编（httpd/cred + atoms 机制核）" \
  "esp32-periph-base 单测编译失败（cargo +esp test --no-run）" \
  "$esp_test_log" --no-default-features --features "${spk_feat},spk-tone,autonomy"; then
  fail=1
fi
if ! rr3_esp_step test-gw rr3_esp_test_build \
  "甲面单测编译（--no-run）：播放面/局域网网关档单测在编" \
  "esp32-periph-base 网关档单测编译失败（cargo +esp test --no-run）" \
  /tmp/rr3-esp32-periph-gw-test.log --no-default-features --features "${plan_feat},autonomy"; then
  fail=1
fi

rr3_esp_step release rr3_esp_release xtensa-esp32-espidf classic \
  --no-default-features --features "${plan_feat}" || fail=1
rel_elf="$RR3_ESP_REL_ELF"
rel_boot="$RR3_ESP_REL_BOOT"

# ⑩ 生产烧录档装配（basic 功能档 = 单文件整片镜像）：产线与无工具链机器只需
#    整片直烧 0x0，不必装 espflash/IDF。espflash 缺位按 SKIP 纪律（CI 预装 4.6.0）。
if [ -f "$rel_elf" ]; then
  merged=/tmp/rr3-build/esp32-classic-safe-merged.bin
  img_args=(--elf "$rel_elf" --chip esp32 --flash-size 4mb --out "$merged"
            --partitions "$plan_part")
  [ -n "${rel_boot:-}" ] && img_args+=(--bootloader "$rel_boot")
  rr3_esp_image classic "$merged" /tmp/rr3-esp32-merge.log \
    "$root/rock3-tools/deploy/image-esp32.sh" ${img_args[@]+"${img_args[@]}"} || fail=1
fi

rr3_esp_time_note classic
exit "$fail"
