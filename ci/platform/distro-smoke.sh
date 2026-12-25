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
# 本地已有 cargo 缓存时挂入并离线构建：crates.io 抖动不再让 Docker 场景假挂（CI 无缓存则走网络）
CARGO_MOUNT=()
if [ -d "$HOME/.cargo/registry" ]; then
  CARGO_MOUNT=(-v "$HOME/.cargo/registry:/usr/local/cargo/registry" -e CARGO_NET_OFFLINE=true)
  [ -f "$HOME/.cargo/config.toml" ] && \
    CARGO_MOUNT+=(-v "$HOME/.cargo/config.toml:/usr/local/cargo/config.toml:ro")
fi
docker run --rm \
  -e CARGO_NET_RETRY="${CARGO_NET_RETRY:-10}" \
  -e CARGO_HTTP_TIMEOUT="${CARGO_HTTP_TIMEOUT:-120}" \
  "${CARGO_MOUNT[@]}" \
  -v "$(pwd)":/work -w /work "$IMAGE" bash -euo pipefail -c '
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
  cargo build -q --locked --release --manifest-path rock3-tools/cli/rr3-flash/Cargo.toml

  echo "== ② 打包器单测（D8 判据：打包脚本单测）=="
  cargo test -q --locked --manifest-path rock3-tools/cli/rr3-pack/Cargo.toml

  echo "== ③ 组装注入产物（两轨同源约定：rr3-modules/<name>/{bin,manifest.toml}）=="
  PAY=/tmp/rr3-payload
  rr3_payload_assemble "$PAY" "$REL" "$MODS"

  echo "== ③-b 打包器形制拒路（用法错必须退出码 2，且点名写了哪一处）=="
  # 为什么在这里：rr3-pack 是发行版制品的**唯一**出包口，而它的形制面（未知选项 /
  # 出口互斥 / 必给项 / 装配单路径口径）此前只有单测。现场敲错一处就可能把 deb 出到
  # 错位置、或拿错装配单出包——出包器静默接受拼错的参数是最贵的错误（包本身是绿）。
  # 用法错以 2 退出是脚本可分派的契约（1 = 运行期失败），两码混用等于丢掉分派面。
  pack_reject() { # 名称 地标 参数…
    local name=$1 want=$2 rc=0
    shift 2
    pack_out=$(/tmp/rr3-target/release/rr3-pack "$@" 2>&1) || rc=$?
    if [ "$rc" -ne 2 ]; then
      echo "FAIL ③-b: ${name} 退出码应为 2（实得 ${rc}）：${pack_out:0:300}"
      exit 1
    fi
    if ! printf %s "$pack_out" | grep -qF -- "$want"; then
      echo "FAIL ③-b: ${name} 未点名 [${want}]：${pack_out:0:300}"
      exit 1
    fi
    echo "  PASS ${name}"
  }
  pack_reject unknown_opt "未知选项 --bogus" --bogus
  pack_reject out_conflict "--out 与 --install-root 互斥" \
    --payload "$PAY" --repo /work --out /tmp/x.deb --install-root /tmp/xroot
  pack_reject missing_req "--payload/--repo 必给" --out /tmp/x.deb
  # 装配单路径口径：换板只改装配单，所以 --profile 必须是仓根相对路径；给绝对路径
  # 等于把部署真值搬到仓外，打包器必须当场拒（否则 staging 会按错档装配）。
  pack_reject profile_form "须给仓根相对装配单路径" \
    --payload "$PAY" --repo /work --out /tmp/x.deb --profile /etc/passwd
  # 拒路必须**零副作用**：四例都在出包之前退，deb 与目标根都不该被创建。
  for p in /tmp/x.deb /tmp/xroot; do
    if [ -e "$p" ]; then
      echo "FAIL ③-b: 形制拒路留下了产物 ${p}（应为零副作用）"
      exit 1
    fi
  done
  # 计数字进 timing 面（job 日志匿名 403）：注解可回读"这四例真的跑了"，
  # 而不是只看作业绿——绿也可能来自用例被误删。
  echo "timing pack_reject_cases=4"

  echo "== ③-c 工厂镜像供给分区注入（N-16②）=="
  bash ci/platform/prov-image-smoke.sh /tmp/rr3-target/release/rr3-flash

  echo "== ③-d Pi4B 工厂整盘镜像构建（P-13 / S45）=="
  bash ci/platform/pi-image-smoke.sh /tmp/rr3-target/release/rr3-flash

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
  # RR3_NOTE_MS=3000（批1203）：周期摘要（supervisor / watchdog 两条生产循环的
  # "第二段日志"）缺省窗口 10min，冒烟时长内永远落不到——这条路径在流水线里从未
  # 执行过。只在本步收紧窗口（测试专用 env，不改部署真值），窗口值同时进 ⑨-g 判据。
  RR3_DATA_DIR=/var/lib/rockrobot3 RR3_BRAIN_CLOUD=mock RR3_PROBE=sim RR3_NOTE_MS=3000 \
    /usr/bin/rrd --socket "$SOCK" \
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

  echo "== ⑨-g 周期摘要落行（supervisor / watchdog 两条生产循环；批1203）=="
  # 为什么在这里：摘要行是"卡住时唯一的自证面"（跑了多久 / 欠什么 / 谁降级 / 最慢
  # 一拍），但缺省窗口 10min，冒烟时长内落不到——此前这条路径在流水线里零执行。
  # 判据四件：两条循环都真落行；窗口值就是本步注入的 3s；健康态模块计数与清单
  # 同源（up=${MODN}）；健康态三态计数为 0/0（降级与判死都必须是 0，否则摘要会
  # 把"机器已经病了"当稳态印出来）。放在 kill 自愈例之前，避免自愈窗口的瞬态
  # 混进来（那些瞬态归 ⑨-d 判）。
  note_ok=""
  for _ in $(seq 1 24); do
    if grep -q "supervisor 稳态" /tmp/rrd-smoke.log \
      && grep -q "watchdog 稳态" /tmp/rrd-smoke.log; then
      note_ok=1
      break
    fi
    sleep 0.5
  done
  if [ -z "$note_ok" ]; then
    echo "FAIL ⑨-g: 12s 内周期摘要未落行（supervisor / watchdog 至少缺一条）"
    tail -5 /tmp/rrd-smoke.log
    exit 1
  fi
  sup_line=$(grep "supervisor 稳态" /tmp/rrd-smoke.log | tail -1)
  wd_line=$(grep "watchdog 稳态" /tmp/rrd-smoke.log | tail -1)
  for want in "窗口=3s" "up=${MODN} " "degraded=0" "failed=0" "低电=无" "非up=无"; do
    case "$sup_line" in
    *"$want"*) ;;
    *) echo "FAIL ⑨-g: supervisor 摘要缺 [${want}]：${sup_line}"; exit 1 ;;
    esac
  done
  for want in "判死=0" "超时=0"; do
    case "$wd_line" in
    *"$want"*) ;;
    *) echo "FAIL ⑨-g: watchdog 摘要缺 [${want}]（健康态）：${wd_line}"; exit 1 ;;
    esac
  done
  # 摘要行数进 timing 面（job 日志匿名 403）：注解可回读"两条循环真的在按窗口吐行"。
  # 最慢一拍 / 最慢扫描同批读数（批1204）：它们是**循环自身的耗时**（心跳扫描、收尸、
  # 计划推进全在这一拍里），与 status_rtt / read_* 那些**往返**读数不是一回事——
  # 流畅度要分别看"别人问它多快答"和"它自己一拍要多久"。
  # 判据形态（批1205，两拍实测校准）：一拍的总时长**含节拍空等**（实测最慢一拍
  # 200085/200092us，节拍=200ms——差值就是真正的工作耗时），所以判的是**超拍量**
  # （最慢一拍 − 节拍），不是绝对值；否则"空等 200ms"会被当成卡顿，阈值也就失去意义。
  # 上限 50ms：实测超拍量 ≈0.1ms（supervisor）与 0（watchdog，扫描 6-7us），50ms 留
  # 约 500 倍余量——只拦"拍内干了重活"的病态回归，不拦正常抖动（与 read_* 同纪律）。
  sup_worst=$(sed -n "s/.*最慢一拍=\([0-9]*\)us.*/\1/p" <<<"$sup_line")
  wd_worst=$(sed -n "s/.*最慢扫描=\([0-9]*\)us.*/\1/p" <<<"$wd_line")
  sup_beat=$(sed -n "s/.*节拍=\([0-9]*\)ms.*/\1/p" <<<"$sup_line")
  wd_beat=$(sed -n "s/.*节拍=\([0-9]*\)ms.*/\1/p" <<<"$wd_line")
  if [ -z "$sup_worst" ] || [ -z "$wd_worst" ] || [ -z "$sup_beat" ] || [ -z "$wd_beat" ]; then
    echo "FAIL ⑨-g: 摘要行缺最慢一拍/最慢扫描/节拍读数（格式漂移）：${sup_line} | ${wd_line}"
    exit 1
  fi
  sup_over=$(( sup_worst / 1000 - sup_beat ))
  wd_over=$(( wd_worst / 1000 - wd_beat ))
  if [ "$sup_over" -lt 0 ]; then sup_over=0; fi
  if [ "$wd_over" -lt 0 ]; then wd_over=0; fi
  LOOP_OVER_CEIL_MS=50
  for pair in "supervisor:${sup_over}" "watchdog:${wd_over}"; do
    loop=${pair%%:*}
    over=${pair##*:}
    if [ "$over" -gt "$LOOP_OVER_CEIL_MS" ]; then
      echo "FAIL ⑨-g: ${loop} 超拍量 ${over}ms 超过上限 ${LOOP_OVER_CEIL_MS}ms（拍内干了重活，循环流畅度回归）"
      exit 1
    fi
  done
  echo "timing note_rows=$(grep -c "supervisor 稳态" /tmp/rrd-smoke.log) wd_rows=$(grep -c "watchdog 稳态" /tmp/rrd-smoke.log) sup_worst_us=${sup_worst} wd_worst_us=${wd_worst} sup_over_ms=${sup_over} wd_over_ms=${wd_over}"
  echo "  PASS 周期摘要两线落行（窗口 3s / up=${MODN} / 三态与判死均 0；超拍量 sup=${sup_over}ms wd=${wd_over}ms）"


  # 读面与自愈面（⑨-b/⑨-c/⑨-d）按职责拆出（批1187，守 ⑯ 的 400 行管理档）：
  # 判据本体只一份，两条宿主腿共用同一片段（机制与策略分离：本文件只管装与起）。
  . ci/platform/distro-smoke-reads.sh

  echo "distro-smoke 绿：deb 装机 → rrd 正门起全模块（${MODN}，sim 面冒烟，部署真值零改），counters 回写落盘，rr3-ctl 读口全现场且无契约占位，kill 后监督环自愈、连崩到上限即停，rrd 停机无孤儿"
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
