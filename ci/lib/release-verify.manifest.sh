#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 发布面 manifest 读取面（批911 自 release-verify.sh 拆出）：层标题/架构/
# attestation/provenance 谓词与标签 digest 的 JSON 解析助手。只读、无状态，
# 由 release-verify.sh 在取数前 source；判据仍住主脚本。

# 层标题集合（oras push 用 org.opencontainers.image.title 记文件名）。
titles_of() {
	python3 - "$1" <<'PY'
import json, sys
m = json.load(open(sys.argv[1], encoding="utf-8"))
for l in m.get("layers", []):
    t = (l.get("annotations") or {}).get("org.opencontainers.image.title")
    if t:
        print(t)
PY
}

archs_of() {
	python3 - "$1" <<'PY'
import json, sys
m = json.load(open(sys.argv[1], encoding="utf-8"))
for e in m.get("manifests", []):
    a = (e.get("platform") or {}).get("architecture")
    if a and a != "unknown":
        print(a)
PY
}

# buildx 的证明面形状（2026-11-27 批185 匿名实测）：单架构索引里只有**一条**
# attestation manifest，SLSA provenance 与 SPDX SBOM 是它内部的两枚 in-toto 层——
# 不是"两条 attestation manifest"（旧文档口径与真实形状不符）。判据据此按层判。
attest_digest() {
	python3 - "$1" <<'PY'
import json, sys
m = json.load(open(sys.argv[1], encoding="utf-8"))
for e in m.get("manifests", []):
    if (e.get("annotations") or {}).get("vnd.docker.reference.type") == "attestation-manifest":
        print(e.get("digest", ""))
        break
PY
}

# 层标题 → digest（深检拉层用）。
title_digest() { # <manifest.json> <title>
	python3 - "$1" "$2" <<'PY'
import json, sys
m = json.load(open(sys.argv[1], encoding="utf-8"))
for l in m.get("layers", []):
    if (l.get("annotations") or {}).get("org.opencontainers.image.title") == sys.argv[2]:
        print(l.get("digest", ""))
        break
PY
}

predicates_of() {
	python3 - "$1" <<'PY'
import json, sys
m = json.load(open(sys.argv[1], encoding="utf-8"))
for l in m.get("layers", []):
    p = (l.get("annotations") or {}).get("in-toto.io/predicate-type")
    if p:
        print(p)
PY
}

# 标签指向的 digest：按 descriptor 取（authoritative），不走"本地重算哈希"。
ref_digest() {
	oras manifest fetch --descriptor "$1" 2>/dev/null \
		| python3 -c 'import json,sys; print(json.load(sys.stdin).get("digest",""))' 2>/dev/null
}
