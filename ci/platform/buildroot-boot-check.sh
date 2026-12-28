#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 出厂轨装载门真跑（批923，#20 用户态半边）：debugfs 抽出 rootfs 的 rrd 与
# /usr/lib/rockrobot3 装机树，qemu-aarch64-static 按 S99rrd 同参真起一次——
# 十条装载校验在 aarch64 环境真判一轮：
#   正例：distro 档（六模块）判 "boot 序（6 项）" 裁定序行，进程存活到判据收口；
#   负例：故意写坏接线档（wire 缺 rated_a，校验⑦ 缺失语义）判 "拒绝 boot"
#         点名 + 进程非 0 退出（ExitCode::FAILURE）。
# 边界诚实（不冒领）：QEMU 用户态不证明整机 U-Boot/内核/串口/分区与模块进程
# 执行（spawn 面归真板 M1）——本件证的是"装载门真跑过、拒起真拒过"两件；
# S99rrd 参数面同形已由镜像锚（buildroot-image-check-init.sh）钉住。
# 判据与自检分离：真跑归 buildroot image job（小时级），形状级自检挂 gate
# scripts（每次 push 防判据腐化）。
# 工具链对表注记（批936）：qemu 真跑面随镜像 job 每拍执法，宿主工具链升级
# （1.100.0 → 1.100.1）不影响 qemu-aarch64 目标根判据——真跑回执随全量镜像拍刷新。
# 用法：buildroot-boot-check.sh <镜像目录> <宿主工具目录> | --self-test
# 退出码：0 = 全过；1 = 任一判据红（注解标题 br-boot-*）；2 = 用法错。
set -uo pipefail

d=""
host=""
target=""

# 前件：qemu-aarch64-static 与 buildroot staging 必须在（image job 既有面）。
rr3_bc_need() {
  if ! command -v qemu-aarch64-static >/dev/null 2>&1; then
    echo "::error title=br-boot::qemu-aarch64-static 缺席（装载门真跑无法执行）"
    return 1
  fi
  if [ ! -d "$d" ]; then
    echo "::error title=br-boot::镜像目录缺位: ${d}（参数指错？用法见脚本头）"
    return 1
  fi
  target="$(cd "${d}/.." && pwd)/target"
  if [ ! -x "$target/bin/sh" ] && [ ! -d "$target/usr/lib" ]; then
    echo "::error title=br-boot::buildroot staging 缺失（${target}，qemu -L 无 sysroot）"
    return 1
  fi
  return 0
}

# 抽取面：rrd + /usr/lib/rockrobot3 整树（debugfs rdump 保持绝对布局），
# 装到临时 shadow root——profile 由 --profile 显式给，modules-root 由装配单
# 路径上两级推导（profile/boot/load.rs），shadow root 内相对布局与板上同形。
rr3_bc_extract() {
  local root="$1"
  mkdir -p "$root/usr/bin" "$root/usr/lib" || return 1
  "${host}/sbin/debugfs" -R "dump /usr/bin/rrd $root/usr/bin/rrd" "${d}/rr_a.ext4" >/dev/null 2>&1
  chmod 0755 "$root/usr/bin/rrd" 2>/dev/null
  [ -x "$root/usr/bin/rrd" ] || {
    echo "::error title=br-boot::rootfs 抽取 rrd 失败（dump 非零或产物不可执行）"
    return 1
  }
  rm -rf "$root/usr/lib/rockrobot3"
  "${host}/sbin/debugfs" -R "rdump /usr/lib/rockrobot3 $root/usr/lib" "${d}/rr_a.ext4" >/dev/null 2>&1
  [ -f "$root/usr/lib/rockrobot3/profiles/variants/distro.toml" ] || {
    echo "::error title=br-boot::rootfs 抽取装机树失败（distro.toml 不在）"
    return 1
  }
  return 0
}

# 真跑一轮：S99rrd 同参（--socket/--contracts/--profile），stdout/stderr 收进
# console，rrd 自身日志走 sink（<socket>.log/rrd.log——判据读 sink）。等判据词
# 出现或上界到，kill 收尸；返回 0 = 进程曾起（rc 由调用方按例判）。
rr3_bc_run() {
  local root="$1" sock="$2" log="$3" i
  mkdir -p "$(dirname "$sock")" || return 1
  : >"$log"
  qemu-aarch64-static -L "$target" "$root/usr/bin/rrd" \
    --socket "$sock" \
    --contracts "$root/usr/lib/rockrobot3/contracts" \
    --profile "$root/usr/lib/rockrobot3/profiles/variants/distro.toml" \
    >"$log" 2>&1 &
  BC_PID=$!
  for i in $(seq 1 150); do
    kill -0 "$BC_PID" 2>/dev/null || return 0
    grep -qE 'boot 序（[0-9]+ 项）|拒绝 boot|拒绝启动' "$log" 2>/dev/null && return 0
    sleep 1
  done
  return 0
}

rr3_bc_kill() {
  [ -n "${BC_PID:-}" ] && kill -KILL "$BC_PID" 2>/dev/null
  wait "${BC_PID:-0}" 2>/dev/null
  BC_PID=""
  return 0
}

# sink 日志定位（rrd log/sink.rs：socket 路径加 .log/ 目录，rrd.log 是守护本体）。
rr3_bc_sink() {
  printf '%s.log/rrd.log' "$1"
}

# 正例：裁定序行在册 = 装载门十条校验全过 + 仲裁排定（14 位判据真跑的证据行）；
# **项数随探测面**（首拍实证：qemu 用户态 probe 全缺 → 缺格 4 跳过、boot 序
# 2 项 connect→brain；真板满配 6 项）——钉死项数会把环境事实误判成判据红。
# 伴随判据 = "进入 accept"（boot 链验收收口行）；进程存活（守护语义）。
rr3_bc_positive() {
  local root sock log
  root=$(mktemp -d "${TMPDIR:-/tmp}/rr3-boot-pos.XXXXXX")
  sock="$root/run/x.sock"
  log="$root/console.log"
  rr3_bc_extract "$root" || {
    rm -rf "$root"
    return 1
  }
  rr3_bc_run "$root" "$sock" "$log"
  local sink
  sink="$(rr3_bc_sink "$sock")"
  local order accept
  order="$(grep -oE 'boot 序（[0-9]+ 项）: .+' "$log" "$sink" 2>/dev/null | head -1)"
  accept="$(grep -c '进入 accept' "$log" "$sink" 2>/dev/null | awk -F: '{s+=$2} END{print s+0}')"
  if [ -n "$order" ] && [ "${accept:-0}" -ge 1 ] \
    && kill -0 "${BC_PID:-0}" 2>/dev/null; then
    echo "PASS  正例：distro 档装载门真跑过（${order}，进入 accept，进程存活）"
    rr3_bc_kill
    rm -rf "$root"
    return 0
  fi
  local tail_line
  tail_line="$(cat "$log" "$sink" 2>/dev/null | tail -8 | tr '\n' '|' | cut -c1-850)"
  echo "::error title=br-boot::正例未达（150s 内未见裁定序/进入 accept 或进程已退）末段: ${tail_line:-空}"
  rr3_bc_kill
  rm -rf "$root"
  return 1
}

# 负例：sed 删接线档 wire 的 rated_a 行（校验⑦ 九字段必填缺失语义）→ 装载门
# 必须拒（拒绝 boot 点名）且 rrd 以非 0 退出——fail-closed 的出厂轨实证。
# 写坏只落在 shadow root 副本，镜像字节不动。
rr3_bc_negative() {
  local root sock log rc=0 i
  root=$(mktemp -d "${TMPDIR:-/tmp}/rr3-boot-neg.XXXXXX")
  sock="$root/run/x.sock"
  log="$root/console.log"
  rr3_bc_extract "$root" || {
    rm -rf "$root"
    return 1
  }
  local wiring="$root/usr/lib/rockrobot3/hardware/machines/distro.toml"
  sed -i.bak '/^rated_a/d' "$wiring" 2>/dev/null
  rm -f "$wiring.bak"
  grep -q '^rated_a' "$wiring" && {
    echo "::error title=br-boot::负例准备失败（rated_a 未删——sed 形状漂移）"
    rm -rf "$root"
    return 1
  }
  rr3_bc_run "$root" "$sock" "$log"
  if kill -0 "${BC_PID:-0}" 2>/dev/null; then
    for i in $(seq 1 20); do
      kill -0 "$BC_PID" 2>/dev/null || break
      sleep 0.1
    done
  fi
  if kill -0 "${BC_PID:-0}" 2>/dev/null; then
    echo "::warning title=br-boot::负例进程在拒绝启动后 2s 未自行退出，强杀（不冒充 fail-closed 退出码）"
    rr3_bc_kill
    rc=0
  else
    wait "${BC_PID:-0}" 2>/dev/null || rc=$?
    BC_PID=""
  fi
  if grep -q '拒绝启动' "$log" "$(rr3_bc_sink "$sock")" 2>/dev/null \
    && [ "${rc:-1}" -ne 0 ]; then
    echo "PASS  负例：坏接线档装载门拒起（拒绝启动点名，退出码非 0）"
    rm -rf "$root"
    return 0
  fi
  local tail_line
  tail_line="$(cat "$log" "$(rr3_bc_sink "$sock")" 2>/dev/null | tail -8 | tr '\n' '|' | cut -c1-850)"
  echo "::error title=br-boot::负例未达（未见拒绝 boot 或退出码 0——fail-closed 断链）rc=${rc} 末段: ${tail_line:-空}"
  rm -rf "$root"
  return 1
}

rr3_bc_main() {
  d="${1:-/tmp/br-out/images}"
  host="${2:-/tmp/br-out/host}"
  rr3_bc_need || return 1
  rr3_bc_positive || return 1
  rr3_bc_negative || return 1
  return 0
}

# 形状级自检（不触 qemu）：负例 sed 词形 / 判据词形 / sink 推导三例——真跑由
# image job 执法；判据词漂移（"拒绝 boot"/"boot 序"改字）在这里先红。
rr3_bc_selftest() {
  local ok=0 s root task
  # 判据词形按脚本自身定位仓根（S49-496）：旧写法用 cwd 相对路径，非仓根调用
  # 会把「找不到文件」误报成「daemon 日志词漂移」，把 cwd 事故伪装成判据腐化。
  root="$(cd "$(dirname "$0")/../.." && pwd)"
  task="$root/rock3-base/runtime/services/rrd/src/daemon/task.rs"
  tmp=$(mktemp -d "${TMPDIR:-/tmp}/rr3-bc-st.XXXXXX")
  trap 'rm -rf "$tmp"' EXIT
  printf 'wire 九字段\nrated_a = 3.0\n' >"$tmp/w.toml"
  sed -i.bak '/^rated_a/d' "$tmp/w.toml" && rm -f "$tmp/w.toml.bak"
  if ! grep -q '^rated_a' "$tmp/w.toml"; then
    echo "PASS  self-test/负例 sed 词形（rated_a 行删除生效）"
  else
    echo "FAIL  self-test/负例 sed 词形"
    ok=1
  fi
  s="$(rr3_bc_sink /tmp/run/x.sock)"
  if [ "$s" = "/tmp/run/x.sock.log/rrd.log" ]; then
    echo "PASS  self-test/sink 推导（socket 路径 + .log/rrd.log）"
  else
    echo "FAIL  self-test/sink 推导：$s"
    ok=1
  fi
  if [ -f "$task" ] && grep -q '拒绝 boot' "$task" && grep -q 'boot 序（' "$task"; then
    echo "PASS  self-test/判据词形（task.rs 两个日志词在册）"
  elif [ ! -f "$task" ]; then
    echo "FAIL  self-test/判据词形（判据件缺位: ${task}）"
    ok=1
  else
    echo "FAIL  self-test/判据词形（daemon 日志词漂移——判据件与实现同批改）"
    ok=1
  fi
  return "$ok"
}

if [ "${1:-}" = "--self-test" ]; then
  rr3_bc_selftest
  exit $?
fi
if [ $# -lt 2 ]; then
  echo "用法: $0 <镜像目录> <宿主工具目录> | --self-test" >&2
  exit 2
fi
rr3_bc_main "$@"
