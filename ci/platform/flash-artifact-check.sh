#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 上板入口的输入校验判据（批1184）：`rock3-tools/deploy/flash-artifact.sh` 的 ①。
#
# 为什么需要它：flash-artifact.sh 是**发布件上板的唯一入口**（固件一律来自流水线
# 制品，不本地构建），它按芯片把分区表钉到工程真值并核验标签（classic 无 spool / S3 含 OTA 双槽与 spool）——espflash 从当前
# 目录猜 partitions.csv，在下载目录直接跑会把内置默认表烧上去，spool 分区缺位即
# 语音段静默降级。但这条入口此前在流水线里**一次都没执行过**：五条 fail-closed
# 校验（ELF magic / 分区表标签 / bootloader 首字节 e9 / chip 枚举 / espflash 4.x）
# 全靠产线拆包时才发现写坏。
#
# 判据用**真产物**（不是桩）：本腿刚构建的 release ELF 与同树真 bootloader。两条
# 正例覆盖 bootloader 的两个分支（显式 `<bin>` 与 espflash 内置），四条负例用真件
# 构造坏输入：文本冒充 ELF、全零 bootloader、未知芯片、ELF 缺位——它们必须在触串口
# 之前就被拒（`--check-only` 断的就是这一步，真烧录归真板）。
#
# 用法：bash ci/platform/flash-artifact-check.sh <esp32|esp32s3>
# 前置：该芯片的 release 档已构建（esp32-gates 的 periph-base 门）且 espflash 4.x 在场。
# 退出：0 = 正/负例都成立；1 = 判据违约（逐项点名）；2 = 用法错误。
set -euo pipefail
# 用法面形制门（S49-527）：多余参数原先被静默忽略（带着跑完整轮真件正负例）；
# --help 落未知芯片分支退 2；两路都收口为：帮助 rc=0 打用法、缺/多参数 rc=2 点名。
if [ "${1:-}" = "--self-test" ]; then
  rc=0; out=$(bash "$0" 2>&1) || rc=$?
  [ "$rc" -eq 2 ] && grep -qF '用法:' <<<"$out" || { echo "FAIL  self-test/缺参未 rc=2 打用法（rc=${rc}）" >&2; exit 1; }
  rc=0; out=$(bash "$0" esp32 extra 2>&1) || rc=$?
  [ "$rc" -eq 2 ] && grep -qF '参数过多' <<<"$out" || { echo "FAIL  self-test/多余参数未拒（rc=${rc}）" >&2; exit 1; }
  rc=0; out=$(bash "$0" --help 2>&1) || rc=$?
  [ "$rc" -eq 0 ] && grep -qF '用法:' <<<"$out" || { echo "FAIL  self-test/--help 未 rc=0 打用法（rc=${rc}）" >&2; exit 1; }
  echo "PASS  flash-artifact-check 自检（缺参/多参 rc=2 点名；--help rc=0）"; exit 0
fi
case "${1:-}" in -h|--help) echo "用法: $0 <esp32|esp32s3>"; exit 0 ;; esac
[ "$#" -eq 1 ] || { echo "用法: $0 <esp32|esp32s3>（参数过多：$# 个）" >&2; exit 2; }
cd "$(dirname "$0")/../.." # 仓根

CHIP=${1:-}
case "$CHIP" in
esp32) TRIPLE=xtensa-esp32-espidf ;;
esp32s3) TRIPLE=xtensa-esp32s3-espidf ;;
*)
  echo "用法: $0 <esp32|esp32s3>" >&2
  exit 2
  ;;
esac
die() {
  echo "FAIL  $*" >&2
  exit 1
}
trap 'echo "FAIL  意外退出：${BASH_COMMAND}（行 ${LINENO}）" >&2' ERR

. ci/lib/cargo-artifact.sh
FLASH=rock3-tools/deploy/flash-artifact.sh

# 产物定位走共享单点（与 periph-base 门同源），不复制第二套路径规则。
elf=$(cd rock3-tools/firmware/esp32-periph-base \
  && rr3_cargo_artifact "$TRIPLE" release esp32-periph-base) \
  || die "release ELF 定位失败（cargo metadata 不可用）"
[ -f "$elf" ] || die "release ELF 不在树: ${elf}（先跑 ${CHIP} 的 periph-base 门）"
boot=$(rr3_idf_bootloader "$elf") || die "同树 bootloader 缺位（发布集缺件）: $(dirname "$elf")"

WORK=$(mktemp -d "${TMPDIR:-/tmp}/rr3-flash-check.XXXXXX")
trap 'rm -rf "$WORK"' EXIT
printf 'not an elf\n' >"$WORK/not-elf.bin"
head -c 64 /dev/zero >"$WORK/badboot.bin"

# 正例：必须判过且 PASS 行点名 bootloader 的来路（显式件 / 内置）。
ok_case() {
  local label="$1" needle="$2" out
  shift 2
  out=$(bash "$FLASH" "$@" 2>&1) || {
    printf '%s\n' "$out" >&2
    die "${label}：正例被拒"
  }
  grep -qF -- "$needle" <<<"$out" || die "${label}：PASS 行未点名 ${needle}"
  echo "PASS  ${label}"
}

# 负例：必须在触串口之前拒绝，且失败行点名成因（板侧只读最后一行）。
reject_case() {
  local label="$1" needle="$2" out rc=0
  shift 2
  out=$(bash "$FLASH" "$@" 2>&1) || rc=$?
  [ "$rc" -ne 0 ] || {
    printf '%s\n' "$out" >&2
    die "${label}：应拒却判成功"
  }
  # `--` 必须写：片段以 `--` 起头（如 `--chip 只支持`）时 grep 会把它当选项，
  # 退出 2 被误读成"未点名"——批1184 首拍 CI 正是在这条上判红（判据抓自己）。
  grep -qF -- "$needle" <<<"$out" || {
    printf '%s\n' "$out" >&2
    die "${label}：被拒但未点名 ${needle}"
  }
  echo "PASS  ${label}"
}

ok_case "正例 显式 bootloader" "bootloader=${boot}" \
  "$elf" --chip "$CHIP" --bootloader "$boot" --check-only
ok_case "正例 内置 bootloader" "bootloader=espflash 内置" \
  "$elf" --chip "$CHIP" --check-only
reject_case "负例 非 ELF" "不是 ELF" \
  "$WORK/not-elf.bin" --chip "$CHIP" --check-only
reject_case "负例 bootloader magic≠e9" "不是 ESP 引导镜像" \
  "$elf" --chip "$CHIP" --bootloader "$WORK/badboot.bin" --check-only
reject_case "负例 未知芯片" "--chip 只支持" \
  "$elf" --chip esp8266 --check-only
reject_case "负例 ELF 缺位" "ELF 不存在" \
  "$WORK/nope.elf" --chip "$CHIP" --check-only
reject_case "负例 --verify 缺 --port" "--verify 需 --port" \
  "$elf" --chip "$CHIP" --verify
reject_case "负例 --monitor 与 --verify 互斥" "互斥" \
  "$elf" --chip "$CHIP" --port "$WORK/nope" --monitor --verify

echo "PASS  上板入口输入校验：正例两分支（显式 bootloader / 内置）+ 负例六条（非 ELF / magic 坏 / 未知芯片 / 缺件 / --verify 缺端口 / monitor-verify 互斥）在真 release 件上成立（${CHIP}）"
echo "::notice title=flash-artifact::上板入口八例成立（${CHIP}：显式与内置 bootloader 放行；非 ELF / magic 坏 / 未知芯片 / 缺件 / --verify 缺端口 / monitor-verify 互斥在触串口前被拒）"
