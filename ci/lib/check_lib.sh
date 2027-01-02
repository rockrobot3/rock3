#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# check.sh 的通用助手（批593 自入口按职责下沉，守 500 行硬线）：PASS/FAIL 渲染、
# CI 注解、测试步 fail-open 封死与 module.toml lang 读取。source 引入，不单独执行；
# 依赖入口设置的 fail/tmpout 全局（调用时解析）。
step() {
  # 段名即归因：上一步 fail 跃迁过就在本段头补一行点名（步骤自身没打 FAIL /
  # 打了但被摘要挤掉时，日志里仍有"哪一步置红"的可读行）。汇总段只收口不新增。
  # 两本账（批1162）：置红段名进 `fail_steps`、段耗时进 `step_times`——汇总段据此
  # 压出"失败步"与"最慢三步"各一行（40 步的日志里人眼要翻整段，CI 注解 tail 也
  # 更容易带住"哪步红、慢在哪"）。只做记录，不改 fail 判定。
  local prev="${step_label:-入口段（叶子门禁等）}" now dur
  if [ "${fail:-0}" -ne "${fail_mark:-0}" ]; then
    printf 'FAIL  上一步置红：%s\n' "$prev"
    fail_steps="${fail_steps:-}${prev}；"
  fi
  fail_mark=${fail:-0}
  # 每步耗时（批1044）：上段收口即落一行，慢步/卡点从日志直读，不靠整体 time
  # 推断；step_t0 未置时从 shell 启动起算（首段 = 叶子门禁等入口耗时）。
  now=$SECONDS
  dur=$((now - ${step_t0:-0}))
  printf '耗时 %ss：%s\n' "$dur" "$prev"
  step_times="${step_times:-}${dur} ${prev}"$'\n'
  step_t0=$now
  step_label="$1"
  printf '\n=== %s ===\n' "$1"
}

# 汇总段的两个压行（批1162，纯渲染）：置红段名按出现序拼一行；步耗时排序取前三。
# 段名与耗时都是 step() 记下的原文，这里不做归并/改写——两者都不影响 fail 判定。
fail_steps_line() {
  printf '%s' "${fail_steps:-}" | sed 's/；$//'
}

slow_top3() {
  local d l out=""
  [ -n "${step_times:-}" ] || return 0
  while read -r d l; do
    [ -n "$d" ] || continue
    out="$out${l} ${d}s；"
  done < <(printf '%s' "$step_times" | sort -rn | head -3)
  printf '%s' "$out" | sed 's/；$//'
}

# 只看退出码的步骤（供 ① 使用）。
run() {
  if "$@"; then
    printf 'PASS  %s\n' "$*"
  else
    printf 'FAIL  %s\n' "$*"
    ci_note "$*"
    fail=1
  fi
}

# CI 注解（仅 GitHub Actions）：失败命令与测试首现场压成单行——job 日志匿名
# 不可读，注解是公开取数面；只靠工作流侧 tail 会把真因挤出 900 字符上限。
ci_note() {
  [ "${GITHUB_ACTIONS:-}" = "true" ] || return 0
  local why=""
  if [ -s "$tmpout" ]; then
    why=$(grep -aE '^test .* FAILED|panicked at|^error(\[|:)|ASR 失败|轮次 ' "$tmpout" 2>/dev/null \
            | tail -6 | tr '\n' ' ')
  fi
  printf '::error title=check.sh::FAIL %s%s\n' "$*" "${why:+ —— $why}"
}

# 必需工具门（G3）：CI 内缺工具即红（禁静默 SKIP）；本机缺工具才显式 SKIP。
# 用法：rr3_need_tool python3 "⑫ 质量度量" || return 0
rr3_need_tool() { # 工具 门名
  if command -v "$1" >/dev/null 2>&1; then
    return 0
  fi
  if [ "${CI:-}" = "true" ] || [ "${RR3_CI_STRICT:-}" = "1" ]; then
    printf 'FAIL  缺必需工具 %s——%s不执行（CI 内禁静默 SKIP）\n' "$1" "$2" >&2
    ci_note "缺必需工具 $1（$2）"
    fail=1
  else
    printf 'SKIP  %s缺必需工具 %s（本机跳过；CI 内缺工具即红）\n' "$2" "$1"
  fi
  return 1
}

# 审计脚本调用（各门共用）：命令失败必须点名。脚本自身没打 FAIL（典型是 Python
# traceback）时补一行并带末行原因——否则整门红在日志摘要里只剩"存在失败项"，
# 归因无从下手（2026-12-09 gate conventions 实证）。输出照常流式落盘。
run_audit() { # <标签> <命令…>
  local label="$1" out rc=0
  shift
  out="$(mktemp)" || {
    printf 'FAIL  %s（mktemp 失败，无法捕获输出）\n' "$label"
    fail=1
    return
  }
  "$@" 2>&1 | tee "$out" || rc=$?
  if [ "$rc" -ne 0 ]; then
    if ! grep -q '^FAIL' "$out"; then
      printf 'FAIL  %s 退出 %s（脚本未点名）：%s\n' "$label" "$rc" \
        "$(grep -v '^[[:space:]]*$' "$out" | tail -1)"
    fi
    fail=1
  fi
  rm -f "$out"
}

# 跑测试的步骤：cargo 退出码为首要信号；退出码 0 时还须同时出现行首的
# "running N tests"（N≥1）与 "test result: ok. N passed"（N≥1）才判 PASS，
# 封死空过滤器/测试集丢失、以及仅凭一行仿造文本蒙混过关的 fail-open。
# 全量输出经 tee 实时流给操作者，同时落盘临时文件供 grep，不吞日志。
run_tests() {
  if ! "$@" 2>&1 | tee "$tmpout"; then
    printf 'FAIL  %s\n' "$*"
    ci_note "$*"
    fail=1
    return
  fi
  if ! grep -qE '^running [1-9][0-9]* tests?' "$tmpout" \
     || ! grep -qE '^test result: ok\. [1-9][0-9]* passed' "$tmpout"; then
    printf 'FAIL  %s ——命令成功但 0 个测试通过（过滤器打空或测试集丢失），视为门禁失效\n' "$*"
    ci_note "$*（0 个测试通过）"
    fail=1
    return
  fi
  printf 'PASS  %s\n' "$*"
}

# 模块语言数据源（读 module.toml `manifest.lang`；schema 必填 + 枚举 rust，contract
# 钉死 schema.rs；python 语言面随 ADR-0016 裁定 3 退役，批338）。⑦-c 件形与 ⑧-a 的
# **唯一判据数据源**——门内零零件名硬编码（0.0.5 批M MC-10 L-2，承 R-8：architecture
# §13"⑦-c 仍留两处 if rr3-brain"收编；参数 = module.toml 路径，供 ⑦-c/$mod 与
# ⑧-a/$mod_dir 两处共用同一真值）。
mod_lang() {
  grep -m1 -E '^lang[[:space:]]*=' "$1" 2>/dev/null | sed -E 's/.*"([^"]*)".*/\1/'
}
