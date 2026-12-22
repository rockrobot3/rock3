#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""面板能力清单门（S36-1）：以 capability/panel-catalog.toml 为单一真源，校验条目
形状/枚举/唯一性，并与 host RR3_PANEL_ROUTES、板侧 RR3_BOARD_ROUTES 逐条等集合、
applies 逐字一致；自带正例 + 6 负例自检。

用法：
  python3 ci/platform/panel-catalog-check.py
  python3 ci/platform/panel-catalog-check.py --self-test
退出码：0 = 全过；1 = 任一判据失败。
"""

import argparse
import pathlib
import re
import sys
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[2]
CATALOG = ROOT / "rock3-contracts" / "capability" / "panel-catalog.toml"
HOST_SRC = (
    ROOT
    / "rock3-modules"
    / "rr3-interact"
    / "src"
    / "adapters"
    / "panel"
    / "server.rs"
)
BOARD_SRC = (
    ROOT / "rock3-tools" / "firmware" / "esp32-periph-base" / "src" / "httpd.rs"
)

KEYS = {"id", "group", "label", "carrier", "method", "path", "kind", "applies"}
GROUPS = {"sys", "auth", "cfg", "mod", "act", "board"}
CARRIERS = {"host", "board"}
KINDS = {"static", "auth", "read", "write", "action"}
METHODS = {"GET", "POST"}
APPLIES = {"", "live", "reboot", "reflash"}


def die(msg):
    print(f"::error title=panel-catalog::{msg}", file=sys.stderr)
    raise SystemExit(1)


def section(text, marker):
    start = text.find(marker)
    if start < 0:
        die(f"源码缺路由申报区段 {marker}")
    end = text.find("\n];", start)
    if end < 0:
        die(f"路由申报区段未闭合 {marker}")
    return text[start:end]


def host_routes(text):
    pat = re.compile(
        r'\(\s*"(GET|POST)",\s*"(/[^"]*)",\s*&\[.*?\],\s*"([^"]*)"\s*,?\s*\)',
        re.S,
    )
    return pat.findall(section(text, "pub const RR3_PANEL_ROUTES"))


def board_routes(text):
    pat = re.compile(
        r'\(\s*"(GET|POST)",\s*"(/[^"]*)",\s*&\[.*?\],\s*"([^"]*)",\s*[^)]*\)',
        re.S,
    )
    return pat.findall(section(text, "RR3_BOARD_ROUTES"))


def enum_errors(e, i):
    errs = []
    if not e["id"] or not e["label"] or not e["path"].startswith("/"):
        errs.append(f"条目 #{i} id/label 空或 path 不以 / 开头")
    checks = (
        ("group", GROUPS),
        ("carrier", CARRIERS),
        ("kind", KINDS),
        ("method", METHODS),
        ("applies", APPLIES),
    )
    for key, allowed in checks:
        if e[key] not in allowed:
            errs.append(f"条目 #{i} {key} 非法: {e[key]}")
    return errs


def row_errors(e, i, seen_ids, seen_paths):
    if not isinstance(e, dict):
        return [f"条目 #{i} 非表"]
    if set(e) != KEYS:
        miss = sorted(KEYS - set(e))
        extra = sorted(set(e) - KEYS)
        return [f"条目 #{i} 键集漂移（缺={miss} 多={extra}）"]
    if not all(isinstance(v, str) for v in e.values()):
        return [f"条目 #{i} 存在非字符串字段"]
    errs = enum_errors(e, i)
    if e["id"] in seen_ids:
        errs.append(f"id 重复: {e['id']}")
    seen_ids.add(e["id"])
    key = (e["carrier"], e["method"], e["path"])
    if key in seen_paths:
        errs.append(f"(carrier,method,path) 重复: {key}")
    seen_paths.add(key)
    return errs


def catalog_maps(entries):
    errs = []
    seen_ids, seen_paths = set(), set()
    for i, e in enumerate(entries):
        errs += row_errors(e, i, seen_ids, seen_paths)
    maps = {"host": {}, "board": {}}
    for e in entries:
        if isinstance(e, dict) and e.get("carrier") in maps and e.get("method") in METHODS:
            maps[e["carrier"]][(e["method"], e.get("path", ""))] = e.get("applies", "")
    return errs, maps


def source_map(rows, carrier, errs):
    out = {}
    for method, path, applies in rows:
        if (method, path) in out:
            errs.append(f"{carrier} 源码路由重复: {method} {path}")
        out[(method, path)] = applies
    return out


def cross_errors(carrier, cat, src):
    errs = []
    for key in sorted(set(src) - set(cat)):
        errs.append(f"{carrier} 目录缺路由条目: {key[0]} {key[1]}")
    for key in sorted(set(cat) - set(src)):
        errs.append(f"{carrier} 目录多余条目: {key[0]} {key[1]}")
    for key in sorted(set(src) & set(cat)):
        if src[key] != cat[key]:
            errs.append(
                f"{carrier} {key[0]} {key[1]} applies 漂移: 目录={cat[key]!r} 源码={src[key]!r}"
            )
    return errs


def check_texts(cat_text, host_text, board_text):
    try:
        doc = tomllib.loads(cat_text)
    except Exception as exc:  # noqa: BLE001 —— 解析失败即判红
        return [f"清单 TOML 解析失败: {exc}"]
    if doc.get("schema_version") != 1:
        return [f"schema_version 必须为 1，收到 {doc.get('schema_version')!r}"]
    entries = doc.get("entries")
    if not isinstance(entries, list) or not entries:
        return ["entries 必须是非空数组"]
    errs, maps = catalog_maps(entries)
    src_host = source_map(host_routes(host_text), "host", errs)
    src_board = source_map(board_routes(board_text), "board", errs)
    errs += cross_errors("host", maps["host"], src_host)
    errs += cross_errors("board", maps["board"], src_board)
    return errs


def self_test():
    host = (
        'pub const RR3_PANEL_ROUTES: &[(&str, &str, &[&str], &str)] = &[\n'
        '    ("GET", "/", &[], ""),\n'
        '    ("POST", "/api/x", &["ops/a"], "live"),\n'
        "];\n"
    )
    board = (
        "pub(crate) const RR3_BOARD_ROUTES: &[(&str, &str, &[&str], &str, Rr3Handler)] = &[\n"
        '    ("GET", "/", &[], "", h),\n'
        "];\n"
    )
    good = (
        "schema_version = 1\nentries = [\n"
        '{ id = "host.sys.index", group = "sys", label = "首页", carrier = "host", method = "GET", path = "/", kind = "static", applies = "" },\n'
        '{ id = "host.mod.x", group = "mod", label = "写口", carrier = "host", method = "POST", path = "/api/x", kind = "write", applies = "live" },\n'
        '{ id = "board.sys.index", group = "board", label = "板首页", carrier = "board", method = "GET", path = "/", kind = "static", applies = "" },\n'
        "]\n"
    )
    if check_texts(good, host, board):
        die(f"自检正例被拒: {check_texts(good, host, board)}")
    cases = [
        ("缺路由条目", good.replace('{ id = "host.mod.x"', '{ id = "host.mod.y"').replace('"/api/x"', '"/api/y"')),
        ("多余条目", good.replace("]\n", '{ id = "host.mod.z", group = "mod", label = "多", carrier = "host", method = "GET", path = "/api/z", kind = "read", applies = "" },\n]\n')),
        ("applies 漂移", good.replace('applies = "live"', 'applies = "reboot"')),
        ("id 重复", good.replace('id = "board.sys.index"', 'id = "host.sys.index"')),
        ("carrier 非法", good.replace('carrier = "board"', 'carrier = "moon"')),
        ("未知键", good.replace('kind = "static"', 'kind = "static", x = "1"', 1)),
    ]
    for label, text in cases:
        if not check_texts(text, host, board):
            die(f"自检负例未拒绝: {label}")
    print(f"PASS  panel-catalog 自检（正例 + {len(cases)} 负例）")


def main():
    ap = argparse.ArgumentParser(description="面板能力清单门")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        self_test()
        return
    errs = check_texts(
        CATALOG.read_text(encoding="utf-8"),
        HOST_SRC.read_text(encoding="utf-8"),
        BOARD_SRC.read_text(encoding="utf-8"),
    )
    if errs:
        for e in errs:
            print(f"::error title=panel-catalog::{e}", file=sys.stderr)
        raise SystemExit(1)
    doc = tomllib.loads(CATALOG.read_text(encoding="utf-8"))
    host_n = sum(1 for e in doc["entries"] if e["carrier"] == "host")
    board_n = sum(1 for e in doc["entries"] if e["carrier"] == "board")
    print(
        f"PASS  面板能力清单：host {host_n} 条 + board {board_n} 条与路由申报逐条一致"
    )


if __name__ == "__main__":
    main()
