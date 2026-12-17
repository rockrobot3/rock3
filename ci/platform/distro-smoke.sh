#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# distro-smoke —— 发行版快路轨冒烟（0.0.2 T5 / D8，ADR-0013 裁定 5 首证）。
#
# 单步容器（rust:bookworm，glibc 自洽）内完成：构建 → 打包器单测 → 组装注入产物 →
# rr3-pack 出 deb → dpkg -i → rrd 装配单正门冒烟（六 Rust 模块 spawn——0.0.8 批N32
# 件四起 brain 也是 Rust，随 deb 装机进 boot 队列，distro.toml 四格绑定兑现）。
# 容器无 RK3566 硬件面：装机 distro.toml 的部署真值 hal_backend=linux 在容器内
# 不可兑现（P0-3 起 supervisor 按装配单注入子进程），⑥ 前把装机副本变换为
# sim（与 rock3-tools/sim/rr3-sim::assemble 沙箱变换同一语义——仓源装配单零改，只改装机副本）。
# macOS 本机无法真装 deb（0.0.2 方案 P1）——打包器装配单测本机跑，真装只认这里（远端回执才算数）。
#
# 仅 CI 调用（需 docker）；本地想单跑装配逻辑用 rr3-pack --stage-only。
set -euo pipefail

cd "$(dirname "$0")/../.." # 仓根

IMAGE="rust:bookworm"
# 时延数字要能被人看到（批199）：job 日志匿名读不到，注解/step summary 是公开面。
# 读数**不再经挂载文件回传**（批1178 aarch64 实证）：宿主临时文件 bind 进容器后，
# 容器侧 `>> 挂载点` 在目标架构宿主上失败，而 ERR trap 只能回显 echo 原文——看不出
# 是"挂载点不是文件"还是"只读"。改成容器把 `timing …` 打到 stdout、宿主用 tee 收
# 一份再从里面取：机制与宿主架构无关，少一个可失败面。
LOG=$(mktemp "${TMPDIR:-/tmp}/rr3-distro-log.XXXXXX")
trap 'rm -f "$LOG"' EXIT
# 镜像先显式拉一次（批1168/1170）：docker run 的隐式拉取失败只剩一句 exit code，把
# "docker.io 限流/鉴权/网络"这类外部原因与脚本缺陷混在一起（2026-12-17 实证：三线同时
# 红在 `auth.docker.io/token: 429` 与 `authentication required`，注解里只有 setup 步骤
# 名）。显式拉取把"镜像不可得"单独点名；再做**有界重试**（3 次，5/15s 退避）——
# docker.io 的瞬时拒绝用重试跨过，真缺镜像/真写错名仍会红，不掩盖缺陷。
pull_try=0
while :; do
  pull_out=$(docker pull -q "$IMAGE" 2>&1) && break
  pull_try=$((pull_try + 1))
  [ "$pull_try" -lt 3 ] || break
  case "$pull_try" in
  1) sleep 5 ;;
  *) sleep 15 ;;
  esac
done
if [ "$pull_try" -ge 3 ]; then
  echo "::error title=distro-smoke-image::镜像拉取失败（${IMAGE}，已试 ${pull_try} 次）：$(printf %s "$pull_out" | tail -2 | tr "\n" " " | cut -c1-500)"
  case "$pull_out" in
  *429* | *"Too Many Requests"* | *"authentication required"*)
    echo "::notice title=distro-smoke-image::docker.io 侧拒绝（限流/鉴权）：外部原因，与本仓改动无关，稍后复跑即可"
    ;;
  esac
  exit 1
fi
docker run --rm -v "$(pwd)":/work -w /work "$IMAGE" bash -euo pipefail -c '
  # 产物统一落 /tmp：容器以 root 跑，不往挂载的仓里写 target/（避免本地残根属主文件）
  export CARGO_TARGET_DIR=/tmp/rr3-target
  REL=$CARGO_TARGET_DIR/release
  # 模块清单取仓内真值（不存在/ls 打空即失败），不再在脚本里抄六件名字。
  . ci/lib/runtime-members.sh
  # 注入载荷装配单点（批1026；两轨同源约定 rr3-modules/<name>/{bin,manifest.toml}）。
  . ci/lib/payload-assembly.sh
  MODS=$(rr3_modules .)
  MODN=$(printf "%s\n" "$MODS" | wc -l | tr -d " ")
  # 意外退出必须带现场（批1166 三跑教训）：job 日志匿名不可读，注解只压"匹配行"，
  # 尾部 FAIL 会被前面 "0 failed" 这类噪声行挤掉。ERR trap 把失败行号与原命令直接
  # 写成注解（workflow command 由 runner 从容器 stdout 解析），不再靠 tail 猜。
  # 注：本段在外层单引号串内——trap 用"函数名"注册，动作体里才展开 ${BASH_LINENO[0]}
  # 与 ${BASH_COMMAND}（在双引号里写会变成注册时展开，行号是 trap 自身）。
  rr3_abort() { echo "::error title=distro-smoke-abort::第 ${BASH_LINENO[0]} 行退出：${BASH_COMMAND}"; }
  trap rr3_abort ERR

  echo "== ① 构建：rock3-base/runtime 工作区 + 全模块（${MODN}）+ rr3-ctl + rr3-ota-ctl + rr3-pack =="
  cargo build -q --locked --release --manifest-path rock3-base/runtime/Cargo.toml -p rrd
  for m in $MODS; do
    cargo build -q --locked --release --manifest-path "rock3-modules/rr3-$m/Cargo.toml"
  done
  cargo build -q --locked --release --manifest-path rock3-tools/cli/rr3-ctl/Cargo.toml
  cargo build -q --locked --release --manifest-path rock3-base/ota/rr3-ota-ctl/Cargo.toml
  cargo build -q --locked --release --manifest-path rock3-tools/cli/rr3-pack/Cargo.toml

  echo "== ② 打包器单测（D8 判据：打包脚本单测）=="
  cargo test -q --locked --manifest-path rock3-tools/cli/rr3-pack/Cargo.toml

  echo "== ③ 组装注入产物（两轨同源约定：rr3-modules/<name>/{bin,manifest.toml}）=="
  PAY=/tmp/rr3-payload
  rr3_payload_assemble "$PAY" "$REL" "$MODS"

  echo "== ④ rr3-pack 出 deb 并安装 =="
  ARCH=$(dpkg --print-architecture)
  VER="${RR3_DEB_VERSION:-$(cat VERSION)}"
  export RR3_DEB_VERSION="$VER"
  /tmp/rr3-target/release/rr3-pack \
    --payload "$PAY" --repo /work --arch "$ARCH" \
    --out "/tmp/rockrobot3_${VER}_${ARCH}.deb"
  dpkg -i "/tmp/rockrobot3_${VER}_${ARCH}.deb"

  echo "== ⑤ 装机位断言（rrd.service 同一组路径；点名式——败即报缺席路径与装机实况，不再裸退）=="
  # 点名断言 helper：失败打印缺席路径 + 父目录 ls + deb 清单/校验比对（装机里到底
  # 有没有）。断言集与断言语义不变——只把"哪条败了、为什么"从猜变成报。
  must_file() {
    test -f "$1" && return 0
    echo "FAIL ⑤: 缺普通文件 $1"
    ls -la "$(dirname "$1")" 2>&1 || true
    echo "--- dpkg -L 同名项（deb 数据包清单）---"
    dpkg -L rockrobot3 2>/dev/null | grep -F "$(basename "$1")" || echo "  （清单无 $(basename "$1")——deb 未含此路径）"
    echo "--- dpkg -V 校验（仅异常项）---"
    dpkg -V rockrobot3 2>&1 || true
    exit 1
  }
  must_exec() {
    test -x "$1" && return 0
    if test -e "$1"; then echo "FAIL ⑤: $1 存在但无可执行位"; ls -la "$1"; else echo "FAIL ⑤: 缺可执行 $1"; ls -la "$(dirname "$1")" 2>&1 || true; fi
    echo "--- dpkg -L 同名项（deb 数据包清单）---"
    dpkg -L rockrobot3 2>/dev/null | grep -F "$(basename "$1")" || echo "  （清单无 $(basename "$1")——deb 未含此路径）"
    exit 1
  }
  must_dir() {
    test -d "$1" && return 0
    echo "FAIL ⑤: 缺目录 $1"
    ls -la "$(dirname "$1")" 2>&1 || true
    exit 1
  }
  must_grep() {
    grep -qF "$1" "$2" && return 0
    echo "FAIL ⑤: $2 不含 [$1]（文件实况如下）"
    cat "$2" 2>&1 || true
    exit 1
  }
  must_exec /usr/bin/rrd
  must_exec /usr/bin/rr3-ctl
  must_exec /usr/bin/rr3-ota-ctl
  must_file /usr/lib/systemd/system/rrd.service
  must_dir /var/lib/rockrobot3 # postinst 建目录（RR3_DATA_DIR，0.0.6 批E-R3）
  # 注：本文件 ⑤-⑧ 整体在 docker bash -c 单引号串内，注释/文案禁用 ASCII 撇号
  # （撇号曾把 -c 串提前闭合，L93 起溢出到宿主执行——run#1-5 五连败根因）
  must_file /usr/lib/rockrobot3/profiles/variants/distro.toml
  must_file /usr/lib/rockrobot3/contracts/messaging/topics.toml
  must_file /usr/lib/rockrobot3/contracts/capability/slots.toml
  must_file /usr/lib/rockrobot3/contracts/capability/roles.toml
  must_file /usr/lib/rockrobot3/contracts/capability/devices.toml
  # 平台事实表（装载必需件，缺即拒 boot——块-15：此前装机断言看不见它缺席的洞）。
  # 册位随装配单 [platform].chip 选册（distro→rk3566）；清单真值 = rrd
  # rr3_runtime_truth_set（基-25），本断言集与 rr3-pack 打包面同单对账。
  must_file /usr/lib/rockrobot3/hardware/soc/rk3566.toml
  must_file /usr/lib/rockrobot3/hardware/machines/distro.toml
  for m in $MODS; do
    must_exec "/usr/lib/rockrobot3/modules/rr3-$m/rr3-$m"
    must_file "/usr/lib/rockrobot3/modules/rr3-$m/module.toml"
    must_file "/usr/lib/rockrobot3/modules/rr3-$m/config.toml"
  done
  must_grep "/usr/lib/rockrobot3/modules/rr3-act/rr3-act" \
    /usr/lib/rockrobot3/modules/rr3-act/module.toml # entry 已装机绝对化

  echo "== ⑥ 装机装配单 sim 变换（部署真值零改；容器无 RK3566 硬件面，见文件头）=="
  must_grep "hal_backend = \"linux\"" /usr/lib/rockrobot3/profiles/variants/distro.toml # 变换前在位
  sed -i "s/^hal_backend = \"linux\"/hal_backend = \"sim\"/" /usr/lib/rockrobot3/profiles/variants/distro.toml
  must_grep "hal_backend = \"sim\"" /usr/lib/rockrobot3/profiles/variants/distro.toml # 变换后生效

  echo "== ⑦ rrd 装配单正门冒烟（参数与 rrd.service 的 ExecStart 一致，仅套接字换测试位；RR3_DATA_DIR 同 unit Environment）=="
  SOCK=/tmp/smoke-ipc.sock
  # RR3_BRAIN_CLOUD=mock：brain 云端压成确定性行为（不发网络，与 rock3-tools/sim/rr3-sim 演练同一纪律）
  # RR3_PROBE=sim：容器是 linux 目标但**没有硬件面**——缺省探测会走五面真值探测
  # （sysfs PWM/GPIO、I2C/SPI 节点、ALSA 卡），于是 act.servo/act.led/act.relay、
  # ui.face、power.charger、audio.* 八格恒判缺，三个模块被"缺格"拒起、⑥ 的六
  # spawn 断言必红。探测档与 hal_backend 同为显式部署数据：容器无硬件可探，
  # 显式置 sim（probe.rs 文件头：sim 档只在 test 面与显式 env 里用）。
  # 流畅度基线（2026-11-27 批184）：boot 就绪此前只有 30s 等待上限，慢到 25s 也算绿。
  # 现在记下六模块 spawn 齐的时刻并按保守上限判红；数字每次打印，供发版回执对表。
  START_MS=$(date +%s%3N)
  RR3_DATA_DIR=/var/lib/rockrobot3 RR3_BRAIN_CLOUD=mock RR3_PROBE=sim /usr/bin/rrd --socket "$SOCK" \
    --contracts /usr/lib/rockrobot3/contracts \
    --profile /usr/lib/rockrobot3/profiles/variants/distro.toml >/tmp/rrd-smoke.log 2>&1 &
  RRDPID=$!
  trap "kill $RRDPID 2>/dev/null || true" EXIT

  echo "== ⑧ 冒烟断言：全模块 spawn（${MODN}，含 Rust brain）+ 0 拒 boot + 0 denied =="
  ok=""
  READY_MS=""
  for _ in $(seq 1 30); do
    n=0
    for m in $MODS; do
      grep -q "spawn rr3-$m pid=" /tmp/rrd-smoke.log && n=$((n + 1))
    done
    if [ "$n" -eq "$MODN" ]; then
      READY_MS=$(( $(date +%s%3N) - START_MS ))
      ok=1
      break
    fi
    sleep 1
  done
  if [ -z "$ok" ]; then
    echo "--- rrd 日志（spawn 不齐）---"
    cat /tmp/rrd-smoke.log
    exit 1
  fi
  # 批259 校准：首拍实测 boot_spawn6_ms=1010（job 140710054135 注解），取约 10 倍
  # 余量；旧值 20000 是"取不到数"前的保守值，只拦病态回归不拦正常抖动。
  BOOT_CEIL_MS=10000
  # 键名 boot_spawn6_ms 是公开面稳定键（历史回执与 status 敞口 29 引用），语义 =
  # 全模块 spawn 齐；模块数变化不影响键名，数值随 MODN 判据一起走。
  echo "timing boot_spawn6_ms=${READY_MS} ceiling=${BOOT_CEIL_MS}"
  if [ "$READY_MS" -gt "$BOOT_CEIL_MS" ]; then
    echo "FAIL ⑧: boot 就绪 ${READY_MS}ms 超过上限 ${BOOT_CEIL_MS}ms（流畅度回归）"
    cat /tmp/rrd-smoke.log
    exit 1
  fi
  # 投递摘要行（批207）：规模与用时一条看全——缺它说明 boot 没走到 accept 边界。
  grep -q "boot 队列已投递: 已投递=${MODN} " /tmp/rrd-smoke.log || {
    echo "--- rrd 日志（缺投递摘要行）---"
    cat /tmp/rrd-smoke.log
    exit 1
  }
  if grep -q "拒绝 boot" /tmp/rrd-smoke.log; then
    echo "--- rrd 日志（出现 拒绝 boot）---"
    cat /tmp/rrd-smoke.log
    exit 1
  fi
  T0_MS=$(date +%s%3N)
  STATUS_OUT=$(/usr/bin/rr3-ctl --bus-path "$SOCK" status)
  RTT_MS=$(( $(date +%s%3N) - T0_MS ))
  echo "$STATUS_OUT" | grep -q "denied_publish = 0"
  # 批259 校准：实测 status_rtt_ms=2（同拍注解），1000ms 只拦总线卡顿/守护假死。
  STATUS_CEIL_MS=1000
  echo "timing status_rtt_ms=${RTT_MS} ceiling=${STATUS_CEIL_MS}"
  if [ "$RTT_MS" -gt "$STATUS_CEIL_MS" ]; then
    echo "FAIL ⑧: status 往返 ${RTT_MS}ms 超过上限 ${STATUS_CEIL_MS}ms（总线/守护卡顿）"
    exit 1
  fi

  echo "== ⑨ counters 回写断言（0.0.6 批E-R3：持久化启用 + boots 落盘）=="
  grep -q "counters 持久化已启用: /var/lib/rockrobot3/counters.json（boots 自增已回写）" /tmp/rrd-smoke.log
  test -f /var/lib/rockrobot3/counters.json
  grep -q "\"boots\"" /var/lib/rockrobot3/counters.json

  echo "== ⑨-b rr3-ctl 子命令现场（七个读口 + 一条拒路；每个读口带时延上限，批1176）=="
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
  ctl_hit health PHASE health
  ctl_hit wiring ROLES wiring
  ctl_hit contracts CONTRACTS contracts
  ctl_hit logs_file "spawn rr3-" logs --file
  ctl_hit logs_unit "rrd spawn rr3-act" logs --unit rr3-act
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
  # ota 拒路（M6 前 rrd 侧恒拒）：退出码必须非 0 且点名被拒——静默成功等于假交付。
  if ctl_run ota ota; then
    ctl_fail "⑨-b: ota 竟然被接受（rrd 侧应恒拒）：$(printf %s "$CTL_OUT" | head -2)"
  fi
  printf %s "$CTL_OUT" | grep -q "被拒" || ctl_fail "⑨-b: ota 拒绝未点名被拒：$(printf %s "$CTL_OUT" | head -2)"
  echo "  PASS ota 拒绝路径"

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

  echo "distro-smoke 绿：deb 装机 → rrd 正门起全模块（${MODN}，sim 面冒烟，部署真值零改），counters 回写落盘，rr3-ctl 读口全现场且无契约占位"
' | tee "$LOG" || exit $?

# timing 回显 + 公开面（无 GITHUB_STEP_SUMMARY 时只回显）：读数是容器打到 stdout 的
# `timing …` 行（tee 收在 $LOG），宿主不猜、也不依赖挂载面。
mapfile -t tl < <(grep -E '^timing ' "$LOG" | sed 's/^timing //')
if [ "${#tl[@]}" -gt 0 ]; then
  echo "== 时延（发版回执可引用）=="
  printf '%s\n' "${tl[@]}"
  # 注解面是唯一**匿名可读**通道（job 日志 403、job summary 需鉴权）：数字不落注解，
  # status 第 29 行"上限贴合实测"就永远缺证据（批258）。与 install-smoke 同通道。
  echo "::notice title=distro-smoke-timing::$(printf '%s ' "${tl[@]}" | cut -c1-900)"
  if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
    {
      echo ""
      echo "### distro-smoke timing"
      echo '```'
      printf '%s\n' "${tl[@]}"
      echo '```'
    } >>"$GITHUB_STEP_SUMMARY"
  fi
fi
