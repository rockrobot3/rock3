#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 对话核心反回归门（§0.19 R2-e）：应用层不得手写轮次事件序列/直调 rr3_ev；
# 固件与 brain 的轮次错误码/计数键集合与契约对账一致。
# 判据体在 ci/audit/dialog_core_gate.py；本壳只做入口与自检双跑（注入旧写法必红）。
set -uo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fail=0
if ! python3 "$root/ci/audit/dialog_core_gate.py" --root "$root"; then
  fail=1
fi
if ! python3 "$root/ci/audit/dialog_core_gate.py" --self-test; then
  fail=1
fi
if [ "$fail" -ne 0 ]; then
  echo "FAIL  dialog-core-gate：对话核心反回归门未过（见上）" >&2
fi
exit "$fail"
