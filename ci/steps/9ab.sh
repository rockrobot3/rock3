# SPDX-License-Identifier: Apache-2.0
# ⑨-ab 生产面桩标记门（批960）：生产源禁 todo!/unimplemented!（语言级桩原语）。
# 由 check.sh 在启动段 source；只读写入口的全局 fail。

rr3_step_9ab() {
  run_audit "⑨-ab 桩标记自检" python3 ci/audit/stub_scan.py --self-test
  run_audit "⑨-ab 桩标记" python3 ci/audit/stub_scan.py
}
