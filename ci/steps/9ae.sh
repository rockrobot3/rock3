# SPDX-License-Identifier: Apache-2.0
# ⑨-ae 机型 ↔ 装配单三方对表（批1093）：`rock3-hardware/index.toml` 的
# `[[machine]]` 机名 ↔ `rock3-profiles/**/<名>.toml` 装配单 ↔ 装配单 stem 与
# 自身 `machine` 字段。三条任一不齐即红：**机器无装配单 = 这块板装不起来**
# （"跨芯片平台快速部署"断在数据面）；装配单指向未登记机名 = 在说一台不存在的
# 板；stem≠machine = 装载按 stem 定位，必然读错档。
# 为什么归伞仓：两叶判据各自只守本仓（hardware 判 index 内部引用、profiles 判
# index 与文件对上），跨仓这一层此前无人判。真仓实测 10 机 ↔ 10 单三向一致。
# 由 check.sh 在启动段 source；只读写入口的全局 fail。

rr3_step_9ae() {
  run_audit "⑨-ae 机型对表自检" python3 ci/audit/machine_map.py --self-test
  run_audit "⑨-ae 机型对表" python3 ci/audit/machine_map.py
}
