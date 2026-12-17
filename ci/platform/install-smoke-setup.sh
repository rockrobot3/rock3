#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 装机器装配面（批917 自 install-smoke.sh 拆出）：失败现场/systemd 门/构建打包/
# deb 装机/sim 部署副本/unit 拉起与六模块判据/真包换树/漂移探针。正负例判据
# （verify/drift_negative/rollback/malformed）与 main 留主册；本册只定义函数
# 与 ERR trap（source 时即生效），判据阈值等全局量仍住主册（动态作用域）。

die() {
  echo "FAIL  $*" >&2
  trap - ERR
  dump_state
  exit 1
}

# 前置命令判据单点（批1026）：die 由本册提供（source 时已定义，动态作用域）。
. ci/lib/cmd-require.sh
# 注入载荷装配单点（批1026；两轨同源约定 rr3-modules/<name>/{bin,manifest.toml}）。
. ci/lib/payload-assembly.sh

# root 直跑或免密 sudo 二选一：CI runner 是非 root + sudo，root 面（容器/真板）直接执行。
as_root() {
  if [ "$(id -u)" -eq 0 ]; then "$@"; else sudo -n "$@"; fi
}

# 时延上限判据（批265）：超限即红并打印实测/上限——回归必须能定位到具体段。
tt_ceiling() {
  local name=$1 ms=$2 ceil=$3
  if [ "$ms" -le "$ceil" ]; then
    return 0
  fi
  die "${name} ${ms}ms 超过上限 ${ceil}ms（流畅度回归；基线见 status 部署面时延四拍）"
}

# 失败现场：unit 状态 + journal + 装机树。归因不能只看脚本自己的一行 FAIL——
# rrd 为什么没起来在 journal 里，现装的是哪棵树在 BUNDLE_VERSION 里。
dump_state() {
  echo "=== 失败现场（systemd / journal / 装机树）===" >&2
  as_root systemctl status rrd --no-pager -l 2>&1 | tail -30 >&2 || true
  as_root journalctl -u rrd --no-pager -n 60 2>&1 | tail -60 >&2 || true
  ls -la /usr/lib/.rockrobot3-prev 2>&1 | head -5 >&2 || true
  sed -n 's/^commit=/装机树 BUNDLE_VERSION commit=/p' \
    "$ROOT/BUNDLE_VERSION" 2>/dev/null >&2 || true
  as_root /usr/bin/rr3-ctl --bus-path "$SOCK" status 2>&1 | head -20 >&2 || true
}
# 意外退出也必须可归因：set -e 下的裸命令失败不会经过 die，公开注解只会剩一句
# "exit code 1"。ERR trap 先打一行 FAIL（带失败命令），再 dump 现场。
trap 'echo "FAIL  意外退出：${BASH_COMMAND}" >&2; dump_state' ERR

# systemd 存在性门：只看"是否有 system manager 可管理 unit"，不看全局收敛态。
# hosted runner 的 VM 在 cloud-init 收尾前 is-system-running 会长时间停在
# "starting"——那是全局目标未收敛，不是 systemctl 不能用（2026-11-27 批217 三次
# 实跑：同一提交一次 running、两次 starting；按全局态判会把可用宿主判死）。
# 真正的功能判据是后面的 systemctl start：起不来时 journal 带根因。
systemd_gate() {
  local st
  [ -d /run/systemd/system ] \
    || die "本机无运行中的 systemd（/run/systemd/system 缺席）：本检查只跑在带 systemd 的宿主/runner"
  rr3_require_cmd systemctl "systemd 宿主才有 unit 面"
  st=$(systemctl is-system-running 2>&1 || true)
  case "$st" in
    offline | unknown | "")
      die "systemd 未在管理本机（is-system-running=${st:-空}）"
      ;;
  esac
  echo "systemd: ${st}（unit 管理可用；全局收敛态不作门槛）"
}

# 宿主前置：systemd 可管理 unit + 打包器 + 构建面 + 提权面。
preflight() {
  systemd_gate
  rr3_require_cmd dpkg-deb "发行版打包器出不了 deb"
  rr3_require_cmd cargo "本检查自建原生产物"
  if [ "$(id -u)" -ne 0 ]; then
    rr3_require_cmd sudo "非 root 且无 sudo：装机器无法落位"
    sudo -n true 2>/dev/null || die "sudo 需免密（CI runner 面）；交互式 sudo 不做"
  fi
}

# 原生十件产物（六模块 + rrd + 三工具；架构随宿主：x86_64 与 aarch64 同一条
# 构建面，目标三元组由主册的 TRIPLE 给）。--target 让 pack-bundle 的
# 产物定位（rr3_cargo_artifact）与后续 bundle 出包同一路径，不复制第二套规则。
build_all() {
  local m
  cargo build -q --locked --release --target "$TRIPLE" \
    --manifest-path rock3-base/runtime/Cargo.toml -p rrd
  for m in $MODULES; do
    cargo build -q --locked --release --target "$TRIPLE" \
      --manifest-path "rock3-modules/rr3-$m/Cargo.toml"
  done
  cargo build -q --locked --release --target "$TRIPLE" \
    --manifest-path rock3-tools/cli/rr3-ctl/Cargo.toml
  cargo build -q --locked --release --target "$TRIPLE" \
    --manifest-path rock3-base/ota/rr3-ota-ctl/Cargo.toml
  cargo build -q --locked --release --target "$TRIPLE" \
    --manifest-path rock3-tools/cli/rr3-pack/Cargo.toml
}

# 注入载荷（两轨同源约定：rr3-modules/<name>/{bin,manifest.toml}）——装配机制单点。
make_payload() {
  rr3_payload_assemble "$WORK/payload" "$REL" "$MODULES"
}

# 真 deb 装机：postinst 建数据目录、装 unit、enable（不 --now，起停归 systemd）。
install_deb() {
  local arch ver deb
  arch=$(dpkg --print-architecture)
  ver=$(cat VERSION)
  deb="$WORK/rockrobot3_${ver}_${arch}.deb"
  "$REL/rr3-pack" --payload "$WORK/payload" --repo "$PWD" \
    --arch "$arch" --out "$deb"
  as_root dpkg -i "$deb"
  [ -f /usr/lib/systemd/system/rrd.service ] || die "deb 未装 rrd.service"
  as_root systemctl daemon-reload
}

# 部署环境注入（仓源与 bundle 都不改）：在 /etc 铺一份与装机同形的 sim 部署副本
# （profiles/<档>.toml + hardware/machines/<档>.toml——rrd 按装配单两级父目录推导
# hardware-root，副本必须同形）；unit 用 drop-in 重写 ExecStart 的 --profile 指向
# 这份副本，其余命令行逐字取自已装 unit（unit 改形时自动跟随）。探测档同由
# drop-in 注入。
sim_deploy() {
  local src="$ROOT/profiles/variants/distro.toml" etc=/etc/rockrobot3
  local drop=/etc/systemd/system/rrd.service.d line override
  grep -q '^hal_backend = "linux"' "$src" \
    || die "装机装配单缺 hal_backend=linux（deb 面漂移）"
  as_root mkdir -p "$etc/profiles" "$etc/hardware/machines" "$drop"
  as_root install -m644 "$src" "$etc/profiles/distro.toml"
  as_root install -m644 "$ROOT/hardware/machines/distro.toml" \
    "$etc/hardware/machines/distro.toml"
  # modules-root 与 contracts 直接链到装机树：rrd 由装配单两级父目录推导
  # modules-root（profile_root），副本根必须能看见模块面；链而不是拷，换树后
  # 自动跟到新树，且不在 /etc 复制第二份二进制。先删再链：重跑时不把链建到旧链里。
  as_root rm -rf "$etc/modules" "$etc/contracts"
  as_root ln -s "$ROOT/modules" "$etc/modules"
  as_root ln -s "$ROOT/contracts" "$etc/contracts"
  as_root sed -i 's/^hal_backend = "linux"/hal_backend = "sim"/' \
    "$etc/profiles/distro.toml"
  grep -q '^hal_backend = "sim"' "$etc/profiles/distro.toml" \
    || die "部署副本 profiles/distro.toml 的 sim 变换未生效"
  line=$(systemctl cat rrd | sed -n 's/^ExecStart=//p' | tail -1)
  override=$(sed "s|--profile [^ ]*|--profile $etc/profiles/distro.toml|" <<<"$line")
  grep -q -- "--profile $etc/profiles/distro.toml" <<<"$override" \
    || die "unit ExecStart 无 --profile 装机位（对表 rock3-base/os/distro/units/rrd.service）"
  printf '[Service]\nEnvironment=RR3_PROBE=sim\nEnvironment=RR3_BRAIN_CLOUD=mock\nExecStart=\nExecStart=%s\n' \
    "$override" | as_root tee "$drop/50-ci-sim.conf" >/dev/null
  as_root systemctl daemon-reload
}

# 毫秒时钟（GNU date；本脚本只在 Linux systemd 宿主跑，preflight 已把容器面挡住）。
now_ms() { date +%s%3N; }

# 挂载注入面（批1183 抽单点）：bind 挂载可选只读 + 卸载。两个用例（换树失败 /
# 二进制位只读）共用同一套；卸载忙则退惰性卸载，失败即点名残留路径而不是留下脏宿主。
bind_on() { # <目录> [ro]
  as_root mkdir -p "$1"
  as_root mount --bind "$1" "$1" || die "bind 挂载失败（注入面不可用）：$1"
  if [ "${2:-}" = ro ]; then
    as_root mount -o remount,ro,bind "$1" || die "remount ro 失败（注入面不可用）：$1"
    # 只读必须**实证**（批1182 首跑教训）：remount 退出 0 但未生效时，后面的用例会
    # 在可写目录上"成功"，把判据变成空跑——探针写不进去才算真只读。
    if as_root touch "$1/.rr3-ro-probe" 2>/dev/null; then
      as_root rm -f "$1/.rr3-ro-probe" || true
      die "只读挂载未生效（注入面不可信）：$1"
    fi
  fi
}

bind_off() { # <目录>
  as_root umount "$1" 2>/dev/null \
    || as_root umount -l "$1" 2>/dev/null \
    || die "挂载点卸载失败（残留 $1）"
}

# 用例小结（批1183）：GitHub 每个 step 的注解有**上限 10 条**，逐例一条 notice 会被
# 静默截掉——本批实证：第 11/12 条的 robin / swapfail 在 annotations API 里根本不存在
# （"写进注解"不等于"读得到"）。改为逐例记账、末尾一条汇总，超长按 900 字符截断：
# 宁可少一条注解，不可静默丢现场。
CASES=()
case_add() { CASES+=("$1"); }
report_cases() {
  local line
  if [ "${#CASES[@]}" -eq 0 ]; then
    return 0
  fi
  line=$(printf '%s；' "${CASES[@]}")
  line=${line%；}
  echo "== 用例小结（${#CASES[@]} 例）=="
  printf '%s\n' "$line"
  echo "::notice title=install-smoke-cases::${line:0:900}"
}

# 失败用例的断言骨架（批1183）：rc 必须非零 + 期望片段逐个命中；失败时把安装器原文
# 整段回显（注解之外的现场就在这里）。标签由调用方给，片段是策略。
assert_failed() { # <标签> <rc> <原文> <片段…>
  local label=$1 rc=$2 out=$3 p
  shift 3
  [ "$rc" -ne 0 ] || {
    printf '%s\n' "$out" >&2
    die "${label}：竟然判成功（失败路径未触发）"
  }
  for p in "$@"; do
    grep -qF "$p" <<<"$out" || {
      printf '%s\n' "$out" >&2
      die "${label}：未点名 [${p}]"
    }
  done
}

# 失败后"零改动 + 服务已回"的共用断言（批1183）：树提交、装机位二进制哈希、rrd active、
# 六模块 running 四件在失败用例里同形——机制一份，文案由调用方给标签。
assert_untouched() { # <标签> <期望树 commit> <期望 /usr/bin/rrd sha256>
  [ "$(sed -n 's/^commit=//p' "$ROOT/BUNDLE_VERSION")" = "$2" ] \
    || die "${1}：装机树被改动（BUNDLE_VERSION 漂移）"
  [ "$(sha256sum /usr/bin/rrd | cut -d' ' -f1)" = "$3" ] \
    || die "${1}：/usr/bin/rrd 被改动（应为零改动）"
  as_root systemctl is-active --quiet rrd || die "${1}：rrd 未 active（失败后没拉回）"
  wait_modules
}

# 三段时延回传：unit 拉起（boot）、换树窗口（停 rrd→换树→起→六模块）、回滚恢复。
# 写入 step summary（公开面）并发一条 notice，便于匿名回读与发版回执引用。
report_timing() {
  local line="boot_systemd_ms=${BOOT_MS} bundle_swap_ms=${SWAP_MS} rollback_ms=${ROLLBACK_MS}"
  echo "timing ${line}"
  echo "::notice title=install-smoke-timing::${line}（unit 拉起 / 换树停机+启动 / 坏包回滚恢复）"
  if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
    {
      echo ""
      echo "### install-smoke timing"
      echo '```'
      echo "$line"
      echo '```'
    } >>"$GITHUB_STEP_SUMMARY"
  fi
}

# rrd 拒 boot 的根因行（journal 里最后几条带错误词的）：die 文案因此带上现场，
# 公开注解与本地输出都能直接看到"为什么没起来"，不用登 runner 翻 journal。
unit_reason() {
  as_root journalctl -u rrd --no-pager -n 40 2>/dev/null \
    | grep -E '错误|失败|拒绝|拒 boot|缺件|无法' | tail -3 | tr '\n' ' '
}

# install-bundle 成功行自带的四段用时（批226）。抓到就并进公开 notice：
# 回滚时长到底是探针窗口还是别处，公开面直接可判，不靠登 runner 翻日志。
# 批255 起坏包由 NRestarts 增量提前判死（不再空等满 30s 窗口）：回滚用时按实测对表。
install_phases() {
  grep -o '停机 [0-9]*ms / 换树 [0-9]*ms / 二进制 [0-9]*ms / 启动探针 [0-9]*ms' \
    <<<"$1" | tail -1
}

# 六模块 running 判据（逐模块断言行，不拿"表里有字"冒充；denied_publish 必须为 0）。
wait_modules() {
  local i m out ok
  for i in $(seq 1 30); do
    if out=$(as_root /usr/bin/rr3-ctl --bus-path "$SOCK" status 2>/dev/null); then
      ok=1
      for m in $UNITS; do
        awk -v m="$m" '$1==m && $3=="running"{f=1} END{exit !f}' <<<"$out" \
          || ok=0
      done
      grep -q 'denied_publish = 0' <<<"$out" || ok=0
      [ "$ok" -eq 1 ] && return 0
    fi
    sleep 1
  done
  echo "--- 最近一次 rr3-ctl status ---" >&2
  printf '%s\n' "${out:-<无应答>}" >&2
  die "30s 内全模块未全 running（${UNITS}）：$(unit_reason)"
}

# unit 拉起 + 六模块判据（正例第一段：deb 装机面由 systemd 真拉起）。
start_unit() {
  local t0
  t0=$(now_ms)
  as_root systemctl start rrd || die "systemctl start rrd 失败：$(unit_reason)"
  as_root systemctl is-active --quiet rrd || die "rrd 未 active：$(unit_reason)"
  wait_modules
  BOOT_MS=$(( $(now_ms) - t0 ))
  tt_ceiling boot_systemd "$BOOT_MS" "$BOOT_CEIL_MS"
  echo "     unit active，全模块 running（boot ${BOOT_MS}ms / 上限 ${BOOT_CEIL_MS}ms）"
  case_add "deb+unit boot=${BOOT_MS}ms"
}

# 版本化 bundle：真出包（仓内 profile 原样 linux，不做任何改写）+ A10 契约复核。
# 部署面差异全在 /etc 与 unit drop-in，换树载荷必须是发布面那一份。
make_bundle() {
  bash rock3-tools/deploy/pack-bundle.sh "$TRIPLE" "$WORK/bundle.tar.gz"
  bash ci/platform/bundle-contract.sh "$WORK/bundle.tar.gz" "$TRIPLE" "$ARCH"
  echo "     $WORK/bundle.tar.gz（真包：仓内 profile/契约/模块逐字节原样）"
}

# 正例第二段：真 unit 下换树。install-bundle 自己会停 rrd、换树、起 rrd、逐模块
# 探针；这里只补外部判据（成功行、BUNDLE_VERSION 是本提交、unit active、六模块）。
install_bundle() {
  local out commit t0 phases
  commit=$(git rev-parse --short=12 HEAD)
  t0=$(now_ms)
  if ! out=$(as_root bash rock3-tools/deploy/install-bundle.sh "$WORK/bundle.tar.gz" 2>&1); then
    printf '%s\n' "$out" >&2
    die "install-bundle 正例失败（失败现场见上）"
  fi
  printf '%s\n' "$out"
  grep -q '^PASS  新树已就位' <<<"$out" || die "install-bundle 未打印成功行"
  grep -qx "commit=$commit" "$ROOT/BUNDLE_VERSION" \
    || die "换树后 BUNDLE_VERSION 不是本提交（${commit}）"
  as_root systemctl is-active --quiet rrd || die "换树后 rrd 未 active"
  wait_modules
  SWAP_MS=$(( $(now_ms) - t0 ))
  tt_ceiling bundle_swap "$SWAP_MS" "$SWAP_CEIL_MS"
  phases=$(install_phases "$out" || true)
  case_add "换树 swap=${SWAP_MS}ms${phases:+（${phases}）}"
}

# 装机面漂移门的单次调用（正例与负例共用同一条命令，避免两处各写一套参数）。
drift_probe() {
  bash rock3-tools/deploy/verify-board-config.sh --repo "$PWD" --local "$ROOT" \
    --unit-dir /usr/lib/systemd/system --profile distro
}
