#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# OTA 签名/验签演练（ADR-0026，A1c）：CI 用临时测试种子走完整链路，
# 不触碰真实私钥；正例一条 + 负例四条（镜像篡改/清单篡改/错公钥/降级）+ 形制拒路六条
# （未知/缺子命令、写命令缺路径、公私钥源同给、降级开关孤立、install 缺 --confirm）
# + slots 读侧对合 + install 正例与目标形态两拒路（批1200/1209）+ M6 upgrade 正例
# 与四拒路（缺 confirm/同槽/factory/坏镜像）+ 在线 OTA 下载链 fetch/online-upgrade
# 正例与拒路（缺 confirm/404/镜像篡改）。退出码 1（业务拒）与 2（用法错）分开
# 断言：运维脚本靠这两个码分派"验签不过"与"参数写错"，混成一个非零码等于把分派面丢掉。
#
# 用法：ota-sign-smoke.sh <rr3-ota-ctl 可执行文件>
# 退出码：0 全部通过；1 任一步失败（文案点名失败对象）。
set -euo pipefail

# 仓根按脚本自身定位（S49-517）：旧写法 git rev-parse 在非仓内 cwd 报「不在 git 仓库内」、
# 在 rock3-tools 等叶仓子目录误定位到叶仓根（cd 后链上步骤全找不到）。
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$root"
BIN="${1:-}"
if [ "${BIN}" = "--self-test" ]; then
  rc=0; out=$(bash "$0" 2>&1) || rc=$?
  [ "$rc" -eq 2 ] && grep -qF '缺可执行 rr3-ota-ctl' <<<"$out" || { echo "FAIL  ota-sign-smoke self-test/缺参未按用法错拒（rc=${rc}）" >&2; exit 1; }
  echo "PASS  ota-sign-smoke 自检（仓根自定位 + 缺参 rc=2 点名）"; exit 0
fi
if [ -z "$BIN" ] || [ ! -x "$BIN" ]; then
  echo "ERROR: 缺可执行 rr3-ota-ctl（用法: $0 <rr3-ota-ctl 可执行文件>）" >&2
  exit 2
fi

work="$(mktemp -d "${TMPDIR:-/tmp}/rr3-ota-sign.XXXXXX")"
trap 'rm -rf "$work"' EXIT

fail() {
  echo "FAIL  $*" >&2
  exit 1
}

key="$work/sign.key"
pub="$work/sign.pub"
image="$work/rr3-rootfs-smoke.img"
manifest="$work/rr3-ota.manifest"
sig="$work/rr3-ota.sig"

umask 077
printf '%s\n' "$(printf '11%.0s' $(seq 1 32))" > "$key"
chmod 600 "$key"
printf 'rr3-rootfs-smoke' > "$image"

"$BIN" keypub --key-file "$key" --out-pub "$pub" >/dev/null || fail "keypub 失败"
"$BIN" manifest --image "$image" --platform rk3566 --board radxa-zero3 --version 0.0.8 --key-file "$key" --out "$manifest" >/dev/null || fail "manifest 生成失败"
"$BIN" sign --manifest "$manifest" --key-file "$key" --sig-out "$sig" >/dev/null || fail "签名失败"

verify() {
  "$BIN" verify --manifest "$manifest" --sig "$sig" --pub "$pub" \
    --image "$image" --platform rk3566 --board radxa-zero3 "$@"
}

verify --current-version 0.0.7 >/dev/null || fail "正例验签失败"
verify --current-version 0.0.8 --allow-downgrade >/dev/null || fail "显式降级应通过"

expect_fail() {
  local needle="$1"
  shift
  local log="$work/negative.log"
  if "$@" >"$log" 2>&1; then
    fail "负例未被拒（期望含 ${needle}）"
  fi
  grep -qF "$needle" "$log" || fail "负例拒因缺 ${needle}（实得：$(tr '\n' ' ' < "$log")）"
}

bad_image="$work/bad.img"
cp "$image" "$bad_image"
printf 'x' >> "$bad_image"
expect_fail "镜像校验失败" \
  "$BIN" verify --manifest "$manifest" --sig "$sig" --pub "$pub" \
  --image "$bad_image" --platform rk3566 --board radxa-zero3

bad_manifest="$work/bad.manifest"
sed 's/version=0.0.8/version=0.0.9/' "$manifest" > "$bad_manifest"
expect_fail "验签失败" \
  "$BIN" verify --manifest "$bad_manifest" --sig "$sig" --pub "$pub" \
  --image "$image" --platform rk3566 --board radxa-zero3

other_key="$work/other.key"
other_pub="$work/other.pub"
printf '%s\n' "$(printf '22%.0s' $(seq 1 32))" > "$other_key"
chmod 600 "$other_key"
"$BIN" keypub --key-file "$other_key" --out-pub "$other_pub" >/dev/null \
  || fail "第二把 keypub 失败"
expect_fail "key_id 不匹配" \
  "$BIN" verify --manifest "$manifest" --sig "$sig" --pub "$other_pub" \
  --image "$image" --platform rk3566 --board radxa-zero3

expect_fail "拒绝降级" \
  "$BIN" verify --manifest "$manifest" --sig "$sig" --pub "$pub" \
  --image "$image" --platform rk3566 --board radxa-zero3 --current-version 0.0.8

# slots 读侧（批1200）：只读打印在册槽位与对合关系，不碰任何路径。对合写错会让
# 现场"回滚到对侧"的处置直接落到错槽位——这条读面此前只有单测。
slots_out="$("$BIN" slots)" || fail "slots 失败"
for want in "rr_a  peer=rr_b" "rr_b  peer=rr_a" "rr_factory  peer=rr_factory" \
  "模块级暂存，无对侧"; do
  grep -qF "$want" <<<"$slots_out" \
    || fail "slots 输出缺 [${want}]（实得：$(tr '\n' ' ' <<<"$slots_out")）"
done
echo "PASS  slots 读侧（三个槽位对合 + 暂存分区）"

# 形制拒路（批1200）：用法错必须**退出码 2**并点名手误类型；业务拒是 1。
# 判据两向都断：码不对（把用法错报成 1 或 0）与文案不对（拒了但没说清）都算红。
expect_use() {
  local needle="$1" rc=0
  shift
  "$@" >"$work/use.log" 2>&1 || rc=$?
  [ "$rc" -eq 2 ] || fail "形制拒路退出码应为 2（实得 ${rc}）：$*"
  grep -qF "$needle" "$work/use.log" \
    || fail "形制拒路未点名 ${needle}（实得：$(tr '\n' ' ' < "$work/use.log" | cut -c1-200)）"
}
expect_use "未知子命令" "$BIN" bogus
expect_use "缺子命令" "$BIN"
# 写命令不缺省碰任何路径（模块头注释的承诺）：缺 --bootconf 必须当场拒，不能猜默认档。
expect_use "必须显式传 --bootconf" "$BIN" switch rr_a
expect_use "二选一" "$BIN" verify --manifest "$manifest" --sig "$sig" \
  --pub "$pub" --pub-dir "$work"
expect_use "只在同时给 --current-version 时有效" "$BIN" verify \
  --manifest "$manifest" --sig "$sig" --pub "$pub" --allow-downgrade
# install 会写目标文件：缺 --confirm 必须在碰目标之前拒（写了才发现敲错就晚了）。
expect_use "必须显式传 --confirm" "$BIN" install --manifest "$manifest" \
  --sig "$sig" --pub "$pub" --image "$image" --target "$work/install-target"
[ ! -e "$work/install-target" ] || fail "install 缺 --confirm 仍碰了目标文件"
echo "PASS  形制拒路六条（用法错一律退出码 2）"

# install 正例（批1209）：这是 CLI 里**唯一的写路径**（OTA staging 落位），此前只有
# "缺 --confirm" 这一条拒路被告过，正例从未在流水线里真跑——而它做的是"独占建临时件
# → 流式写 + fsync → 摘要复核 → rename"的原子落位，坏了的表现是"目标文件看着在、
# 内容却是半截/旧版"，装到板子上才发现。判据三件：点名"安装完成"；目标与源镜像
# **逐字节相同**（cmp，不只看大小）；再核 sha256（摘要复核是它自己的语义，这里独立复核）。
tgt="$work/install-target"
if ! "$BIN" install --manifest "$manifest" --sig "$sig" --pub "$pub" \
     --image "$image" --target "$tgt" --confirm >"$work/install.log" 2>&1; then
  fail "install 正例失败：$(tr '\n' ' ' < "$work/install.log" | cut -c1-200)"
fi
grep -qF "安装完成" "$work/install.log" || fail "install 正例未点名「安装完成」"
cmp -s "$image" "$tgt" || fail "install 落位内容与源镜像不一致（原子写/摘要复核失效）"
[ "$(sha256sum "$image" | cut -d' ' -f1)" = "$(sha256sum "$tgt" | cut -d' ' -f1)" ] \
  || fail "install 落位 sha256 与源镜像不同"
# 目标形态拒路（批1209）：块设备/槽位写入归 M6，普通文件以外的目标必须在写之前拒；
# 目标=源同样是歧义（原地覆盖等于把交付物写坏），两条都属业务拒（退出码 1）。
expect_fail "拒绝安装：源镜像与目标路径相同" "$BIN" install \
  --manifest "$manifest" --sig "$sig" --pub "$pub" --image "$image" \
  --target "$image" --confirm
mkdir -p "$work/target-dir"
expect_fail "不是普通文件" "$BIN" install --manifest "$manifest" --sig "$sig" \
  --pub "$pub" --image "$image" --target "$work/target-dir" --confirm
echo "PASS  install 正例（原子落位逐字节一致）+ 目标形态两拒路"

# S01 信任边界（批B60）：rr3-ota-ctl 生产面只读装配注入的受控目录/主机表，缺表
# fail-closed 拒。本演练以临时目录与回环 HTTP 服务作受控面，显式注入；不改变
# 生产缺省（部署不设即拒）。
export RR3_OTA_TRUST_SLOT_DEV="$work"
export RR3_OTA_TRUST_KEYS="$work"
export RR3_OTA_TRUST_HOSTS="127.0.0.1"
export RR3_OTA_TRUST_ALLOW_HTTP=1
# 主机面冒烟以普通文件模拟槽位（无块设备）：双重显式（本环境 + 命令行旗标）才放行，
# 生产缺省忽略（生产面拒任意普通文件槽位）。
export RR3_OTA_TEST_ALLOW_REGULAR=1

# upgrade 正例（M6 主机面）：验签 → 写对侧槽+回读 → 持锁上膛 → 切引导。
# 负例先跑且都不得改槽/env/引导；正例最后断言槽头逐字节、env 四变量与引导标签。
up="$work/upgrade"
mkdir -p "$up/by-label"
dd if=/dev/zero of="$up/rr_a.dev" bs=4096 count=1 status=none
dd if=/dev/zero of="$up/rr_b.dev" bs=4096 count=1 status=none
cp "$up/rr_b.dev" "$up/rr_b.orig"
ln -s ../rr_b.dev "$up/by-label/rr_b"
cat > "$up/extlinux.conf" <<'EOF'
label rockrobot3
    append root=LABEL=rr_a rootwait rw console=ttyS2,1500000
EOF
envf="$up/uboot.env"
python3 - "$envf" <<'PY'
import struct, sys, zlib
size = 256
payload = b"bootcmd=run distro_bootcmd\x00\x00"
payload = payload.ljust(size - 4, b"\x00")
open(sys.argv[1], "wb").write(struct.pack("<I", zlib.crc32(payload) & 0xffffffff) + payload)
PY
printf '%s 0 256\n' "$envf" > "$up/fw_env.config"
printf 'console=ttyS2,1500000 root=LABEL=rr_a rootwait\n' > "$up/cmdline"
upgrade() {
  "$BIN" upgrade --manifest "$manifest" --sig "$sig" --pub "$pub" \
    --platform rk3566 --board radxa-zero3 --slot rr_b --dev-dir "$up/by-label" \
    --cmdline "$up/cmdline" --bootconf "$up/extlinux.conf" \
    --env "$up/fw_env.config" --limit 3 --altcmd "run altboot" \
    --test-allow-regular-slot --test-allow-cmdline "$@"
}
expect_use "必须显式传 --confirm" upgrade
expect_fail "拒绝写入当前运行槽" "$BIN" upgrade \
  --manifest "$manifest" --sig "$sig" --pub "$pub" --platform rk3566 \
  --board radxa-zero3 --slot rr_a --slot-dev "$up/rr_a.dev" \
  --cmdline "$up/cmdline" --bootconf "$up/extlinux.conf" \
  --env "$up/fw_env.config" --limit 3 --altcmd "run altboot" --test-allow-regular-slot --test-allow-cmdline --confirm
expect_fail "rr_factory" "$BIN" upgrade \
  --manifest "$manifest" --sig "$sig" --pub "$pub" --platform rk3566 \
  --board radxa-zero3 --slot rr_factory --dev-dir "$up/by-label" \
  --cmdline "$up/cmdline" --bootconf "$up/extlinux.conf" \
  --env "$up/fw_env.config" --limit 3 --altcmd "run altboot" --test-allow-regular-slot --test-allow-cmdline --confirm
expect_fail "镜像校验失败" "$BIN" upgrade \
  --manifest "$manifest" --sig "$sig" --pub "$pub" --image "$bad_image" \
  --platform rk3566 --board radxa-zero3 --slot rr_b --dev-dir "$up/by-label" \
  --cmdline "$up/cmdline" --bootconf "$up/extlinux.conf" \
  --env "$up/fw_env.config" --limit 3 --altcmd "run altboot" --test-allow-regular-slot --test-allow-cmdline --confirm
cmp -s "$up/rr_b.dev" "$up/rr_b.orig" || fail "upgrade 负例改动了目标槽"
grep -qF "root=LABEL=rr_a" "$up/extlinux.conf" || fail "upgrade 负例改动了引导配置"
if ! upgrade --confirm > "$up/upgrade.log" 2>&1; then
  fail "upgrade 正例失败：$(tr '\n' ' ' < "$up/upgrade.log" | cut -c1-200)"
fi
grep -qF "升级完成" "$up/upgrade.log" || fail "upgrade 正例未点名「升级完成」"
img_sz="$(wc -c < "$image" | tr -d ' ')"
head -c "$img_sz" "$up/rr_b.dev" > "$up/slot-head"
cmp -s "$image" "$up/slot-head" || fail "槽位头部与源镜像不一致（写入/回读失败）"
[ "$(wc -c < "$up/rr_b.dev" | tr -d ' ')" -eq 4096 ] || fail "槽位容量被意外截断"
grep -qF "root=LABEL=rr_b" "$up/extlinux.conf" || fail "引导配置未切到 rr_b"
grep -aqF "upgrade_available=1" "$envf" || fail "env 未上膛 upgrade_available=1"
grep -aqF "bootcount=0" "$envf" || fail "env 未归零 bootcount"
grep -aqF "bootlimit=3" "$envf" || fail "env 未写入 bootlimit=3"
grep -aqF "altbootcmd=run altboot" "$envf" || fail "env 未写入 altbootcmd"
echo "PASS  upgrade 正例（写槽+回读+上膛+切引导）+ 缺 confirm / 同槽 / factory / 坏镜像 四拒路"

# 在线 OTA 下载链（M6 板上批）：本地 HTTP 服务按规范名提供镜像/manifest/签名，
# fetch 只下载验签落盘；online-upgrade 完成下载→验签→标准四步升级。负例先跑且
# 都不得改槽/env/引导；服务只绑 127.0.0.1，退出即杀。
rel="$work/online-rel"
mkdir -p "$rel" "$work/fetched"
on_img="$rel/rr3-rootfs-rk3566-0.0.8.img"
cp "$image" "$on_img"
"$BIN" manifest --image "$on_img" --platform rk3566 --board radxa-zero3 \
  --version 0.0.8 --key-file "$key" --out "$on_img.manifest" >/dev/null
"$BIN" sign --manifest "$on_img.manifest" --key-file "$key" --sig-out "$on_img.sig" >/dev/null
port="$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1]); s.close()')"
python3 -m http.server "$port" --bind 127.0.0.1 --directory "$rel" >"$work/http.log" 2>&1 &
http_pid=$!
lo_a=""
lo_b=""
cleanup() {
  kill "$http_pid" 2>/dev/null || true
  [ -z "${bad_pid:-}" ] || kill "$bad_pid" 2>/dev/null || true
  [ -z "$lo_a" ] || losetup -d "$lo_a" 2>/dev/null || true
  [ -z "$lo_b" ] || losetup -d "$lo_b" 2>/dev/null || true
  rm -rf "$work"
}
trap cleanup EXIT
for _ in $(seq 1 50); do
  python3 -c "import socket,sys; s=socket.socket(); s.settimeout(0.2); sys.exit(0 if s.connect_ex(('127.0.0.1',$port))==0 else 1)" && break
  sleep 0.1
done
base="http://127.0.0.1:$port"
if ! "$BIN" fetch --url "$base" --platform rk3566 --board radxa-zero3 --version 0.0.8 \
     --pub "$pub" --out-dir "$work/fetched" > "$work/fetch.log" 2>&1; then
  fail "fetch 正例失败：$(tr '\n' ' ' < "$work/fetch.log" | cut -c1-200)"
fi
grep -qF "下载并验签通过" "$work/fetch.log" || fail "fetch 正例未点名「下载并验签通过」"
cmp -s "$image" "$work/fetched/rr3-rootfs-rk3566-0.0.8.img" \
  || fail "fetch 落盘镜像与源镜像不一致"
[ -f "$work/fetched/rr3-rootfs-rk3566-0.0.8.img.manifest" ] || fail "fetch 缺 manifest 落盘"
[ -f "$work/fetched/rr3-rootfs-rk3566-0.0.8.img.sig" ] || fail "fetch 缺签名落盘"
echo "PASS  fetch 正例（规范名下载 + 验签 + 逐字节落盘）"

on="$work/online-up"
mkdir -p "$on/by-label"
dd if=/dev/zero of="$on/rr_a.dev" bs=4096 count=1 status=none
dd if=/dev/zero of="$on/rr_b.dev" bs=4096 count=1 status=none
cp "$on/rr_b.dev" "$on/rr_b.orig"
ln -s ../rr_b.dev "$on/by-label/rr_b"
cat > "$on/extlinux.conf" <<'EOF'
label rockrobot3
    append root=LABEL=rr_a rootwait rw console=ttyS2,1500000
EOF
onen="$on/uboot.env"
python3 - "$onen" <<'PY'
import struct, sys, zlib
size = 256
payload = b"bootcmd=run distro_bootcmd\x00\x00"
payload = payload.ljust(size - 4, b"\x00")
open(sys.argv[1], "wb").write(struct.pack("<I", zlib.crc32(payload) & 0xffffffff) + payload)
PY
printf '%s 0 256\n' "$onen" > "$on/fw_env.config"
printf 'console=ttyS2,1500000 root=LABEL=rr_a rootwait\n' > "$on/cmdline"
online() {
  "$BIN" online-upgrade --url "$base" --platform rk3566 --board radxa-zero3 \
    --pub "$pub" --slot rr_b --dev-dir "$on/by-label" \
    --cmdline "$on/cmdline" --bootconf "$on/extlinux.conf" \
    --env "$on/fw_env.config" --limit 3 --altcmd "run altboot" \
    --test-allow-regular-slot --test-allow-cmdline "$@"
}
expect_use "必须显式传 --confirm" online --version 0.0.8
expect_fail "HTTP 404" online --version 0.0.9 --confirm
# 篡改镜像：服务目录换成镜像多一字节的另一份（manifest/签名保持原样）
badrel="$work/online-bad"
cp -a "$rel" "$badrel"
printf 'x' >> "$badrel/rr3-rootfs-rk3566-0.0.8.img"
badport="$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1]); s.close()')"
python3 -m http.server "$badport" --bind 127.0.0.1 --directory "$badrel" >"$work/http-bad.log" 2>&1 &
bad_pid=$!
for _ in $(seq 1 50); do
  python3 -c "import socket,sys; s=socket.socket(); s.settimeout(0.2); sys.exit(0 if s.connect_ex(('127.0.0.1',$badport))==0 else 1)" && break
  sleep 0.1
done
expect_fail "镜像校验失败" "$BIN" online-upgrade --url "http://127.0.0.1:$badport" \
  --platform rk3566 --board radxa-zero3 --version 0.0.8 --pub "$pub" \
  --slot rr_b --dev-dir "$on/by-label" --cmdline "$on/cmdline" \
  --bootconf "$on/extlinux.conf" --env "$on/fw_env.config" --limit 3 \
  --altcmd "run altboot" --test-allow-regular-slot --test-allow-cmdline --confirm
kill "$bad_pid" 2>/dev/null || true
cmp -s "$on/rr_b.dev" "$on/rr_b.orig" || fail "online-upgrade 负例改动了目标槽"
grep -qF "root=LABEL=rr_a" "$on/extlinux.conf" || fail "online-upgrade 负例改动了引导配置"
if ! online --version 0.0.8 --confirm > "$on/online.log" 2>&1; then
  fail "online-upgrade 正例失败：$(tr '\n' ' ' < "$on/online.log" | cut -c1-200)"
fi
grep -qF "升级完成" "$on/online.log" || fail "online-upgrade 正例未点名「升级完成」"
head -c "$img_sz" "$on/rr_b.dev" > "$on/slot-head"
cmp -s "$image" "$on/slot-head" || fail "online-upgrade 槽位头部与源镜像不一致"
grep -qF "root=LABEL=rr_b" "$on/extlinux.conf" || fail "online-upgrade 引导配置未切到 rr_b"
grep -aqF "upgrade_available=1" "$onen" || fail "online-upgrade env 未上膛"
grep -aqF "altbootcmd=run altboot" "$onen" || fail "online-upgrade env 未写 altbootcmd"
echo "PASS  online-upgrade 正例（下载→验签→写槽+回读→上膛→切引导）+ 缺 confirm / 404 / 镜像篡改 三拒路"

# U-Boot 回滚链（标准序第 4/6 步）：ok 解除两变量保留落点/上限；arm 重上膛四变量；
# 形制拒路（limit 非数/缺 altcmd 退出码 2）与业务拒（limit=0 退出码 1）。
if ! "$BIN" rollback ok --env "$up/fw_env.config" > "$work/rb-ok.log" 2>&1; then
  fail "rollback ok 失败：$(tr '\n' ' ' < "$work/rb-ok.log" | cut -c1-200)"
fi
grep -qF "回滚链已解除" "$work/rb-ok.log" || fail "rollback ok 未点名解除"
grep -aqF "upgrade_available=0" "$envf" || fail "rollback ok 未清 upgrade_available"
grep -aqF "bootcount=0" "$envf" || fail "rollback ok 未归零 bootcount"
grep -aqF "bootlimit=3" "$envf" || fail "rollback ok 不应清除 bootlimit"
grep -aqF "altbootcmd=run altboot" "$envf" || fail "rollback ok 不应清除 altbootcmd"
if ! "$BIN" rollback arm --limit 5 --altcmd "run altboot2" --env "$up/fw_env.config" \
     > "$work/rb-arm.log" 2>&1; then
  fail "rollback arm 失败：$(tr '\n' ' ' < "$work/rb-arm.log" | cut -c1-200)"
fi
grep -qF "回滚链已上膛" "$work/rb-arm.log" || fail "rollback arm 未点名上膛"
grep -aqF "upgrade_available=1" "$envf" || fail "rollback arm 未上膛"
grep -aqF "bootcount=0" "$envf" || fail "rollback arm 未归零 bootcount"
grep -aqF "bootlimit=5" "$envf" || fail "rollback arm 未写 bootlimit=5"
grep -aqF "altbootcmd=run altboot2" "$envf" || fail "rollback arm 未写 altbootcmd"
expect_use "必须显式传 --altcmd" "$BIN" rollback arm --limit 5 --env "$up/fw_env.config"
expect_use "只收无符号整数" "$BIN" rollback arm --limit abc --altcmd "run x" --env "$up/fw_env.config"
expect_fail "bootlimit 不得为 0" "$BIN" rollback arm --limit 0 --altcmd "run x" --env "$up/fw_env.config"
echo "PASS  U-Boot 回滚链 arm/ok（四变量上膛/解除保留落点上限）+ 三拒路"

# 真实块设备槽位演练（容器特权 + loop 设备，无板）：两块 4MiB loop 块设备冒充
# rr_a/rr_b，upgrade 写块设备槽 + 回读 + 上膛 + 切引导；install 目标为块设备必须按
# 「普通文件门」拒（块设备槽位只走 upgrade）。无可用 loop 设备（普通容器/CI 无特权）
# 时显式 SKIP，不静默冒充已覆盖。
if command -v losetup >/dev/null 2>&1 && losetup -f >/dev/null 2>&1; then
  blk_cov=""
  truncate -s 4M "$work/blk-a.img" "$work/blk-b.img"
  # 探测通过不等于真挂得上（runner 环境可能轮换后收走 /dev/loop 权限）：
  # setup 失败不走红，显式 SKIP 并点名原因，不静默冒充已覆盖。
  lo_a="$(losetup -f --show "$work/blk-a.img" 2>/dev/null)" || lo_a=""
  if [ -z "$lo_a" ]; then
    echo "SKIP  真实块设备槽位演练（loop 挂载被运行环境拒绝，探测可用但 setup 失败）"
  else
  lo_b="$(losetup -f --show "$work/blk-b.img" 2>/dev/null)" || lo_b=""
  if [ -z "$lo_b" ]; then
    losetup -d "$lo_a" 2>/dev/null || true
    echo "SKIP  真实块设备槽位演练（第二块 loop 挂载被运行环境拒绝）"
  else
  [ -b "$lo_a" ] && [ -b "$lo_b" ] || fail "loop 块设备未建立"
  expect_fail "不是普通文件" "$BIN" install --manifest "$manifest" \
    --sig "$sig" --pub "$pub" --image "$image" --target "$lo_b" --confirm
  printf 'label rockrobot3\n    append root=LABEL=rr_a rootwait rw\n' > "$up/extlinux.conf"  # 块设备真值住 /dev：本支临时补受控前缀（仅此调用）
  if ! RR3_OTA_TRUST_SLOT_DEV="$work:/dev" "$BIN" upgrade --manifest "$manifest" --sig "$sig" --pub "$pub" \
       --platform rk3566 --board radxa-zero3 --slot rr_b --slot-dev "$lo_b" \
       --cmdline "$up/cmdline" --bootconf "$up/extlinux.conf" \
       --env "$up/fw_env.config" --limit 3 --altcmd "run altboot" --test-allow-regular-slot --test-allow-cmdline --confirm \
       > "$work/blk-up.log" 2>&1; then
    fail "upgrade 写块设备失败：$(tr '\n' ' ' < "$work/blk-up.log" | cut -c1-200)"
  fi
  grep -qF "升级完成" "$work/blk-up.log" || fail "块设备 upgrade 未点名「升级完成」"
  dd if="$lo_b" of="$work/blk-head" bs=1 count="$img_sz" status=none
  cmp -s "$image" "$work/blk-head" || fail "块设备槽头部与源镜像不一致"
  [ "$(blockdev --getsize64 "$lo_b")" -eq 4194304 ] || fail "块设备容量被意外改写"
  grep -qF "root=LABEL=rr_b" "$up/extlinux.conf" || fail "块设备引导未切到 rr_b"
  echo "PASS  真实块设备槽位（loop 写槽+回读+上膛+切引导 + install 普通文件门拒）"
  blk_cov="已覆盖"
  fi
  fi
else
  echo "SKIP  真实块设备槽位演练（无可用 loop 设备；特权容器内运行覆盖）"
  blk_cov=""
fi

if [ -n "$blk_cov" ]; then
  echo "PASS  ota-sign-smoke（keypub→manifest→sign→verify + slots 读侧 + install 正例 + 4 负例 + 6 形制拒路 + 2 目标形态拒路 + upgrade 正例与 4 拒路 + fetch/online-upgrade 正例与 3 拒路 + rollback arm/ok 与 3 拒路 + 块设备槽位）"
else
  echo "PASS  ota-sign-smoke（keypub→manifest→sign→verify + slots 读侧 + install 正例 + 4 负例 + 6 形制拒路 + 2 目标形态拒路 + upgrade 正例与 4 拒路 + fetch/online-upgrade 正例与 3 拒路 + rollback arm/ok 与 3 拒路 + 块设备槽位 SKIP 未冒充）"
fi
