#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""RK3566 实构建镜像结构断言（S44-1）：以 rk3566-image.toml 为唯一真源核对
GPT 分区集合/偏移、裸区 loader 字节一致与板级 dtb 在场，替代 workflow 内联硬编码。

用法：
  python3 ci/platform/rk-image-assert.py --dir /tmp/br-out/images
  python3 ci/platform/rk-image-assert.py --self-test
退出码：0 = 全过；1 = 任一断言失败。
"""

import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import tempfile

try:
    import tomllib
except ModuleNotFoundError:
    tomllib = None

ROOT = pathlib.Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "rock3-contracts" / "deploy" / "rk3566-image.toml"
UNIT = {"K": 1 << 10, "M": 1 << 20, "G": 1 << 30}


def die(title, msg):
    print(f"::error title=rk-assert-{title}::{msg}", file=sys.stderr)
    raise SystemExit(1)


def _toml_value(raw):
    """契约只含字符串/布尔/整数/字符串数组；无 tomllib 时按该子集解析。"""
    raw = raw.strip()
    if raw.startswith('"') and raw.endswith('"'):
        return json.loads(raw)
    if raw == "true":
        return True
    if raw == "false":
        return False
    if raw.startswith("[") and raw.endswith("]"):
        inner = raw[1:-1].strip()
        return [_toml_value(x) for x in inner.split(",") if x.strip()] if inner else []
    return int(raw)


def _parse_contract(text):
    """Ubuntu 22.04 镜像作业的 Python 3.10 无 tomllib；按契约子集兜底解析。"""
    doc, cur = {}, None
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("[[") and line.endswith("]]"):
            cur = {}
            doc.setdefault(line[2:-2].strip(), []).append(cur)
            continue
        if "=" not in line:
            raise ValueError(f"非法契约行: {raw!r}")
        key, val = line.split("=", 1)
        (cur if cur is not None else doc)[key.strip()] = _toml_value(val)
    return doc


def load_contract(path):
    text = pathlib.Path(path).read_text(encoding="utf-8")
    if tomllib is not None:
        return tomllib.loads(text)
    return _parse_contract(text)


def parse_size(text):
    m = re.fullmatch(r"(\d+)([KMG]?)", str(text).strip())
    if not m:
        die("size", f"非法尺寸: {text}")
    return int(m.group(1)) * UNIT.get(m.group(2), 1)


def gpt_map(image):
    out = subprocess.run(
        ["sfdisk", "-d", str(image)], capture_output=True, text=True
    )
    if out.returncode != 0:
        die("gpt", f"sfdisk 读不出分区表: {out.stderr.strip()}")
    rows = {}
    for line in out.stdout.splitlines():
        if "start=" not in line:
            continue
        m = re.search(r"start=\s*(\d+)", line)
        if not m:
            die("gpt", f"sfdisk 分区行缺 start=: {line.strip()}")
        nm = re.search(r'name="([^"]*)"', line)
        name = nm.group(1) if nm else ""
        if not name:
            die("part", f"GPT 出现无名分区（契约外，offset={int(m.group(1)) * 512}）")
        if name in rows:
            die("part", f"GPT 分区名重复: {name}")
        rows[name] = int(m.group(1))
    if not rows:
        die("gpt", "镜像未含带名 GPT 分区")
    return rows


def check_files(d, doc, image):
    if not image.is_file() or image.stat().st_size == 0:
        die("image", f"整盘镜像缺失或为空: {image}")
    for art in doc.get("artifact", []):
        p = d / art["name"]
        if not p.is_file() or p.stat().st_size == 0:
            die("artifact", f"制品缺失或为空: {p}")


def check_gpt(doc, image):
    known = {p["name"] for p in doc.get("partition", [])}
    rows = gpt_map(image)
    extra = sorted(set(rows) - known)
    if extra:
        die("part", f"GPT 出现契约外分区: {extra}")
    for p in doc.get("partition", []):
        name = p["name"]
        if p.get("kind") == "raw":
            if name not in rows:
                die("part", f"GPT 缺裸区分区 {name}")
        elif name not in rows:
            die("part", f"GPT 缺分区 {name}")
        off = p.get("offset")
        if off and rows[name] * 512 != parse_size(off):
            die("offset", f"{name} 偏移漂移: {rows[name] * 512} != {parse_size(off)}")
    print(f"PASS  GPT {len(rows)} 分区与契约名称/偏移一致")


def raw_bounds(doc, sizes):
    parts = [
        (p["name"], parse_size(p["offset"]), p.get("kind"))
        for p in doc.get("partition", [])
        if p.get("offset")
    ]
    parts.sort(key=lambda x: x[1])
    for i, (name, off, kind) in enumerate(parts):
        if kind != "raw":
            continue
        end = off + sizes.get(name, 0)
        if i + 1 < len(parts):
            nxt, noff, _ = parts[i + 1]
            if end > noff:
                die("raw", f"{name} 裸区越界: {off}+{end - off} > {nxt}@{noff}（整盘写入会踩下一分区）")


def check_raw(d, doc, image):
    sizes = {}
    for p in doc.get("partition", []):
        if p.get("kind") != "raw" or not p.get("offset"):
            continue
        off = parse_size(p["offset"])
        src = (d / p["image"]).read_bytes()
        sizes[p["name"]] = len(src)
        with open(image, "rb") as f:
            f.seek(off)
            got = f.read(len(src))
        if got != src:
            die("raw", f"{p['name']} 裸区内容与 {p['image']} 不一致（offset={off}）")
        print(f"PASS  {p['name']}@{p['offset']} 与 {p['image']} 逐字节一致")
    if not sizes:
        die("raw", "契约未声明任何裸区 loader 分区")
    raw_bounds(doc, sizes)


def check_dtb(d, doc):
    names = doc.get("dtb", [])
    if not names:
        die("dtb", "契约未声明板级 dtb")
    for n in names:
        p = d / n
        if not p.is_file() or p.stat().st_size == 0:
            die("dtb", f"板级 dtb 缺失或为空: {n}")
    print(f"PASS  dtb {len(names)} 件在场")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def assert_dir(d, contract, image_name=None):
    doc = load_contract(contract)
    d = pathlib.Path(d)
    name = image_name or doc.get("merged_image")
    image = d / name
    check_files(d, doc, image)
    check_gpt(doc, image)
    check_raw(d, doc, image)
    check_dtb(d, doc)
    sha = sha256_file(image)
    print(f"PASS  RK3566 镜像结构断言: {name} sha256={sha}")
    return True


def write_gpt(image, parts):
    script = "label: gpt\nfirst-lba: 34\n" + "".join(
        f'start={s}, size={n}, name="{name}"\n' for name, s, n in parts
    )
    out = subprocess.run(
        ["sfdisk", str(image)], input=script, capture_output=True, text=True
    )
    if out.returncode != 0:
        die("fixture", f"夹具 GPT 生成失败: {out.stderr.strip()}")


def make_fixture(tmp, doc):
    for art in doc.get("artifact", []):
        (tmp / art["name"]).write_bytes(b"X" * 4096)
    (tmp / "idbloader.img").write_bytes(b"IDB" * 1024)
    (tmp / "u-boot.itb").write_bytes(b"ITB" * 2048)
    for p in doc.get("partition", []):
        (tmp / p["image"]).write_bytes(b"P" * 512)
    for n in doc.get("dtb", []):
        (tmp / n).write_bytes(b"D" * 128)
    image = tmp / doc["merged_image"]
    image.write_bytes(b"\0" * (24 << 20))
    layout = [
        ("uboot-idbloader", 64, 64),
        ("uboot-itb", 12288, 32),
        ("boot", 32768, 4096),
        ("rr_a", 36864, 1024),
        ("rr_b", 37888, 1024),
        ("rr_factory", 38912, 1024),
        ("rr_staging", 39936, 1024),
        ("data", 40960, 1024),
    ]
    write_gpt(image, layout)
    with open(image, "r+b") as f:
        for p in doc.get("partition", []):
            if p.get("kind") == "raw":
                f.seek(parse_size(p["offset"]))
                f.write((tmp / p["image"]).read_bytes())
    return image


def expect_fail(label, fn):
    try:
        fn()
    except SystemExit:
        print(f"PASS  自检负例拒绝: {label}")
        return
    die("self-test", f"自检负例未拒绝: {label}")


def self_test():
    text = CONTRACT.read_text(encoding="utf-8")
    if tomllib is not None and _parse_contract(text) != tomllib.loads(text):
        die("self-test", "契约兜底解析与 tomllib 不一致")
    doc = load_contract(CONTRACT)
    with tempfile.TemporaryDirectory(prefix="rr3-rk-assert-") as td:
        tmp = pathlib.Path(td)
        image = make_fixture(tmp, doc)
        assert_dir(tmp, CONTRACT)
        with open(image, "r+b") as f:
            f.seek(parse_size("6M") + 8)
            f.write(b"Z")
        expect_fail("loader 裸区字节漂移", lambda: assert_dir(tmp, CONTRACT))
        (tmp / doc["dtb"][0]).unlink()
        expect_fail("dtb 缺失", lambda: assert_dir(tmp, CONTRACT))
        bad = {
            "partition": [
                {"name": "uboot-itb", "offset": "6M", "kind": "raw"},
                {"name": "boot", "offset": "16M", "kind": "efi"},
            ]
        }
        expect_fail("裸区越界踩下一分区", lambda: raw_bounds(bad, {"uboot-itb": 11 << 20}))
        raw_bounds(doc, {"uboot-idbloader": 3072, "uboot-itb": 6144})
        unnamed = tmp / "unnamed.img"
        unnamed.write_bytes(b"\0" * (1 << 20))
        write_gpt(unnamed, [("", 64, 64), ("boot", 256, 64)])
        expect_fail("GPT 无名分区", lambda: check_gpt(doc, unnamed))
        dup = tmp / "dup.img"
        dup.write_bytes(b"\0" * (1 << 20))
        write_gpt(dup, [("boot", 64, 64), ("boot", 256, 64)])
        expect_fail("GPT 分区名重复", lambda: check_gpt(doc, dup))
        print("PASS  rk-image-assert 自检（正例 + 5 负例）")


def main():
    ap = argparse.ArgumentParser(description="RK3566 实构建镜像结构断言")
    ap.add_argument("--dir", default="/tmp/br-out/images")
    ap.add_argument("--image")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        self_test()
        return
    assert_dir(args.dir, CONTRACT, args.image)


if __name__ == "__main__":
    main()
