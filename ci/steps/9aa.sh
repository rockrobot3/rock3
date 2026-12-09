# SPDX-License-Identifier: Apache-2.0
# ⑨-aa 生产面整读点门（批823）：运行时/模块面禁 fs::read_to_string。
# 由 check.sh 在启动段 source；只读写入口的全局 fail。

rr3_step_9aa() {
  run_audit "⑨-aa 整读点自检" python3 ci/audit/read_face.py --self-test
  run_audit "⑨-aa 整读点" python3 ci/audit/read_face.py
}
