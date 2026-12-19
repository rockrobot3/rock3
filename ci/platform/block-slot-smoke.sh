#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 真实块设备槽位演练（容器特权 + loop 设备，无板）：losetup 造两块 4MiB 块设备
# 冒充 rr_a/rr_b，走 upgrade 写块设备槽 + 回读 + 上膛 + 切引导；并验证 install
# 目标为块设备时按「普通文件门」拒（块设备槽位只走 upgrade）。
#
# 用法：block-slot-smoke.sh <rr3-ota-ctl 可执行文件>
# 退出码：0 全部通过；1 任一步失败（文案点名失败对象）。
set -euo pipefail

root="$(git rev-parse --show-toplevel 2>/dev/null)" || {
  echo "ERROR: 不在 git 仓库内" >&2
  exit 1
}
cd "$root"

BIN="${1:-}"
if [ -z "$BIN" ] || [ ! -x "$BIN" ]; then
  echo "用法: $0 <rr3-ota-ctl 可执行文件>" >&2
  exit 1
fi

work="$(mktemp -d "${TMPDIR:-/tmp}/rr3-block-slot.XXXXXX")"
lo_a=""
lo_b=""
cleanup() {
  [ -z "$lo_a" ] || losetup -d "$lo_a" 2>/dev/null || true
  [ -z "$lo_b" ] || losetup -d "$lo_b" 2>/dev/null || true
  rm -rf "$work"
}
trap cleanup EXIT

fail() {
  echo "FAIL  $*" >&2
  exit 1
}

expect_fail() {
  local why="$1"
  shift
  local rc=0
  "$@" >"$work/last.log" 2>&1 || rc=$?
  if [ "$rc" -ne 1 ]; then
    fail "期望业务拒(1) 实际 $rc：$why：$(tr '\n' ' ' < "$work/last.log" | cut -c1-200)"
  fi
}

umask 077
key="$work/sign.key"
pub="$work/sign.pub"
image="$work/rr3-rootfs-block.img"
manifest="$work/rr3-ota.manifest"
sig="$work/rr3-ota.sig"
printf '%s\n' "$(printf '22%.0s' $(seq 1 32))" > "$key"
chmod 600 "$key"
printf 'rr3-rootfs-block-slot' > "$image"
"$BIN" keypub --key-file "$key" --out-pub "$pub" >/dev/null
"$BIN" manifest --image "$image" --platform rk3566 --board radxa-zero3 \
  --version 0.0.8 --key-file "$key" --out "$manifest" >/dev/null
"$BIN" sign --manifest "$manifest" --key-file "$key" --sig-out "$sig" >/dev/null

truncate -s 4M "$work/a.img" "$work/b.img"
lo_a="$(losetup -f --show "$work/a.img")"
lo_b="$(losetup -f --show "$work/b.img")"
[ -b "$lo_a" ] || fail "未建立 rr_a 块设备"
[ -b "$lo_b" ] || fail "未建立 rr_b 块设备"
echo "PASS  loop 块设备就位（rr_a=$lo_a rr_b=$lo_b）"

up="$work/up"
mkdir -p "$up"
cat > "$up/extlinux.conf" <<'EOF'
label rockrobot3
    append root=LABEL=rr_a rootwait rw console=ttyS2,1500000
EOF
envf="$up/uboot.env"
python3 - "$envf" <<'PY'
import struct, sys, zlib
size = 256
payload = b"bootcmd=run distro_bootcmd\x00\x00"
payload = payload.ljust(size - 4, b"\x00")
open(sys.argv[1], "wb").write(struct.pack("<I", zlib.crc32(payload) & 0xffffffff) + payload)
PY
printf '%s 0 256\n' "$envf" > "$up/fw_env.config"
printf 'console=ttyS2,1500000 root=LABEL=rr_a rootwait\n' > "$up/cmdline"

# install 目标形态门：块设备必须拒（只认普通文件）
expect_fail "install 目标为块设备" "$BIN" install --manifest "$manifest" \
  --sig "$sig" --pub "$pub" --image "$image" --target "$lo_b" --confirm
grep -qF "不是普通文件" "$work/last.log" || fail "install 块设备拒文案未点名普通文件门"

if ! "$BIN" upgrade --manifest "$manifest" --sig "$sig" --pub "$pub" \
     --platform rk3566 --board radxa-zero3 --slot rr_b --slot-dev "$lo_b" \
     --cmdline "$up/cmdline" --bootconf "$up/extlinux.conf" \
     --env "$up/fw_env.config" --limit 3 --altcmd "run altboot" --confirm \
     > "$up/up.log" 2>&1; then
  fail "upgrade 写块设备失败：$(tr '\n' ' ' < "$up/up.log" | cut -c1-200)"
fi
grep -qF "升级完成" "$up/up.log" || fail "upgrade 未点名「升级完成」"
img_sz="$(wc -c < "$image" | tr -d ' ')"
dd if="$lo_b" of="$up/slot-head" bs=1 count="$img_sz" status=none
cmp -s "$image" "$up/slot-head" || fail "块设备槽头部与源镜像不一致（写入/回读失败）"
blk_sz="$(blockdev --getsize64 "$lo_b")"
[ "$blk_sz" -eq 4194304 ] || fail "块设备容量被意外改写：$blk_sz"
grep -qF "root=LABEL=rr_b" "$up/extlinux.conf" || fail "引导配置未切到 rr_b"
grep -aqF "upgrade_available=1" "$envf" || fail "env 未上膛"
grep -aqF "altbootcmd=run altboot" "$envf" || fail "env 未写 altbootcmd"
echo "PASS  upgrade 写真实块设备槽（写槽+回读+上膛+切引导）"
echo "PASS  block-slot-smoke（块设备槽位与普通文件门分离）"
