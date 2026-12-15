# SPDX-License-Identifier: Apache-2.0
# ⑨-ac 配置键读者面门（批1089）：`rock3-modules/*/config.toml` 的每个键，要么被
# 模块生产源按名取用（字面量读者），要么被装配槽 `src_key` 点中；两者皆无 =
# **声明未生效**（配置里摆着"看起来能调"的旋钮，改了没反应）。真实缺陷：
# `rr3-brain/config.toml` 的 `[rr3-brain] log_level` 自 0.0.5 起无读者（同批
# rr3-power 的同名键已按"被读或删除，选删除"删除，brain 这行漏了）。
# 读者面与 ⑨-ab 同源口径：测试路径与 `#[cfg(test)]` 块裁除——夹具里提到键名
# 不算读者（否则死键靠测试自证存活）。
# 由 check.sh 在启动段 source；只读写入口的全局 fail。

rr3_step_9ac() {
  run_audit "⑨-ac 配置键读者面自检" python3 ci/audit/cfg_readers.py --self-test
  run_audit "⑨-ac 配置键读者面" python3 ci/audit/cfg_readers.py
}
