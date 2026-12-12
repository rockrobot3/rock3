#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# ① 族步骤体（批915 自 check.sh 编排区下沉）：workspace 编译 / 全量测试 /
# rustfmt 全量核对（含独立工程 fmt 循环）/ clippy -D warnings。判据总纲随册；
# step 标题与调用序仍住 check.sh（gate_steps 审计按入口文本对序）。

# ① 用 --all-targets：普通 cargo check 根本不编译 #[cfg(test)] 目标，
#    测试代码里的类型错误会一路绿灯（实测：注入 E0308 后 check 退 0，--all-targets 退 1）。
# ①b 跑 workspace 全量测试：②/③ 只点名 rr-registry 的 contract 目标（③ 是它的子集），
#    其余用例——含 rr-ipc 的 envelope 契约守护与 rr-registry 的注册表形状 pin——若不在此步
#    覆盖，门里就没有任何力量行 rock3-contracts/README 所称"契约的执行入口"。
#    逐步实测条数只登记在 rock3-docs/docs-closed/process/conventions.md §2，本文件不抄数字：
#    测试集每加一条就要改一处注释，抄第二次必然失真。
# 测试步（①b/②/②b/③/⑥）除退出码外还断言"至少一个测试真实通过"：cargo 对打空的过滤器
# 仍以 0 退出（fail-open），只看退出码会在过滤器笔误/测试集改名时静默放行；
# 退出码仍是首要信号（编译错误、错误 --test 目标名照样红）。① 不跑测试，只看得退出码。


# ①c/①d 与 CI 门禁 workflow 的 conventions job 同源（2026-11-27 订正：
# 原文写 .github/workflows/ci.yml lint job，ci.yml 已按职责拆六条流水线）。
# 此前本地门禁缺
# fmt/clippy 两步，手工折行与 clippy 告警一路入库（e1a93eb 收 ⑱ 文件漂移、
# eae280e 收 too_many_arguments 即实证）——"CI 绿本地红"的两套逻辑由此补齐。
# fmt 不编译，对 esp 条件工程照跑（CI lint 同口径）；clippy 宿主 stable 对
# esp 专用工程必红，独立工程侧归 ④b 排除、由各自专用门执法（口径同 ④）。
rr3_step_1() {
  run sh -c 'cd rock3-base/runtime && cargo check --locked --all-targets --workspace'
}

rr3_step_1b() {
  run_tests sh -c 'cd rock3-base/runtime && cargo test --locked --workspace'
}

rr3_step_1c() {
  run sh -c 'cargo fmt --manifest-path rock3-base/runtime/Cargo.toml --all -- --check'
  while IFS= read -r -d '' manifest; do
    run sh -c "cargo fmt --manifest-path '$manifest' -- --check"
  done < <(find rock3-modules rock3-tools rock3-base/ota -name Cargo.toml \
              -not -path "*/target/*" -not -path "rock3-base/runtime/*" -print0 | sort -z)
}

rr3_step_1d() {
  run sh -c 'cargo clippy --locked -q --all-targets --manifest-path rock3-base/runtime/Cargo.toml --workspace -- -D warnings'
}
