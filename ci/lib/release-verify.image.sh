#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 发布面镜像类判据（批1073 自 release-verify.sh 拆出，守 ⑯ 400 管理档）：
# 运行镜像的包名解析与三架构/证明面核对。函数体与拆分前逐字等价；
# 依赖主脚本的全局（OWNER / WORK / FETCH_FAILS / DIGESTS）与 bad / ok / fetch /
# record_digest / verify_sig，由 release-verify.sh 在 source 主件之后加载。

# 运行镜像包名候选表（批1071，机制与策略分离）：判据只回答"该 tag 的制品在
# registry"，包名是策略。仓由 rockrobot3 更名为 rock3 后，**ghcr 包不随仓迁移**——
# v0.0.8 及更早的镜像仍住在旧名包 `rockrobot3`，新制品落新名包 `rock3`。钉死任一
# 单名都会让判据面对另一半失明（批1070 实锤：新名包只有 edge 族，旧名包 10 tag 完整）。
# 顺序即优先级：同名 tag 两包都在时取前一个（新制品优先，避免旧包同名残留劫持）。
IMAGE_PKGS="rock3 rockrobot3"

# 包名解析：按候选顺序找承载该 tag 的镜像包，manifest 落入 <out>，成功回显包名。
# 返回码沿用 fetch() 的两分法——1 = 全部候选明确不存在（缺件，退 1）；
# 2 = 至少一处取数失败（401/403/网络，未定，退 2）。诊断串由调用方打印。
rr3_pick_img() { # <tag> <out>
	local tag="$1" out="$2" p err last errs="" allmiss=1
	for p in $IMAGE_PKGS; do
		if err=$(oras manifest fetch "ghcr.io/${OWNER}/${p}:${tag}" 2>&1 >"$out") \
			&& [ -s "$out" ]; then
			printf '%s' "$p"
			return 0
		fi
		last=$(printf '%s' "$err" | head -n 1)
		errs="${errs}${errs:+；}${p}: ${last}"
		printf '%s' "$last" | grep -qiE 'not found|manifest unknown|404' || allmiss=0
	done
	printf '%s' "$errs" >&2
	[ "$allmiss" -eq 1 ] && return 1
	return 2
}

# 打开镜像（批1071）：解析承载 tag 的包、点名、记 digest，成功置 IMG_REF。
# 与 check_image 分家守 ⑫ 50 行线——取数失败与缺件的分账只住这里一处。
rr3_open_image() { # <tag>
	local tag="$1" d="$WORK/index.json" pkg rc=0
	pkg=$(rr3_pick_img "$tag" "$d"); rc=$?
	if [ "$rc" -eq 1 ]; then
		bad "缺件 镜像 ${tag}（候选包名 ${IMAGE_PKGS// / } 均无该 tag）"
		return 1
	fi
	if [ "$rc" -eq 2 ]; then
		FETCH_FAILS=$((FETCH_FAILS + 1))
		printf 'FAIL  取数失败 镜像 %s（候选包名 %s 全部未取到，原因见上）\n' \
			"$tag" "${IMAGE_PKGS// / }"
		return 1
	fi
	IMG_REF="ghcr.io/${OWNER}/${pkg}"
	ok "镜像包 ${pkg}（承载 ${tag}）"
	record_digest 镜像 "${IMG_REF}:${tag}" "$(ref_digest "${IMG_REF}:${tag}")"
}

# 镜像索引：三架构齐全；每条单架构清单带一条 attestation，内有两枚 in-toto 谓词。
check_image() { # <tag>
	local tag="$1" d="$WORK/index.json" a f dg af preds miss
	rr3_open_image "$tag" || return 1
	local img="$IMG_REF" archs want="amd64 arm64 riscv64" miss=""
	archs=$(archs_of "$d")
	for a in $want; do
		printf '%s\n' "$archs" | grep -qx "$a" || miss="$miss $a"
	done
	if [ -n "$miss" ]; then
		bad "镜像索引缺架构：${miss# }"
	else
		ok "镜像索引三架构齐（amd64/arm64/riscv64）"
	fi
	verify_sig 镜像总账 "${IMG_REF#ghcr.io/}" "$(ref_digest "${img}:${tag}")"
	for a in $want; do
		f="$WORK/img-$a.json"
		if ! fetch "${img}:${tag}-${a}" "$f"; then
			continue
		fi
		dg=$(attest_digest "$f")
		if [ -z "$dg" ]; then
			bad "镜像 ${a} 缺 attestation manifest"
			continue
		fi
		af="$WORK/att-$a.json"
		fetch "${img}@${dg}" "$af" || continue
		preds=$(predicates_of "$af")
		miss=""
		for pred in https://slsa.dev/provenance/v1 https://spdx.dev/Document; do
			printf '%s\n' "$preds" | grep -qxF "$pred" || miss="$miss $pred"
		done
		if [ -n "$miss" ]; then
			bad "镜像 ${a} 证明面缺：${miss# }"
		else
			ok "镜像 ${a} 证明面=SLSA provenance + SPDX SBOM"
		fi
	done
}
