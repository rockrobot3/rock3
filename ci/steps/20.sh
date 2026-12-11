#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# ⑳ 供应链审计步骤体：cargo-deny 四判据，缺位按脚本自身纪律 SKIP（批915 自 check.sh 编排区下沉）。step 标题与调用序仍住 check.sh。

# ⑳ 供应链审计（批780）：许可证 / RustSec 公告 / 来源白名单 / 通配依赖四判据此前
# 只在 CI 跑——2026-12-07 新公告 RUSTSEC-2026-0649 首拍红才显形，本地门却全绿。
# 本机装了 cargo-deny 即按同一脚本、同一策略（.cargo/deny.toml）审计全部工程根；
# 未装按脚本自身纪律 SKIP 明说（CI 用 --strict 把工具缺位判红，禁止 SKIP 冒充通过）。

rr3_step_20() {
  run_audit "⑳ 供应链" bash ci/platform/supply-audit.sh
}
