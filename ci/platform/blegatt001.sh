#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# BLE-GATT-001 真机 GATT 自检（root，系统 D-Bus 直调 rr3-connect 真实 GATT 对象）。
#
# **不在门禁步序内**：依赖已部署的 BlueZ + rrd，CI 容器无硬件与系统总线；供板侧
# 验收/现场排查使用。按真实线协议验证：
#   1. GATT 服务与 4 特征对象模型齐全；
#   2. 未配对写 ctrl 被拒（配对门）；
#   3. 连续 3 次错码后锁定，正确码仍被拒；
#   4. 干净会话配对后写扫描请求分片，reply 读回 `RR 0x82` 应答帧；
#   5. 写未知请求类型整帧，reply 读回 `RR 0x83` 错误帧（req=0x7f code=ARG）；
#   6. 写空载荷 connect 整帧，reply 回 `RR 0x83`（req=0x02 code=ARG，不触网）；
#   7. 结束重启 rrd 复位，确认 paired=false 与 LE 广播 ActiveInstances=1。
# 全程不打印配对码/口令；任一步失败退出码 1（EXIT trap 仍会重启 rrd 复位）。
#
# 用法：sudo bash ci/platform/blegatt001.sh
# 环境可覆盖：RR3_BLE_UNIT（默认 rrd）/ RR3_BLE_LOG / RR3_BLE_CTL / RR3_BLE_ADAPTER。
set -euo pipefail

UNIT="${RR3_BLE_UNIT:-rrd}"
LOG="${RR3_BLE_LOG:-/run/rock3-ipc.sock.log/rr3-connect.log}"
CTL="${RR3_BLE_CTL:-/usr/bin/rr3-ctl}"
ADAPTER="${RR3_BLE_ADAPTER:-/org/bluez/hci0}"
APP="/org/rockrobot3/ble/app"
SVC="$APP/service0"
IFACE="org.bluez.GattCharacteristic1"
BUS=""

die() {
  echo "FAIL  BLE-GATT-001: $*" >&2
  exit 1
}

pass() {
  echo "PASS  $*"
}

cleanup() {
  systemctl restart "$UNIT" >/dev/null 2>&1 || true
}

check_prereq() {
  [ "$(id -u)" -eq 0 ] || die "须 root 运行（busctl 系统总线与凭据读取）"
  command -v busctl >/dev/null || die "缺 busctl（apt install systemd/bluez）"
  command -v od >/dev/null || die "缺 od（coreutils）"
  command -v awk >/dev/null || die "缺 awk"
  [ -x "$CTL" ] || die "缺可执行 $CTL"
  [ -f "$LOG" ] || die "缺日志 $LOG"
  systemctl is-active --quiet "$UNIT" || die "服务 $UNIT 未运行"
}

restart_wait() {
  local before new bus i
  before=$(wc -l <"$LOG")
  systemctl restart "$UNIT"
  BUS=""
  for i in $(seq 1 50); do
    new=$(tail -n +"$((before + 1))" "$LOG" 2>/dev/null || true)
    if printf '%s\n' "$new" | grep -q "BLE GATT 就绪"; then
      bus=$(printf '%s\n' "$new" | grep -o 'bus=:[0-9.]*' | tail -1 | cut -d= -f2 || true)
      if [ -n "$bus" ]; then
        BUS="$bus"
        return 0
      fi
    fi
    sleep 0.2
  done
  die "等待 $UNIT 重启后 BLE GATT 就绪超时（日志 $LOG）"
}

write_char() {
  local name="$1" n="$2"
  shift 2
  busctl --system call "$BUS" "$SVC/$name" "$IFACE" WriteValue 'aya{sv}' "$n" "$@" 0
}

read_char() {
  local name="$1"
  busctl --system call "$BUS" "$SVC/$name" "$IFACE" ReadValue 'a{sv}' 0
}

status_byte() {
  local out
  out=$(read_char status)
  awk '{print $3}' <<<"$out"
}

pin_bytes() {
  local pin="$1"
  PIN_BYTES=()
  read -r -a PIN_BYTES < <(printf '%s' "$pin" | od -An -tu1)
}

check_objects() {
  local om need
  om=$(busctl --system call "$BUS" "$APP" org.freedesktop.DBus.ObjectManager GetManagedObjects)
  for need in "$SVC/pair" "$SVC/status" "$SVC/ctrl" "$SVC/reply" \
      52524b33-0002-4b33-8000-000000000002 52524b33-0003-4b33-8000-000000000003 \
      52524b33-0004-4b33-8000-000000000004 52524b33-0005-4b33-8000-000000000005; do
    grep -qF "$need" <<<"$om" || die "GetManagedObjects 缺 $need"
  done
  pass "GATT 对象模型：服务与 pair/status/ctrl/reply 4 特征齐全（bus=$BUS）"
}

check_unpaired_gate() {
  local out
  if out=$(write_char ctrl 1 0 2>&1); then
    die "未配对写 ctrl 未被拒绝"
  fi
  grep -q "BLE 未配对或已锁定" <<<"$out" || die "未配对拒写文案异常: $out"
  pass "未配对写 ctrl 被拒（BLE 未配对或已锁定）"
}

check_lock_path() {
  local pin wrong out i st
  pin=$("$CTL" ble pin --show)
  [ "${#pin}" -eq 6 ] || die "配对码非 6 位"
  wrong="${pin:0:5}$(( (10#${pin:5:1} + 1) % 10 ))"
  pin_bytes "$wrong"
  for i in 1 2 3; do
    write_char pair "${#wrong}" "${PIN_BYTES[@]}" >/dev/null 2>&1 || true
  done
  st=$(status_byte)
  [ "$st" = "50" ] || die "3 次错码后 status 非锁定态 '2'（实际 byte=$st）"
  pin_bytes "$pin"
  if out=$(write_char pair "${#pin}" "${PIN_BYTES[@]}" 2>&1); then
    die "锁定后正确配对码仍被接受"
  fi
  grep -q "BLE 配对码拒绝" <<<"$out" || die "锁定拒写文案异常"
  pass "错码 3 次锁定：status=2 且正确配对码仍拒绝"
}

check_pair_scan() {
  local pin reply n bytes plen i
  local -a arr chunk
  pin=$("$CTL" ble pin --show)
  pin_bytes "$pin"
  write_char pair "${#pin}" "${PIN_BYTES[@]}" >/dev/null
  [ "$(status_byte)" = "49" ] || die "配对成功但 status 非 '1'（byte=$(status_byte)）"
  chunk=(1 3 0 1 0 10 0 0 82 82 1 1 0 1 0 0 39 73)
  write_char ctrl 18 "${chunk[@]}" >/dev/null
  reply=""
  for i in $(seq 1 30); do
    reply=$(read_char reply)
    n=$(awk '{print $2}' <<<"$reply")
    if [ "${n:-0}" -gt 10 ]; then
      break
    fi
    sleep 0.2
  done
  n=$(awk '{print $2}' <<<"$reply")
  [ "${n:-0}" -gt 10 ] || die "扫描应答超时（reply len=${n:-0}）"
  read -r -a arr < <(awk '{$1="";$2="";print}' <<<"$reply")
  [ "${arr[0]}" = "82" ] && [ "${arr[1]}" = "82" ] || die "应答帧魔数非 RR"
  [ "${arr[2]}" = "1" ] && [ "${arr[3]}" = "130" ] || die "应答版本/类型非 ver1/scan(0x82)"
  [ "${arr[4]}" = "0" ] && [ "${arr[5]}" = "1" ] || die "应答 seq 非 1"
  plen=$((arr[6] * 256 + arr[7]))
  [ $((n - 10)) -eq "$plen" ] || die "应答长度不自洽（n=$n plen=$plen）"
  pass "配对成功 → ctrl 扫描分片 → reply 读回整帧 len=$n payload=$plen"
}

check_bad_kind_reply() {
  local reply n i ok=""
  local -a arr chunk
  chunk=(1 3 0 2 0 10 0 0 82 82 1 127 0 2 0 0 172 55)
  write_char ctrl 18 "${chunk[@]}" >/dev/null
  for i in $(seq 1 30); do
    reply=$(read_char reply)
    n=$(awk '{print $2}' <<<"$reply")
    if [ "${n:-0}" -gt 10 ]; then
      read -r -a arr < <(awk '{$1="";$2="";print}' <<<"$reply")
      if [ "${arr[3]}" = "131" ] && [ "${arr[5]}" = "2" ]; then
        ok=1
        break
      fi
    fi
    sleep 0.2
  done
  [ "$ok" = "1" ] || die "未知请求类型未回 RSP_ERR/seq=2（reply=$reply）"
  [ "${arr[2]}" = "1" ] && [ "${arr[8]}" = "127" ] && [ "${arr[9]}" = "1" ] \
    || die "RSP_ERR 载荷异常（req=${arr[8]} code=${arr[9]}）"
  pass "未知请求类型 kind=0x7f 回 RSP_ERR(req=0x7f code=ARG)"
}

check_bad_connect_reply() {
  local reply n i ok=""
  local -a arr chunk
  chunk=(1 3 0 3 0 10 0 0 82 82 1 2 0 3 0 0 167 251)
  write_char ctrl 18 "${chunk[@]}" >/dev/null
  for i in $(seq 1 30); do
    reply=$(read_char reply)
    n=$(awk '{print $2}' <<<"$reply")
    if [ "${n:-0}" -gt 10 ]; then
      read -r -a arr < <(awk '{$1="";$2="";print}' <<<"$reply")
      if [ "${arr[3]}" = "131" ] && [ "${arr[5]}" = "3" ]; then
        ok=1
        break
      fi
    fi
    sleep 0.2
  done
  [ "$ok" = "1" ] || die "空载荷 connect 未回 RSP_ERR/seq=3（reply=$reply）"
  [ "${arr[2]}" = "1" ] && [ "${arr[8]}" = "2" ] && [ "${arr[9]}" = "1" ] \
    || die "空载荷 connect 错误载荷异常（req=${arr[8]} code=${arr[9]}）"
  pass "空载荷 connect 回 RSP_ERR(req=0x02 code=ARG，未触网)"
}

check_clean_restore() {
  local new ai
  restart_wait
  new=$(tail -n 10 "$LOG")
  printf '%s\n' "$new" | grep -q "BLE GATT 就绪.*paired=false" || die "复位后日志未见 paired=false"
  ai=$(busctl --system get-property org.bluez "$ADAPTER" org.bluez.LEAdvertisingManager1 ActiveInstances | awk '{print $2}')
  [ "$ai" = "1" ] || die "复位后 LE 广播 ActiveInstances=$ai（须 1）"
  pass "复位：rrd 重启后 paired=false、LE 广播 ActiveInstances=1"
}

main() {
  check_prereq
  trap cleanup EXIT
  restart_wait
  check_objects
  [ "$(status_byte)" = "48" ] || die "干净会话 status 非 '0'"
  check_unpaired_gate
  check_lock_path
  restart_wait
  check_pair_scan
  check_bad_kind_reply
  check_bad_connect_reply
  check_clean_restore
  trap - EXIT
  echo "BLE-GATT-001：全部通过"
}

main "$@"
