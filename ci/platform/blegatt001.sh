#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# BLE-GATT-001 真机 GATT 自检（root，系统 D-Bus 直调 rr3-connect 真实 GATT 对象）。
#
# **不在门禁步序内**：依赖已部署的 BlueZ + rrd，CI 容器无硬件与系统总线；供板侧
# 验收/现场排查使用。按真实线协议验证：
#   1. GATT 服务与 4 特征对象模型齐全；广播对象 Release 后自动恢复；
#   2. 未配对写 ctrl/pair 被拒（配对门）、写 reply 无效方法拒；
#   3. 连续 3 次错码后锁定，正确码仍被拒；未开启 StartNotify 时锁定变更不发 status 通知；
#   4. 干净会话配对（status 实发通知 Value=49）后写扫描请求分片，reply 读回应答帧并实发 Reply 通知（RR/0x82）；
#   5. status/reply 特征 StartNotify/StopNotify 状态位切换正常；
#   6. 写未知请求类型整帧，reply 读回 `RR 0x83` 错误帧（req=0x7f code=ARG）；未开通知时不发 reply 信号；
#   7. 写空载荷 connect 整帧，reply 回 `RR 0x83`（req=0x02 code=ARG，不触网）；
#   8. 非法分片全拒（缺首片/错序号/错偏移/超长/重组超时）、错误帧长度/CRC 拒、连续非法请求后队列恢复；
#   9. 结束重启 rrd 复位，确认 paired=false 与 LE 广播 ActiveInstances=1。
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
RR_REPLY=""
SIG_OUT=""
RR_LEN=0
RR_ARR=()

die() {
  echo "FAIL  BLE-GATT-001: $*" >&2
  exit 1
}

pass() {
  echo "PASS  $*"
}

cleanup() {
  [ -n "$SIG_OUT" ] && rm -f "$SIG_OUT"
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
  die "等待 ${UNIT} 重启后 BLE GATT 就绪超时（日志 ${LOG}）"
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

wait_reply() {
  local want="$1" i reply n
  for i in $(seq 1 30); do
    reply=$(read_char reply)
    n=$(awk '{print $2}' <<<"$reply")
    if [ "${n:-0}" -gt 10 ]; then
      RR_REPLY="$reply"
      RR_LEN="$n"
      read -r -a RR_ARR < <(awk '{$1="";$2="";print}' <<<"$reply")
      if [ -z "$want" ] || { [ "${RR_ARR[3]}" = "131" ] && [ "${RR_ARR[5]}" = "$want" ]; }; then
        return 0
      fi
    fi
    sleep 0.2
  done
  die "等待应答超时（want=${want} 最后 reply=${reply}）"
}

check_objects() {
  local om need
  om=$(busctl --system call "$BUS" "$APP" org.freedesktop.DBus.ObjectManager GetManagedObjects)
  for need in "$SVC/pair" "$SVC/status" "$SVC/ctrl" "$SVC/reply" \
      52524b33-0002-4b33-8000-000000000002 52524b33-0003-4b33-8000-000000000003 \
      52524b33-0004-4b33-8000-000000000004 52524b33-0005-4b33-8000-000000000005; do
    grep -qF "$need" <<<"$om" || die "GetManagedObjects 缺 $need"
  done
  pass "GATT 对象模型：服务与 pair/status/ctrl/reply 4 特征齐全（bus=${BUS}）"
}

check_adv_restore() {
  local before
  before=$(wc -l <"$LOG")
  busctl --system call "$BUS" /org/rockrobot3/ble/adv0 org.bluez.LEAdvertisement1 Release >/dev/null
  sleep 1.2
  tail -n +"$((before + 1))" "$LOG" \
    | grep -q "LE 广播仍由 BlueZ 在册\|LE 广播已恢复" \
    || die "广播 Release 后未自动恢复"
  pass "广播 Release 后自动恢复（BlueZ 在册同步/重注册）"
}

check_unpaired_gate() {
  local out
  if out=$(write_char ctrl 1 0 2>&1); then
    die "未配对写 ctrl 未被拒绝"
  fi
  grep -q "BLE 未配对或已锁定" <<<"$out" || die "未配对拒写文案异常: $out"
  if out=$(write_char pair 1 48 2>&1); then
    die "未配对写 pair 形制错误未被拒"
  fi
  grep -q "BLE 配对码形制非法" <<<"$out" || die "未配对写 pair 错误文案异常: $out"
  if out=$(write_char reply 0 2>&1); then
    die "写只读 reply 特征未被拒"
  fi
  pass "未配对写 ctrl/pair 被拒（配对门/形制门）、写 reply 无效方法拒"
}

chunk_err() {
  local want="$1"
  shift
  local out
  if out=$(write_char ctrl "$@" 2>&1); then
    die "非法写入未被拒绝（期望 ${want}）"
  fi
  grep -q "$want" <<<"$out" || die "非法写入错误文案异常（期望 ${want}）: $out"
}

check_bad_chunks() {
  chunk_err "缺首片或已超时" 12 1 2 0 9 0 10 0 6 0 0 0 0
  write_char ctrl 14 1 1 0 9 0 10 0 0 82 82 1 1 0 0 >/dev/null
  chunk_err "序号/总长/偏移不连续" 12 1 2 0 8 0 10 0 6 0 0 0 0
  write_char ctrl 14 1 1 0 9 0 10 0 0 82 82 1 1 0 0 >/dev/null
  chunk_err "序号/总长/偏移不连续" 11 1 2 0 9 0 10 0 7 0 0 0
  chunk_err "分片形制非法" 9 1 3 0 1 2 1 0 0 0
  write_char ctrl 14 1 1 0 9 0 10 0 0 82 82 1 1 0 0 >/dev/null
  sleep 11
  chunk_err "缺首片或已超时" 12 1 2 0 9 0 10 0 6 0 0 0 0
  pass "非法分片全拒：缺首片/错序号/错偏移/超长/重组超时"
}

check_bad_frame() {
  chunk_err "帧头/长度非法" 19 1 3 0 7 0 11 0 0 82 82 1 1 0 7 0 2 0 0 0
  chunk_err "CRC 校验失败" 18 1 3 0 7 0 10 0 0 82 82 1 1 0 7 0 0 0 0
  pass "错误整帧被拒：帧头/长度非法与 CRC 校验失败"
}

check_err_queue() {
  local i reply n
  write_char ctrl 18 1 3 0 10 0 10 0 0 82 82 1 1 0 10 0 0 215 184 >/dev/null
  for i in $(seq 1 30); do
    reply=$(read_char reply)
    n=$(awk '{print $2}' <<<"$reply")
    if [ "${n:-0}" -gt 10 ]; then
      read -r -a RR_ARR < <(awk '{$1="";$2="";print}' <<<"$reply")
      if [ "${RR_ARR[3]}" = "130" ] && [ "${RR_ARR[5]}" = "10" ]; then
        pass "连续非法请求后队列恢复：valid scan seq=10 正常应答"
        return 0
      fi
    fi
    sleep 0.2
  done
  die "连续非法请求后队列未恢复（最后 reply=${reply:-空}）"
}

check_lock_path() {
  local pin wrong out i st mon
  SIG_OUT=$(mktemp)
  timeout 3 busctl --system monitor --json=short >"$SIG_OUT" 2>&1 &
  mon=$!
  sleep 0.3
  pin=$("$CTL" ble pin --show)
  [ "${#pin}" -eq 6 ] || die "配对码非 6 位"
  wrong="${pin:0:5}$(( (10#${pin:5:1} + 1) % 10 ))"
  pin_bytes "$wrong"
  for i in 1 2 3; do
    write_char pair "${#wrong}" "${PIN_BYTES[@]}" >/dev/null 2>&1 || true
  done
  st=$(status_byte)
  [ "$st" = "50" ] || die "3 次错码后 status 非锁定态 '2'（实际 byte=${st}）"
  pin_bytes "$pin"
  if out=$(write_char pair "${#pin}" "${PIN_BYTES[@]}" 2>&1); then
    die "锁定后正确配对码仍被接受"
  fi
  grep -q "BLE 配对码拒绝" <<<"$out" || die "锁定拒写文案异常"
  sleep 0.4
  kill "$mon" 2>/dev/null || true
  wait "$mon" 2>/dev/null || true
  if grep -q "\"path\":\"$SVC/status\".*\"member\":\"PropertiesChanged\"" "$SIG_OUT"; then
    die "未开启 StartNotify 时锁定变更仍发 status 通知"
  fi
  rm -f "$SIG_OUT"
  SIG_OUT=""
  pass "错码 3 次锁定：status=2 且正确配对码仍拒绝"
  pass "未开启 StartNotify 时锁定变更不发 status 通知"
}

check_pair_scan() {
  local pin plen mon
  local -a chunk
  busctl --system call "$BUS" "$SVC/status" "$IFACE" StartNotify >/dev/null
  busctl --system call "$BUS" "$SVC/reply" "$IFACE" StartNotify >/dev/null
  SIG_OUT=$(mktemp)
  timeout 3 busctl --system monitor --json=short >"$SIG_OUT" 2>&1 &
  mon=$!
  sleep 0.4
  pin=$("$CTL" ble pin --show)
  pin_bytes "$pin"
  write_char pair "${#pin}" "${PIN_BYTES[@]}" >/dev/null
  [ "$(status_byte)" = "49" ] || die "配对成功但 status 非 '1'（byte=$(status_byte)）"
  chunk=(1 3 0 1 0 10 0 0 82 82 1 1 0 1 0 0 39 73)
  write_char ctrl 18 "${chunk[@]}" >/dev/null
  wait_reply ""
  sleep 0.5
  kill "$mon" 2>/dev/null || true
  wait "$mon" 2>/dev/null || true
  grep -q "\"path\":\"$SVC/status\".*\"member\":\"PropertiesChanged\".*\"Value\".*\[49\]" "$SIG_OUT" \
    || die "status 通知未实发 PropertiesChanged Value=49"
  grep -q "\"path\":\"$SVC/reply\".*\"member\":\"PropertiesChanged\".*\"data\":\[82,82,1,130" "$SIG_OUT" \
    || die "reply 通知未实发 PropertiesChanged RR/0x82"
  rm -f "$SIG_OUT"
  SIG_OUT=""
  pass "配对/扫描触发 status(49) 与 reply(RR/0x82) 通知实发"
  plen=$((RR_ARR[6] * 256 + RR_ARR[7]))
  [ "${RR_ARR[0]}" = "82" ] && [ "${RR_ARR[1]}" = "82" ] \
    || die "应答帧魔数非 RR（reply=${RR_REPLY}）"
  [ "${RR_ARR[2]}" = "1" ] && [ "${RR_ARR[3]}" = "130" ] \
    || die "应答版本/类型非 ver1/scan(0x82)（reply=${RR_REPLY}）"
  [ "${RR_ARR[4]}" = "0" ] && [ "${RR_ARR[5]}" = "1" ] \
    || die "应答 seq 非 1（reply=${RR_REPLY}）"
  [ $((RR_LEN - 10)) -eq "$plen" ] || die "应答长度不自洽（n=${RR_LEN} plen=${plen}）"
  pass "配对成功 → ctrl 扫描分片 → reply 读回整帧 len=${RR_LEN} payload=${plen}"
}

check_notify() {
  local name val
  for name in status reply; do
    busctl --system call "$BUS" "$SVC/$name" "$IFACE" StartNotify >/dev/null
    val=$(busctl --system get-property "$BUS" "$SVC/$name" "$IFACE" Notifying | awk '{print $2}')
    [ "$val" = "true" ] || die "$name StartNotify 后 Notifying=${val:-?}"
    busctl --system call "$BUS" "$SVC/$name" "$IFACE" StopNotify >/dev/null
    val=$(busctl --system get-property "$BUS" "$SVC/$name" "$IFACE" Notifying | awk '{print $2}')
    [ "$val" = "false" ] || die "$name StopNotify 后 Notifying=${val:-?}"
  done
  pass "status/reply 特征 StartNotify/StopNotify 状态位切换正常"
}

check_kind_err() {
  local mon
  local -a chunk
  SIG_OUT=$(mktemp)
  timeout 3 busctl --system monitor --json=short >"$SIG_OUT" 2>&1 &
  mon=$!
  sleep 0.3
  chunk=(1 3 0 2 0 10 0 0 82 82 1 127 0 2 0 0 172 55)
  write_char ctrl 18 "${chunk[@]}" >/dev/null
  wait_reply 2
  sleep 0.3
  kill "$mon" 2>/dev/null || true
  wait "$mon" 2>/dev/null || true
  if grep -q "\"path\":\"$SVC/reply\".*\"member\":\"PropertiesChanged\"" "$SIG_OUT"; then
    die "未开启 StartNotify 时应答更新仍发 reply 通知"
  fi
  rm -f "$SIG_OUT"
  SIG_OUT=""
  [ "${RR_ARR[2]}" = "1" ] && [ "${RR_ARR[8]}" = "127" ] && [ "${RR_ARR[9]}" = "1" ] \
    || die "RSP_ERR 载荷异常（req=${RR_ARR[8]:-?} code=${RR_ARR[9]:-?} reply=${RR_REPLY}）"
  pass "未知请求类型 kind=0x7f 回 RSP_ERR(req=0x7f code=ARG)"
  pass "未开启 StartNotify 时应答更新不发 reply 通知"
}

check_conn_empty() {
  local -a chunk
  chunk=(1 3 0 3 0 10 0 0 82 82 1 2 0 3 0 0 167 251)
  write_char ctrl 18 "${chunk[@]}" >/dev/null
  wait_reply 3
  [ "${RR_ARR[2]}" = "1" ] && [ "${RR_ARR[8]}" = "2" ] && [ "${RR_ARR[9]}" = "1" ] \
    || die "空载荷 connect 错误载荷异常（req=${RR_ARR[8]:-?} code=${RR_ARR[9]:-?} reply=${RR_REPLY}）"
  pass "空载荷 connect 回 RSP_ERR(req=0x02 code=ARG，未触网)"
}

check_clean_restore() {
  local new ai
  restart_wait
  new=$(tail -n 10 "$LOG")
  printf '%s\n' "$new" | grep -q "BLE GATT 就绪.*paired=false" || die "复位后日志未见 paired=false"
  ai=$(busctl --system get-property org.bluez "$ADAPTER" org.bluez.LEAdvertisingManager1 ActiveInstances | awk '{print $2}')
  [ "$ai" = "1" ] || die "复位后 LE 广播 ActiveInstances=${ai}（须 1）"
  pass "复位：rrd 重启后 paired=false、LE 广播 ActiveInstances=1"
}

main() {
  check_prereq
  trap cleanup EXIT
  restart_wait
  check_objects
  check_adv_restore
  [ "$(status_byte)" = "48" ] || die "干净会话 status 非 '0'"
  check_unpaired_gate
  check_lock_path
  restart_wait
  check_pair_scan
  check_bad_chunks
  check_bad_frame
  check_err_queue
  check_notify
  check_kind_err
  check_conn_empty
  check_clean_restore
  trap - EXIT
  echo "BLE-GATT-001：全部通过"
}

main "$@"
