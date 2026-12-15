# SPDX-License-Identifier: Apache-2.0
# 叶子仓门禁统一聚合（由 check.sh source 后调用）。全部叶子的独立门禁集中在
# ci/leaves/，叶子仓自身不再保留 ci/。逐件执行、任一失败整门失败；目录打空即
# 门禁失效，不放行。读入口全局 root/fail。
# 仓面形状执法（ADR-0032 裁定 6 追记的机器半边）：叶内重现 ci/ 或 .github 即红
# ——判据集中是用户裁定，"写了不执法"等于条款不存在（L-24 同型）。
rr3_leaf_shape_check() {
  local leaf leaf_bad=0 out
  for leaf in "$root"/rock3-* "$root"/rock3-modules/rr3-* "$root"/rock3-docs/docs-*; do
    [ -d "$leaf" ] || continue
    out=""
    [ -e "$leaf/ci" ] && out="$out ci/"
    [ -e "$leaf/.github" ] && out="$out .github/"
    if [ -n "$out" ]; then
      printf 'FAIL  叶子仓 %s 内出现门禁目录（%s ）——判据已集中伞仓 ci/leaves，ADR-0032 裁定 6 追记禁止\n' \
        "${leaf#"$root"/}" "$out"
      leaf_bad=1
    fi
  done
  if [ "$leaf_bad" -eq 0 ]; then
    echo "PASS  叶子仓仓面形状（全部叶无 ci/ 与 .github，判据集中纪律在位）"
  else
    fail=1
  fi
}
rr3_run_leaf_gates() {
  rr3_leaf_shape_check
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
