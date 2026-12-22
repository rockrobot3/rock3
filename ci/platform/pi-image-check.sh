#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Pi4B 工厂镜像契约结构门（S45-1）：契约/板册/打包脚本/板级配置/首启字段对账。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
python3 - "$ROOT" <<'PY'
import pathlib, sys, tomllib
root = pathlib.Path(sys.argv[1])
cp = root / "rock3-contracts/deploy/pi4b-image.toml"
doc = tomllib.loads(cp.read_text(encoding="utf-8"))
bad = []
if doc.get("schema_version") != 1 or doc.get("schema") != "pi4b-image":
    bad.append("契约 schema 非法")
for k in ("target", "board_doc", "pack_script", "profile", "base_image", "provision_file"):
    if not doc.get(k):
        bad.append(f"契约缺字段: {k}")
board = root / str(doc.get("board_doc", ""))
pack = root / str(doc.get("pack_script", ""))
for p in (board, pack):
    if not p.is_file():
        bad.append(f"文件缺失: {p}")
if board.is_file():
    text = board.read_text(encoding="utf-8")
    if "Raspberry Pi OS" not in text:
        bad.append("板册未记录 Raspberry Pi OS 基础镜像")
    if "pi4b-solo" not in text:
        bad.append("板册未记录 pi4b-solo 档")
if pack.is_file():
    text = pack.read_text(encoding="utf-8")
    if "RR3_PROFILE" not in text or "pi4b-solo" not in text:
        bad.append("pack-arm64.sh 未支持 pi4b-solo 档")
    if "config-pi4b.toml" not in text:
        bad.append("pack-arm64.sh 未校验 pi4b 板级配置")
profile = root / "rock3-profiles/products" / (str(doc.get("profile", "")) + ".toml")
if not profile.is_file():
    bad.append(f"profile 缺失: {profile}")
for rel in ("rock3-base/os/distro/boards/pi4b-solo/etc/asound.conf",
            "rock3-base/os/distro/boards/pi4b-solo/etc/systemd/system/rrd.service.d/pi4b-solo.conf",
            "rock3-modules/rr3-sense/config-pi4b.toml"):
    if not (root / rel).is_file():
        bad.append(f"板级配置缺失: {rel}")
arts = doc.get("artifact", [])
if not arts:
    bad.append("artifact 为空")
for a in arts:
    for k in ("name", "kind", "role"):
        if not a.get(k):
            bad.append(f"artifact 字段不全: {a}")
if not doc.get("base_digest_required"):
    bad.append("base_digest_required 必须为 true")
prov = doc.get("provision", [])
fields = {p.get("field") for p in prov if p.get("required")}
for f in ("schema_version", "sku", "sn", "channel", "profile"):
    if f not in fields:
        bad.append(f"首启供给缺必需字段: {f}")
if bad:
    for b in bad:
        print(f"FAIL  {b}", file=sys.stderr)
    sys.exit(1)
print(f"PASS  Pi4B 镜像契约：{len(arts)} 制品 / {len(prov)} 首启字段与板册/打包脚本/板级配置一致")
PY
