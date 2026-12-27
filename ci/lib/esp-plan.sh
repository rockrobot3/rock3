#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# N-33 固件构建计划单点：`fw_plan.env` 与两份分区表由 rr3-codegen 从装配单
# `[enabled_slots]` 生成（check.sh ⑨-d `rr3-codegen --check` 守漂移）。
# 构建/烧录/发布脚本只消费本单点，不手抄 feature 集与分区文件名。

_rr3_plan_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../rock3-tools/firmware/esp32-periph-base" && pwd)"
# shellcheck disable=SC1091
. "${_rr3_plan_dir}/fw_plan.env"

# 芯片档 → 计划 feature 集（classic safe：esp32,voice-local,face；
# S3 full：esp32s3,voice-local,face,playout,autonomy,cloud）。
rr3_fw_features() {
  case "${1:-}" in
    esp32|classic) printf '%s\n' "${RR3_FW_FEATURES_CLASSIC}" ;;
    esp32s3|s3) printf '%s\n' "${RR3_FW_FEATURES_S3}" ;;
    *) echo "FAIL  未知芯片档: ${1:-}" >&2; return 1 ;;
  esac
}

# 芯片档 → 计划分区表绝对路径。
rr3_fw_part() {
  case "${1:-}" in
    esp32|classic) printf '%s/%s\n' "${_rr3_plan_dir}" "${RR3_FW_PART_CLASSIC}" ;;
    esp32s3|s3) printf '%s/%s\n' "${_rr3_plan_dir}" "${RR3_FW_PART_S3}" ;;
    *) echo "FAIL  未知芯片档: ${1:-}" >&2; return 1 ;;
  esac
}

# 芯片档 → 计划标签串（逗号分隔，诊断/门禁用）。
rr3_fw_labels() {
  case "${1:-}" in
    esp32|classic) printf '%s\n' "${RR3_FW_LABELS_CLASSIC}" ;;
    esp32s3|s3) printf '%s\n' "${RR3_FW_LABELS_S3}" ;;
    *) echo "FAIL  未知芯片档: ${1:-}" >&2; return 1 ;;
  esac
}

# 芯片档 → 同时导出 plan_feat / plan_part（ESP 构建门共用，避免两门各写两行克隆）。
rr3_fw_vars() {
  plan_feat="$(rr3_fw_features "${1}")" || return 1
  plan_part="$(rr3_fw_part "${1}")" || return 1
}
