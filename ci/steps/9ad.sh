# SPDX-License-Identifier: Apache-2.0
# ⑨-ad 文件头规范门（批1090）：`.rs/.py/.sh` 头部 5 行内须有 SPDX 标识、12 行内
# 须有用途说明（`//`/`#`/`//!` 或 Python 模块文档串；SPDX 行与 shebang 不算——
# shebang 只说怎么跑，不说干什么）。此前只是人工约定：全仓实测 1019 个源文件都
# 有 SPDX、只有一个缺用途说明（`rr-ota/src/sign/tests.rs`），但没有任何门。
# 扫面走 workspace_files（伞仓 + 已拆叶子 + 嵌套叶子的追踪面）；未入册文件由
# ⑬ 另判，本门只对"已入册的源文件"执法。
# 由 check.sh 在启动段 source；只读写入口的全局 fail。

rr3_step_9ad() {
  run_audit "⑨-ad 文件头规范自检" python3 ci/audit/file_head.py --self-test
  run_audit "⑨-ad 文件头规范" python3 ci/audit/file_head.py
}
