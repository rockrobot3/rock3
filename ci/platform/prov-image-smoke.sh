#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 工厂镜像供给分区注入冒烟（N-16②）：合成 ext4 分区 -> provision -> provision-image -> debugfs 回读。
# 由 distro-smoke.sh 在容器内调用，依赖 rr3-flash、mkfs.ext4 与 debugfs。
set -euo pipefail

BIN=${1:-/tmp/rr3-target/release/rr3-flash}
DIR=$(mktemp -d "${TMPDIR:-/tmp}/rr3-provi.XXXXXX")
trap 'rm -rf "$DIR"' EXIT

IMG=$DIR/boot.ext4
dd if=/dev/zero of="$IMG" bs=1M count=8 status=none
mkfs.ext4 -q -F "$IMG"

"$BIN" provision --target pi4b --sku pi4b-solo --sn SN0001 --channel factory \
  --profile pi4b-solo --out "$DIR/rr3-provision.toml" --json >/dev/null
OUT=$("$BIN" provision-image --target pi4b --image "$IMG" --from "$DIR/rr3-provision.toml" --json)
printf '%s' "$OUT" | grep -q '"partition_injected":true' || {
  echo "FAIL prov-image: 回执未标注入: $OUT"
  exit 1
}
printf '%s' "$OUT" | grep -q '"readback":true' || {
  echo "FAIL prov-image: 回执未标回读: $OUT"
  exit 1
}
if ! debugfs -R "cat /boot/firmware/rr3-provision.toml" "$IMG" 2>/dev/null | grep -q '^sn = "SN0001"$'; then
  echo "FAIL prov-image: 分区回读缺 sn=SN0001"
  exit 1
fi
echo "  PASS 工厂镜像供给分区注入（ext4 真镜像回读一致）"
