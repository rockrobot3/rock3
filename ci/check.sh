#!/usr/bin/env bash
# 伞仓门禁入口（ADR-0032，迁移期）。
# 已拆出的叶子先跑各自门禁，再委托 tools/ci/check.sh 跑伞仓判据；
# 两者都绿才算绿。每拆出一个仓，就在这里加一行聚合调用。
set -uo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
fail=0

# 已拆出的叶子仓（按 rock3.toml 顺序；未拆出的仓无独立门禁，跳过）。
# tools 的 ci/check.sh 是伞仓判据，叶子自检另件 ci/leaf-check.sh。
for leaf in contracts base hardware profiles tools modules docs; do
  case "$leaf" in
    tools) leaf_gate="$root/$leaf/ci/leaf-check.sh" ;;
    *)     leaf_gate="$root/$leaf/ci/check.sh" ;;
  esac
  if [ -f "$leaf_gate" ]; then
    echo "=== 叶子仓门禁：$leaf ==="
    if ! bash "$leaf_gate"; then
      fail=1
    fi
  fi
done

gate="$root/tools/ci/check.sh"
if [ ! -f "$gate" ]; then
  echo "ERROR: $gate 不存在——tools 叶子未挂载或路径漂移，拒绝执行。" >&2
  exit 1
fi
echo "=== 伞仓判据：tools/ci/check.sh ==="
# 显式传伞仓根：tools 拆为独立仓后脚本内不能再靠 git 猜。
if ! ROCK3_ROOT="$root" bash "$gate" "$@"; then
  fail=1
fi
exit "$fail"
