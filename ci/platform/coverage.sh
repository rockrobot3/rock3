#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# coverage.sh —— 覆盖率基线采集（质量项 2，先出基线不设死线）。
#
# 用法：ci/platform/coverage.sh [--write-baseline]
# 依赖：cargo-llvm-cov（本机/CI 工具链外装；缺位即红，不静默跳过）+ llvm-tools-preview。
# 范围：rock3-base/runtime workspace（20 crate / 全量测试）；产物写 /tmp，源码区零产物。
# 说明：只采集行覆盖基线并落 ci/baseline/coverage-by-crate.json；暂不作门禁硬线，
#       后续按季度趋势与关键面覆盖率分档收紧（见方案册质量项 2）。
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$root"

command -v cargo-llvm-cov >/dev/null 2>&1 || {
  echo "FAIL  coverage: 缺 cargo-llvm-cov（cargo install cargo-llvm-cov --locked）" >&2
  exit 1
}

out="${TMPDIR:-/tmp}/rr3-coverage.json"
rm -f "$out"
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-/tmp/rr3-build}"

cargo llvm-cov \
  --manifest-path rock3-base/runtime/Cargo.toml \
  --workspace \
  --summary-only --json --output-path "$out" --failure-mode all \
  --ignore-filename-regex '(/tests/|tests\.rs$)' >/dev/null

args=(--json "$out" --root "$root" --scope "rock3-base/runtime workspace (cargo-llvm-cov 行覆盖)")
if [ "${1:-}" = "--write-baseline" ]; then
  args+=(--write-baseline "ci/baseline/coverage-by-crate.json")
fi
python3 ci/audit/coverage_sum.py "${args[@]}"
