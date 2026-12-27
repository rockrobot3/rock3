# SPDX-License-Identifier: Apache-2.0
# ⑨-af 面板应答构造单点门（§0.15.13 设计审查 A4，2026-12-27 建门）：
# `Rr3PanelReply::json/err` 裸构造只许住在 exec.rs 语义构造器内，存量白名单只降不升。
# 由 check.sh 在启动段 source；只读写入口的全局 fail。

rr3_step_9af() {
  run_audit "⑨-af 面板应答构造单点自检" python3 ci/audit/panel_reply.py --self-test
  run_audit "⑨-af 面板应答构造单点" python3 ci/audit/panel_reply.py
}
