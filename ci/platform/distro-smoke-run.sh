#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# distro-smoke 的失败归因包装（批1178 由 integration.yml 内联 step 下沉为单点）。
#
# 为什么要单独一件：distro-smoke 现在在两条腿上跑（x86_64 与原生 aarch64 宿主），
# 失败归因原写在 workflow 内联 step 里——第二条腿照抄一遍就是十几行同形代码（⑫
# 重复率门会直接判红），且"注解格式改一处漏一处"正是批1166 的病根（真 FAIL 落在
# 匹配窗口外、注解里只剩噪声）。归因是机制、宿主架构是策略：机制住本件，架构由
# workflow 的 runs-on 给。
#
# 判据与命令零改：仍调 ci/platform/distro-smoke.sh，构建全程在 rust:bookworm 容器内
# （宿主不装工具链、不挂缓存）。退出：0 = 冒烟绿；1 = 冒烟红（先出 FAIL 行注解，
# 再出末段注解——两条都匿名可读，job 日志 403 时仍有现场）。
set -uo pipefail
cd "$(dirname "$0")/../.." # 仓根

log="${RUNNER_TEMP:-/tmp}/distro-smoke.log"
if bash ci/platform/distro-smoke.sh 2>&1 | tee "$log"; then
  exit 0
fi
fails=$(grep -E "^FAIL|^::error" "$log" | tail -5 | tr "\n" " ")
if [ -n "$fails" ]; then
  echo "::error title=distro-smoke::${fails:0:900}"
fi
# 静默退出（没有任何 FAIL 行）时末段是唯一现场：单独一条注解。
echo "::error title=distro-smoke-tail::$(tail -25 "$log" | tr "\n" " " | cut -c1-900)"
exit 1
