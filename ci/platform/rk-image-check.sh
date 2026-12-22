#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# RK3566 镜像/分区契约结构门（S44-1）：契约与 genimage/注入脚本/烧录文档对账。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
python3 - "$ROOT" <<'PY'
import pathlib, re, sys, tomllib
root = pathlib.Path(sys.argv[1])
cp = root / "rock3-contracts/deploy/rk3566-image.toml"
doc = tomllib.loads(cp.read_text(encoding="utf-8"))
bad = []
if doc.get("schema_version") != 1 or doc.get("schema") != "rk3566-image":
    bad.append("契约 schema 非法")
gen = root / doc.get("genimage", "")
post = root / doc.get("post_image", "")
flash = root / doc.get("flash_doc", "")
for p in (gen, post, flash):
    if not p.is_file():
        bad.append(f"文件缺失: {p}")
if bad:
    for b in bad:
        print(f"FAIL  {b}", file=sys.stderr)
    sys.exit(1)
gt = gen.read_text(encoding="utf-8")
pt = post.read_text(encoding="utf-8")
ft = flash.read_text(encoding="utf-8")
parts = doc.get("partition", [])
if not parts:
    bad.append("分区为空")
for part in parts:
    for k in ("name", "image", "kind"):
        if not part.get(k):
            bad.append(f"分区缺字段: {part}")
    name = part.get("name", "")
    img = part.get("image", "")
    if not re.search(rf"partition\s+{re.escape(name)}\b", gt):
        bad.append(f"genimage 缺分区: {name}")
    if f'image = "{img}"' not in gt:
        bad.append(f"genimage 缺镜像: {img}")
    off = part.get("offset")
    if off and f"offset = {off}" not in gt:
        bad.append(f"genimage 缺偏移: {name}={off}")
if doc.get("merged_image") and doc["merged_image"] not in gt:
    bad.append(f"genimage 缺整盘镜像: {doc['merged_image']}")
dtbs = doc.get("dtb", [])
if not dtbs:
    bad.append("契约缺 dtb 声明")
patches = root / "rock3-base/os/buildroot/board/radxa-zero3/patches"
ptxt = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in patches.glob("*.patch"))
for b in dtbs:
    if not b.endswith(".dtb"):
        bad.append(f"dtb 名称非法: {b}")
    elif b[:-4] + ".dts" not in ptxt:
        bad.append(f"板级 patch 未注册 dts: {b}")
for art in doc.get("artifact", []):
    if not art.get("name") or not art.get("kind"):
        bad.append(f"artifact 字段不全: {art}")
    if art.get("name", "") not in gt:
        bad.append(f"genimage 未产出制品: {art.get('name')}")
for ph in sorted(set(re.findall(r"@([A-Z_]+)@", gt))):
    if ph == "TARGET_DIR":
        if "TARGET_DIR" not in pt:
            bad.append("post-image 未处理 TARGET_DIR")
    elif f"inject {ph}" not in pt:
        bad.append(f"post-image 未注入占位符: {ph}")
if "rr3-flash" not in ft:
    bad.append("flash-maskrom.md 未指向 rr3-flash 入口")
if "真板" not in ft:
    bad.append("flash-maskrom.md 未标注真板待验")
if bad:
    for b in bad:
        print(f"FAIL  {b}", file=sys.stderr)
    sys.exit(1)
print(f"PASS  RK3566 镜像契约：{len(parts)} 分区 / {len(doc.get('artifact', []))} 制品与 genimage/post-image/烧录文档一致")
PY
