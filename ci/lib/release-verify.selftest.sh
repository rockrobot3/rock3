#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# release-verify 自检册（2026-11-27 批178，从主文件拆出）。
#
# 判据：用假 oras 喂 manifest 夹具（release-verify.fixture.py 生成），逐项注入违约，
# 核对巡检器的退出码与点名；「全齐」一例同时防误报。夹具与假件都只在临时目录里。
#
# 结构（批1067 热点整改）：夹具搭建（rv_fix）与收尾判定（rv_expect）是机制单点，
# 各用例只写策略差异——变异开关、命令行参数、期望码与期望片段。

rv_lib="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
rv_main="$rv_lib/release-verify.sh"

# 假 oras：只认 `oras manifest fetch <ref>`，按 ref 末段点名夹具文件。
rv_stub() {
	local dir="$1"
	{
		rv_stub_head
		rv_stub_tags
		rv_stub_case
	} >"$dir/bin/oras"
	chmod 0755 "$dir/bin/oras"
	# cosign 桩（批188）：默认验签通过；RR3_COSIGN_FAIL=1 模拟无匹配签名。
	printf '%s\n' '#!/usr/bin/env bash' \
		'[ "${RR3_COSIGN_FAIL:-}" = 1 ] && { echo "Error: no matching signatures" >&2; exit 1; }' \
		'echo "{\"critical\":{}}"' >"$dir/bin/cosign"
	chmod 0755 "$dir/bin/cosign"
}

# 假 oras 三段（批1078 拆件守 ⑫ 50 行线）：头部（全局失败开关与 pull）、tags、
# 其余 manifest 取数。
rv_stub_head() {
	printf '%s\n' '#!/usr/bin/env bash' \
		'[ "${RR3_ORAS_FAIL:-}" = 1 ] && { echo "401 Unauthorized" >&2; exit 1; }' \
		'if [ "$1" = "pull" ]; then' \
		'  dir=""; shift' \
		'  while [ $# -gt 0 ]; do [ "$1" = "-o" ] && dir="$2"; shift; done' \
		'  [ -n "$dir" ] || { echo "pull 缺 -o" >&2; exit 1; }' \
		'  [ "${RR3_PULL_FAIL:-}" = 1 ] && { echo "pull failed" >&2; exit 1; }' \
		'  t=rockrobot3-distro-0.0.8-aarch64.tar.gz' \
		'  if [ "${RR3_DEEP_BAD:-}" = 1 ]; then echo bad >"$dir/$t"; else cp "$FIX/$t" "$dir/"; fi' \
		'  exit 0' \
		'fi'
}

# tags 分支：RR3_TAGS_404 = 首包 404（另一包带正式 tag）；RR3_OLD_TAG = 旧名包
# 带 tag；RR3_TAGS_EMPTY = 全包无正式 tag。
rv_stub_tags() {
	printf '%s\n' \
		'if [ "$2" = "tags" ]; then' \
		'  if [ "${RR3_TAGS_404:-}" = 1 ]; then' \
		'    case "${3:-}" in *rockrobot3) printf "edge\nv0.0.8\n";; *) echo "404 not found" >&2; exit 1;; esac' \
		'    exit 0' \
		'  fi' \
		'  if [ "${RR3_OLD_TAG:-}" = 1 ]; then' \
		'    case "${3:-}" in *rockrobot3) printf "edge\nv0.0.8\n";; *) echo edge;; esac' \
		'    exit 0' \
		'  fi' \
		'  if [ "${RR3_TAGS_EMPTY:-}" = 1 ]; then echo edge; else printf "v0.0.7\nedge\nv0.0.8\nlatest\n"; fi' \
		'  exit 0' \
		'fi'
}

# manifest 取数：按 ref 末段点名夹具文件；404 族与缺夹具都按"明确不存在"。
rv_stub_case() {
	printf '%s\n' \
		'if [ "$3" = "--descriptor" ]; then echo "{\"digest\":\"sha256:deadbeef\"}"; exit 0; fi' \
		'ref="${3:-}"' \
		'case "$ref" in' \
		'  *rockrobot3-firmware:*) f=firmware.json ;;' \
		'  *rockrobot3-distro:*) f=distro.json ;;' \
		'  *rockrobot3-ota:v*)' \
		'    { [ "${RR3_BARE_TAG:-}" = 1 ] || [ "${RR3_NO_TAG:-}" = 1 ]; } && { echo "404 not found $ref" >&2; exit 1; }' \
		'    f=ota.json ;;' \
		'  *rockrobot3-ota:*)' \
		'    [ "${RR3_NO_TAG:-}" = 1 ] && { echo "404 not found $ref" >&2; exit 1; }' \
		'    f=ota.json ;;' \
		'  *rockrobot3-buildroot:v*)' \
		'    { [ "${RR3_BARE_TAG:-}" = 1 ] || [ "${RR3_NO_TAG:-}" = 1 ]; } && { echo "404 not found $ref" >&2; exit 1; }' \
		'    f=buildroot.json ;;' \
		'  *rockrobot3-buildroot:*)' \
		'    [ "${RR3_NO_TAG:-}" = 1 ] && { echo "404 not found $ref" >&2; exit 1; }' \
		'    f=buildroot.json ;;' \
		'  *@sha256:att*) f=attest.json ;;' \
		'  *rockrobot3:v0.0.8*)' \
		'    [ "${RR3_NO_IMG:-}" = 1 ] && { echo "404 not found $ref" >&2; exit 1; }' \
		'    case "$ref" in *-amd64) f=img-amd64.json;; *-arm64) f=img-arm64.json;;' \
		'      *-riscv64) f=img-riscv64.json;; *) f=index.json;; esac ;;' \
		'  *rock3:v0.0.8*)' \
		'    { [ "${RR3_NO_IMG:-}" = 1 ] || [ "${RR3_OLD_PKG:-}" = 1 ]; } && { echo "404 not found $ref" >&2; exit 1; }' \
		'    case "$ref" in *-amd64) f=img-amd64.json;; *-arm64) f=img-arm64.json;;' \
		'      *-riscv64) f=img-riscv64.json;; *) f=index.json;; esac ;;' \
		'  *) echo "404 not found $ref" >&2; exit 1 ;;' \
		'esac' \
		'[ -f "$FIX/$f" ] || { echo "404 not found $ref" >&2; exit 1; }' \
		'cat "$FIX/$f"'
}

# 夹具搭建单点：假 oras/cosign 落位 + manifest 夹具生成（变异语义见 fixture.py）。
rv_fix() { # 目录 变异
	local d="$1"
	mkdir -p "$d/bin"
	rv_stub "$d"
	python3 "$rv_lib/release-verify.fixture.py" "$d/fix" "$2" >/dev/null
}

# 收尾判定单点：期望码精确对账 + 期望片段逐条 grep（空片段跳过）+ PASS/FAIL 文案。
rv_expect() { # 名称 期望码 实得码 巡检输出 [片段…]
	local name="$1" want="$2" got="$3" out="$4"
	shift 4
	if [ "$got" -ne "$want" ]; then
		printf 'FAIL  self-test/%s（期望 %d 实得 %d）\n' "$name" "$want" "$got"
		return 1
	fi
	local frag
	for frag in "$@"; do
		[ -n "$frag" ] || continue
		if ! printf '%s' "$out" | grep -qF "$frag"; then
			printf 'FAIL  self-test/%s（未点名：%s）\n' "$name" "$frag"
			return 1
		fi
	done
	printf 'PASS  self-test/%s（退出码 %d）\n' "$name" "$got"
	return 0
}

# 单例：变异夹具 → 跑巡检器 → 期望码 + 期望点名片段。
rv_case() { # 名称 期望码 变异 期望片段
	local d out rc
	d=$(mktemp -d)
	if ! rv_fix "$d" "$3"; then
		rm -rf "$d"
		printf 'FAIL  self-test/%s（夹具生成失败）\n' "$1"
		return 1
	fi
	out=$(FIX="$d/fix" PATH="$d/bin:$PATH" bash "$rv_main" --tag v0.0.8 --repo test 2>&1)
	rc=$?
	rm -rf "$d"
	rv_expect "$1" "$2" "$rc" "$out" "$4"
}

# 类别过滤：只核 firmware 时，distro/镜像夹具缺失不应拖红——publish 与 buildroot
# 两条流水线各产一半，tag 窗口不能用"全齐"卡对方尚未完成的产物。
rv_class_case() {
	local d out rc
	d=$(mktemp -d)
	rv_fix "$d" none
	rm -f "$d/fix/distro.json" "$d/fix/index.json"
	out=$(FIX="$d/fix" PATH="$d/bin:$PATH" bash "$rv_main" --tag v0.0.8 --classes firmware 2>&1)
	rc=$?
	rm -rf "$d"
	rv_expect 类别过滤只核所选 0 "$rc" "$out" 'classes=firmware'
}

# 缺件（批186）：远端明确 not found 时结论是缺件（退出 1），不是"未定"。
rv_missing_case() {
	local d out rc
	d=$(mktemp -d)
	rv_fix "$d" none
	rm -f "$d/fix/distro.json"
	out=$(FIX="$d/fix" PATH="$d/bin:$PATH" bash "$rv_main" --tag v0.0.8 --classes distro 2>&1)
	rc=$?
	rm -rf "$d"
	rv_expect 远端明确不存在报缺件 1 "$rc" "$out" '缺件'
}

# 取数失败（批183）：401/网络错误必须报"未定"（退出 2），不能与"缺件"混成同一结论。
rv_fetch_fail_case() {
	local d out rc
	d=$(mktemp -d)
	rv_fix "$d" none
	out=$(RR3_ORAS_FAIL=1 FIX="$d/fix" PATH="$d/bin:$PATH" bash "$rv_main" --tag v0.0.8 2>&1)
	rc=$?
	rm -rf "$d"
	rv_expect 取数失败报未定 2 "$rc" "$out" '取数失败'
}

# 环境注入单例（批188 立作签名面，批1071 起兼作包名与开关族）：一个 env 赋值 +
# 命令行参数 + 期望码与点名片段。名字不叫 sig——它已不只服务签名用例。
rv_env_case() { # 名称 期望码 环境赋值 额外参数 期望片段 [rm-cosign]
	local d out rc
	d=$(mktemp -d)
	rv_fix "$d" none
	[ "${6:-}" = rm-cosign ] && rm -f "$d/bin/cosign"
	# 空开关时给一个无害变量，绕开 bash 3.2 的空数组 + set -u。
	out=$(env "${3:-RR3_NOOP}=1" FIX="$d/fix" PATH="$d/bin:$PATH" \
		bash "$rv_main" --tag v0.0.8 $4 2>&1)
	rc=$?
	rm -rf "$d"
	rv_expect "$1" "$2" "$rc" "$out" "$5"
}

# --tag auto（批189）：取 registry 最新正式 semver tag；一个正式 tag 都没有时必须报未定，
# 不能退化成"随便挑一个 edge/latest 去核"。
rv_auto_case() { # 名称 期望码 空tag开关 期望片段
	local d out rc
	d=$(mktemp -d)
	rv_fix "$d" none
	out=$(env "${3:-RR3_NOOP}=1" FIX="$d/fix" PATH="$d/bin:$PATH" \
		bash "$rv_main" --tag auto --repo test --classes firmware 2>&1)
	rc=$?
	rm -rf "$d"
	rv_expect "$1" "$2" "$rc" "$out" "$4"
}

# digest 汇总表（批192）：回执直接引用，必须逐类列出并带 digest（stub 固定 deadbeef）。
rv_digest_case() {
	local d out rc
	d=$(mktemp -d)
	rv_fix "$d" none
	out=$(FIX="$d/fix" PATH="$d/bin:$PATH" bash "$rv_main" --tag v0.0.8 2>&1)
	rc=$?
	rm -rf "$d"
	rv_expect digest汇总表 0 "$rc" "$out" '制品 digest' 'sha256:deadbeef'
}

# 深检（批201）：拉回 tar 过 A10 契约；坏包必须红，拉层失败按未定。
rv_deep_case() { # 名称 期望码 开关 期望片段
	local d out rc
	d=$(mktemp -d)
	rv_fix "$d" none
	out=$(env "${3:-RR3_NOOP}=1" FIX="$d/fix" PATH="$d/bin:$PATH" \
		bash "$rv_main" --tag v0.0.8 --classes distro --deep 2>&1)
	rc=$?
	rm -rf "$d"
	rv_expect "$1" "$2" "$rc" "$out" "$4"
}

# 用法面：非正式版 tag 与选项缺值都必须在取数之前拒绝（退出 2）。
rv_usage_case() {
	local rc out
	bash "$rv_main" --tag latest >/dev/null 2>&1
	rc=$?
	rv_expect 非semver拒绝 2 "$rc" "" || return 1
	out=$(bash "$rv_main" --tag 2>&1)
	rc=$?
	rv_expect 选项缺值拒绝 2 "$rc" "$out" 'ERROR: --tag 缺参数' '用法'
}

rr3_rv_self_test() {
	local fail=0
	rv_case 五类全齐过 0 none "" || fail=1
	rv_case distro缺层红 1 distro-sha "distro 缺层：distro-sha256.txt" || fail=1
	rv_case 镜像缺架构红 1 index-riscv "缺架构：riscv64" || fail=1
	rv_case 固件缺引导红 1 fw-boot "固件 缺层：rr3-bootloader-esp32-dev.bin" || fail=1
	rv_case 固件历史单分区表口径过 0 fw-legacy "历史单分区口径" || fail=1
	rv_case 固件缺双分区表红 1 fw-no-part "固件 缺层：rr3-partitions-classic.csv rr3-partitions-s3.csv" || fail=1
	rv_case 证明面不足红 1 attest "证明面缺：https://spdx.dev/Document" || fail=1
	# 制品类型（批1160）：成员齐但 artifactType 被换成默认 OCI（oras 缺 --artifact-type）
	# 时，按类型选件的消费方装不上；四类各自钉一例，判据腐化即红。
	rv_case 固件类型被换成默认OCI红 1 atype-firmware "固件 artifactType 不符" || fail=1
	rv_case distro类型被换成默认OCI红 1 atype-distro "distro artifactType 不符" || fail=1
	rv_case OTA类型被换成默认OCI红 1 atype-ota "OTA artifactType 不符" || fail=1
	rv_case buildroot类型被换成默认OCI红 1 atype-buildroot "buildroot artifactType 不符" || fail=1
	rv_class_case || fail=1
	rv_missing_case || fail=1
	rv_fetch_fail_case || fail=1
	rv_env_case 签名全通过 0 "" "--with-signature" "签名验证通过" || fail=1
	rv_env_case 无匹配签名红 1 RR3_COSIGN_FAIL "--with-signature" "签名验证失败" || fail=1
	rv_env_case 缺cosign未定 2 "" "--with-signature" "cosign" rm-cosign || fail=1
	rv_auto_case 自动取最新tag 0 "" "tag auto → v0.0.8" || fail=1
	rv_auto_case 无正式tag报未定 2 RR3_TAGS_EMPTY "均无 v*.*.* tag" || fail=1
	rv_auto_case 旧包有正式tag仍解析 0 RR3_OLD_TAG "tag auto → v0.0.8" || fail=1
	# 取数失败与"没有"两分（批1078）：tags 查询 401/网络失败必须走"未定 + 取数失败"
	# 话术，不许读成"正式版未发布"；首包 404 只算该候选不存在，不中断解析。
	rv_auto_case tags取数失败报未定 2 RR3_ORAS_FAIL "取数失败" || fail=1
	rv_auto_case 首包404不中断 0 RR3_TAGS_404 "tag auto → v0.0.8" || fail=1
	rv_env_case 旧名包兜底取镜像 0 RR3_OLD_PKG "--classes image" "镜像包 rockrobot3" || fail=1
	rv_env_case 两包皆无报缺件 1 RR3_NO_IMG "--classes image" "缺件 镜像 v0.0.8" || fail=1
	# tag 候选（批1159）：历史命名是裸版本号（首发 0.0.8），现行工作流推 v 前缀。
	# 命中历史命名必须放行并明说；两候选都取不到才是缺件——只认一种会造假红。
	rv_env_case 历史裸版本号命中 0 RR3_BARE_TAG "--classes ota" "历史命名" || fail=1
	rv_env_case buildroot裸版本号命中 0 RR3_BARE_TAG "--classes buildroot" "历史命名" || fail=1
	rv_env_case 两候选皆无报缺件 1 RR3_NO_TAG "--classes ota" "均不存在" || fail=1
	rv_digest_case || fail=1
	rv_deep_case 深检通过 0 "" "深检：发布包过 A10 契约" || fail=1
	rv_deep_case 深检坏包红 1 RR3_DEEP_BAD "深检：发布包不合 A10 契约" || fail=1
	rv_deep_case 深检拉层失败未定 2 RR3_PULL_FAIL "深检拉层" || fail=1
	rv_usage_case || fail=1
	[ "$fail" -eq 0 ] || return 3
	return 0
}
