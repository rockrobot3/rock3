#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# distro-smoke 的读面 / 自愈面 / 停机面判据段（批1187 自 distro-smoke.sh 按职责拆出）。
#
# 为什么单独成篇：`distro-smoke.sh` 到 410 行撞 ⑯ 的 400 行管理档，而它身上压着两件
# 互不相干的事——"装配容器、装 deb、起 rrd"（策略面：装什么、怎么装）与"读面/判据账/
# 自愈面"（机制面：装完之后系统是否可读、可自愈）。本片段只回答后者，由 `distro-smoke.sh`
# 在容器内 `source` 执行——单份判据，两条宿主腿（x86_64 / aarch64）共用，不复制。
#
# 契约（调用方保证）：在容器内 `cd` 到仓根后 source；`SOCK` / `MODS` / `MODN` 已由
# 调用方按仓内真值设好；`/tmp/rrd-smoke.log` 是本次 rrd 的日志。片段只读不装，
# 退出码 0 = 全部读面与自愈面成立；任一条不成立即 `ctl_fail`（注解 + FAIL 行 + 退出）。
# 打印面：逐读口 `timing read_<名>_ms=`、自愈 `timing supervise_restart_ms=`，
# 供宿主侧的 notice 汇总（job 日志匿名 403，数字必须进注解面）。
  echo "== ⑨-b rr3-ctl 子命令现场（七个读口 + 诊断包 + 一条拒路；每个读口带时延上限，批1176）=="
  # 为什么在这里：rr3-ctl 是现场排障的唯一入口（日志/接线/契约都靠它读），但 CI 里
  # 只有 status 有过一次现场——其余子命令的命令行解析、帧往返与渲染器坏了，要到板上
  # 才发现。rrd 与套接字在本段仍然活着（trap 退出时才 kill），所以就地真跑。
  # 设计取舍：reboot 不跑（缺省拒但解锁面在装机环境，真跑有重启容器的风险），tail 不跑
  # （注册型观察者要事件面，属另一套机制，sim 面无稳定事件源）。
  # 失败行同时带 rrd 日志末段（批1177 首跑教训）：读面失败常是 rrd 侧拒因/断链，
  # 而拒因只在 daemon 日志里；注解是唯一匿名通道，不并进去等于下一轮还得手工翻日志。
  ctl_fail() { # <消息>：注解（含现场）+ FAIL 行 + 退出
    echo "::error title=distro-smoke-ctl::${1:0:600}；rrd 日志末 3 行：$(tail -3 /tmp/rrd-smoke.log 2>/dev/null | tr "\n" " " | cut -c1-200)"
    echo "FAIL ${1}"
    exit 1
  }
  # 读面时延上限（批1176）：七个读口此前只有 status 有 rtt 判据，其余"内容对就算过"——
  # 读面退化到百 ms 级（装配快照全量扫描、契约账遍历变慢）不会让任何断言变红，只会
  # 让现场排障变卡。上限与 status 同量级（1000ms）：只拦病态回归，不拦正常抖动；
  # 超限点名到**具体子命令**，直接回答"卡在哪条读口"。
  CTL_CEIL_MS=1000
  READ_MAX_MS=0
  READ_MAX_CMD=""
  # 计时包装（批1177）：**所有**读面走同一口径——逐次打印 read_<名>_ms，超上限即点名
  # 该子命令；输出落 CTL_OUT，返回 rr3-ctl 自己的退出码（ota 拒路要用非零做判据）。
  # 拒绝原因与退出码同落 CTL_OUT/CTL_RC：读面失败的归因（拒因/连接错误）只在 stderr 里，
  # 不把现场带进 FAIL 行，下一轮仍得靠猜（批1177 首跑实证：counters 非零但无线索）。
  ctl_run() { # 名称 子命令…
    local name=$1 t0 ms rc=0
    shift
    # 内部用法护栏（批1177 首跑实证）：漏传子命令时 rr3-ctl 走 usage 退出 2，
    # 会被读成"读面失败"——用法错误必须自己点名，别和产品故障混成一个现象。
    [ "$#" -gt 0 ] || ctl_fail "⑨-b: ${name} 调用缺子命令（内部用法错误）"
    t0=$(date +%s%3N)
    CTL_OUT=$(/usr/bin/rr3-ctl --bus-path "$SOCK" "$@" 2>&1) || rc=$?
    CTL_RC=$rc
    ms=$(( $(date +%s%3N) - t0 ))
    # 逐条读数只进 stdout 与 FAIL 文案（notice 要简洁）；汇总行才落 timing 文件。
    echo "timing read_${name}_ms=${ms} ceiling=${CTL_CEIL_MS}"
    if [ "$ms" -gt "$CTL_CEIL_MS" ]; then
      ctl_fail "⑨-b: ${name} 往返 ${ms}ms 超过上限 ${CTL_CEIL_MS}ms（读面卡顿）"
    fi
    if [ "$ms" -gt "$READ_MAX_MS" ]; then
      READ_MAX_MS=$ms
      READ_MAX_CMD=$name
    fi
    return $rc
  }
  ctl_hit() { # 名称 地标 子命令…
    local name=$1 want=$2 rc=0
    shift 2
    ctl_run "$name" "$@" || rc=$?
    [ "$rc" -eq 0 ] || ctl_fail "⑨-b: ${name} 退出非零：$(printf %s "$CTL_OUT" | head -3)"
    printf %s "$CTL_OUT" >"/tmp/ctl-${name}.out"
    if ! printf %s "$CTL_OUT" | grep -q "$want"; then
      ctl_fail "⑨-b: ${name} 未见地标 [${want}]：$(printf %s "$CTL_OUT" | head -3)"
    fi
    echo "  PASS ${name}"
  }
  printf %s "$STATUS_OUT" >/tmp/ctl-status.out
  # 欠账三格（批1212）：status 必须给出计划/活/待启，健康态下 alive = 模块数、due = 0。
  # 这两格是"机器正在自愈中"与"稳态"的分界线：待启 > 0 时机器还没收敛，不该被当健康。
  for want in "sup_alive = ${MODN}" "sup_due = 0"; do
    printf %s "$STATUS_OUT" | grep -q "$want" \
      || ctl_fail "⑨-b: status 缺欠账三格 [${want}]：$(printf %s "$STATUS_OUT" | head -8)"
  done
  ctl_hit health PHASE health
  ctl_hit wiring ROLES wiring
  ctl_hit contracts CONTRACTS contracts
  ctl_hit logs_file "spawn rr3-" logs --file
  # 来源行（批1210）：`logs` 读内存环、`logs --file/--unit` 读落盘，是两种东西；不标来源
  # 时"日志怎么少了前几行"会被读成丢日志。两条读口各断言自己的来源行，顺带把**环读口**
  # 也纳入现场（此前 ⑨-b 只跑落盘两个口，`rr3.ctl.logs` 的帧往返没人验）。
  printf %s "$CTL_OUT" | grep -q "来源：落盘" \
    || ctl_fail "⑨-b: logs --file 未标落盘来源：$(printf %s "$CTL_OUT" | head -2)"
  ctl_hit logs_ring "来源：rrd 内存环" logs
  ctl_hit logs_unit "rrd spawn rr3-act" logs --unit rr3-act
  # 名门两拒路（批1195）：现场敲错模块名是最常见的误操作，CLI 的 fail-closed 必须
  # **点名**而不是给一段空输出——空输出会被读成"这个模块没日志"，把人引向错误方向。
  # 判据两条：`--unit` 名字不合 `rr3-<小写字母>` 即拒；`--file` 与 `--unit` 同给即拒。
  if ctl_run logs_badname logs --unit rr3-Sense; then
    ctl_fail "⑨-b: logs --unit 非法名（rr3-Sense）竟被接受"
  fi
  printf %s "$CTL_OUT" | grep -q "模块名非法" \
    || ctl_fail "⑨-b: logs --unit 非法名未点名：$(printf %s "$CTL_OUT" | head -2)"
  if ctl_run logs_both logs --file --unit rr3-act; then
    ctl_fail "⑨-b: logs --file 与 --unit 同给竟被接受"
  fi
  printf %s "$CTL_OUT" | grep -q "二选一" \
    || ctl_fail "⑨-b: logs 同给两源未点名二选一：$(printf %s "$CTL_OUT" | head -2)"
  echo "  PASS logs 名门两拒路"
  # 形制与命令名拒路（批1196）：名门只挡"模块名写错"，另外三类手误各有各的现场——
  # 命令名打错、给只读子命令多塞参数、`logs` 把模块名当位置参敲。三者都必须非零退出
  # 并**点名**是哪种手误；静默接受等于让人对着空输出或旧数据下结论。
  # 判据共用一个 helper（拒绝 + 地标），地标取 CLI 文案里最稳定的那段中文。
  ctl_reject() { # 名称 地标 子命令…
    local name=$1 want=$2 rc=0
    shift 2
    ctl_run "$name" "$@" || rc=$?
    [ "$rc" -gt 0 ] || ctl_fail "⑨-b: ${name} 竟被接受（应 fail-closed）"
    printf %s "$CTL_OUT" | grep -qF -- "$want" \
      || ctl_fail "⑨-b: ${name} 未点名 [${want}]：$(printf %s "$CTL_OUT" | head -2)"
    echo "  PASS ${name}"
  }
  ctl_reject cmd_unknown "未知命令" bogus
  # 打错命令名时还必须列出可用项——只说"未知命令"等于让人去翻文档。
  printf %s "$CTL_OUT" | grep -q "可用：" \
    || ctl_fail "⑨-b: 未知命令未列出可用项：$(printf %s "$CTL_OUT" | head -2)"
  ctl_reject logs_noarg "只认 --unit <name>、--file 或 --audit" logs --unit
  ctl_reject logs_shape "只认 --unit <name>、--file 或 --audit" logs rr3-act
  ctl_reject cmd_extra "不接受参数" status --verbose
  # wiring/contracts 的判据账必须读得出来且无失败：装配快照与契约面在发行版档上自相
  # 矛盾时，运维读到的快照就不可信。三态（pass/fail/not-applicable）分开核——只有
  # 全 0 才说明判果没被读出来（本批修的正是这一处：rrd 发字符串、CLI 按布尔读）。
  for c in wiring contracts; do
    ctl_run "checks-$c" "$c" \
      || ctl_fail "⑨-b: ${c} 判据账读取失败（rc=${CTL_RC}）：$(printf %s "$CTL_OUT" | head -3)"
    chk=$(printf %s "$CTL_OUT" | grep -o "CHECKS（pass=[0-9]* fail=[0-9]* not-applicable=[0-9]*）" | head -1)
    [ -n "$chk" ] || ctl_fail "⑨-b: ${c} 缺三态判据账（契约漂移）"
    case "$chk" in *"fail=0 "*) ;; *) ctl_fail "⑨-b: ${c} 有判据失败 ${chk}" ;; esac
    case "$chk" in *"pass=0 fail=0 not-applicable=0）"*) ctl_fail "⑨-b: ${c} 判果全空 ${chk}" ;; esac
  done
  # counters：排障时读的是"有没有数"；空表也合法（模块尚未写计数），但退出码必须 0。
  # 标签与子命令同名（ctl_run 的第一参是读数标签，第二参起才是 rr3-ctl 参数）。
  ctl_run counters counters \
    || ctl_fail "⑨-b: counters 读取失败（rc=${CTL_RC}）：$(printf %s "$CTL_OUT" | head -3)"
  [ -n "$CTL_OUT" ] || ctl_fail "⑨-b: counters 输出为空"
  printf %s "$CTL_OUT" >/tmp/ctl-counters.out
  # ota 拒路（CLI 侧先校验参数面，缺参即拒；rrd 侧另有恒拒门兜底）：退出码必须非 0
  # 且点名被拒——空参时 CLI 列全参数面与确认门，静默成功等于假交付。
  if ctl_run ota ota; then
    ctl_fail "⑨-b: ota 竟然被接受（rrd 侧应恒拒）：$(printf %s "$CTL_OUT" | head -2)"
  fi
  printf %s "$CTL_OUT" | grep -q "在线升级参数" || ctl_fail "⑨-b: ota 拒绝未点名被拒：$(printf %s "$CTL_OUT" | head -2)"
  echo "  PASS ota 拒绝路径"
  # reboot 缺省拒（批1201）：这是全 CLI 面**最高危**的写命令，双重门（cfg(linux) 且
  # env RR3_REBOOT_OK=1）的"缺省恒拒"此前只有单测，没有一次在真 deb 装机面 + 真套接字
  # 上验过。容器里 rrd 由本步手工拉起（不带 RR3_REBOOT_OK），所以这一问必然被拒；
  # 拒得不对（真重启 / 静默成功）就是最高危的假交付。
  # 判据三件：退出码非 0；文案点名"未解锁"与解锁开关名（读的人不用翻代码）；
  # rrd 日志必须有拒绝留痕——"有人敲过 reboot"本身是运维要看的事件。
  if ctl_run reboot reboot; then
    ctl_fail "⑨-b: reboot 竟被接受（缺省应恒拒；容器 rrd 未注入 RR3_REBOOT_OK）"
  fi
  printf %s "$CTL_OUT" | grep -q "未解锁" \
    || ctl_fail "⑨-b: reboot 拒绝未点名解锁面：$(printf %s "$CTL_OUT" | head -2)"
  printf %s "$CTL_OUT" | grep -q "RR3_REBOOT_OK" \
    || ctl_fail "⑨-b: reboot 拒绝未点名解锁开关：$(printf %s "$CTL_OUT" | head -2)"
  grep -q "ctl.reboot 被拒" /tmp/rrd-smoke.log \
    || ctl_fail "⑨-b: reboot 被拒但 rrd 日志无留痕（尝试事件不可回溯）：$(tail -3 /tmp/rrd-smoke.log | tr "\n" " ")"
  echo "  PASS reboot 缺省拒（点名双重门 + 日志留痕）"
  # 审计尾 CLI（S37）：上一步 reboot 被拒已落 audit.jsonl；这里在真装机面读回并核对
  # 方法名与失败标记，证明审计写→读闭环而非只有落盘文件。
  ctl_run audit logs --audit \
    || ctl_fail "⑨-b: logs --audit 读取失败（rc=${CTL_RC}）：$(printf %s "$CTL_OUT" | head -3)"
  printf %s "$CTL_OUT" | grep -q "最近 200 条审计" \
    || ctl_fail "⑨-b: logs --audit 未标审计尾来源：$(printf %s "$CTL_OUT" | head -2)"
  printf %s "$CTL_OUT" | grep -q '"method":"rr3.ctl.reboot"' \
    || ctl_fail "⑨-b: 审计尾缺 reboot 拒绝记录：$(printf %s "$CTL_OUT" | head -3)"
  printf %s "$CTL_OUT" | grep -q '"ok":false' \
    || ctl_fail "⑨-b: 审计尾 reboot 拒绝未标 ok=false"
  echo "  PASS logs --audit 审计尾闭环"
  # 诊断包导出（S41-2c）：在真 deb 装机面 + 真套接字上走一遍全链——六路 ctl 读口 +
  # per-unit 日志聚合 + 脱敏 + 原子落盘 + manifest sha256；文件缺件/未脱敏/目录覆盖
  # 都要能当场抓住。容器里只验结构与退出码，脱敏正反例由 rr3-ctl 单测钉死。
  rm -rf /tmp/rr3-diag-bundle
  printf 'probe token=supersecret123 sk-abcdef123456\n' > "$SOCK.log/rr3-diagtest.log"
  ctl_run diag diag --out /tmp/rr3-diag-bundle \
    || ctl_fail "⑨-b: diag 导出失败（rc=${CTL_RC}）：$(printf %s "$CTL_OUT" | head -3)"
  printf %s "$CTL_OUT" | grep -q "诊断包已导出" \
    || ctl_fail "⑨-b: diag 未报导出成功：$(printf %s "$CTL_OUT" | head -2)"
  for f in manifest.json status.json health.json counters.json contracts.json wiring.json logs.json unit_logs.json selftest.json audit.json; do
    [ -f "/tmp/rr3-diag-bundle/$f" ] || ctl_fail "⑨-b: diag 缺 ${f}"
  done
  grep -q '"schema_version": 1' /tmp/rr3-diag-bundle/manifest.json \
    || ctl_fail "⑨-b: diag manifest 缺 schema_version=1"
  grep -q '"sha256"' /tmp/rr3-diag-bundle/manifest.json \
    || ctl_fail "⑨-b: diag manifest 缺 sha256"
  grep -q '"lines"' /tmp/rr3-diag-bundle/logs.json \
    || ctl_fail "⑨-b: diag logs.json 缺 lines"
  grep -q 'token=\*\*\*' /tmp/rr3-diag-bundle/unit_logs.json \
    || ctl_fail "⑨-b: diag unit_logs 未脱敏 token"
  if grep -qE 'supersecret123|sk-abcdef123456' /tmp/rr3-diag-bundle/unit_logs.json; then
    ctl_fail "⑨-b: diag unit_logs 泄漏原始密钥"
  fi
  rm -f "$SOCK.log/rr3-diagtest.log"
  echo "  PASS diag 诊断包导出（10 件含 manifest + 脱敏）"

  # 读面时延汇总（批1176/1177）：**所有**读面（ctl_hit 七条 + 判据账两条 + counters +
  # ota 拒路）的最大值单独一行，发版回执可直接引用；值落到注解面（job 日志匿名 403）。
  echo "timing read_max_ms=${READ_MAX_MS} read_max_cmd=${READ_MAX_CMD:-none}"

  echo "== ⑨-c 读面契约：表格里不得出现缺字段占位 ?（rrd 应答 ↔ CLI 读面的类型漂移探测器）=="
  # 为什么用 ?：CLI 的 cell/cell_bool 把"缺字段或类型不符"统一渲染成 ?（与数字口径
  # 同一条），所以 ? 是**契约漂移**的机器特征——批1164 的 wiring 全 ? 就是 rrd 发三态
  # 字符串、CLI 按布尔读。发行版档是全字段装配，读面不该有任何 ?；出现即点名到行。
  # 只扫五个结构化读面（logs 是原始日志文本，? 可能是日志正文，不算）。
  for f in status health wiring contracts counters; do
    [ -f "/tmp/ctl-${f}.out" ] || ctl_fail "⑨-c: 缺 ${f} 的现场输出（前一段没跑？）"
    # 无命中是**正常**（grep 退 1），必须 `|| true` 兜住：`set -e` 下这一句会让整步
    # 在"没有占位符"时反而红（批1166 四跑实证——探测器自己先坏了，延迟了真信号）。
    bad=$(grep -nE "(^|[[:space:]])\?([[:space:]]|$)" "/tmp/ctl-${f}.out" | head -3 | tr "\n" " " || true)
    if [ -n "$bad" ]; then
      # 命中行自己进注解（job 日志匿名 403，tail 注解只带末段——不把现场写进消息，
      # 下一轮还得靠猜是哪一列）。
      ctl_fail "⑨-c: ${f} 出现缺字段占位 ?（${bad:0:600}）"
    fi
  done
  echo "  PASS 五个结构化读面无占位符"

  # 契约漂移负例（⑨-c2）按判据面拆出（批1214）：本片段到 353 行，漂移探针要造病
  # 再复原，与"只读不装"的读面是两种动作——单成一篇，本片段仍只管读与判。
  . ci/platform/distro-smoke-drift.sh

  # 活进程查找（按 comm 精确匹配，**跳过僵尸**）。为什么要跳僵尸（批1190 实证）：
  # 已经被杀、等父进程收尸的进程在 /proc 里 comm 仍是 rr3-<名>，对它 `kill -KILL`
  # 是空操作——判据会把"这一拍根本没崩"记成一次崩溃，于是 6 拍只出 2 个重启计划，
  # 上限永远到不了、红得还像是产品缺陷。/proc/<pid>/stat 第三列 `Z` 即僵尸态。
  live_pid() { # <comm>
    local p st
    for p in /proc/[0-9]*; do
      st=$(sed -n "s/^[^)]*) \(.\).*/\1/p" "$p/stat" 2>/dev/null || true)
      [ "$st" = "Z" ] && continue
      if [ "$(cat "$p/comm" 2>/dev/null || true)" = "$1" ]; then
        printf "%s\n" "${p#/proc/}"
        return 0
      fi
    done
    return 1
  }

  echo "== ⑨-d 自愈面：kill 一个真模块，监督环必须把它拉回（批1187）=="
  # 为什么在这里：模块崩溃后是否被监督环拉回，此前只有 rrd 的 e2e 夹具（合成子进程）
  # 与 sim-chain 的仿真对端验过——**真实六模块在 deb 装机后的组合**从没跑过这条路径。
  # 现场最常见的可用性故障正是"某个模块挂了但整机看着正常"，而它能不能自愈决定了
  # 用户要不要断电重启。判据三层：进程真的死了（不是没杀到）→ 监督环重新 spawn
  # （日志 spawn 行计数增长）→ status 回到 running 且其余模块不受牵连、无新拒绝。
  # 模块集的真值取仓内（MODS），"能自愈"的那一件由**策略数据**选（模块档
  # `restart_policy = "always"`），不按清单顺序假定——策略改了这条判据跟着走，
  # 不会因为"第一个模块恰好改成 never"而误红。进程按 /proc/<pid>/comm 精确匹配
  # （容器不一定有 pgrep）。
  # 判果用 grep 锚 status 表格行（NAME/TASK/PHASE 三列，phase 在行尾；不引 awk——
  # 本段整体处在单引号容器脚本里，awk 的单引号会截断外层串，批1187 首版即被 ⑬ 抓住）。
  sup_mod=""
  for m in $MODS; do
    grep -qE "^restart_policy[[:space:]]*=[[:space:]]*\"always\"" "rock3-modules/rr3-$m/module.toml" || continue
    sup_mod=$m
    break
  done
  [ -n "$sup_mod" ] || ctl_fail "⑨-d: 无 restart_policy=always 的模块（自愈例无从构造）"
  # 口径差（批1187 首跑实证）：`MODS` 是裸名（act / brain / …），status 的 NAME 列是
  # `rr3-<名>`；按裸名锚行恒不命中，于是 spawn 已长到 2 行、判据仍报"未回来"。
  sup_name="rr3-${sup_mod}"
  sup_before=$(grep -c "spawn ${sup_name} pid=" /tmp/rrd-smoke.log || true)
  sup_pid=$(live_pid "$sup_name" || true)
  [ -n "$sup_pid" ] || ctl_fail "⑨-d: 取不到 ${sup_name} 的活进程（自愈例前件不成立）"
  t0=$(date +%s%3N)
  kill -KILL "$sup_pid" || ctl_fail "⑨-d: kill -KILL ${sup_name}（pid=${sup_pid}）失败"
  RESTART_MS=""
  for _ in $(seq 1 60); do
    sup_now=$(grep -c "spawn ${sup_name} pid=" /tmp/rrd-smoke.log || true)
    if [ "$sup_now" -gt "$sup_before" ] \
      && /usr/bin/rr3-ctl --bus-path "$SOCK" status 2>/dev/null \
        | grep -qE "^${sup_name}[[:space:]].*[[:space:]]running([[:space:]]|$)"; then
      RESTART_MS=$(( $(date +%s%3N) - t0 ))
      break
    fi
    sleep 0.25
  done
  # 上限 15s：实测重启远快于此（退避首档 + 重新注册）；只拦"根本没拉回"这一种。
  RESTART_CEIL_MS=15000
  [ -n "$RESTART_MS" ] \
    || ctl_fail "⑨-d: kill 后 15s 内未回到 running（spawn 行 ${sup_before}→$(grep -c "spawn ${sup_name} pid=" /tmp/rrd-smoke.log || true)；status 里的模块行：$(/usr/bin/rr3-ctl --bus-path "$SOCK" status 2>/dev/null | grep "^rr3-" | tr "\n" " " | cut -c1-300)）"
  echo "timing supervise_restart_ms=${RESTART_MS} ceiling=${RESTART_CEIL_MS}"
  [ "$RESTART_MS" -le "$RESTART_CEIL_MS" ] \
    || ctl_fail "⑨-d: 监督环拉回 ${RESTART_MS}ms 超过上限 ${RESTART_CEIL_MS}ms（自愈退避退化）"
  # 自愈不得牵连别人：六模块仍全 running，且这条路径不许出现"拒绝"（拒绝 = 重启后
  # 注册/槽位对不上，属于"拉回来了但不可用"，与没拉回同罪）。
  STATUS_OUT=$(/usr/bin/rr3-ctl --bus-path "$SOCK" status) \
    || ctl_fail "⑨-d: 自愈后 status 读取失败"
  for m in $MODS; do
    grep -qE "^rr3-${m}[[:space:]].*[[:space:]]running([[:space:]]|$)" <<<"$STATUS_OUT" \
      || ctl_fail "⑨-d: 自愈后 rr3-${m} 未 running：$(echo "$STATUS_OUT" | head -8)"
  done
  if grep -q "拒绝" /tmp/rrd-smoke.log; then
    ctl_fail "⑨-d: 自愈路径出现「拒绝」（模块回来了但不可用）：$(grep "拒绝" /tmp/rrd-smoke.log | tail -2 | tr "\n" " ")"
  fi
  # 反向自证（批1191）：健康态的 EXHAUSTED 必须是 no——否则"到上限会标 yes"的正例
  # 可能只是渲染器写死，判据等于没判。两向都验，列才有意义。
  heal_row=$(/usr/bin/rr3-ctl --bus-path "$SOCK" health 2>/dev/null | grep -E "^${sup_name}[[:space:]]" | head -1)
  [ -n "$heal_row" ] || ctl_fail "⑨-d: health 表里没有 ${sup_name} 的行（EXHAUSTED 列无从核对）"
  case "$heal_row" in
  *yes*) ctl_fail "⑨-d: 健康态 health 却标 EXHAUSTED=yes（列不可信）：$(echo "$heal_row" | cut -c1-200)" ;;
  esac
  echo "  PASS 监督环拉回 rr3-${sup_mod}（${RESTART_MS}ms），六模块全 running，EXHAUSTED=no"

  echo "== ⑨-e 崩溃循环上限：连续崩到上限后必须停止自动拉起（防 fork 风暴）=="
  # 为什么是安全项：模块反复崩溃时监督环若**不设上限**，退避表会把拉起变成持续
  # fork——板子上出现"崩—拉—崩"的长期抖动，日志被刷爆、执行器反复初始化。
  # 判据链：连崩到 `RR3_RESTART_FAILURE_CAP` 次 → 日志必须出现统一的「停止重启」
  # 文案（含次数与上限）→ 之后 3s 内 spawn 计数不再增长（真的没再拉）。
  # 退避用生产缺省（1000ms × 1/2/4/8）：**不改部署策略**，只让判据等够它。
  # 连击是**跨轮累计**的（⑨-d 那次崩也算在 streak 里），所以不预设"再崩几次"——
  # 一拍一拍崩，直到出现上限文案为止；不按固定次数写死（首版按 5 次写死，会在
  # 第 4 拍就因模块不再回拉而误报）。
  crash_name=$sup_name
  crash_before=$(grep -c "spawn ${crash_name} pid=" /tmp/rrd-smoke.log || true)
  crash_cap=""
  crash_kills=0
  for i in $(seq 1 6); do
    crash_pid=""
    for _ in $(seq 1 100); do
      if grep -q "停止重启 ${crash_name}：连续崩溃" /tmp/rrd-smoke.log; then
        crash_cap=1
        break
      fi
      crash_pid=$(live_pid "$crash_name" || true)
      [ -n "$crash_pid" ] && break
      sleep 0.25
    done
    [ -n "$crash_cap" ] && break
    [ -n "$crash_pid" ] \
      || ctl_fail "⑨-e: 第 ${i} 拍既没等到回拉也没等到上限文案（判据前件不成立）：$(grep -oE "计划第 [0-9]+ 次|attempt=[0-9]+" /tmp/rrd-smoke.log | tail -8 | tr "\n" " ")"
    kill -KILL "$crash_pid" || ctl_fail "⑨-e: 第 ${i} 次 kill -KILL ${crash_name} 失败"
    crash_kills=$((crash_kills + 1))
  done
  [ -n "$crash_cap" ] \
    || ctl_fail "⑨-e: 连崩 ${crash_kills} 次后未出现「停止重启」（崩溃循环未被抑制，会持续 fork）；崩溃账：$(grep -oE "计划第 [0-9]+ 次|attempt=[0-9]+" /tmp/rrd-smoke.log | tail -8 | tr "\n" " ")"
  crash_n1=$(grep -c "spawn ${crash_name} pid=" /tmp/rrd-smoke.log || true)
  sleep 3
  crash_n2=$(grep -c "spawn ${crash_name} pid=" /tmp/rrd-smoke.log || true)
  [ "$crash_n1" = "$crash_n2" ] \
    || ctl_fail "⑨-e: 达上限后仍被拉起（spawn ${crash_n1}→${crash_n2}，上限文案与行为不一致）"
  # 运维可见面（批1191）：上限一旦生效，`rr3-ctl health` 的 EXHAUSTED 列必须是 yes。
  # 只判日志等于"rrd 知道了但现场看不到"——现场只有 rr3-ctl 一条读口，看得见才叫可归因。
  crash_health=$(/usr/bin/rr3-ctl --bus-path "$SOCK" health 2>&1) \
    || ctl_fail "⑨-e: 上限后 health 读取失败：$(echo "$crash_health" | head -3)"
  crash_row=$(echo "$crash_health" | grep -E "^${crash_name}[[:space:]]" | head -1)
  [ -n "$crash_row" ] \
    || ctl_fail "⑨-e: health 表里没有 ${crash_name} 的行（运维读不到它的终态）：$(echo "$crash_health" | head -4 | tr "\n" " ")"
  case "$crash_row" in
  *yes*) : ;;
  *) ctl_fail "⑨-e: health 未把 ${crash_name} 标成 EXHAUSTED（现场看不出为什么不再拉起）：$(echo "$crash_row" | cut -c1-200)" ;;
  esac
  # 欠账三格的反向取证（批1213）：健康态 `sup_alive = 模块数` 分不清"真在数"与"写死常量"。
  # 耗尽态必须少一格（该模块已无活进程、也不再排队重试）——两态合起来才证明这三格是
  # 真值而不是渲染出来的漂亮数字。
  crash_status=$(/usr/bin/rr3-ctl --bus-path "$SOCK" status 2>&1) \
    || ctl_fail "⑨-e: 上限后 status 读取失败：$(echo "$crash_status" | head -3)"
  printf %s "$crash_status" | grep -q "sup_alive = $((MODN - 1))" \
    || ctl_fail "⑨-e: 耗尽态 sup_alive 不是 $((MODN - 1))（欠账三格与实际不符）：$(printf %s "$crash_status" | grep "sup_" | tr "\n" " ")"
  printf %s "$crash_status" | grep -q "sup_due = 0" \
    || ctl_fail "⑨-e: 耗尽态 sup_due 非 0（上限生效后不该再排队重试）：$(printf %s "$crash_status" | grep "sup_" | tr "\n" " ")"
  echo "timing crashloop_kills=${crash_kills} crashloop_spawns=$((crash_n2 - crash_before)) ceiling_extra_spawns=0"
  echo "  PASS 崩溃循环到上限即停（本段崩 ${crash_kills} 次），3s 内 spawn 无新增，health 标 EXHAUSTED，sup_alive=$((MODN - 1))"

  echo "== ⑨-f 停机面：rrd 退出后不得留下孤儿模块（下一次启动会叠成两套执行器）=="
  # 为什么是安全项而不是整洁项：模块是 rrd 的子进程，rrd 一死它们就是孤儿。若某个
  # 模块不自行退出，`systemctl restart rrd` 之后同一块板上就会有**两个 rr3-act**
  # 同时驱动舵机/继电器——这是执行器双写的直接来源，比"多了个进程"严重得多。
  # 判据：rrd 收到 TERM 后 10s 内退出；其后 10s 内 /proc 里不得再有 `rr3-*` 进程。
  t0=$(date +%s%3N)
  kill -TERM "$RRDPID" 2>/dev/null || ctl_fail "⑨-f: 向 rrd（pid=${RRDPID}）发 TERM 失败"
  for _ in $(seq 1 40); do
    kill -0 "$RRDPID" 2>/dev/null || break
    sleep 0.25
  done
  kill -0 "$RRDPID" 2>/dev/null \
    && ctl_fail "⑨-f: rrd 收到 TERM 后 10s 未退出（停机无响应，systemd 只能 SIGKILL）"
  left=""
  for _ in $(seq 1 40); do
    left=""
    for m in $MODS; do
      p=$(live_pid "rr3-${m}" || true)
      [ -n "$p" ] && left="${left} ${p}"
    done
    [ -z "$left" ] && break
    sleep 0.25
  done
  [ -z "$left" ] \
    || ctl_fail "⑨-f: rrd 退出 10s 后仍有模块进程存活（pid${left}）——重启会与新模块叠成两套执行器"
  echo "timing stop_orphans_ms=$(( $(date +%s%3N) - t0 )) ceiling=20000"
  echo "  PASS rrd TERM 后退出且无孤儿模块"
