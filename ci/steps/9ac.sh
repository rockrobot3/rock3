# SPDX-License-Identifier: Apache-2.0
# ⑨-ac 配置键读者面门（批1089）：配置里每个键都必须有读者（生产源按名取用或
# 装配槽 src_key 点中）——无读者 = 声明未生效，改了没反应，卡住查不出。
# 由 check.sh 在启动段 source；只读写入口的全局 fail。

rr3_step_9ac() {
  run_audit "⑨-ac 配置键读者面自检" python3 ci/audit/cfg_readers.py --self-test
  run_audit "⑨-ac 配置键读者面" python3 ci/audit/cfg_readers.py
}
