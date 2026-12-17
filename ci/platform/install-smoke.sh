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

# 变体包夹具（批1174）：从现成 bundle 解包 → 改一处 → 重打包，打印坏包路径。
# 三处共用（坏 rrd 回滚 / 结构缺件预检 / 首次安装失败），机制一份：
#   variant_bundle <名> <包内相对路径> <bad|drop>
variant_bundle() {
  local name="$1" rel="$2" how="$3" d out top
  d=$(mktemp -d "$WORK/var-$name.XXXXXX")
  out="$WORK/variant-$name.tar.gz"
  tar -xzf "$WORK/bundle.tar.gz" -C "$d"
  top=$(basename "$(find "$d" -mindepth 1 -maxdepth 1 -type d)")
  if [ "$how" = drop ]; then
    rm -f "$d/$top/$rel"
  else
    printf 'not-an-elf\n' >"$d/$top/$rel"
  fi
  tar -C "$d" -czf "$out" "$top"
  printf '%s\n' "$out"
}

# 回滚例：坏 rrd（非 ELF）能通过解包前检查，但起不来——install-bundle 必须回滚。
# 判据：非 0 退出 + 点名回滚 + 装机树仍是上一版 + rrd 恢复 running。
rollback_case() {
  local bad out rc=0 commit t0 attempt why
  commit=$(git rev-parse --short=12 HEAD)
  bad=$(variant_bundle badrrd bin/rrd bad)
  t0=$(now_ms)
  out=$(as_root bash rock3-tools/deploy/install-bundle.sh "$bad" 2>&1) || rc=$?
  if [ "$rc" -eq 0 ]; then
    printf '%s\n' "$out" >&2
    die "坏 rrd 的包竟然安装成功（回滚路径未触发）"
  fi
  if ! grep -q '已回滚到上一版' <<<"$out"; then
    printf '%s\n' "$out" >&2
    die "失败信息未点名回滚（rc=${rc}）"
  fi
  # 回滚行必须自带原因（批270）：板侧常只读最后一行，没原因就得翻整段日志。
  grep -qE '原因：(rrd 崩溃重启|systemctl start rrd 失败)' <<<"$out" \
    || die "回滚行未点名原因（最后一行不可归因）"
  grep -qx "commit=$commit" "$ROOT/BUNDLE_VERSION" \
    || die "回滚后装机树不是上一版（BUNDLE_VERSION 漂移）"
  as_root systemctl is-active --quiet rrd || die "回滚后 rrd 未 active"
  wait_modules
  ROLLBACK_MS=$(( $(now_ms) - t0 ))
  tt_ceiling rollback "$ROLLBACK_MS" "$ROLLBACK_CEIL_MS"
  attempt=$(grep -o '本次尝试 [0-9]*ms' <<<"$out" | tail -1 || true)
  # 失败原因进公开面（批272）：job 日志匿名 403，注解是唯一可读通道；原因只在日志里
  # 等于公开面仍不可归因。逐例只记短行（批1183：注解有 10 条上限，末尾统一汇总）。
  why=$(grep -oE '原因：[^；]*' <<<"$out" | tail -1 || true)
  echo "     回滚证据：rc=${rc}，$(grep '已回滚' <<<"$out" | tail -1)"
  [ -n "$why" ] || die "回滚行未带失败原因（公开面不可归因）"
  case_add "回滚=${ROLLBACK_MS}ms（${attempt:+${attempt}；}${why}）"
}

# 坏包预检例（批309/311）：结构缺件必须在停 rrd **之前**被拒——整机不停机、树不变，
# 失败行点名缺件；防的是"坏包换来一次真实停机 + 回滚"。
expect_pre_reject() {
  local label="$1" rm_rel="$2" needle="$3"
  local bad out rc=0 before after
  bad=$(variant_bundle "$label" "$rm_rel" drop)
  before=$(sed -n 's/^commit=//p' "$ROOT/BUNDLE_VERSION")
  out=$(as_root bash rock3-tools/deploy/install-bundle.sh "$bad" 2>&1) || rc=$?
  if [ "$rc" -eq 0 ]; then
    printf '%s\n' "$out" >&2
    die "缺 ${rm_rel} 的包竟然被接受（预检未生效，${label}）"
  fi
  grep -qF "$needle" <<<"$out" \
    || { printf '%s\n' "$out" >&2; die "坏包被拒但未点名缺件（${label}）"; }
  after=$(sed -n 's/^commit=//p' "$ROOT/BUNDLE_VERSION")
  [ "$before" = "$after" ] || die "坏包被拒后装机树却变了（${before} → ${after}）"
  as_root systemctl is-active --quiet rrd || die "坏包被拒后 rrd 不再 active（停机副作用）"
  case_add "预检 ${label} 拒绝"
}

malformed_case() {
  expect_pre_reject "mod-bin" "modules/rr3-sense/rr3-sense" \
    "包内缺 modules/rr3-sense/rr3-sense"
  expect_pre_reject "contract" "contracts/capability/slots.toml" "包内缺 contracts/capability/slots.toml"
}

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

# 换树失败例（批1173）：装机根是挂载点（真板上常是独立分区）时，rename 第一步
# 就 EBUSY——这条分支此前没有任何流水线执行过，而它一旦走错（交给 ERR trap 裸退）
# 机器人就停在"树完好、服务不起"的哑状态。判据：rc=1、原因点名"旧树换位失败"、
# 树与 /usr/bin 二进制逐字节未动、rrd 被重新拉起且六模块 running。
# 注入手段是 OS 级而非桩：把复制出来的假装机根自 bind 成挂载点，让 rename 必然
# 被内核拒——与真板"安装根独立分区"同一条失败面。
swap_fail_case() {
  local fake="$WORK/swapfail" out rc=0 commit before
  as_root rm -rf "$fake"
  as_root mkdir -p "$fake/root"
  as_root cp -a "$ROOT/." "$fake/root/"
  bind_on "$fake/root"
  commit=$(sed -n 's/^commit=//p' "$ROOT/BUNDLE_VERSION")
  # 基线取**装机位**二进制（/usr/bin/rrd）：失败发生在二进制替换之前，它必须逐字节不变。
  before=$(sha256sum /usr/bin/rrd | cut -d' ' -f1)
  out=$(as_root bash rock3-tools/deploy/install-bundle.sh \
    "$WORK/bundle.tar.gz" "$fake/root" 2>&1) || rc=$?
  bind_off "$fake/root"
  assert_failed "换树失败例" "$rc" "$out" \
    '旧树换位失败' '装机树与二进制均未改动' 'rrd 已恢复 active'
  assert_untouched "换树失败例" "$commit" "$before"
  case_add "换树失败→已拉回"
}

# 首次安装失败例（批1174）：装到一个**还不存在的安装根**（没有上一版树可回退），
# 坏 rrd 让它停在启动那一步。判据：rc≠0、点名"首次安装失败且无上一版可回退"、
# 新树已删除，且**机器原状态恢复**——/usr/bin 二进制逐字节还原、rrd 重新 active、
# 六模块 running。脚本 stop 的是全局 rrd，所以"既有安装被杀"是这条路径的真实
# 可用性面（不是测试造出来的），修复前的实现会留下半更新二进制 + 停机的服务。
fresh_case() {
  local root="$WORK/fresh/root" bad out rc=0 before
  as_root rm -rf "$WORK/fresh"
  mkdir -p "$WORK/fresh"
  bad=$(variant_bundle freshrrd bin/rrd bad)
  commit=$(sed -n 's/^commit=//p' "$ROOT/BUNDLE_VERSION")
  before=$(sha256sum /usr/bin/rrd | cut -d' ' -f1)
  out=$(as_root bash rock3-tools/deploy/install-bundle.sh "$bad" "$root" 2>&1) || rc=$?
  assert_failed "首次安装失败例" "$rc" "$out" \
    '首次安装失败且无上一版可回退' '新树已删除' '机器原状态已恢复'
  [ ! -e "$root" ] || die "首次安装失败例：${root} 仍在（新树未删除）"
  assert_untouched "首次安装失败例" "$commit" "$before"
  case_add "首次安装失败→已还原"
}

# 预检干跑例（批1186）：`--check-only` 的口径是"只验不动"——产线与现场先验下载件，
# 再决定是否换树。判据两向都要求零改动：正例 rc=0 且点名"未停 rrd、未动装机树"；
# 负例（包里缺契约件）必须在**不停机**的前提下被拒并点名缺件。若 check-only 走了
# 换树路径，assert_untouched 会当场抓到树/二进制/服务任一漂移。
check_only_case() {
  local out rc=0 commit before bad
  commit=$(sed -n 's/^commit=//p' "$ROOT/BUNDLE_VERSION")
  before=$(sha256sum /usr/bin/rrd | cut -d' ' -f1)
  out=$(as_root bash rock3-tools/deploy/install-bundle.sh --check-only "$WORK/bundle.tar.gz" 2>&1) || rc=$?
  if [ "$rc" -ne 0 ]; then
    printf '%s\n' "$out" >&2
    die "check-only 正例被拒（rc=${rc}）"
  fi
  grep -qF 'check-only：未停 rrd、未动装机树' <<<"$out" \
    || die "check-only 正例未点名「未停 rrd、未动装机树」（语义不可见）"
  assert_untouched "check-only 正例" "$commit" "$before"
  bad=$(variant_bundle noiter contracts/capability/slots.toml drop)
  rc=0
  out=$(as_root bash rock3-tools/deploy/install-bundle.sh --check-only "$bad" 2>&1) || rc=$?
  assert_failed "check-only 负例" "$rc" "$out" '包内缺 contracts/capability/slots.toml'
  assert_untouched "check-only 负例" "$commit" "$before"
  case_add "预检干跑 正/负例"
}

# 装配单在包内例（批1193）：ADR-0034 要求 unit 的 `--profile` 指向装机树内的装配单，
# 而装机侧据此判"该 profile 必须随包发出"。CI 的 drop-in 把部署副本放在 `/etc`，走的
# 是"安装根之外 → 跳过"分支——这条一致性判据因此在流水线里**从未执行过**。本例用
# 第二个 drop-in 把 `--profile` 指进安装根（`$ROOT/profiles/variants/distro.toml`），
# 正例必须放行且不出现"安装根之外"，负例（变体包删掉该档）必须被拒并点名。跑完撤除
# 该 drop-in 并复核 unit 已回到 /etc 副本（后续用例共用同一套装机面）。
profile_pin_case() {
  local drop=/etc/systemd/system/rrd.service.d pin=60-ci-pin.conf
  local line pout prc=0 nout nrc=0 bad
  line=$(systemctl cat rrd | sed -n 's/^ExecStart=//p' | tail -1)
  printf '[Service]\nExecStart=\nExecStart=%s\n' \
    "$(sed "s|--profile [^ ]*|--profile $ROOT/profiles/variants/distro.toml|" <<<"$line")" \
    | as_root tee "$drop/$pin" >/dev/null
  as_root systemctl daemon-reload
  pout=$(as_root bash rock3-tools/deploy/install-bundle.sh --check-only "$WORK/bundle.tar.gz" 2>&1) || prc=$?
  bad=$(variant_bundle noprof profiles/variants/distro.toml drop)
  nout=$(as_root bash rock3-tools/deploy/install-bundle.sh --check-only "$bad" 2>&1) || nrc=$?
  as_root rm -f "$drop/$pin"
  as_root systemctl daemon-reload
  systemctl cat rrd | grep -q -- "--profile /etc/rockrobot3/profiles/distro.toml" \
    || die "装配单在包内例：撤除 drop-in 后 unit 未回到 /etc 部署副本（后续用例的装机面已被污染）"
  if [ "$prc" -ne 0 ] || grep -q '安装根之外' <<<"$pout"; then
    printf '%s\n' "$pout" >&2
    die "装配单在包内例：正例未走包内校验（rc=${prc}，仍按安装根之外跳过）"
  fi
  assert_failed "装配单在包内例" "$nrc" "$nout" \
    '包内缺 profiles/variants/distro.toml' '未停 rrd'
  case_add "装配单在包内 正/负例"
}

# 无 unit 前置门例（批1194）：干净机上"先 bundle 后 deb"是最常见的误操作，安装器的
# 第一条 fail-closed 判据（`未找到已装 rrd.service` → 先装 deb 铺 base 层）在流水线里
# 从未执行过。做法：先把服务停稳、再把 unit 与它的 drop-in 目录一并移开（只移 unit
# 不够：drop-in 里的 ExecStart 仍会被 `systemctl cat` 读到，安装器会以为 unit 在位），
# 断言安装器**在动树之前**点名拒绝；随后恢复并复核 rrd 重新 active、六模块齐。
#
# 为什么要先停服务（首拍实证 `11e08aa9`）：运行中的服务在"unit 从盘上消失 + reload"
# 之后被 systemd 连同 cgroup 一起清掉——`kill -0 <MainPID>` 当场失败，红的是判据的
# 前提而不是产品。这个用例要的是"没有 unit 的机器"这一形态，停机正是它的真实状态。
no_unit_case() {
  local unit=/usr/lib/systemd/system/rrd.service
  local drop=/etc/systemd/system/rrd.service.d
  local out rc=0 commit before
  commit=$(sed -n 's/^commit=//p' "$ROOT/BUNDLE_VERSION")
  before=$(sha256sum /usr/bin/rrd | cut -d' ' -f1)
  as_root test -f "$unit" || die "无 unit 例：${unit} 不在（前件不成立）"
  as_root systemctl stop rrd || die "无 unit 例：停 rrd 失败（前件不成立）"
  as_root mv "$unit" "$unit.ci-hidden"
  if as_root test -d "$drop"; then as_root mv "$drop" "$drop.ci-hidden"; fi
  as_root systemctl daemon-reload
  out=$(as_root bash rock3-tools/deploy/install-bundle.sh "$WORK/bundle.tar.gz" 2>&1) || rc=$?
  as_root mv "$unit.ci-hidden" "$unit"
  if as_root test -d "$drop.ci-hidden"; then as_root mv "$drop.ci-hidden" "$drop"; fi
  as_root systemctl daemon-reload
  assert_failed "无 unit 前置门" "$rc" "$out" '未找到已装 rrd.service' '再换树'
  [ "$(sed -n 's/^commit=//p' "$ROOT/BUNDLE_VERSION")" = "$commit" ] \
    || die "无 unit 例：装机树被改动（判据本应在动树之前拒）"
  [ "$(sha256sum /usr/bin/rrd | cut -d' ' -f1)" = "$before" ] \
    || die "无 unit 例：/usr/bin/rrd 被改动（判据本应在动树之前拒）"
  as_root systemctl start rrd || die "无 unit 例：恢复 unit 后 rrd 启动失败"
  for _ in $(seq 1 60); do
    as_root systemctl is-active --quiet rrd && break
    sleep 1
  done
  as_root systemctl is-active --quiet rrd \
    || die "无 unit 例：恢复 unit 后 rrd 不 active（后续用例的装机面已被污染）"
  wait_modules
  case_add "无 unit 前置门→拒"
}

# 二进制安装位不可写例（批1182）：板侧 /usr 只读或介质故障时，`install` 在**二进制
# 替换**处就失败。这条分支此前零覆盖，而旧行为是"回滚自己也崩在还原里、rrd 停在
# 停机态"——变更根本没发生，服务却哑了。注入面用只读 bind 挂载（普通 0555 目录挡不住
# root），把 RR3_INSTALL_BIN 指过去；还原失败必须记账而不是就地崩。
readonly_bin_case() {
  local bin="$WORK/robin" out rc=0 commit before
  as_root rm -rf "$bin"
  mkdir -p "$bin"
  bind_on "$bin" ro
  commit=$(sed -n 's/^commit=//p' "$ROOT/BUNDLE_VERSION")
  before=$(sha256sum /usr/bin/rrd | cut -d' ' -f1)
  # 环境经 sudo 会丢（env_reset）：用 `env` 显式带上，才能让安装器读到只读安装位。
  out=$(as_root env RR3_INSTALL_BIN="$bin" bash rock3-tools/deploy/install-bundle.sh \
    "$WORK/bundle.tar.gz" 2>&1) || rc=$?
  bind_off "$bin"
  assert_failed "只读二进制位" "$rc" "$out" \
    '二进制 rrd 安装失败' '已回滚到上一版' '二进制还原失败 3 件'
  assert_untouched "只读二进制位" "$commit" "$before"
  case_add "只读二进制位→记账+拉回"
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
  profile_pin_case
  no_unit_case
  readonly_bin_case
  swap_fail_case
  report_cases
  report_timing
  echo "PASS  装机器正例：deb→systemd 全模块 running；真包换树成功且装机面无漂移；坏包预检拒绝且机器未停机；坏包回滚成功；首次安装失败后机器原状态已恢复；预检干跑正/负例零改动；二进制位只读时零改动且 rrd 拉回；换树失败后 rrd 已拉回"
}

main "$@"
