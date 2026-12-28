# SPDX-License-Identifier: Apache-2.0
# Buildroot 镜像断言的 init 判据册（批920 自 buildroot-image-check.sh 拆出）：
# S99rrd 与守护壳 rrd-supervise 的判据（参数同形/语法两级/宿主自检）。依赖
# 主册全局量 d（镜像目录）与 host（宿主工具目录）——本册只装函数，主册在
# 全局量定义后 source，函数运行时解析（bash 动态作用域）。
# S99rrd 两件（批340/341）：装载正门参数同形 + 启动失败点名。
# S99rrd 接线与判红锚（S49-528 自 rr3_br_s99 抽出守 50 行门）：token 清单 + start-stop-daemon
# 失败后紧跟 exit 1 的判红锚（镜像面独立再钉，不靠静态契约门）。
rr3_br_s99_tok() {
  local k s99=$1
  for k in "/usr/bin/rrd-supervise" "rrd-child.pid" "已有守护壳" "孤儿 rrd" "rrd-console.log" \
    "RR3_HEARTBEAT_FILE" "RR3_SUPERVISE_HEARTBEAT" "/var/run/rrd.heartbeat" \
    "RR3_SUPERVISE_PERSIST_DIR=/data/rr3/logs" \
    "RR3_SUPERVISE_SNAPSHOT_SRC=/var/run/rock3-ipc.sock.log" \
    "RR3_SUPERVISE_SNAPSHOT_DIR=/data/rr3/crash" \
    "RR3_OTA_TRUST_BOOTCONF=/boot/extlinux" \
    "RR3_OTA_TRUST_ENV=/etc" \
    "RR3_OTA_TRUST_CMDLINE=/proc" \
    "RR3_OTA_TRUST_KEYS=/data/rockrobot3/keys" \
    "RR3_OTA_TRUST_SLOT_DEV=/dev" \
    "/data/rockrobot3/rrd-trust.env" \
    "restart 失败" "未启动新实例"; do
    if ! printf '%s\n' "$s99" | grep -q -- "$k"; then
      echo "::error title=br-s99rrd::S99rrd 缺 ${k}（崩溃后无人重启或自检判错对象）"
      exit 1
    fi
  done
  # 启动失败判红锚（S49-519/528）：镜像里 S99rrd 若是旧版（start-stop-daemon 失败只点名
  # 照返 0），restart 会把启动失败吞成成功——镜像面独立再钉一次 exit 1，不靠静态契约门。
  if ! printf '%s\n' "$s99" | grep -A1 '守护壳启动失败' | grep -q 'exit 1'; then
    echo "::error title=br-s99rrd::S99rrd start-stop-daemon 失败未判红（缺 exit 1；restart 假成功）"
    exit 1
  fi
}

rr3_br_s99() {
  local k s99 tmp_s99
  # 装载正门参数（批340）：S99rrd 必须与 rrd.service 的 ExecStart 同形传 --contracts
  # 与 --profile。历史上这里只传 --socket/--manifest，装载门十位判据一位不跑而 rrd
  # 退出 0（status 敞口 20 的病形）——参数漂移必须由镜像断言拦下。
  # 只取 stdout：debugfs 把版本横幅打到 stderr（实测 "debugfs 1.4x.x …"），
  # 与内容合并后 `sh -n` 会把横幅当第一条语句判红——语法门的输入必须是纯文件内容。
  s99=$("${host}/sbin/debugfs" -R "cat /etc/init.d/S99rrd" "${d}/rr_a.ext4" 2>/dev/null || true)
  for k in "--contracts" "--profile"; do
    if ! printf '%s\n' "$s99" | grep -q -- "$k"; then
      echo "::error title=br-s99rrd::/etc/init.d/S99rrd 缺 ${k}（装载门不跑却会绿）"
      exit 1
    fi
  done
  echo "PASS  S99rrd 传 --contracts 与 --profile（装载正门同形）"
  # 启动失败点名（批341）：-b 后台化后 rrd 的 stderr 不落串口，装载门拒起时若连
  # 点名都没有，现场只剩"没有模块、没有原因"。脚本里必须有这条诊断与手工复现命令。
  if ! printf '%s\n' "$s99" | grep -q 'S99rrd: rrd 未存活'; then
    echo "::error title=br-s99rrd::S99rrd 缺启动失败点名（装载门拒起时启动面静默）"
    exit 1
  fi
  echo "PASS  S99rrd 含启动失败点名与手工复现命令"
  # 守护壳接线（批469）：S99rrd 必须经 rrd-supervise 起 rrd，且自检按子进程 pid
  # 判活——壳会持续重试，"壳活着"不等于"rrd 活着"（旧自检读 /var/run/rrd.pid）。
  # 心跳接线（批920 #33）：假死判龄的路径注入必须一处两端同值——缺任一变量，
  # 判龄面静默退回"只判退出码"，假死守护名存实亡。
  # 日志留存接线（批921 #32）：持久位 + 崩溃快照三变量——缺任一，重启原因与
  # 崩溃现场在掉电后不可回溯（壳日志与控制台退回 tmpfs）。
  rr3_br_s99_tok "$s99"
  echo "PASS  S99rrd 经 rrd-supervise 起 rrd，自检读子进程 pid"
  # 语法门（批360/批364）：字符串断言看不见语法错——板上 BusyBox ash 遇到语法错会
  # 整脚本拒跑，rrd 根本不启，而"含某字符串"仍全绿。先宿主 `sh -n` 判 POSIX 大致面，
  # 再交目标根 BusyBox ash 复判（宿主解释器不是目标解释器，语法子集不同）。
  rr3_br_s99_syntax "$s99"
}

rr3_br_s99_syntax() { # 语法门相位（批1032 拆相位）：<S99rrd 内容>——宿主 sh -n + 目标根 ash 复判
  local s99=$1 tmp_s99 err
  tmp_s99=$(mktemp "${TMPDIR:-/tmp}/rr3-s99.XXXXXX")
  err="${tmp_s99}.err"
  printf '%s\n' "$s99" >"$tmp_s99"
  if ! sh -n "$tmp_s99" 2>"$err"; then
    echo "::error title=br-s99rrd::/etc/init.d/S99rrd 语法不过 sh -n（BusyBox ash 启动即拒）"
    head -5 "$err"
    rm -f "$tmp_s99" "$err"
    exit 1
  fi
  echo "PASS  S99rrd 过宿主 sh -n（POSIX 语法）"
  rr3_br_s99_ash "$tmp_s99"
  rm -f "$tmp_s99" "$err"
}

# 目标解释器语法门（批364）：真正解释 S99rrd 的是板上 BusyBox ash，不是宿主 sh。
# 判据 = 用镜像同源目标根的 busybox 在 qemu-aarch64 下 `ash -n`；qemu/busybox 缺位
# 即红（不吃"跳过"当通过——那会把解释器差异留在真板首启）。
rr3_br_s99_ash() {
  local target bb label="${2:-S99rrd}" err
  target="$(cd "${d}/.." && pwd)/target"
  bb="${target}/bin/busybox"
  if ! command -v qemu-aarch64-static >/dev/null 2>&1; then
    echo "::error title=br-tool::qemu-aarch64-static 缺席（目标 busybox 语法门无法执行）"
    exit 1
  fi
  if [ ! -x "$bb" ]; then
    echo "::error title=br-tool::目标根缺 ${bb}（无法用板上解释器判 ${label}）"
    exit 1
  fi
  err="$(mktemp "${TMPDIR:-/tmp}/rr3-ash.XXXXXX")" || {
    echo "::error title=br-tool::mktemp 失败（目标 busybox 语法门无法收口）"
    exit 1
  }
  if ! qemu-aarch64-static -L "$target" "$bb" ash -n "$1" 2>"$err"; then
    echo "::error title=br-s99rrd::${label} 不过目标 BusyBox ash -n（板上 ash 启动即拒）"
    head -5 "$err"
    rm -f "$err"
    exit 1
  fi
  rm -f "$err"
  echo "PASS  ${label} 过目标 BusyBox ash -n（与板上同解释器）"
}

# 守护壳（批469）：与 S99rrd 同三道判据（在场/语法/目标解释器），外加宿主自检
# ——壳的重启—退出策略是行为面，字符串断言看不见"失败后不重启/正常退出仍重启"。
# 拆册后（批921）自检住 rrd-supervise-selftest.sh：按原 basename 抽两文件进同一
# 临时目录再跑——壳 source "$(dirname "$0")/rrd-supervise-selftest.sh" 的路径
# 判据在生产与断言两端同形；自检册缺席即红（板上 --self-test 能力断链）。
rr3_br_supervise() {
  local sv st tmp_dir tmp_sv tmp_st
  sv=$("${host}/sbin/debugfs" -R "cat /usr/bin/rrd-supervise" "${d}/rr_a.ext4" 2>/dev/null || true)
  st=$("${host}/sbin/debugfs" -R "cat /usr/bin/rrd-supervise-selftest.sh" "${d}/rr_a.ext4" 2>/dev/null || true)
  if [ -z "$sv" ]; then
    echo "::error title=br-supervise::rootfs 缺 /usr/bin/rrd-supervise（崩溃后 rrd 不回来）"
    exit 1
  fi
  if [ -z "$st" ]; then
    echo "::error title=br-supervise::rootfs 缺 /usr/bin/rrd-supervise-selftest.sh（自检册断链）"
    exit 1
  fi
  tmp_dir=$(mktemp -d "${TMPDIR:-/tmp}/rr3-sv.XXXXXX")
  tmp_sv="$tmp_dir/rrd-supervise.sh"
  tmp_st="$tmp_dir/rrd-supervise-selftest.sh"
  printf '%s\n' "$sv" >"$tmp_sv"
  printf '%s\n' "$st" >"$tmp_st"
  if ! sh -n "$tmp_sv" 2>"$tmp_dir/sv-syntax.log"; then
    echo "::error title=br-supervise::rrd-supervise 语法不过 sh -n"
    head -5 "$tmp_dir/sv-syntax.log"
    rm -rf "$tmp_dir"
    exit 1
  fi
  if ! sh -n "$tmp_st" 2>"$tmp_dir/st-syntax.log"; then
    echo "::error title=br-supervise::rrd-supervise-selftest 语法不过 sh -n"
    head -5 "$tmp_dir/st-syntax.log"
    rm -rf "$tmp_dir"
    exit 1
  fi
  rr3_br_s99_ash "$tmp_sv" rrd-supervise
  rr3_br_s99_ash "$tmp_st" selftest
  if ! sh "$tmp_sv" --self-test >"$tmp_dir/selftest.log" 2>&1; then
    echo "::error title=br-supervise-selftest::rrd-supervise 宿主自检失败（重启/退出策略漂移）"
    # 逐行压注解：job 日志要鉴权，自检输出是唯一匿名可读的归因面（批475）。
    while IFS= read -r line; do
      [ -n "$line" ] && printf '::error title=br-supervise-selftest::%s\n' "${line:0:900}"
    done < <(head -8 "$tmp_dir/selftest.log")
    rm -rf "$tmp_dir"
    exit 1
  fi
  sed -n 's/^PASS  /PASS  /p' "$tmp_dir/selftest.log"
  rm -rf "$tmp_dir"
}

# 真板演练脚本（P19 B1 / S49-386）：rk3566-drill 与自检册必须真在镜像里且可执行、
# 过宿主 sh -n 与目标 BusyBox ash -n、宿主自检可跑——缺任一件板上 §0.11 行 5/8 即断链。
rr3_br_drill() {
  local dr st tmp_dir tmp_dr tmp_st
  dr=$("${host}/sbin/debugfs" -R "cat /usr/bin/rk3566-drill" "${d}/rr_a.ext4" 2>/dev/null || true)
  st=$("${host}/sbin/debugfs" -R "cat /usr/bin/rk3566-drill-selftest.sh" "${d}/rr_a.ext4" 2>/dev/null || true)
  if [ -z "$dr" ] || [ -z "$st" ]; then
    echo "::error title=br-drill::rootfs 缺 /usr/bin/rk3566-drill 或自检册（板上演练断链）"
    exit 1
  fi
  tmp_dir=$(mktemp -d "${TMPDIR:-/tmp}/rr3-drill.XXXXXX")
  tmp_dr="$tmp_dir/rk3566-drill.sh"
  tmp_st="$tmp_dir/rk3566-drill-selftest.sh"
  printf '%s\n' "$dr" >"$tmp_dr"
  printf '%s\n' "$st" >"$tmp_st"
  for f in "$tmp_dr" "$tmp_st"; do
    if ! sh -n "$f" 2>"$tmp_dir/syntax.log"; then
      echo "::error title=br-drill::$(basename "$f") 语法不过 sh -n"
      head -5 "$tmp_dir/syntax.log"
      rm -rf "$tmp_dir"
      exit 1
    fi
  done
  rr3_br_s99_ash "$tmp_dr" rk3566-drill
  rr3_br_s99_ash "$tmp_st" drill-selftest
  if ! sh "$tmp_dr" --self-test >"$tmp_dir/selftest.log" 2>&1; then
    echo "::error title=br-drill-selftest::rk3566-drill 宿主自检失败（装载门/判据夹具漂移）"
    while IFS= read -r line; do
      [ -n "$line" ] && printf '::error title=br-drill-selftest::%s\n' "${line:0:900}"
    done < <(head -8 "$tmp_dir/selftest.log")
    rm -rf "$tmp_dir"
    exit 1
  fi
  sed -n 's/^PASS  /PASS  /p' "$tmp_dir/selftest.log"
  rm -rf "$tmp_dir"
}
