#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 装机器正例（批217）：真 deb → systemd 起 rrd（sim 档）→ 版本化 bundle 换树 → 回滚。
#
# 为什么需要它：distro-smoke 在容器里直接跑 rrd（容器没有 systemd），platforms 的
# 装机器只验"干净机拒绝"；install-bundle.sh 的**成功换树**、**失败回滚**与
# **换树失败**（批1173：装机根是挂载点时 rename 被 EBUSY 拒）三条路径此前没有
# 任何流水线执行过——它们是 RK3566 distro 快路轨的唯一落地方式，坏了要等真板
# 才发现。GitHub hosted runner 是带 systemd 的 VM，本检查因此装真 deb、由
# unit 拉起 rrd，再以真 unit 跑 bundle 换树、坏包回滚与挂载点换树失败。
# 安装失败的分级判据一致：**任何失败都不能让机器变哑**（树/二进制零改动且 rrd
# 被拉回旧版），只有"首次安装失败且无上一版"才允许停服务。
#
# 部署真值零改：仓内 rock3-profiles/variants/distro.toml 是 hal_backend=linux（真板语义），CI 机
# 没有硬件面。装配单是部署数据，本脚本只在 /etc 铺一份 sim 部署副本、以 unit
# drop-in 把 --profile 指过去（与 distro-smoke ⑥、rock3-tools/sim/rr3-sim::assemble 同一纪律）；
# 仓源与 bundle 逐字节不动，换树后才能用 verify-board-config 以**真包**判装机面
# 一致。探测档与云端同由 drop-in 显式注入：RR3_PROBE=sim、RR3_BRAIN_CLOUD=mock。
#
# 用法：bash ci/platform/install-smoke.sh
#   架构面由宿主决定、只有目标三元组与 ELF 架构串两处需要说（批1171）：
#     缺省 x86_64-unknown-linux-gnu / x86-64（ubuntu-latest 宿主）；
#     aarch64 宿主（platforms 的 arm64-install，RK3566 目标架构）设
#     RR3_TRIPLE=aarch64-unknown-linux-gnu RR3_ARCH=aarch64。
#   deb 的 Architecture 与产物落点本就随宿主（dpkg --print-architecture 与
#   --target 目录），所以本脚本没有第二处架构硬编码。
# 前置：Linux + 运行中的 systemd + 免密 sudo + dpkg-deb + Rust 工具链。
# 退出：0 = 正例与回滚例都成立；1 = 任一步失败（ERR trap 打印 journal 与树实况）。
set -euo pipefail
cd "$(dirname "$0")/../.." # 仓根

TRIPLE=${RR3_TRIPLE:-x86_64-unknown-linux-gnu}
ARCH=${RR3_ARCH:-x86-64}
REL=/tmp/rr3-build/$TRIPLE/release
WORK=/tmp/rr3-install-smoke
ROOT=/usr/lib/rockrobot3
SOCK=/var/run/rock3-ipc.sock
# 模块清单取仓内真值（ci/lib/runtime-members.sh）；空清单即失败，不跑空。
. ci/lib/runtime-members.sh
# 装配面函数册（批917 拆出）：die/dump_state/构建打包/装机/拉起/换树/漂移探针。
. "$(dirname "$0")/install-smoke-setup.sh"
MODULES=$(rr3_modules .)
UNITS=$(rr3_module_bins . | tr '\n' ' ')

# 时延观测（批221）与上限（批265）：三段各记一次并经 notice 公开回传。
# 四拍基线（notice 可回读）：rollback 4359/4374/4453/4513ms、swap 2319-2531ms、
# boot_systemd 1651-2137ms。上限取约 3-5 倍余量，只拦回涨——旧回滚 32619ms 会被
# 15000ms 直接拦下；正常抖动不触发。
BOOT_CEIL_MS=10000
SWAP_CEIL_MS=10000
ROLLBACK_CEIL_MS=15000
BOOT_MS=""
SWAP_MS=""
ROLLBACK_MS=""

# 装机面漂移门正例：真包换树后，仓与装机应逐字节相等。判据体复用
# rock3-tools/deploy/verify-board-config.sh（此前只有 20 条自检与真板远端，没有一次
# "刚装完的机器"本地正例）；这里只决定跑法与断言，不复制比对逻辑。
verify_install() {
  local out
  out=$(drift_probe 2>&1) \
    || { printf '%s\n' "$out" >&2; die "装机面漂移门判红（真包换树后不应有漂移/缺件）"; }
  printf '%s\n' "$out" | tail -3
  grep -q '结论：装机面.*与仓内一致' <<<"$out" \
    || die "装机面漂移门未给出「与仓内一致」结论"
  case_add "漂移门 正例一致"
}

# 漂移门负例（批222）：在真装机树上改一件 config，门必须判 DRIFT 并点名；还原后
# 必须重回一致。正例只证明"没漂时不误报"，负例才证明"漂了看得见"——两者合起来
# 才是这台门在真装机面上的完整回执。
drift_negative() {
  local target="$ROOT/modules/rr3-sense/config.toml" backup="$WORK/config.toml.bak"
  local out rc=0
  cp "$target" "$backup"
  printf '\n# ci drift probe\n' | as_root tee -a "$target" >/dev/null
  out=$(drift_probe 2>&1) || rc=$?
  as_root install -m644 "$backup" "$target"
  [ "$rc" -eq 1 ] \
    || die "改一件 config 后漂移门未判红（rc=${rc}）：$(tail -2 <<<"$out" | tr '\n' ' ')"
  grep -q '^DRIFT rock3-modules/rr3-sense/config.toml' <<<"$out" \
    || die "漂移门未点名被改的 config（DRIFT 行缺席）"
  drift_probe >/dev/null || die "还原 config 后漂移门仍判红"
  case_add "漂移门 负例 DRIFT"
}

. "$(dirname "$0")/install-smoke-cases.sh"

# 日志留存例（批924，#32 发行版轨 B 对称）：postinst 的 journald 持久化三件在
# 装机面上真在场——持久目录、drop-in（Storage=persistent + SystemMaxUse），
# 且 journalctl 能读到本机 rrd 单元行（装机冒烟 rrd 已真起，journal 里必有
# 装载/启动行）——掉电可回溯语义由真装机面证明，不是 postinst 文本自证。
journal_case() {
  as_root test -d /var/log/journal \
    || die "journald 持久目录 /var/log/journal 不在场（postinst 未生效）"
  as_root grep -q 'Storage=persistent' /etc/systemd/journald.conf.d/rockrobot3.conf \
    || die "journald drop-in 缺 Storage=persistent（掉电回溯退回内存态）"
  as_root grep -q 'SystemMaxUse=200M' /etc/systemd/journald.conf.d/rockrobot3.conf \
    || die "journald drop-in 缺 SystemMaxUse（无上界防吃满盘）"
  as_root journalctl -u rrd --no-pager -n 5 2>/dev/null | grep -q . \
    || die "journalctl 读不到 rrd 单元行（持久化未接管本机单元日志）"
  case_add "journald 持久化三件"
}

# 崩溃快照例（批925，#32 发行版轨 C 对称）：kill -KILL rrd → systemd Restart
# 拉起 → ExecStopPost 按 SERVICE_RESULT=signal 收快照——正例判 crash/latest
# 含 rrd 日志且只有 latest 一份；反例 systemctl stop（success）不产生快照——
# 稳态不写闪存语义由真装机面证明。恢复态（active + 模块齐）在两例后复核。
crash_snapshot_case() {
  as_root rm -rf /var/lib/rockrobot3/crash
  local pid
  pid=$(as_root systemctl show -p MainPID --value rrd)
  [ -n "$pid" ] && [ "$pid" != "0" ] || die "取 rrd MainPID 失败（kill 例前件）"
  as_root kill -KILL "$pid" 2>/dev/null || die "kill -KILL rrd 失败"
  for _ in $(seq 1 60); do
    as_root systemctl is-active --quiet rrd && break
    sleep 1
  done
  as_root systemctl is-active --quiet rrd || die "kill 后 rrd 未被 systemd 拉回"
  wait_modules
  as_root test -f /var/lib/rockrobot3/crash/latest/rrd.log \
    || die "kill -KILL 后快照未落（ExecStopPost 快照链断）"
  local n
  n=$(as_root find /var/lib/rockrobot3/crash -mindepth 1 -maxdepth 1 -type d | wc -l)
  [ "$n" -eq 1 ] || die "快照应只有 latest 一份（保留最近一份语义断），实得 ${n}"
  as_root systemctl stop rrd
  n=$(as_root find /var/lib/rockrobot3/crash -mindepth 1 -maxdepth 1 -type d | wc -l)
  [ "$n" -eq 1 ] || die "正常 stop 产生了新快照（success 误触发，稳态写闪存）"
  as_root systemctl start rrd
  for _ in $(seq 1 60); do
    as_root systemctl is-active --quiet rrd && break
    sleep 1
  done
  as_root systemctl is-active --quiet rrd || die "restart 后 rrd 未 active"
  wait_modules
  case_add "kill 快照 / stop 零快照"
}

main() {
  preflight
  mkdir -p "$WORK"
  build_all
  make_payload
  install_deb
  sim_deploy
  start_unit
  journal_case
  crash_snapshot_case
  make_bundle
  install_bundle
  verify_install
  drift_negative
  malformed_case
  rollback_case
  fresh_case
  check_only_case
  concurrent_case
  profile_pin_case
  no_unit_case
  readonly_bin_case
  swap_archive_case
  swap_fail_case
  root_guard_case
  lock_shape_case
  usage_case
  report_cases
  report_timing
  echo "PASS  装机器正例：deb→systemd 全模块 running；真包换树成功且装机面无漂移；坏包预检拒绝且机器未停机；坏包回滚成功；首次安装失败后机器原状态已恢复；预检干跑正/负例零改动；并发安装与并发预检都被互斥锁原地拒且不停机；二进制位只读时零改动且 rrd 拉回；换树失败后 rrd 已拉回"
}

main "$@"
