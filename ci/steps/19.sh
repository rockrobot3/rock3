#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# ⑲ 流水线结构审计步骤体：八组自检与执法，python3 缺位显式 SKIP（批915 自 check.sh 编排区下沉）。step 标题与调用序仍住 check.sh。

# ⑲ 流水线结构审计（2026-12-03 批646）：CI gate `scripts` 的两步（自检 + 结构
# 审计：并发组 / job 超时 / action 版本矩阵 / 权限与失败显形 / 路径滤器活性 /
# 纯文档跳过面与 gate 全量 / 白名单含自身 / 手动 dispatch 可补拍 / 五芯片矩阵腿 /
# 发布面 / 制品托管）此前只在 CI 跑——本地改 workflow 时 check.sh 全绿、推送后
# 才红，治理面本地与 CI 不同源。判据与 CI 逐字同源（同一脚本、同两步，不抄规则）；
# python3 缺位按 SKIP 明说（同 ⑮ 纪律）。

rr3_step_19() {
  rr3_need_tool python3 "⑲ 流水线结构审计" || return 0
  # 巡检工具自检（批712）：`ci-status.sh --self-test`（含 CACHE 分族/判据渲染）此前
  # 只在 CI gate 跑——改过的判据在本地无人执法，"本地全绿、推送后红"是同一类缺口
  # （⑲ 批646 立的初衷）。它离线可跑，不取真数据、不触网。
  run_audit "⑲ 巡检工具自检" bash ci/ci-status.sh --self-test
  run_audit "⑲ 流水线结构审计自检" python3 ci/audit/workflows_audit.py --self-test
  run_audit "⑲ 流水线结构审计" python3 ci/audit/workflows_audit.py
  # 缓存出清政策/机制自检（批727）：前缀匹配与清单解析是删除动作的唯一判据，
  # 不能只在工作流真跑时才验证——删除是破坏性动作，错一行就误删在用键。
  run_audit "⑲ 缓存出清自检" python3 ci/audit/cache_prune.py --self-test
  # esp 逐档耗时读口自检（批739）：注解筛选错了会把"没有耗时"报成漂移，
  # 读口自身先钉住（真跑由人工/巡检按 run id 触发，不进退出码）。
  run_audit "⑲ esp 耗时读口自检" python3 ci/audit/esp_times.py --self-test
  # 覆盖率基线门自检（2026-12-10）：周程 workspace 腿的下限门；llvm-cov 表格
  # 列序随版本变，解析面必须离线可验，坏档 fail-closed。
  run_audit "⑲ 覆盖率基线门自检" python3 ci/audit/coverage_gate.py --self-test
  # 门禁步骤清单（批700 并门）：check.sh 的 `=== … ===` 步骤行必须与
  # baseline/gate_steps.txt 逐字同序。它原先只在 CI gate 跑——本轮加 ⑪ 步就是
  # "本地全绿、推送后红"的实证（同一类缺口，⑲ 批646 立的初衷）。判据与 CI 同源。
  run_audit "⑲ 门禁步骤清单自检" python3 ci/audit/gate_steps_audit.py --self-test
  run_audit "⑲ 门禁步骤清单" python3 ci/audit/gate_steps_audit.py
  # 判据脚本接线（批858）：每个判据脚本必须能从入口走得到——"没人跑"的判据与
  # "被判据删掉"在门禁输出里长得一样，只有可达性判据能把它们分开。
  run_audit "⑲ 判据脚本接线自检" python3 ci/audit/wiring_audit.py --self-test
  run_audit "⑲ 判据脚本接线" python3 ci/audit/wiring_audit.py
  # 板上探针公共件自检（批863）：帧边界/残尾保留/坏长度/轮转守卫四条合成流判据。
  # 探针本身只在板侧真跑，但"同一段流谁能解"这条判据是纯 Python，门禁可验。
  run_audit "⑲ 探针公共件自检" python3 rock3-tools/probes/pi-periph-probe/probe_common.py --self-test
  # DoA 探针判据自检（批1054）：judge 映射/验收输出快照/计分表——批916 拆 probe_tty
  # 丢 import sys 的实证教训（十探针 import 即崩、A 轨挂起未暴露），探针判据面
  # 从此接周期执法，拆件损伤不再静默。
  run_audit "⑲ DoA 探针判据自检" python3 rock3-tools/probes/pi-periph-probe/doa_probe_selftest.py
  # Python 未定义名字静态判据（批1056）：作用域感知解析（闭包链/分支赋值/推导式/
  # Lambda 参数/星号导入），拆件丢依赖即红——同批实证抓出 probe_tty 缺 struct
  # （macOS 高波特率分支）与 doa_probe 缺 parse_errors 初始化两个真阳性。
  run_audit "⑲ Python 未定义名字" python3 ci/audit/py_undef.py
  # 门禁自身健康（G3）：禁静默 SKIP / pipefail / 步骤函数全接线 / 禁吞失败。
  run_audit "⑲ 门禁自身健康自检" python3 ci/audit/gate_health.py --self-test
  run_audit "⑲ 门禁自身健康" python3 ci/audit/gate_health.py --root .
}
