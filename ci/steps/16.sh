# SPDX-License-Identifier: Apache-2.0
# ⑯ 源文件行数门步骤体（跨挂载点的 .rs/.py/.sh；500 行硬线 + 400 管理档）。
# 由 check.sh 在启动段 source；函数读写入口的全局 fail。
#
# 判据：≥500 = 铁律破坏（2026-11-22 硬线由 600 收紧到 500，存量已清零）；
# ≥400 = 管理档（2026-12-10 方案 P0「无新增 400+ 行文件」）——硬线只管铁律不破，
# 本档管"不再长胖"：存量 33 只降不升，新增一个 ≥400 行的文件即红。
# 基线键 hard_500 / warn_400，缺键或形状坏 fail-closed；扫面打空亦红（防 glob 失效）。
# 枚举走 workspace_files.py：rock3-base/tools 拆为独立叶后，伞仓 git ls-files 只覆盖自身。

rr3_step_16_base() { # 基线装载（fail-closed 两道；批1031 拆档）
  lines_base_file="ci/baseline/gate-lines-baseline.txt"
  if [ ! -f "$lines_base_file" ]; then
    printf 'FAIL  ⑯ 缺基线文件 %s（fail-closed）\n' "$lines_base_file"
    fail=1
    return 1
  fi
  base_hard="$(rr3_lines_key hard_500)"
  base_warn="$(rr3_lines_key warn_400)"
  if [ -z "$base_hard" ] || [ -z "$base_warn" ]; then
    printf 'FAIL  ⑯ 基线缺 hard_500/warn_400 整数（fail-closed）\n'
    fail=1
    return 1
  fi
}

rr3_step_16_scan() { # 扫面计数（工作区 .rs/.py/.sh 行数两档归堆；批1031 拆档）
  scanned=0
  hard_cnt=0
  warn_cnt=0
  hard_list=()
  warn_list=()
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    if ! n="$(awk 'END { print NR }' "$f" 2>/dev/null)"; then
      printf 'FAIL  ⑯ 读取失败 %s（fail-closed）\n' "$f"
      fail=1
      continue
    fi
    scanned=$((scanned + 1))
    if [ "$n" -ge 500 ]; then
      hard_cnt=$((hard_cnt + 1))
      hard_list+=("$n  $f")
    fi
    if [ "$n" -ge 400 ]; then
      warn_cnt=$((warn_cnt + 1))
      warn_list+=("$n  $f")
    fi
  done < <(python3 ci/audit/workspace_files.py '*.rs' '*.py' '*.sh')

  if [ "$scanned" -eq 0 ]; then
    printf 'FAIL  ⑯ 扫面打空（工作区 .rs/.py/.sh 零命中，门禁失效）\n'
    fail=1
    return 1
  fi

  printf '⑯ 扫面 %s 个源文件：≥500 硬线 %s 个（上限 %s）、≥400 管理档 %s 个（上限 %s）\n' \
    "$scanned" "$hard_cnt" "$base_hard" "$warn_cnt" "$base_warn"
}

rr3_step_16_judge() { # 两档三态判定（超限点名/拆完下调/顶格铁律；批1031 拆档）
  if [ "$hard_cnt" -gt "$base_hard" ]; then
    printf '%s\n' "${hard_list[@]}" | sort -rn | head -10 | sed 's/^/  硬线超标  /'
    printf 'FAIL  ⑯ ≥500 行文件回涨（%s > %s）：先拆再评审，不许上调基线\n' "$hard_cnt" "$base_hard"
    fail=1
  elif [ "$hard_cnt" -lt "$base_hard" ]; then
    printf 'PASS  ⑯ 硬线超标 %s < 上限 %s（拆完同批下调 %s）\n' "$hard_cnt" "$base_hard" "$lines_base_file"
  else
    printf 'PASS  ⑯ 硬线超标 %s = 上限 %s（铁律：每个源文件 <500 行）\n' "$hard_cnt" "$base_hard"
  fi

  if [ "$warn_cnt" -gt "$base_warn" ]; then
    printf '%s\n' "${warn_list[@]}" | sort -rn | head -10 | sed 's/^/  400 档新增  /'
    printf 'FAIL  ⑯ ≥400 行文件回涨（%s > %s）：新增件先按职责拆到 <400，或同批评审下调\n' \
      "$warn_cnt" "$base_warn"
    fail=1
  elif [ "$warn_cnt" -lt "$base_warn" ]; then
    printf 'PASS  ⑯ 400 档 %s < 上限 %s（拆完同批下调 %s 的 warn_400）\n' \
      "$warn_cnt" "$base_warn" "$lines_base_file"
  else
    printf 'PASS  ⑯ 400 档 %s = 上限 %s（无新增 400+ 行文件）\n' "$warn_cnt" "$base_warn"
  fi
}

rr3_step_16() { # 编排（批1031 拆档：装载 → 扫面 → 判定）
  rr3_step_16_base || return
  rr3_step_16_scan || return
  rr3_step_16_judge
}

# 基线取整数键（读不到回空串，由调用方 fail-closed）。
rr3_lines_key() { # <键名>
  sed -nE "s/^$1[[:space:]]*=[[:space:]]*([0-9]+)$/\\1/p" "$lines_base_file" | head -1
}
