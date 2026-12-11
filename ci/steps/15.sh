#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# ⑮ 锁内 I/O 门步骤体：python3 在位执法 / 缺位显式 SKIP（批915 自 check.sh 编排区下沉）。step 标题与调用序仍住 check.sh。

# ⑮ 锁内 I/O 门（续轮二十二）：人工巡检三轮归零后改为机器判据——拦三类已实证
# 回潮：lock 与 log 同行 / 条件位临时 guard 延寿到块体 / 直调会写待落盘日志的
# registry 方法；扫面打空即门禁失效（fail-closed）。

rr3_step_15() {
  if command -v python3 >/dev/null 2>&1; then
    run_audit "⑮ 锁内 I/O" python3 ci/audit/lockio_audit.py
  else
    printf 'SKIP  ⑮ python3 缺位——锁内 I/O 门不执行（CI runner 自带 python3）\n'
  fi
}
