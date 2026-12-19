#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 发布面齐套巡检（只读，批178）：一个 tag 的五类制品是否都在 ghcr、成员与证明面是否合规。
#
# 为什么需要它：发版后"东西齐不齐"此前靠人按 runbook B 逐条 curl/imagetools，判据散在
# 文档里、命名靠记忆（2026-11-27 核对时就发现 status 里 OTA 标签写法与 buildroot.yml
# 实推的 `v<VER>` 不一致）。本脚本把发布集收成一张数据表，逐项只读核对并打印 digest，
# 不发任何写请求；发布面本身仍由 publish.yml / buildroot.yml 产出（机制与策略分离）。
# tag 候选（批1159）：OTA / buildroot 的历史命名是**裸版本号**（首发 0.0.8 的推送点无 v
# 前缀），现行 buildroot.yml 推 `v${VER}`——判据按"现行优先、历史兜底"两个候选取数，
# 命中历史命名时明说；只认一种会把"发过但命名不同"读成缺件（批1128 镜像面同型纪律）。
#
# 用法：release-verify.sh --tag vX.Y.Z|auto [--repo owner/name] [--classes image,firmware,distro,ota,buildroot]
#                             [--with-signature] [--deep]
#       release-verify.sh --self-test
# 判据：0 所选类别全齐且成员/证明面合规 / 1 有缺件或不合规（逐项点名）
#       2 用法错误，或取数失败（凭据/网络/包不可见——"看不到"不等于"没有"，未定）
# 依赖：oras（按 docker 登录凭据读私有包）、python3；本脚本不登录、不推送。
set -uo pipefail

root=$(git rev-parse --show-toplevel 2>/dev/null) || {
	echo "FAIL  不在 git 仓库内" >&2
	exit 2
}

TAG=""
OWNER="rockrobot3"
CLASSES="image,firmware,distro,ota,buildroot"
# 签名身份约束与 runbook B.1 同源（只认 publish.yml 在正式 semver tag 上的 keyless 身份）。
# 双仓交替（批1071）：v0.0.8 制品由改名前的 `rockrobot3/rockrobot3` 工作流身份签发，
# 新制品由 `rock3` 签发——身份仍锁 publish.yml 与正式 tag 形态，只放宽仓名这一段。
SIGN=0
DEEP=0
SIG_ID_RE='^https://github\.com/rockrobot3/(rock3|rockrobot3)/\.github/workflows/publish\.yml@refs/tags/v[0-9]+\.[0-9]+\.[0-9]+$'
SIG_ISSUER='https://token.actions.githubusercontent.com'
# 制品类型契约（批1160）：artifactType 是"按类型选件"的消费方（安装器 / OTA 客户端）认的
# 字段。推侧写死在发布流水线里（publish.yml 的 firmware/distro、buildroot.yml 的
# OTA/buildroot），回读侧逐类核对——成员齐但类型被写成默认 OCI（oras 缺 --artifact-type）
# 时，tag 与成员判据都看不见，装到板上才失败。两端的耦合由真实 registry 做仲裁
# （发布 tag 窗口 + 周程匿名回读都走本判据），不在这里再抄第三份字面量。
ATYPE_FIRMWARE="application/vnd.rr3.firmware.v1+json"
ATYPE_DISTRO="application/vnd.rr3.distro-bundle.v1.tar+gzip"
ATYPE_OTA="application/vnd.rr3.ota.bundle.v1+json"
ATYPE_BUILDROOT="application/vnd.rr3.buildroot.image.v1+json"
WORK=""
FAILS=0
FETCH_FAILS=0
# 回执用 digest 表（批192）：B.2 第 3 项要求五类 digest，人工抄五条易错；巡检时顺手记。
DIGESTS=""

. "$(dirname "$0")/release-verify.manifest.sh"
# 镜像类判据（批1073 按职责拆出，守 ⑯ 400 管理档）：包名候选表与解析、打开镜像、
# 三架构与证明面核对。依赖上面 manifest 件的解析助手与主件的 bad/ok/fetch 等。
. "$(dirname "$0")/release-verify.image.sh"

# 类别过滤：publish 与 buildroot 两条流水线各自只产一半，tag 窗口不能用"全齐"卡
# 对方的产物（buildroot 是小时级，晚于 publish）。默认五类，操作者用全量口径。
has_class() {
	case ",${CLASSES}," in
	*",$1,"*) return 0 ;;
	esac
	return 1
}

usage() {
	sed -n '3,18p' "$0" | sed 's/^# \{0,1\}//'
	exit 2
}

# 计数型判据：每件只打印一行，FAILS 汇总，避免 set -e 在第一件就中断后面的核对。
ok() { printf 'PASS  %s\n' "$*"; }

record_digest() { # <类别> <ref> <digest>
	DIGESTS="${DIGESTS}$(printf '%-9s %-62s %s\n' "$1" "$2" "${3:-未取到}")"$'\n'
}
bad() {
	printf 'FAIL  %s\n' "$*"
	FAILS=$((FAILS + 1))
}

# 取回 manifest 到文件。失败再分两种（批186 实测必要）：
#   not found / manifest unknown / 404 ⇒ **缺件**（结论明确，退 1）
#   401/403/网络/其它                 ⇒ **未定**（凭据或可见性，退 2）
# 混成一种会把"还没发"读成"看不到"（v0.0.8 的 OTA/buildroot 正是前者）。
fetch() { # <ref> <out>
	local ref="$1" out="$2" err
	err=$(oras manifest fetch "$ref" 2>&1 >"$out")
	if [ $? -eq 0 ] && [ -s "$out" ]; then
		ok "取回 ${ref}"
		return 0
	fi
	if printf '%s' "$err" | grep -qiE 'not found|manifest unknown|404'; then
		bad "缺件 ${ref}"
		return 1
	fi
	FETCH_FAILS=$((FETCH_FAILS + 1))
	printf 'FAIL  取数失败 %s：%s\n' "$ref" "$(printf '%s' "$err" | head -n 1)"
	# 拒绝（非 404）的常见根因是**包还没转公开**（批704 记账）：ghcr 首次推送出来的
	# 包默认私有，改 visibility 只能人工在包设置里做（GITHUB_TOKEN 无权改），故这条
	# 永远不可能被 CI 自愈——把它说出来，省得下次把"私有"读成"没发"。
	if printf '%s' "$err" | grep -qiE '403|unauthorized|denied|forbidden'; then
		printf 'NOTE  %s 被拒绝（非缺件）：包很可能是私有的。首推后需在包设置改 visibility=public（GITHUB_TOKEN 无权改），再把该类别纳入 release-anon 的 --classes\n' \
			"$ref"
	fi
	return 1
}


# 包 tag 候选（批1159）：同名产物在发布历史上出现过两种 tag 命名——首发 `0.0.8` 的
# OTA / buildroot 推的是**裸版本号**（当时推送点无 v 前缀），现行 `buildroot.yml` 推
# `v${VER}`。只认一种会在另一侧造出假红（批1128 在镜像面立过同型候选纪律）。
# 候选顺序 = 现行命名优先、历史命名兜底；命中历史命名时明说，免得读成"现行工作流错"。
# 返回 0 = 取回（`RR3_REF` 置命中 ref）；1 = 候选全缺（缺件）；2 = 取数失败（未定）。
rr3_fetch_any() { # <包名> <manifest 落点>
	local pkg="$1" out="$2" cand ref err rc
	for cand in "$TAG" "${TAG#v}"; do
		ref="ghcr.io/${OWNER}/${pkg}:${cand}"
		err=$(oras manifest fetch "$ref" 2>&1 >"$out")
		rc=$?
		if [ "$rc" -eq 0 ] && [ -s "$out" ]; then
			RR3_REF="$ref"
			if [ "$cand" = "$TAG" ]; then
				ok "取回 ${ref}"
			else
				ok "取回 ${ref}（历史命名：该版推裸版本号，现行工作流推 ${TAG}）"
			fi
			return 0
		fi
		case "$err" in
		*"not found"* | *"manifest unknown"* | *404*) continue ;;
		esac
		FETCH_FAILS=$((FETCH_FAILS + 1))
		printf 'FAIL  取数失败 %s：%s\n' "$ref" "$(printf '%s' "$err" | head -n 1)"
		return 2
	done
	bad "缺件 ghcr.io/${OWNER}/${pkg}（tag 候选 ${TAG} / ${TAG#v} 均不存在）"
	return 1
}

# 成员层标题里的版本号：从命中 ref 的 tag 去 v 前缀（两种命名产物内部都是裸版本号）。
rr3_ref_ver() { # <ref>
	local t="${1##*:}"
	printf '%s' "${t#v}"
}

# cosign keyless 验签（批188）：身份约束是安全判据，不做可配置放宽。
# 未启用 --with-signature 时零成本跳过；启用而本机缺 cosign 由调用前 gate 拒绝。
verify_sig() { # <标签> <仓（owner/name）> <digest>
	[ "$SIGN" -eq 1 ] || return 0
	local label="$1" repo="$2" dg="$3" err
	if [ -z "$dg" ]; then
		bad "${label} 无 digest，无法验签"
		return 1
	fi
	err=$(cosign verify "ghcr.io/${repo}@${dg}" \
		--certificate-identity-regexp "$SIG_ID_RE" \
		--certificate-oidc-issuer "$SIG_ISSUER" 2>&1 >/dev/null)
	if [ $? -eq 0 ]; then
		ok "${label} 签名验证通过（keyless 身份约束）"
		return 0
	fi
	# 已登记签名失效豁免（S17 裁定，2026-12-19）：v0.0.8 的旧 .sig 签的是重组前旧
	# digest，验签必失败；Release 已点名失效并裁定随 v0.0.9 流水线补签。仅在调用方
	# 显式给出 RR3_SIG_WAIVER_TAGS（逗号分隔 tag 表）且命中当前 tag 时输出 WARN、
	# 不计 FAIL；未设置或其它 tag（如 v0.0.9）仍 fail-closed 判红，不冒充已签。
	case ",${RR3_SIG_WAIVER_TAGS:-}," in
	*",${TAG},"*)
		echo "WARN  ${label} 签名失效（已登记：tag ${TAG} 旧 .sig 签旧 digest，随 v0.0.9 补签）"
		return 0
		;;
	esac
	bad "${label} 签名验证失败：$(printf '%s' "$err" | head -n 1)"
	return 1
}

# 精确成员判据：required 逐个在层标题里找，缺一即 FAIL（点名缺哪件）。
need_titles() { # <标签> <json> <标题...>
	local label="$1" json="$2" t have miss=""
	have=$(titles_of "$json")
	shift 2
	for t in "$@"; do
		printf '%s\n' "$have" | grep -qxF "$t" || miss="$miss $t"
	done
	if [ -n "$miss" ]; then
		bad "${label} 缺层：${miss# }"
	else
		ok "${label} 成员齐（$# 件）"
	fi
}

# 制品类型判据（批1160）：manifest.artifactType 必须等于发布端声明的类型；空 = 缺字段
# （oras 未带 --artifact-type 时落默认 OCI 类型或空），按不符计并点名期望值。
check_atype() { # <标签> <json> <期望类型>
	local label="$1" json="$2" want="$3" got
	got=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1],encoding="utf-8")).get("artifactType",""))' "$json")
	if [ "$got" = "$want" ]; then
		ok "${label} artifactType=${got}"
	else
		bad "${label} artifactType 不符：${got:-空}（期望 ${want}）"
	fi
}

# 固件与 distro：成员清单是发布合同的一部分（与 publish.yml 的资产集逐名对齐）。
check_firmware() {
	local ref="ghcr.io/${OWNER}/rockrobot3-firmware:${TAG}" d="$WORK/firmware.json"
	fetch "$ref" "$d" || return 1
	record_digest 固件 "$ref" "$(ref_digest "$ref")"
	need_titles 固件 "$d" \
		rr3-periph-base-esp32-safe-dev.elf \
		rr3-periph-base-esp32s3-full-dev.elf \
		rr3-esp32-safe-merged.bin \
		rr3-esp32s3-full-merged.bin \
		rr3-bootloader-esp32-dev.bin \
		rr3-bootloader-esp32s3-dev.bin \
		rr3-partitions.csv FLASHING.md firmware-sha256.txt
	check_atype 固件 "$d" "$ATYPE_FIRMWARE"
	verify_sig 固件 "${OWNER}/rockrobot3-firmware" "$(ref_digest "$ref")"
}

check_distro() {
	local ref="ghcr.io/${OWNER}/rockrobot3-distro:${TAG}" d="$WORK/distro.json" ver="${TAG#v}"
	fetch "$ref" "$d" || return 1
	record_digest distro "$ref" "$(ref_digest "$ref")"
	need_titles distro "$d" "rockrobot3-distro-${ver}-aarch64.tar.gz" distro-sha256.txt
	check_atype distro "$d" "$ATYPE_DISTRO"
	verify_sig distro "${OWNER}/rockrobot3-distro" "$(ref_digest "$ref")"
	deep_distro "$ref" "$d" "rockrobot3-distro-${ver}-aarch64.tar.gz"
}

# 深检（批201，--deep）：把已发布的 tar 拉回本地再过 A10 契约——层名对只证明"有这个名字"，
# 不证明"内容还能装"。已发布包的提交是 tag 当时的，故契约按 `any` 跳 commit 锚（tag 真伪
# 由 cosign 签名背书），其余成员判据一条不松。
deep_distro() { # <ref> <manifest.json> <tar 层标题>
	[ "$DEEP" -eq 1 ] || return 0
	local dg dir tar
	dg=$(title_digest "$2" "$3")
	if [ -z "$dg" ]; then
		bad "distro 深检：清单里没有 ${3} 层"
		return 1
	fi
	dir="$WORK/deep-distro"
	mkdir -p "$dir"
	if ! oras pull "$1" -o "$dir" >/dev/null 2>"$WORK/pull.err"; then
		FETCH_FAILS=$((FETCH_FAILS + 1))
		printf 'FAIL  取数失败 %s（深检拉层）：%s\n' "$1" "$(head -n 1 "$WORK/pull.err")"
		return 1
	fi
	tar="$dir/$3"
	if [ ! -f "$tar" ]; then
		bad "distro 深检：拉回缺 ${3}"
		return 1
	fi
	if bash "$root/ci/platform/bundle-contract.sh" "$tar" \
		aarch64-unknown-linux-musl 'ARM aarch64' any >/dev/null 2>&1; then
		ok "distro 深检：发布包过 A10 契约（${3}）"
		return 0
	fi
	bad "distro 深检：发布包不合 A10 契约（${3}）"
	return 1
}

# OTA：签名链与密钥必须随包（keys/*.pub 名称带 key_id，按形状判）。
check_ota() {
	local d="$WORK/ota.json" ver have
	rr3_fetch_any rockrobot3-ota "$d" || return 1
	ver=$(rr3_ref_ver "$RR3_REF")
	record_digest OTA "$RR3_REF" "$(ref_digest "$RR3_REF")"
	need_titles OTA "$d" "rr3-rootfs-rk3566-${ver}.img" "rr3-rootfs-rk3566-${ver}.img.manifest" \
		"rr3-rootfs-rk3566-${ver}.img.sig" checksums.txt bundle.txt
	check_atype OTA "$d" "$ATYPE_OTA"
	have=$(titles_of "$d")
	if printf '%s\n' "$have" | grep -qE '^keys/[^/]+\.pub$'; then
		ok "OTA 含公钥层（keys/<id>.pub）"
	else
		bad "OTA 缺公钥层（keys/<id>.pub）"
	fi
}

check_buildroot() {
	local d="$WORK/buildroot.json"
	rr3_fetch_any rockrobot3-buildroot "$d" || return 1
	record_digest buildroot "$RR3_REF" "$(ref_digest "$RR3_REF")"
	need_titles buildroot "$d" rock3-zero3.img rk3566-radxa-zero-3w.dtb \
		rk3566-radxa-zero-3e.dtb checksums.txt
	check_atype buildroot "$d" "$ATYPE_BUILDROOT"
}

rr3_run() {
	WORK=$(mktemp -d)
	trap 'rm -rf "$WORK"' EXIT
	has_class image && check_image "$TAG"
	has_class firmware && check_firmware
	has_class distro && check_distro
	has_class ota && check_ota
	has_class buildroot && check_buildroot
	printf '\n== 制品 digest（回执直接引用）==\n%s\n' "$DIGESTS"
	# "看不到"与"没有"必须分开：鉴权/网络失败时打"不齐"会把操作者引去查制品，
	# 而真正要修的是凭据。取数失败只要有一处，整份结论就是未定（退出 2）。
	if [ "$FETCH_FAILS" -ne 0 ]; then
		echo "结论：取数失败 ${FETCH_FAILS} 处（凭据/网络/包不可见），另有不合规 ${FAILS} 处——未定（tag=${TAG}）"
		return 2
	fi
	if [ "$FAILS" -ne 0 ]; then
		echo "结论：发布面不齐/不合规 ${FAILS} 处（tag=${TAG}）"
		return 1
	fi
	echo "结论：发布面齐套（classes=${CLASSES}，tag=${TAG}）"
	return 0
}

# --tag auto（批189）：取 registry 上最新的正式 semver tag。周程不能用仓根 VERSION
# 直接拼 tag——"VERSION 已 bump、tag 未推"是发布前的正常窗口，按 VERSION 会周程常红；
# 取已发布的最新 tag 才是"公开交付面现在是什么"的正确问题。
rr3_resolve_tag() {
	[ "$TAG" = auto ] || return 0
	local found="" p t out loss=0
	# 候选包名的 tag 取并集后再取最高（批1071）：只查单名时，改名前的正式 tag
	# 会整片看不见，周程把"制品仍在"读成"正式版未发布"。
	for p in $IMAGE_PKGS; do
		if ! out=$(oras repo tags "ghcr.io/${OWNER}/${p}" 2>&1); then
			rr3_tag_miss "$p" "$out" || loss=1
			continue
		fi
		t=$(printf '%s\n' "$out" | grep -oE 'v[0-9]+\.[0-9]+\.[0-9]+' | sort -V | tail -n 1)
		[ -n "$t" ] || continue
		found=$(printf '%s\n%s\n' "$found" "$t" \
			| grep -oE 'v[0-9]+\.[0-9]+\.[0-9]+' | sort -V | tail -n 1)
	done
	if [ -z "$found" ]; then
		rr3_tag_empty "$loss" "$IMAGE_PKGS"
		return 2
	fi
	TAG="$found"
	ok "tag auto → ${TAG}"
	return 0
}

# 单个候选包的取数失败分类（批1078）：`not found` 族 = 该包不存在（跳过，常态）；
# 其余（401/403/网络）= **看不到**，记一行 NOTE 并由调用方升级成"未定"结论——
# 与 fetch() 的两分法同一条纪律，不许把"看不到"读成"没有"。
rr3_tag_miss() { # <包> <oras 输出>；返回 0 = 明确不存在，1 = 取数失败
	case "$2" in
	*"not found"* | *"manifest unknown"* | *404*) return 0 ;;
	esac
	printf 'NOTE  候选包 %s 的 tags 取数失败：%s（看不到 ≠ 没有，先排除凭据/网络/可见性）\n' \
		"$1" "$(printf '%s' "$2" | head -n 1)" >&2
	return 1
}

# 一个正式 tag 都没取到时的话术（批1078）：全包无 tag ≠ 取数失败，两种结论
# 分开说——混成"正式版未发布"会把凭据/网络问题指错方向。
rr3_tag_empty() { # <是否有取数失败> <候选包名串>
	if [ "$1" = 1 ]; then
		echo "FAIL  --tag auto 取不到正式 tag：候选包名 ${2// / } 有取数失败（凭据/网络/可见性——未定，与「没发」分开）" >&2
		return 0
	fi
	echo "FAIL  --tag auto 未取到正式 tag（候选包名 ${2// / } 均无 v*.*.* tag：正式版未发布或已被清）" >&2
}

while [ $# -gt 0 ]; do
	case "$1" in
	--tag) TAG="${2:?--tag 缺参数}"; shift 2 ;;
	# `--repo` 只取首段作为 registry owner：运行镜像 = ghcr.io/<owner>/rock3，
	# 其余制品 = rockrobot3-*；仓库名不参与取数；签名身份另由 SIG_ID_RE 固定 canonical 仓，
	# 两者都不随本参数放宽。
	--repo) OWNER="${2:?--repo 缺参数}"; OWNER="${OWNER%%/*}"; shift 2 ;;
	--classes) CLASSES="${2:?--classes 缺参数}"; shift 2 ;;
	--with-signature) SIGN=1; shift ;;
	--deep) DEEP=1; shift ;;
	--self-test)
		# 自检以假 oras 喂夹具，判据腐化即红（见文件末自检段）。
		. "$(dirname "$0")/release-verify.selftest.sh"
		rr3_rv_self_test
		exit $?
		;;
	*) usage ;;
	esac
done
[ -n "$TAG" ] || usage
# 类别名只认五值：拼错时若静默跳过全部判据，巡检会"全绿"而一件没看（F-2 同型）。
case "$CLASSES" in
"" | *, | ,* | *,,* | *[!a-z,]*)
	echo "FAIL  --classes 只认 image,firmware,distro,ota,buildroot（实得 ${CLASSES}）" >&2
	exit 2
	;;
esac
for c in ${CLASSES//,/ }; do
	case " image firmware distro ota buildroot " in
	*" $c "*) ;;
	*) echo "FAIL  --classes 含未知类别 ${c}" >&2; exit 2 ;;
	esac
done
command -v oras >/dev/null || { echo "FAIL  本机无 oras（发布面取数依赖它）" >&2; exit 2; }
rr3_resolve_tag || exit $?
printf '%s' "$TAG" | grep -qE '^v[0-9]+\.[0-9]+\.[0-9]+$' \
	|| { echo "FAIL  --tag 只认正式版 vX.Y.Z 或 auto（实得 ${TAG}）" >&2; exit 2; }
if [ "$SIGN" -eq 1 ]; then
	command -v cosign >/dev/null || {
		echo "FAIL  --with-signature 需要 cosign（keyless 验签不可跳过）" >&2
		exit 2
	}
fi
rr3_run
