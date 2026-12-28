#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 烧录覆盖矩阵门（0.0.8 R3-a1）：7 目标 × 9 命令显式矩阵 × 适配器声明对账，
# 并真跑 rr3-flash targets --json；正例全绿、删一格/空原因/deferred/声明缺失即红。
set -euo pipefail
find_root() {
  local d="$1"
  while [ "$d" != "/" ] && [ -n "$d" ]; do
    if [ -f "$d/rock3.toml" ]; then
      printf '%s\n' "$d"
      return 0
    fi
    d="$(dirname "$d")"
  done
  return 1
}
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
root="${ROCK3_ROOT:-$(find_root "$script_dir/.." || true)}"
if [ -z "$root" ] || [ ! -f "$root/rock3.toml" ]; then
  echo "ERROR: 未找到伞仓根 rock3.toml（flash-coverage.sh 须挂在 rock3 下运行）" >&2
  exit 1
fi
export PYTHONDONTWRITEBYTECODE=1
if [ "${1:-}" = "--self-test" ]; then
  exec python3 "$root/ci/audit/flash_coverage.py" --root "$root" --self-test
fi
fail=0
python3 "$root/ci/audit/flash_coverage.py" --root "$root" "$@" || fail=1
python3 "$root/ci/audit/flash_coverage.py" --root "$root" --self-test || fail=1
exit "$fail"
