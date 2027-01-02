#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# RK3566 参考机到货前静态点验（A3）：只查"数据面是否齐、是否自相矛盾"，
# 不冒充真板证据。缺件/字段不符退出 1；轴档案未标定只警告（归真板标定）。
#
# 用法：rk3566-onboard-check.sh [--strict] | --self-test
#   --strict：轴档案缺失也判红（发布前使用）；缺省只警告。
#   --self-test：自检用法面形制门（不跑静态点验）。
set -euo pipefail

# 用法面形制门（S49-512）：旧写法 `[ "${1:-}" = "--strict" ] && strict=1` 对其余
# 参数一律静默忽略——发布前手误 `--stric` 会降级成缺省非 strict 照绿（fail-open）。
# 现在只认 --strict：手误选项/多余参数按用法错 rc=2 点名。
strict=0
if [ "$#" -gt 1 ]; then
  echo "FAIL  参数过多（$# 个；用法: rk3566-onboard-check.sh [--strict]）" >&2
  exit 2
fi
case "${1:-}" in
  "") ;;
  --strict) strict=1 ;;
  -h | --help) sed -n '3,8p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
  --self-test)
    out=$(bash "$0" --stric 2>&1) && rc=0 || rc=$?
    if [ "$rc" -ne 2 ] || ! grep -qF '未知参数: --stric' <<<"$out"; then
      printf 'FAIL  self-test/手误选项未按用法错拒（rc=%s；%s）\n' "$rc" "${out:0:160}" >&2
      exit 1
    fi
    echo "PASS  rk3566-onboard-check 自检（手误选项 rc=2 点名）"
    exit 0
    ;;
  *) echo "FAIL  未知参数: ${1}（用法: rk3566-onboard-check.sh [--strict]）" >&2; exit 2 ;;
esac

# 仓根按脚本自身定位（S49-498）：旧写法用 git rev-parse，cwd 不在仓内即报
# 「不在 git 仓库内」——静态点验件应能在任意 cwd 运行，且不依赖 .git 存在。
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$root"

fail=0
warn=0

ok() { echo "  PASS  $1"; }
bad() { echo "  FAIL  $1"; fail=1; }
warned() { echo "  WARN  $1"; warn=1; }

check_file() {
  [ -s "$1" ] && ok "$1" || bad "$1 缺席或为空"
}

echo "== RK3566 数据面 =="
for f in \
  rock3-profiles/reference/default.toml rock3-profiles/variants/distro.toml \
  rock3-hardware/machines/default.toml rock3-hardware/machines/distro.toml \
  rock3-hardware/soc/rk3566.toml rock3-contracts/capability/slots.toml rock3-contracts/capability/roles.toml \
  rock3-contracts/capability/devices.toml rock3-contracts/messaging/topics.toml \
  rock3-base/os/buildroot/board/radxa-zero3/genimage.cfg \
  rock3-base/os/buildroot/board/radxa-zero3/extlinux.conf \
  rock3-base/os/distro/units/rrd.service; do
  check_file "$f"
done

for p in rock3-profiles/reference/default.toml rock3-profiles/variants/distro.toml; do
  grep -Eq '^chip = "rk3566"' "$p" && ok "$p chip=rk3566" || bad "$p chip 不是 rk3566"
  grep -Eq '^tier = "host"' "$p" && ok "$p tier=host" || bad "$p tier 不是 host"
  grep -Eq '^hal_backend = "linux"' "$p" && ok "$p hal_backend=linux" || bad "$p hal_backend 不是 linux"
done

echo "== 装配单引用面 =="
mods="$(awk -F'"' '/^"[a-z0-9._-]+" *= *"/ {print $4}' rock3-profiles/reference/default.toml | sort -u)"
[ -n "$mods" ] || bad "default.toml bindings 为空"
for m in $mods; do
  [ -f "rock3-modules/$m/module.toml" ] && ok "bindings → rock3-modules/$m" || bad "bindings 引用未在册模块 $m"
done
for m in $mods; do
  [ -f "rock3-modules/$m/config.toml" ] || warned "rock3-modules/$m/config.toml 缺席（模块可能用内置缺省）"
done

echo "== 接线与轴档案 =="
grep -q '^\[\[wire\]\]' rock3-hardware/machines/default.toml \
  && ok "rock3-hardware/machines/default.toml 有 [[wire]]" \
  || bad "rock3-hardware/machines/default.toml 无 [[wire]]"
grep -q '^\[\[wire\]\]' rock3-hardware/machines/distro.toml \
  && ok "rock3-hardware/machines/distro.toml 有 [[wire]]" \
  || bad "rock3-hardware/machines/distro.toml 无 [[wire]]"
for d in default distro; do
  if compgen -G "rock3-hardware/machines/axis/$d-*.toml" >/dev/null; then
    ok "rock3-hardware/machines/axis/$d-*.toml 在位"
  else
    if [ "$strict" -eq 1 ]; then
      bad "rock3-hardware/machines/axis/$d-*.toml 缺席（发布前必须标定）"
    else
      warned "rock3-hardware/machines/axis/$d-*.toml 缺席（真板标定前允许，归 A-PLAT/A-VOL）"
    fi
  fi
done

echo "== 平台表来源注记 =="
grep -q '待器件\|演练实例\|来源' rock3-hardware/soc/rk3566.toml \
  && ok "rk3566.toml 保留来源/待器件注记（不冒充已核对）" \
  || warned "rk3566.toml 无来源/待器件注记（真板对账前应有）"

echo "== 出厂镜像契约与引导链（到板前静态，2026-12-27 前移）=="
for f in \
  rock3-contracts/deploy/rk3566-image.toml \
  rock3-base/os/buildroot/board/radxa-zero3/post-image.sh \
  rock3-base/os/buildroot/board/radxa-zero3/flash-maskrom.md; do
  check_file "$f"
done
if bash ci/platform/rk-image-check.sh >/dev/null; then
  ok "rk-image-check 契约/genimage/post-image/烧录文档一致"
else
  bad "rk-image-check 未过（契约与镜像脚本漂移）"
fi
ext="rock3-base/os/buildroot/board/radxa-zero3/extlinux.conf"
grep -Eq '^[[:space:]]*append .*root=LABEL=rr_a' "$ext" \
  && ok "extlinux.conf 默认从 A 槽起（root=LABEL=rr_a）" \
  || bad "extlinux.conf 缺 root=LABEL=rr_a"
grep -Eq '^[[:space:]]*append .*console=ttyS2,1500000' "$ext" \
  && ok "extlinux.conf 串口 console=ttyS2,1500000" \
  || bad "extlinux.conf 缺 console=ttyS2,1500000"
grep -q 'rr3-ota-ctl' "$ext" \
  && ok "extlinux.conf 保留 A/B 切换口径注记（rr3-ota-ctl）" \
  || warned "extlinux.conf 未提 rr3-ota-ctl 切换口径（真板核对前应有）"

echo "== 出厂轨 S99rrd 装载门与观测接线（到板前静态）=="
pb="rock3-base/os/buildroot/board/radxa-zero3/post-build.sh"
s99="rock3-base/os/buildroot/board/radxa-zero3/S99rrd.sh"
for tok in \
  '--contracts /usr/lib/rockrobot3/contracts' \
  '--profile /usr/lib/rockrobot3/profiles/variants/distro.toml' \
  'RR3_HEARTBEAT_FILE=/var/run/rrd.heartbeat' \
  'RR3_SUPERVISE_HEARTBEAT=/var/run/rrd.heartbeat' \
  'RR3_SUPERVISE_PERSIST_DIR=/data/rr3/logs' \
  'RR3_SUPERVISE_SNAPSHOT_DIR=/data/rr3/crash' \
  'RR3_OTA_TRUST_KEYS=/data/rr3/keys' \
  '/data/rr3/rrd-trust.env'; do
  grep -qF -- "$tok" "$s99" && ok "S99rrd 含 $tok" || bad "S99rrd 缺接线：$tok"
done
grep -qF -- '/data/rockrobot3' "$s99" \
  && bad "S99rrd 仍写旧持久面 /data/rockrobot3（与 /data/rr3 裂面，配置不生效）" \
  || ok "S99rrd 持久面统一 /data/rr3（无旧路径残留）"
for f in \
  rock3-base/os/buildroot/board/radxa-zero3/S99rrd.sh \
  rock3-base/os/buildroot/board/radxa-zero3/rrd-supervise.sh \
  rock3-base/os/buildroot/board/radxa-zero3/rrd-supervise-selftest.sh \
  rock3-base/os/buildroot/board/radxa-zero3/rk3566-drill.sh \
  rock3-base/os/buildroot/board/radxa-zero3/rk3566-drill-selftest.sh; do
  check_file "$f"
done
for it in \
  'rrd-supervise.sh:/usr/bin/rrd-supervise' \
  'rrd-supervise-selftest.sh:/usr/bin/rrd-supervise-selftest.sh' \
  'rk3566-drill.sh:/usr/bin/rk3566-drill' \
  'rk3566-drill-selftest.sh:/usr/bin/rk3566-drill-selftest.sh' \
  'S99rrd.sh:/etc/init.d/S99rrd'; do
  src="${it%%:*}"
  dst="${it#*:}"
  needle=$(printf '%s" "$TARGET%s' "$src" "$dst")
  grep -qF -- "$needle" "$pb" \
    && ok "post-build 安装 ${dst}" \
    || bad "post-build 缺安装行：${src} → ${dst}"
done
if sh "$s99" --self-test >/dev/null 2>&1; then
  ok "S99rrd 宿主自检 PASS（pid 读口形制门：符号链接/非数字/超长/FIFO 拒）"
else
  bad "S99rrd 宿主自检未过"
fi
grep -q 'RR3_SUPERVISE_HEARTBEAT_AGE:-45' rock3-base/os/buildroot/board/radxa-zero3/rrd-supervise.sh \
  && ok "假死判龄缺省 45s（2 次超龄+poll+重启 ≈57s ≤ 60s 判据）" \
  || bad "假死判龄缺省漂移（须 45s 才满足 kill -STOP ≤60s 重启）"
if sh rock3-base/os/buildroot/board/radxa-zero3/rrd-supervise.sh --self-test >/dev/null 2>&1; then
  ok "rrd-supervise 宿主自检 PASS（重启/判龄/日志/假死演练）"
else
  bad "rrd-supervise 宿主自检未过"
fi
if sh rock3-base/os/buildroot/board/radxa-zero3/rk3566-drill.sh --self-test >/dev/null 2>&1; then
  ok "rk3566-drill 自检 PASS（装载门正反例/日志留存/判据夹具）"
else
  bad "rk3566-drill 自检未过"
fi

echo "== 结果 =="
if [ "$fail" -ne 0 ]; then
  echo "FAIL  RK3566 到货前静态点验未过（$warn 类警告）" >&2
  exit 1
fi
echo "PASS  RK3566 到货前静态点验通过（警告 $warn 类；真板证据不在本门）"
