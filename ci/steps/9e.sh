# SPDX-License-Identifier: Apache-2.0
# ⑨-e 行程真值单点步骤体（门 g：旧行程键名与板侧旧行程常量名全仓零命中；
#  rock3-docs/target/.embuild 与含字面量的本文件自身豁免）。
# 由 check.sh 在启动段 source；函数读写入口的全局 fail。

rr3_step_9e() {
  local self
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
       -- . ':(exclude)docs' ':(exclude)rock3-docs' ':(exclude)target' ':(exclude).embuild' \
       ":(exclude)ci/steps/${self}" > "$travel_hits" 2>/dev/null || true
  if [ -s "$travel_hits" ]; then
    cat "$travel_hits"
    printf 'FAIL  ⑨-e 行程字面零命中被击穿（见上行号）——行程唯一真值点 = rock3-hardware/machines/axis/esp32-mini-*.toml 的 center/lo/hi，出现即读者回流：撤字面量改引注入/生成表\n'
    fail=1
  else
    printf 'PASS  ⑨-e 行程真值单点（旧行程键名与板侧旧行程常量名全仓零命中，读者仅档案→装配注入/生成表两路）\n'
  fi
  rm -f "$travel_hits"
}
