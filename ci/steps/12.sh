#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# ⑫ 质量度量门步骤体：python3 在位执法 / 缺位显式 SKIP（批915 自 check.sh 编排区下沉）。step 标题与调用序仍住 check.sh。

# ⑫ 质量度量门（B11，基线钉数）：重复率硬门槛 3%；圈复杂度、超长生产函数名与
# 生产长睡字面量按 ci/baseline/metrics-baseline.json 只降不升（长睡项补"长阻塞主
# 循环"的静态半边：模块/rrd 主循环面 ≥1s 的字面量 sleep 基线 0）。度量核为纯
# Python 标准库脚本（无外网依赖）；python3 缺位按 SKIP 纪律明说不放行静默。

rr3_step_12() {
  if command -v python3 >/dev/null 2>&1; then
    run_audit "⑫ 质量度量" python3 ci/audit/metrics.py
  else
    printf 'SKIP  ⑫ python3 缺位——质量度量门不执行（CI runner 自带 python3）\n'
  fi
}
