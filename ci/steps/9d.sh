# SPDX-License-Identifier: Apache-2.0
# ⑨-d 生成物一致性步骤体（rr3-codegen --check：真值点 → 生成物 diff 为空；
# 板侧 topics_gen.rs / axis_gen.rs / pins_classic.rs / pins_s3.rs / boot/markers_gen.rs /
# res_gen.rs + 探针 envelope_gen.py + rr-dialog-mech/generated.rs + rr-cloud-proto/contract_gen.rs
# + deploy/image-manifest-defaults_gen.toml）。
# 由 check.sh 在启动段 source；函数读写入口的全局 fail。

rr3_step_9d() {
  if codegen_out="$(cd rock3-tools/cli/rr3-codegen && cargo run --locked -q -- --check 2>&1)"; then
    printf '%s\n' "$codegen_out"
    printf 'PASS  ⑨-d 生成物一致（topics_gen.rs / axis_gen.rs / pins_classic.rs / pins_s3.rs / markers_gen.rs / res_gen.rs / envelope_gen.py / generated.rs / contract_gen.rs / image-manifest-defaults_gen.toml 与真值点同步）\n'
  else
    printf '%s\n' "$codegen_out"
    printf 'FAIL  ⑨-d 生成物漂移（topics_gen.rs / axis_gen.rs / pins_classic.rs / pins_s3.rs / markers_gen.rs / res_gen.rs / envelope_gen.py / generated.rs / contract_gen.rs / image-manifest-defaults_gen.toml 之一与真值点不一致；在仓根跑 cd rock3-tools/cli/rr3-codegen && cargo run 重生成并审阅）\n'
    fail=1
  fi
  # ESP 共享核 host 侧契约/形制门（S49-233 / P-10）：契约消费面不依赖 xtensa 工具链；
  # esp32/esp32s3 专用门 preflight 之前同跑，本地缺工具链整门 SKIP 时此判据仍生效。
  if ! python3 ci/audit/esp_contract.py --self-test; then
    printf 'FAIL  ⑨-d ESP 共享核形制门自检失败（判据反证链断裂）\n'
    fail=1
  fi
  if ! python3 ci/audit/esp_contract.py --root .; then
    printf 'FAIL  ⑨-d ESP 共享核契约形制回退（见上点名；查 rock3-tools/firmware/esp32-periph-base 共享核接线与契约常量单源）\n'
    fail=1
  fi
  # ESP 统一日志门（U25/T1-3）：facade 契约 + 裸打印白名单（仅启动兜底/观测行）。
  if ! python3 ci/audit/esp_log_gate.py --self-test; then
    printf 'FAIL  ⑨-d ESP 日志门自检失败（判据反证链断裂）\n'
    fail=1
  fi
  if ! python3 ci/audit/esp_log_gate.py --root .; then
    printf 'FAIL  ⑨-d ESP 日志门未过（见上点名；裸打印改走 facade 或登记白名单）\n'
    fail=1
  fi
  # 宿主/Rust 日志门（C3/C4）：统一行契约/脱敏清洗 + 失败卡点字段（supervisor/cloud/OTA/panel）。
  if ! python3 ci/audit/host_log_gate.py --self-test; then
    printf 'FAIL  宿主/Rust 日志门自检失败（判据反证链断裂）\n'
    fail=1
  fi
  if ! python3 ci/audit/host_log_gate.py --root .; then
    printf 'FAIL  宿主/Rust 日志门未过（见上点名；统一行契约/脱敏/失败卡点字段回退）\n'
    fail=1
  fi
  # ESP 测试面登记门（质量基线项 1）：#[test] 要么宿主实跑，要么 xtensa-only 入账。
  if ! python3 ci/audit/xtensa_tests.py --self-test; then
    printf 'FAIL  ⑨-d ESP 测试面登记门自检失败（判据反证链断裂）\n'
    fail=1
  fi
  if ! python3 ci/audit/xtensa_tests.py --root .; then
    printf 'FAIL  ⑨-d ESP 测试面登记未过（见上点名；宿主编入或同批改 ci/baseline/xtensa-tests.txt）\n'
    fail=1
  fi
}
