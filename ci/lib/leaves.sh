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
    local name out rc=0
    name="$(basename "$leaf_gate" .sh)"
    echo "=== 叶子仓门禁：${name} ==="
    out="$(mktemp)" || {
      fail=1
      continue
    }
    ROCK3_ROOT="$root" bash "$leaf_gate" 2>&1 | tee "$out" || rc=$?
    if [ "$rc" -ne 0 ]; then
      # 叶子门禁自己没打 FAIL（缩进项/traceback）时补一行：否则整门红在日志
      # 摘要里只剩"存在失败项"，连哪一片叶子都没人知道（2026-12-09 实证）。
      if ! grep -q '^FAIL' "$out"; then
        printf 'FAIL  叶子门禁 %s 退出 %s（未点名）：%s\n' "$name" "$rc" \
          "$(grep -v '^[[:space:]]*$' "$out" | tail -1)"
      fi
      fail=1
    fi
    rm -f "$out"
  done
}
