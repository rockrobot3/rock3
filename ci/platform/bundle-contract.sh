#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 版本化部署包（A10）结构契约的流水线判据（2026-11-27 批168）。
#
# 为什么需要它：`pack-bundle.sh` 是 rk3566 快路轨的交付件，A10 契约此前只写在脚本
# 与文档里——流水线从不真出包，"包长什么样"没有任何机器判据；2026-11-08 真板事故
# 正是包内成员版本偏斜（HEAD rrd + 旧 profile/旧模块）。本脚本把契约变成可执行断言：
# 出包之后、上传之前逐项核对，缺一件即红，且不依赖目标架构可执行（只读 `file`）。
#
# 用法：bundle-contract.sh <bundle.tar.gz> <target-triple> [预期 ELF 架构串] [期望提交|any]
#       bundle-contract.sh --self-test
#   期望提交缺省取仓 HEAD 的 12 位；`any` 用于校验**已发布**的包——它的提交是发布 tag
#   当时的提交，不是当前 HEAD，tag 真实性由 cosign 签名背书（批201 深检用）。
# 判据：0 合规 / 1 违约（逐项点名） / 2 用法错误 / 3 self-test 失败
set -euo pipefail

# 仓根按脚本自身定位（S49-498）：旧写法用 git rev-parse，cwd 不在仓内即退 2——
# 契约判据应能在任意 cwd 运行；提交号等 git 取数仍用 `git -C "$repo"`。
repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)

fail() {
	echo "FAIL  $*" >&2
	exit 1
}

# 契约期望的模块集 = 仓内模块全集减 musl 交叉例外 brain（与 pack-bundle 的例外同源：
# ring 需目标 C 工具链，musl/rust-lld 腿不带，归板上原生构建）。新增模块自动进契约。
. "$repo/ci/lib/runtime-members.sh"
mods=$(rr3_modules "$repo") || fail "仓内没有任何 rock3-modules/rr3-*/module.toml（模块清单真值缺席）"

bundle_mods() {
	local m
	for m in $mods; do
		if [ "$m" = brain ]; then
			continue
		fi
		printf 'rr3-%s\n' "$m"
	done
}

# 临时目录用全局变量 + EXIT trap：trap 在进程退出时执行，函数局部变量那时已出栈，
# 用 local 会在 `set -u` 下报 unbound（批168 自检首跑实测）。
TMPROOT=""
cleanup() {
	[ -n "$TMPROOT" ] && rm -rf "$TMPROOT"
	return 0
}
trap cleanup EXIT

# 顶层名 + BUNDLE_VERSION：包根必须叫 rockrobot3-<commit>，版本行与仓 HEAD、目标
# 三元组、八件组件一致——这三样是"同 commit 出包"的唯一凭据，缺一即版本偏斜旧病。
check_manifest() {
	local dir="$1" commit="$2" want_target="$3" f="$1/BUNDLE_VERSION" comps m
	[ -f "$f" ] || fail "缺 BUNDLE_VERSION（非 A10 版本化包）"
	if [ "$commit" != any ]; then
		[ "$(sed -n 's/^commit=//p' "$f")" = "$commit" ] \
			|| fail "BUNDLE_VERSION commit ≠ 仓 HEAD（期望 ${commit}）"
	fi
	[ "$(sed -n 's/^target=//p' "$f")" = "$want_target" ] \
		|| fail "BUNDLE_VERSION target ≠ ${want_target}"
	comps="$(sed -n 's/^components=//p' "$f")"
	for m in rrd rr3-ctl rr3-ota-ctl $(bundle_mods); do
		case ",$comps," in
		*",$m,"*) ;;
		*) fail "components 缺 $m" ;;
		esac
	done
	# natives 一致性（批1181）：板上原生件覆盖（RR3_BUNDLE_NATIVE_DIR）靠 natives 行
	# 追溯"这一件是原生件不是交叉件"——它若能指向包内不存在的件，追溯就失真，而包
	# 结构看起来仍然一切正常。逐名钉两件事：必须在 components 里，且包内真有该模块
	# 目录（natives 是"哪些件被换过"的账，不是自由文本）。
	natives="$(sed -n 's/^natives=//p' "$f")"
	for m in $(printf '%s' "$natives" | tr ',' ' '); do
		case ",$comps," in
		*",$m,"*) ;;
		*) fail "natives 含 ${m} 但 components 没有（追溯指向包外）" ;;
		esac
		[ -f "$dir/modules/$m/$m" ] \
			|| fail "natives 含 ${m} 但包内无 modules/${m}/${m}"
	done
}

check_bins() {
	local dir="$1" b
	for b in rrd rr3-ctl rr3-ota-ctl; do
		[ -f "$dir/bin/$b" ] || fail "缺 bin/$b"
		[ -x "$dir/bin/$b" ] || fail "bin/$b 无执行位"
	done
}

check_modules() {
	local dir="$1" m
	for m in $(bundle_mods); do
		[ -x "$dir/modules/$m/$m" ] || fail "缺 rock3-modules/$m/$m 或不可执行"
		[ -f "$dir/modules/$m/module.toml" ] || fail "缺 rock3-modules/$m/module.toml"
		[ -f "$dir/modules/$m/config.toml" ] || fail "缺 rock3-modules/$m/config.toml"
	done
}

# 数据面按仓内真值逐个对：装配单全量、契约四册、各平台册、各机型 wiring。
# 包内布局无 `rock3-` 前缀（profiles/contracts/hardware，与 pack-bundle.sh 的
# 出包 staging 同源）；仓内真值在 rock3-profiles / rock3-contracts /
# rock3-hardware——两侧名字不同，映射写在这里一处，别在别处再抄。
# 不写名单字面量——名单的真值在仓里，包少一件就是漏装，多一件不判（向前兼容）。
check_data() {
	local dir="$1" f rel
	for f in $(find "$repo/rock3-profiles" -type f -name '*.toml' ! -name index.toml | sort); do
		rel="${f#"$repo"/rock3-}"
		[ -f "$dir/$rel" ] || fail "缺 $rel"
	done
	for f in messaging/topics capability/slots capability/roles capability/devices; do
		[ -f "$dir/contracts/$f.toml" ] || fail "缺 rock3-contracts/$f.toml"
	done
	for f in "$repo"/rock3-hardware/soc/*.toml; do
		rel="hardware/soc/$(basename "$f")"
		[ -f "$dir/$rel" ] || fail "缺 $rel"
	done
	for f in "$repo"/rock3-hardware/machines/*.toml; do
		rel="hardware/machines/$(basename "$f")"
		[ -f "$dir/$rel" ] || fail "缺 $rel"
	done
}

# 八件二进制全是 ELF64（包不该装进任何脚本占位件）；给了架构串就再钉芯片。
check_elf() {
	local dir="$1" want="$2" b line m files="bin/rrd bin/rr3-ctl bin/rr3-ota-ctl"
	for m in $(bundle_mods); do
		files="$files modules/$m/$m"
	done
	for b in $files; do
		line="$(file -b "$dir/$b")"
		case "$line" in
		ELF\ 64-bit*) ;;
		*) fail "$b 非 ELF64：$line" ;;
		esac
		if [ -n "$want" ]; then
			case "$line" in
			*"$want"*) ;;
			*) fail "$b 架构不符（期望 ${want}）：$line" ;;
			esac
		fi
	done
}

main_check() {
	local bundle="$1" want_target="$2" want_arch="${3:-}" want_commit="${4:-}" tmp top
	[ -f "$bundle" ] || fail "包不存在: ${bundle}"
	tmp="$(mktemp -d)"
	TMPROOT="$tmp"
	top="$(tar -tzf "$bundle" | sed -n '1s|/.*||p')"
	case "$top" in
	rockrobot3-*) ;;
	*) fail "顶层目录不是 rockrobot3-<commit>：${top:-空}" ;;
	esac
	tar -xzf "$bundle" -C "$tmp"
	[ -n "$want_commit" ] || want_commit="$(git -C "$repo" rev-parse --short=12 HEAD)"
	check_manifest "$tmp/$top" "$want_commit" "$want_target"
	check_bins "$tmp/$top"
	check_modules "$tmp/$top"
	check_data "$tmp/$top"
	check_elf "$tmp/$top" "$want_arch"
	echo "PASS  bundle A10 契约合规：${top}（target=${want_target} arch=${want_arch:-只验 ELF64}）"
}

# 自检：合成包由仓内数据 + ELF64 头占位件组成（不编译），逐项注入违约判红。
st_build() {
	local stage="$1" m comps="rrd,rr3-ctl,rr3-ota-ctl" files="bin/rrd bin/rr3-ctl bin/rr3-ota-ctl"
	mkdir -p "$stage/bin" "$stage/modules"
	for d in profiles contracts hardware; do
		[ -d "$repo/rock3-$d" ] && cp -R "$repo/rock3-$d" "$stage/$d"
	done
	for m in $(bundle_mods); do
		mkdir -p "$stage/modules/$m"
		cp "$repo/rock3-modules/$m/module.toml" "$repo/rock3-modules/$m/config.toml" "$stage/modules/$m/"
		comps="$comps,$m"
		files="$files modules/$m/$m"
	done
	for m in $files; do
		printf '\177ELF\002\001\001\000\000\000\000\000\000\000\000\000\002\000\267\000' >"$stage/$m"
		chmod 0755 "$stage/$m"
	done
	printf 'commit=%s\nbuilt_at=selftest\ntarget=aarch64-unknown-linux-musl\ncomponents=%s\nnatives=\n' \
		"$(git -C "$repo" rev-parse --short=12 HEAD)" "$comps" >"$stage/BUNDLE_VERSION"
}

st_pack() {
	local stage="$1" out="$2"
	tar -C "$(dirname "$stage")" -czf "$out" "$(basename "$stage")"
}

st_case() { # 名称 期望码 [第 4 参]
	local rc=0
	bash "$0" "$st_bundle" aarch64-unknown-linux-musl "" "${3:-}" >/dev/null 2>&1 || rc=$?
	if [ "$rc" -eq "$2" ]; then
		printf 'PASS  self-test/%s（退出码 %d）\n' "$1" "$rc"
	else
		printf 'FAIL  self-test/%s（期望 %d 实得 %d）\n' "$1" "$2" "$rc"
		st_fail=1
	fi
}

st_pb() { # pack-bundle 产物路径形制门（S49-489）：落源码区须在出包前拒
	local rc=0 out
	out=$(bash "$repo/rock3-tools/deploy/pack-bundle.sh" aarch64-unknown-linux-musl \
		"$repo/rock3-tools/deploy/rr3-forbidden.tar.gz" 2>&1) || rc=$?
	if [ "$rc" -ne 1 ] || ! grep -qF '不得写入 rock3 源码区' <<<"$out" \
		|| [ -e "$repo/rock3-tools/deploy/rr3-forbidden.tar.gz" ]; then
		printf 'FAIL  self-test/pack-bundle 源码区产物路径未拒（rc=%s；%s）\n' "$rc" "${out:0:200}"
		return 1
	fi
	rc=0
	out=$(bash "$repo/rock3-tools/deploy/pack-bundle.sh" --target x 2>&1) || rc=$?
	if [ "$rc" -ne 2 ] || ! grep -qF '未知参数: --target' <<<"$out"; then
		printf 'FAIL  self-test/pack-bundle 手误选项未按用法错拒（rc=%s；%s）\n' "$rc" "${out:0:200}"
		return 1
	fi
	printf 'PASS  self-test/pack-bundle 源码区产物路径拒 + 手误选项 rc=2 点名\n'
}

st_pa() { # pack-arm64 形制门（S49-490）：源码区 OUT / 非 X.Y.Z 版本在编译前拒
	local rc=0 out
	out=$(bash "$repo/rock3-tools/deploy/pack-arm64.sh" \
		"$repo/rock3-tools/deploy/rr3-forbidden-arm64" 2>&1) || rc=$?
	if [ "$rc" -ne 2 ] || ! grep -qF '不得写入 rock3 源码区' <<<"$out" \
		|| [ -e "$repo/rock3-tools/deploy/rr3-forbidden-arm64" ]; then
		printf 'FAIL  self-test/pack-arm64 源码区 OUT 未拒（rc=%s；%s）\n' "$rc" "${out:0:200}"
		return 1
	fi
	rc=0
	out=$(RR3_DEB_VERSION=1.2 bash "$repo/rock3-tools/deploy/pack-arm64.sh" /tmp/rr3-st-pa 2>&1) || rc=$?
	if [ "$rc" -ne 2 ] || ! grep -qF '不是 X.Y.Z' <<<"$out"; then
		printf 'FAIL  self-test/pack-arm64 非 X.Y.Z 版本未拒（rc=%s；%s）\n' "$rc" "${out:0:200}"
		return 1
	fi
	printf 'PASS  self-test/pack-arm64 源码区 OUT 与非 X.Y.Z 版本均拒\n'
}

self_test() {
	local tmp
	tmp="$(mktemp -d)"
	TMPROOT="$tmp"
	st_bundle="$tmp/b.tar.gz"
	st_build "$tmp/rockrobot3-selftest"
	st_pack "$tmp/rockrobot3-selftest" "$st_bundle"
	st_case 合规包过 0
	rm "$tmp/rockrobot3-selftest/modules/rr3-sense/config.toml"
	st_pack "$tmp/rockrobot3-selftest" "$st_bundle"
	st_case 模块缺config红 1
	st_build "$tmp/rockrobot3-selftest2"
	printf 'not-an-elf\n' >"$tmp/rockrobot3-selftest2/bin/rrd"
	st_pack "$tmp/rockrobot3-selftest2" "$st_bundle"
	st_case 非ELF件红 1
	st_build "$tmp/rockrobot3-selftest3"
	sed -i.bak 's/^commit=.*/commit=000000000000/' "$tmp/rockrobot3-selftest3/BUNDLE_VERSION"
	rm -f "$tmp/rockrobot3-selftest3/BUNDLE_VERSION.bak"
	st_pack "$tmp/rockrobot3-selftest3" "$st_bundle"
	st_case commit不符红 1
	# 已发布包的校验模式（批201）：提交是 tag 当时的值，`any` 跳过 commit 锚；
	# 其余成员判据一条不松。
	st_case 发布包any跳过commit过 0 any
	# natives 一致性（批1181）：natives 是"哪些件被原生件替换过"的账，指向包外即失真。
	# rr3-brain 在 musl 包契约里既不在 components 也没有目录——最贴近真实误写的形态。
	st_build "$tmp/rockrobot3-selftest4"
	sed -i.bak 's/^natives=.*/natives=rr3-brain/' "$tmp/rockrobot3-selftest4/BUNDLE_VERSION"
	rm -f "$tmp/rockrobot3-selftest4/BUNDLE_VERSION.bak"
	st_pack "$tmp/rockrobot3-selftest4" "$st_bundle"
	st_case 覆盖件指向包外红 1
	st_build "$tmp/rockrobot3-selftest5"
	sed -i.bak 's/^natives=.*/natives=rr3-act/' "$tmp/rockrobot3-selftest5/BUNDLE_VERSION"
	rm -f "$tmp/rockrobot3-selftest5/BUNDLE_VERSION.bak"
	st_pack "$tmp/rockrobot3-selftest5" "$st_bundle"
	st_case 覆盖件在册放行 0
	st_pb || st_fail=1
	st_pa || st_fail=1
	[ "$st_fail" -eq 0 ] || return 3
	return 0
}

case "${1:-}" in
--self-test)
	st_fail=0
	self_test
	exit $?
	;;
"")
	echo "用法: $0 <bundle.tar.gz> <target-triple> [预期 ELF 架构串] [期望提交|any]" >&2
	exit 2
	;;
*) main_check "$@" ;;
esac
