#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 脚本语法门（批1110）：工作区全部追踪 .sh 过一遍 `bash -n`，含已拆叶仓与嵌套叶。
#
# 为什么需要：CI 的 scripts job 原本用 `git ls-files '*.sh'` 枚举——那只是**伞仓索引**，
# 结构迁移后叶仓脚本（rock3-tools/deploy、rock3-base/os 等）根本不在扫面里；本地
# 门禁此前完全没有语法面。后果：写坏的叶脚本只有"跑到它"时才炸，没人跑的脚本可以
# 一直烂着（与 ⑨-e 批1009、⑬ 批1010 的同型缺口：伞仓索引看不见子模块内容）。
#
# 口径：枚举用 `ci/audit/workspace_files.py '*.sh'`（伞仓 + 已拆叶子 + 嵌套叶子，与
# ⑫/⑯ 同一份文件集），逐件 `bash -n`；语法错逐件点名并整步 FAIL。python3 缺位按
# SKIP 明说（同 ⑮/⑲ 纪律）：本门靠枚举器才能覆盖叶仓，无枚举器等于假装覆盖。
#
# 用法：bash ci/platform/sh-syntax.sh
# 退出码：0 = 全部通过（或 python3 缺位 SKIP）；1 = 有语法错或枚举失败。
set -uo pipefail

root="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$root" || exit 1

if ! command -v python3 >/dev/null 2>&1; then
  printf 'SKIP  脚本语法门：python3 缺位（无工作区枚举器，叶仓脚本无法覆盖）\n'
  exit 0
fi

files="$(python3 ci/audit/workspace_files.py '*.sh')" || {
  printf 'FAIL  脚本语法门：工作区枚举失败（workspace_files.py 非零退出）\n' >&2
  exit 1
}
[ -n "$files" ] || {
  printf 'FAIL  脚本语法门：枚举结果为空（门禁失效：扫面打空不放行）\n' >&2
  exit 1
}

bad=0
count=0
while IFS= read -r f; do
  [ -n "$f" ] || continue
  count=$((count + 1))
  if ! out="$(bash -n "$f" 2>&1)"; then
    bad=$((bad + 1))
    printf 'FAIL  %s: %s\n' "$f" "$(printf '%s' "$out" | head -1)"
  fi
done <<<"$files"

if [ "$bad" -ne 0 ]; then
  printf 'FAIL  脚本语法门：%s 处语法错（共扫 %s 件；写了就炸，先修语法再谈判据）\n' "$bad" "$count" >&2
  exit 1
fi
printf 'PASS  脚本语法门：%s 件 .sh 全部通过 bash -n（含叶仓与嵌套叶）\n' "$count"
