#!/usr/bin/env bash
# 伞仓门禁入口（ADR-0032，迁移期）。
# 单仓阶段：委托 tools/ci/check.sh，保证只有一个真值入口。
# 叶子拆出后：本脚本按 rock3.toml 逐仓编排，判据实现仍留在各仓。
set -uo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
gate="$root/tools/ci/check.sh"
if [ ! -f "$gate" ]; then
  echo "ERROR: $gate 不存在——tools 叶子未挂载或路径漂移，拒绝执行。" >&2
  exit 1
fi
exec bash "$gate" "$@"
