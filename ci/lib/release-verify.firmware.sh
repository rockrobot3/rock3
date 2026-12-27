#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 固件发布集成员与证明面巡检（S49-377 从 release-verify.sh 按职责拆出，守 ⑯ 400 管理档）。
# 成员合同：现行发布为双分区表（classic/s3，S49-363 起）；历史 v0.0.8 首发为单表
# rr3-partitions.csv——现行优先、历史兜底（同 tag 候选纪律），两边都缺则逐名点名。

check_fw_members() { # <manifest.json>
	local d="$1" have
	have=$(titles_of "$d")
	if printf '%s\n' "$have" | grep -qxF rr3-partitions.csv \
		&& ! printf '%s\n' "$have" | grep -qxF rr3-partitions-classic.csv; then
		need_titles 固件 "$d" \
			rr3-periph-base-esp32-safe-dev.elf \
			rr3-periph-base-esp32s3-full-dev.elf \
			rr3-esp32-safe-merged.bin \
			rr3-esp32s3-full-merged.bin \
			rr3-bootloader-esp32-dev.bin \
			rr3-bootloader-esp32s3-dev.bin \
			rr3-partitions.csv FLASHING.md firmware-sha256.txt
		printf 'NOTE  固件分区表按历史单分区口径（rr3-partitions.csv；v0.0.8 首发时点，现行发布为 classic/s3 双表）\n'
		return
	fi
	need_titles 固件 "$d" \
		rr3-periph-base-esp32-safe-dev.elf \
		rr3-periph-base-esp32s3-full-dev.elf \
		rr3-esp32-safe-merged.bin \
		rr3-esp32s3-full-merged.bin \
		rr3-bootloader-esp32-dev.bin \
		rr3-bootloader-esp32s3-dev.bin \
		rr3-partitions-classic.csv rr3-partitions-s3.csv FLASHING.md firmware-sha256.txt
}

check_firmware() {
	local ref="ghcr.io/${OWNER}/rockrobot3-firmware:${TAG}" d="$WORK/firmware.json"
	fetch "$ref" "$d" || return 1
	record_digest 固件 "$ref" "$(ref_digest "$ref")"
	check_fw_members "$d"
	check_atype 固件 "$d" "$ATYPE_FIRMWARE"
	verify_sig 固件 "${OWNER}/rockrobot3-firmware" "$(ref_digest "$ref")"
}
