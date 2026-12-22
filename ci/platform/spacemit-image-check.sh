#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# K1/K3 板级镜像契约结构门（S46-1）：契约/板册/riscv 构建/平台表/真板待验标注对账。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
python3 - "$ROOT" <<'PY'
import pathlib, sys, tomllib
root = pathlib.Path(sys.argv[1])
cp = root / "rock3-contracts/deploy/spacemit-image.toml"
doc = tomllib.loads(cp.read_text(encoding="utf-8"))
bad = []
if doc.get("schema_version") != 1 or doc.get("schema") != "spacemit-image":
    bad.append("契约 schema 非法")
targets = doc.get("targets", [])
if targets != ["k1", "k3"]:
    bad.append(f"targets 应为 k1/k3: {targets}")
for k in ("board_doc", "riscv_build", "sdk_note"):
    if not doc.get(k):
        bad.append(f"契约缺字段: {k}")
board = root / str(doc.get("board_doc", ""))
build = root / str(doc.get("riscv_build", ""))
for p in (board, build):
    if not p.is_file():
        bad.append(f"文件缺失: {p}")
if board.is_file():
    text = board.read_text(encoding="utf-8")
    for k in ("K1", "K3", "待硬件"):
        if k not in text:
            bad.append(f"板册缺标注: {k}")
if build.is_file():
    text = build.read_text(encoding="utf-8")
    for k in ("riscv64gc-unknown-linux-gnu", "cross-artifacts.sh"):
        if k not in text:
            bad.append(f"riscv 构建脚本缺: {k}")
for t in ("k1", "k3"):
    for rel in (f"rock3-profiles/reference/spacemit-{t}.toml",
                f"rock3-hardware/boards/spacemit-{t}.toml",
                f"rock3-hardware/soc/spacemit-{t}.toml"):
        if not (root / rel).is_file():
            bad.append(f"平台表缺失: {rel}")
arts = doc.get("artifact", [])
if not arts:
    bad.append("artifact 为空")
for a in arts:
    for k in ("target", "name", "kind", "role"):
        if not a.get(k):
            bad.append(f"artifact 字段不全: {a}")
    if a.get("target") not in targets:
        bad.append(f"artifact target 非法: {a.get('target')}")
for t in targets:
    kinds = {a.get("kind") for a in arts if a.get("target") == t}
    for k in ("merged", "manifest"):
        if k not in kinds:
            bad.append(f"{t} 缺制品类型: {k}")
if bad:
    for b in bad:
        print(f"FAIL  {b}", file=sys.stderr)
    sys.exit(1)
print(f"PASS  K1/K3 镜像契约：{len(arts)} 制品 / 平台表与板册/riscv 构建/真板待验标注一致")
PY
