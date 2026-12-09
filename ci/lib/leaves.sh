# SPDX-License-Identifier: Apache-2.0
# 叶子仓门禁统一聚合（由 check.sh source 后调用）。全部叶子的独立门禁集中在
# ci/leaves/，叶子仓自身不再保留 ci/。逐件执行、任一失败整门失败；目录打空即
# 门禁失效，不放行。读入口全局 root/fail。
rr3_run_leaf_gates() {
  local leaves_dir="$root/ci/leaves" leaf_gate leaf_gates
  if [ ! -d "$leaves_dir" ]; then
    echo "ERROR: $leaves_dir 不存在——叶子门禁缺失，拒绝执行。" >&2
    exit 1
  fi
  leaf_gates=( "$leaves_dir"/*.sh )
  if [ ! -e "${leaf_gates[0]}" ]; then
    echo "ERROR: ci/leaves/ 下无叶子门禁（打空即门禁失效，不放行）。" >&2
    exit 1
  fi
  for leaf_gate in "${leaf_gates[@]}"; do
    echo "=== 叶子仓门禁：$(basename "$leaf_gate" .sh) ==="
    if ! ROCK3_ROOT="$root" bash "$leaf_gate"; then
      fail=1
    fi
  done
}
