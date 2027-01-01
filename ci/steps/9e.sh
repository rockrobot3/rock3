# SPDX-License-Identifier: Apache-2.0
# ⑨-e 行程真值单点步骤体（门 g：旧行程键/旧方向键/旧 tilt 区间与 DoA 手写 raw 角全仓零命中；
#  rock3-docs/target/.embuild 与含字面量的本文件自身豁免）。
# 由 check.sh 在启动段 source；函数读写入口的全局 fail。

rr3_step_9e() {
  local self grc=0
  self="$(basename "${BASH_SOURCE[0]}")"
  travel_hits="$(mktemp)" || { echo "ERROR: mktemp 失败。" >&2; exit 1; }
  # 扫描面 = 仓内跟踪文件（git grep）：未跟踪的本地草稿/历史档案不属仓面。
  # 用 grep -r 扫工作区会让本门在本地假红、在 CI 假绿（CI 检出里没有该文件），
  # 同一判据必须在同一面上判。路径排除与 -I（跳二进制）语义不变。
  # --recurse-submodules（批1009 缺口修复）：嵌套叶 rr3-* 七件与基座叶是真生产
  # 码面，伞仓 git grep 默认不下钻子模块——旧行程字面量回流嵌套叶会假绿（注入
  # 实锤：boot.rs 探针修复前零命中）。排除面 rock3-docs = 历史档案语义（status/
  # conventions/全案/ADR 是历史账不改史；主仓 docs 防御性保留）。
  git grep -n -I --recurse-submodules \
       -e 'angle_limit_deg' -e 'AXIS_CENTER_DEG' -e 'PAN_LIMIT_DEG' -e 'TILT_LIMIT_DEG' \
       -e 'dir_sign' -e '\[80, *100\]' -e '94, *114, *134' \
       -- . ':(exclude)docs' ':(exclude)rock3-docs' ':(exclude)target' ':(exclude).embuild' \
       ":(exclude)ci/steps/${self}" > "$travel_hits" 2>/dev/null || grc=$?
  if [ "$grc" -gt 1 ]; then
    printf 'FAIL  ⑨-e git grep 执行失败（rc=%s，扫描面不可用）——门禁失效，不放行\n' "$grc"
    fail=1
  elif [ -s "$travel_hits" ]; then
    cat "$travel_hits"
    printf 'FAIL  ⑨-e 行程/规范角旧字面零命中被击穿（见上行号）——行程唯一真值点 = rock3-hardware/machines/axis/*.toml 的 center/lo/hi 与 ui_at_rlo/ui_at_rhi，出现即回流：撤旧字面量改引注入/生成表\n'
    fail=1
  else
    printf 'PASS  ⑨-e 行程真值单点（旧行程键与旧舵机字面量全仓零命中，读者仅档案→装配注入/生成表两路）\n'
  fi
  rm -f "$travel_hits"
}

if [ "${BASH_SOURCE[0]}" = "$0" ] && [ "${1:-}" = "--self-test" ]; then
  td="$(mktemp -d)" || exit 1
  ok=1
  if ! ( cd "$td" && fail=0 && rr3_step_9e >/dev/null 2>&1; [ "$fail" -eq 1 ] ); then
    echo "FAIL  ⑨-e 自检：git grep 不可用被当零命中放行"
    ok=0
  fi
  hi="$(mktemp -d)" || exit 1
  if git -C "$hi" init -q && printf 'dir_sign = 1\n' > "$hi/hit.rs" \
     && git -C "$hi" -c user.name=t -c user.email=t@t add hit.rs; then
    if ! ( cd "$hi" && fail=0 && rr3_step_9e >/dev/null 2>&1; [ "$fail" -eq 1 ] ); then
      echo "FAIL  ⑨-e 自检：旧方向键字面量注入未被判红"
      ok=0
    fi
  else
    echo "FAIL  ⑨-e 自检：注入夹具构造失败"
    ok=0
  fi
  clean="$(mktemp -d)" || exit 1
  if git -C "$clean" init -q && printf 'ui_at_rlo = 60\n' > "$clean/ok.rs" \
     && git -C "$clean" -c user.name=t -c user.email=t@t add ok.rs; then
    if ! ( cd "$clean" && fail=0 && rr3_step_9e >/dev/null 2>&1; [ "$fail" -eq 0 ] ); then
      echo "FAIL  ⑨-e 自检：合规夹具被误判红"
      ok=0
    fi
  else
    echo "FAIL  ⑨-e 自检：合规夹具构造失败"
    ok=0
  fi
  rm -rf "$td" "$hi" "$clean"
  if [ "$ok" -eq 1 ]; then
    echo "PASS  ⑨-e 自检：非 git fail-closed + 旧字面注入判红 + 合规夹具判绿"
    exit 0
  fi
  exit 1
fi
