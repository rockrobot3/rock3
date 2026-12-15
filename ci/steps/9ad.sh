# SPDX-License-Identifier: Apache-2.0
# ⑨-ad 文件头规范门（批1090）：源文件头部须有 SPDX 标识与用途说明（Linux 社区规范
# 的最小可执行面）。此前只是人工约定，新文件漏头没有任何一步会红。
# 由 check.sh 在启动段 source；只读写入口的全局 fail。

rr3_step_9ad() {
  run_audit "⑨-ad 文件头规范自检" python3 ci/audit/file_head.py --self-test
  run_audit "⑨-ad 文件头规范" python3 ci/audit/file_head.py
}
