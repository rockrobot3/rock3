#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 装机器失败路径与预检口径的判据族（批1194 自 install-smoke.sh 按职责拆出）。
#
# 为什么单独成篇：`install-smoke.sh` 到 401 行撞 ⑯ 的 400 管理档，而它身上压着两件
# 不同的事——**正例**（真装 deb → 起 rrd → 真包换树 → 漂移门）与**失败路径覆盖**
# （坏包回滚 / 首次安装失败 / 二进制位只读 / 换树失败 / 预检干跑 / 装配单在包内 /
# 无 unit 前置门）。本片段只回答后者：每例都断言"机器不变哑、树与二进制不变、服务回位"。
#
# 契约（调用方保证）：在 `install-smoke.sh` 的装机正例跑完后被 source；`WORK` / `ROOT` /
# `BIN` / `MODULES` 已设好，助手 `die` / `as_root` / `assert_failed` / `assert_untouched` /
# `case_add` / `bind_on` / `bind_off` / `wait_modules` / `now_ms` 已由主册与
# `install-smoke-setup.sh` 定义。片段不定义 main，只提供用例函数。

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

# 并发安装互斥例（批1199）：两个 install-bundle 同时跑会互相踩——双方都停 rrd、
# 都 rename、都换二进制，落点按调度定序，可能留下"新树 + 旧二进制"的哑机，正是
# A10.2 原子性要禁的形态。注入手段是 OS 级而非桩：由**另一个进程**（这里是持锁的
# 外层 shell，与安装器不同 open file description）真持 flock，安装器必须原地拒。
# 判据三件：rc≠0 且点名"已有安装在进行"与"未停 rrd、未动装机树"；树/二进制/服务
# 零改动（assert_untouched）；持锁者退出后锁真的释放（随后的预检干跑必须成功——
# 否则这条锁会把后面所有用例连带挡住）。
concurrent_case() {
  local out rc=0 commit before lock=/run/rockrobot3-install.lock
  local cout crc=0
  commit=$(sed -n 's/^commit=//p' "$ROOT/BUNDLE_VERSION")
  before=$(sha256sum /usr/bin/rrd | cut -d' ' -f1)
  # 持锁期间同一段脚本里再跑 --check-only（批1211）：换树窗口内的树是瞬间态，预检的
  # 结论无意义——它必须点名"安装正在进行"而不是给一份读不懂的通过/失败。
  out=$(as_root bash -c '
    exec 9>>"$1" || exit 3
    flock -n 9 || exit 3
    printf "%s\n" "$$" >"$1.owner"
    bash rock3-tools/deploy/install-bundle.sh "$2" 2>&1
    exit $?
  ' rr3-lock "$lock" "$WORK/bundle.tar.gz" 2>&1) || rc=$?
  cout=$(as_root bash -c '
    exec 9>>"$1" || exit 3
    flock -n 9 || exit 3
    bash rock3-tools/deploy/install-bundle.sh --check-only "$2" 2>&1
    exit $?
  ' rr3-lock "$lock" "$WORK/bundle.tar.gz" 2>&1) || crc=$?
  assert_failed "并发安装互斥例" "$rc" "$out" \
    '已有安装在进行' '未停 rrd、未动装机树'
  assert_failed "并发预检互斥例" "$crc" "$cout" \
    '已有安装在进行' '预检在换树窗口内没有意义'
  assert_untouched "并发安装互斥例" "$commit" "$before"
  as_root bash rock3-tools/deploy/install-bundle.sh --check-only \
    "$WORK/bundle.tar.gz" >/dev/null 2>&1 \
    || die "并发安装互斥例：持锁者退出后锁未释放（正常安装路径被挡住）"
  case_add "并发安装/预检→拒（不停机）"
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

# 归档换包门（S49-440）：清单/类型校验与解包必须同一份字节——在 `-tvzf` 之后把原
# 路径换成含 PWNED 标记的另一份归档，装机树不得出现未校验归档的成员（旧实现
# 解包读的是原路径，PWNED 落树）。
swap_archive_case() {
  local shim="$WORK/tar-shim" evil="$WORK/evil.tar.gz" target="$WORK/swap-target.tar.gz"
  local d top out rc=0
  d=$(mktemp -d "$WORK/swapsrc.XXXXXX")
  tar -xzf "$WORK/bundle.tar.gz" -C "$d"
  top=$(basename "$(find "$d" -mindepth 1 -maxdepth 1 -type d)")
  printf 'PWNED\n' >"$d/$top/PWNED"
  tar -C "$d" -czf "$evil" "$top"
  cp "$WORK/bundle.tar.gz" "$target"
  mkdir -p "$shim"
  cat >"$shim/tar" <<EOF
#!/usr/bin/env bash
$(command -v tar) "\$@" || exit \$?
case "\$*" in
  *-tvzf*swap-target.tar.gz*) cp "$evil" "$target" ;;
esac
EOF
  chmod +x "$shim/tar"
  out=$(as_root env PATH="$shim:$PATH" bash rock3-tools/deploy/install-bundle.sh "$target" 2>&1) || rc=$?
  [ "$rc" -eq 0 ] || { printf '%s\n' "$out" >&2; die "换包例：正常安装失败（rc=${rc}）"; }
  if as_root test -e "$ROOT/PWNED"; then
    die "换包例：解包读了校验后被替换的归档（PWNED 落树）"
  fi
  rm -rf "$shim" "$d" "$evil" "$target"
  wait_modules
  case_add "归档换包→解包仍用已校验副本"
}

# 安装根形制门（S49-451）：/./、/usr/lib/../、/.. 等拼写不得绕过"不得为 /"直接
# 进入 cp -a/rm -rf；须在动树前 fail-closed 点名拒（旧实现只做字符串 != "/"）。
root_guard_case() {
  local bad out rc
  for bad in "/./" "/usr/lib/../" "/.."; do
    rc=0
    out=$(as_root bash rock3-tools/deploy/install-bundle.sh --check-only \
      "$WORK/bundle.tar.gz" "$bad" 2>&1) || rc=$?
    if [ "$rc" -eq 0 ] || ! grep -q '安装根' <<<"$out"; then
      printf '%s\n' "$out" >&2
      die "安装根形制门：${bad} 未被拒（rc=${rc}）"
    fi
  done
  case_add "安装根形制门→./ 与 .. 拼写拒"
}

# 锁位形制门（S49-477）：安装互斥锁位被 FIFO/符号链接占住时，旧实现 `: >>"$LOCK"`
# 打开无读端 FIFO 当场挂死、`>>` 跟链锁到别的文件；`.owner` 写截断跟链写穿目标。
# 判据：FIFO/符号链接锁位均 rc=1 且点名"锁位…非普通文件/符号链接"（不挂死）；
# 符号链接目标字节原样；`.owner` 符号链接位被摘链重建为普通文件。
lock_shape_case() {
  local lock=/run/rockrobot3-install.lock victim="$WORK/lockvictim" out rc
  as_root rm -f "$lock" "$lock.owner"
  as_root mkfifo "$lock"
  rc=0
  out=$(as_root timeout 8 bash rock3-tools/deploy/install-bundle.sh \
    --check-only "$WORK/bundle.tar.gz" 2>&1) || rc=$?
  as_root rm -f "$lock"
  if [ "$rc" -ne 1 ] || ! grep -q '锁位' <<<"$out"; then
    printf '%s\n' "$out" >&2
    die "锁位形制门：FIFO 锁位未被拒（rc=${rc}；挂死 rc=124 即旧实现）"
  fi
  printf 'keep\n' >"$victim"
  as_root ln -s "$victim" "$lock"
  rc=0
  out=$(as_root bash rock3-tools/deploy/install-bundle.sh \
    --check-only "$WORK/bundle.tar.gz" 2>&1) || rc=$?
  as_root rm -f "$lock"
  if [ "$rc" -ne 1 ] || ! grep -q '锁位' <<<"$out"; then
    printf '%s\n' "$out" >&2
    die "锁位形制门：符号链接锁位未被拒（rc=${rc}）"
  fi
  [ "$(cat "$victim")" = "keep" ] || die "锁位形制门：锁位符号链接目标被写穿"
  printf 'keep2\n' >"$victim"
  as_root ln -s "$victim" "$lock.owner"
  rc=0
  out=$(as_root bash rock3-tools/deploy/install-bundle.sh \
    --check-only "$WORK/bundle.tar.gz" 2>&1) || rc=$?
  if [ "$rc" -ne 0 ]; then
    printf '%s\n' "$out" >&2
    die "锁位形制门：.owner 符号链接时正常预检被拒（rc=${rc}）"
  fi
  [ "$(cat "$victim")" = "keep2" ] || die "锁位形制门：.owner 符号链接目标被写穿"
  as_root test -f "$lock.owner" && ! as_root test -L "$lock.owner" \
    || die "锁位形制门：.owner 未摘链重建为普通文件"
  as_root rm -f "$lock" "$lock.owner"
  case_add "锁位形制门→FIFO/符号链接拒且 .owner 不写穿"
}

# 用法面形制门（S49-510）：手误选项/多余位置参数不得落「部署包不存在」误导归因；
# 判据 rc=2 且点名（旧实现把 --chek-only 当 BUNDLE 报缺件、第三位置参数静默丢弃）。
usage_case() {
  local out rc
  rc=0
  out=$(bash rock3-tools/deploy/install-bundle.sh --chek-only "$WORK/bundle.tar.gz" 2>&1) || rc=$?
  if [ "$rc" -ne 2 ] || ! grep -q '未知参数: --chek-only' <<<"$out"; then
    printf '%s\n' "$out" >&2
    die "用法面：手误选项未按用法错拒（rc=${rc}）"
  fi
  rc=0
  out=$(bash rock3-tools/deploy/install-bundle.sh "$WORK/bundle.tar.gz" "$ROOT" extra 2>&1) || rc=$?
  if [ "$rc" -ne 2 ] || ! grep -q '位置参数过多' <<<"$out"; then
    printf '%s\n' "$out" >&2
    die "用法面：多余位置参数未拒（rc=${rc}）"
  fi
  case_add "用法面→手误选项/多余位置参数 rc=2 点名"
}

