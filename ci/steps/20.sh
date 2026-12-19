#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# ⑳ 供应链审计步骤体：cargo-deny 四判据，统一 --strict（批915 自 check.sh 编排区下沉）。step 标题与调用序仍住 check.sh。

# ⑳ 供应链审计（批780）：许可证 / RustSec 公告 / 来源白名单 / 通配依赖四判据此前
# 只在 CI 跑——2026-12-07 新公告 RUSTSEC-2026-0649 首拍红才显形，本地门却全绿。
# 本机装了 cargo-deny 即按同一脚本、同一策略（.cargo/deny.toml）审计全部工程根；
# S22 起统一传 --strict：工具缺位不再 SKIP 冒充通过（缺工具即红，fail-closed）。

rr3_step_20() {
  run_audit "⑳ 供应链" bash ci/platform/supply-audit.sh --strict
}

# 自检（S22-1）：步骤体必须以 --strict 调用供应链审计（缺工具不得 SKIP）。
step20_selftest() {
  local out
  out="$( run_audit() { printf '%s\n' "$*"; }; rr3_step_20 )"
  case "$out" in
    *supply-audit.sh\ --strict*)
      echo "PASS  ⑳ 自检：供应链审计以 --strict 调用" ;;
    *)
      echo "FAIL  ⑳ 自检：供应链审计未带 --strict"; return 1 ;;
  esac
}

if [ "${BASH_SOURCE[0]}" = "$0" ] && [ "${1:-}" = "--self-test" ]; then
  step20_selftest
  exit $?
fi
