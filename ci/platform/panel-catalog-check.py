#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""面板能力清单门（S36-1 / P-03 schema v4）：以 capability/panel-catalog.toml 为
单一真源，校验条目形状/枚举/唯一性/v3 能力字段与写/动作闭环声明，并与 host
RR3_PANEL_ROUTES、板侧 RR3_BOARD_ROUTES 逐条等集合、applies 逐字一致；自带正例
+ 负例自检。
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
from panel_cas_owners import CAS_OWNERS, cas_owner_errors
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
KEYS = {
    "id",
    "group",
    "label",
    "carrier",
    "method",
    "path",
    "kind",
    "applies",
    "covers",
    "schema",
    "widget",
    "danger",
    "confirm",
    "verify",
    "audit",
    "cas",
    "audience",
    "title",
    "page",
    "desc",
    "impact",
    "order",
}
GROUPS = {"sys", "auth", "cfg", "mod", "act", "board"}
CARRIERS = {"host", "board"}
KINDS = {"static", "auth", "read", "write", "action"}
METHODS = {"GET", "POST"}
APPLIES = {"", "live", "reboot", "reflash"}
WIDGETS = {"status", "table", "form", "action", "log", "console", "catalog"}
DANGERS = {"low", "medium", "high"}
CONFIRMS = {"none", "required"}
CASES = {"none", "required"}
AUDIENCES = {"operator", "dev", "both"}
PAGES = {"overview", "dialog", "model", "network", "maintenance", "debug", "device"}
OPERATOR_BANNED = (
    ("端点路径", re.compile(r"(?:GET|POST)?\s*/api/")),
    ("内部方法", re.compile(r"\b(?:rr3|ctl)\.(?:ctl\.[a-z_]+|[a-z_]+)\b")),
    ("内部缩写", re.compile(r"\bCAS\b|saved/active/pending|0-1000|\bschema\b")),
)
PLACEHOLDER_DESC = re.compile(
    r"（(?:sys|auth|cfg|mod|act|board)/(?:static|auth|read|write|action|board)）$"
)
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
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
def cover_errors(e, i):
    covers = e["covers"]
    if not isinstance(covers, list) or not covers:
        return [f"条目 #{i} covers 必须是非空字符串数组"]
    if not all(isinstance(c, str) and NAME_RE.match(c) for c in covers):
        return [f"条目 #{i} covers 含非法能力名: {covers!r}"]
    if len(set(covers)) != len(covers):
        return [f"条目 #{i} covers 重复: {covers!r}"]
    return []
def text_errors(e, i):
    errs = []
    for key in ("title", "desc", "impact"):
        if not e[key].strip():
            errs.append(f"条目 #{i} {key} 不得为空")
    if not isinstance(e["order"], int) or isinstance(e["order"], bool) or e["order"] < 1:
        errs.append(f"条目 #{i} order 须为正整数: {e['order']!r}")
    if not e["desc"].strip() or e["desc"] == e["label"]:
        errs.append(f"条目 #{i} desc 须提供独立说明文案")
    if PLACEHOLDER_DESC.search(e["desc"]):
        errs.append(f"条目 #{i} desc 仍为占位式 group/kind 模板: {e['id']}")
    return errs
def name_errors(e, i):
    errs = []
    if not NAME_RE.match(e["schema"]):
        errs.append(f"条目 #{i} schema 非法: {e['schema']!r}")
    if e["verify"] and not e["verify"].startswith("/"):
        errs.append(f"条目 #{i} verify 须为空或面板路径: {e['verify']!r}")
    if e["audit"] and not NAME_RE.match(e["audit"]):
        errs.append(f"条目 #{i} audit 非法: {e['audit']!r}")
    return errs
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
        ("widget", WIDGETS),
        ("danger", DANGERS),
        ("confirm", CONFIRMS),
        ("cas", CASES),
        ("audience", AUDIENCES),
        ("page", PAGES),
    )
    for key, allowed in checks:
        if e[key] not in allowed:
            errs.append(f"条目 #{i} {key} 非法: {e[key]}")
    return errs + text_errors(e, i) + name_errors(e, i)
def operator_errors(e, i):
    if e["audience"] == "dev":
        return []
    errs = []
    for key in ("label", "title", "desc", "impact"):
        for name, pat in OPERATOR_BANNED:
            m = pat.search(e[key])
            if m:
                errs.append(
                    f"条目 #{i} operator 文案含内部术语({name}): {e['id']}.{key}={m.group(0)!r}"
                )
    return errs
def confirm_errors(e, i, write):
    if write and e["confirm"] != "required":
        return [f"条目 #{i} 写/动作未声明 confirm=required: {e['id']}"]
    if not write and e["confirm"] != "none":
        return [f"条目 #{i} 非写/动作不得要求确认: {e['id']}"]
    return []
def cas_errors(e, i, write):
    if write and e["cas"] not in CASES:
        return [f"条目 #{i} 写/动作 cas 非法: {e['id']}"]
    if not write and e["cas"] != "none":
        return [f"条目 #{i} 非写/动作不得要求 CAS: {e['id']}"]
    return []
def verify_errors(e, i, write):
    if write and not e["verify"]:
        return [f"条目 #{i} 写/动作缺 verify 回读路径: {e['id']}"]
    if not write and e["verify"]:
        return [f"条目 #{i} 非写/动作不得声明 verify: {e['id']}"]
    return []
def audit_errors(e, i, need):
    if need and not e["audit"]:
        return [f"条目 #{i} 写/动作/登录缺 audit 审计事件: {e['id']}"]
    if not need and e["audit"]:
        return [f"条目 #{i} 非写/动作不得声明 audit: {e['id']}"]
    return []
def closed_errors(e, i):
    write = e["kind"] in {"write", "action"}
    need_audit = write or (e["kind"] == "auth" and e["method"] == "POST")
    errs = (
        confirm_errors(e, i, write)
        + cas_errors(e, i, write)
        + verify_errors(e, i, write)
        + audit_errors(e, i, need_audit)
    )
    if e["danger"] == "high" and not write:
        errs.append(f"条目 #{i} 非写/动作不得标 high 危险级: {e['id']}")
    return errs
def row_errors(e, i, seen_ids, seen_paths):
    if not isinstance(e, dict):
        return [f"条目 #{i} 非表"]
    if set(e) != KEYS:
        miss = sorted(KEYS - set(e))
        extra = sorted(set(e) - KEYS)
        return [f"条目 #{i} 键集漂移（缺={miss} 多={extra}）"]
    str_keys = KEYS - {"covers", "order"}
    if not all(isinstance(e[k], str) for k in str_keys):
        return [f"条目 #{i} 存在非字符串字段"]
    errs = cover_errors(e, i)
    if errs:
        return errs
    errs = enum_errors(e, i) + closed_errors(e, i) + operator_errors(e, i)
    if e["id"] in seen_ids:
        errs.append(f"id 重复: {e['id']}")
    seen_ids.add(e["id"])
    key = (e["carrier"], e["method"], e["path"])
    if key in seen_paths:
        errs.append(f"(carrier,method,path) 重复: {key}")
    seen_paths.add(key)
    return errs
def ref_errors(entries):
    errs = []
    gets = {
        (e.get("carrier"), e.get("path"))
        for e in entries
        if isinstance(e, dict) and e.get("method") == "GET"
    }
    audits = {}
    for i, e in enumerate(entries):
        if not isinstance(e, dict):
            continue
        v = e.get("verify", "")
        if v and (e.get("carrier"), v) not in gets:
            errs.append(
                f"条目 #{i} verify 指向不存在的同载体 GET 路径: {e.get('id')} -> {v}"
            )
        a = e.get("audit", "")
        if not a:
            continue
        if a in audits:
            errs.append(f"条目 #{i} audit 事件名重复: {a}（#{audits[a]} 已用）")
        else:
            audits[a] = i
    return errs
def order_errors(entries):
    errs, seen = [], {}
    for i, e in enumerate(entries):
        if not isinstance(e, dict):
            continue
        key = (e.get("carrier"), e.get("page"))
        order = e.get("order")
        if key in seen and seen[key] == order:
            errs.append(f"条目 #{i} 页内 order 重复: {key} order={order}")
        seen[key] = order
    return errs
def catalog_maps(entries):
    errs = []
    seen_ids, seen_paths = set(), set()
    for i, e in enumerate(entries):
        errs += row_errors(e, i, seen_ids, seen_paths)
    errs += ref_errors(entries) + order_errors(entries)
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
    if doc.get("schema_version") != 4:
        return [f"schema_version 必须为 4，收到 {doc.get('schema_version')!r}"]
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
        '    ("GET", "/api/x", &[], ""),\n'
        '    ("POST", "/api/x", &["ops/a"], "live"),\n'
        '    ("POST", "/api/y", &["ops/a"], "live"),\n'
        "];\n"
    )
    board = (
        "pub(crate) const RR3_BOARD_ROUTES: &[(&str, &str, &[&str], &str, Rr3Handler)] = &[\n"
        '    ("GET", "/", &[], "", h),\n'
        "];\n"
    )
    def add_v4(text):
        n = [0]
        def one(m):
            n[0] += 1
            return m.group(0)[:-3] + f', audience = "both", title = "标题", page = "overview", desc = "独立说明{n[0]}", impact = "只读", order = {n[0]} }},'
        return re.sub(r'\{ id = ".*?" \},', one, text)
    good = add_v4(
        "schema_version = 4\nentries = [\n"
        '{ id = "host.sys.index", group = "sys", label = "首页", carrier = "host", method = "GET", path = "/", kind = "static", applies = "", covers = ["panel"], schema = "panel.index.v1", widget = "console", danger = "low", confirm = "none", verify = "", audit = "", cas = "none" },\n'
        '{ id = "host.mod.xr", group = "mod", label = "读口", carrier = "host", method = "GET", path = "/api/x", kind = "read", applies = "", covers = ["ops"], schema = "panel.xr.v1", widget = "table", danger = "low", confirm = "none", verify = "", audit = "", cas = "none" },\n'
        '{ id = "host.mod.x", group = "mod", label = "写口", carrier = "host", method = "POST", path = "/api/x", kind = "write", applies = "live", covers = ["ops"], schema = "panel.x.v1", widget = "form", danger = "medium", confirm = "required", verify = "/api/x", audit = "panel.x", cas = "required" },\n'
        '{ id = "host.mod.y", group = "mod", label = "写口2", carrier = "host", method = "POST", path = "/api/y", kind = "write", applies = "live", covers = ["ops"], schema = "panel.y.v1", widget = "form", danger = "medium", confirm = "required", verify = "/api/x", audit = "panel.y", cas = "required" },\n'
        '{ id = "board.sys.index", group = "board", label = "板首页", carrier = "board", method = "GET", path = "/", kind = "static", applies = "", covers = ["panel"], schema = "board.index.v1", widget = "console", danger = "low", confirm = "none", verify = "", audit = "", cas = "none" },\n'
        "]\n"
    )
    if check_texts(good, host, board):
        die(f"自检正例被拒: {check_texts(good, host, board)}")
    cases = [
        ("缺路由条目", good.replace('{ id = "host.mod.x"', '{ id = "host.mod.y"').replace('"/api/x"', '"/api/y"')),
        ("多余条目", good.replace("]\n", '{ id = "host.mod.z", group = "mod", label = "多", carrier = "host", method = "GET", path = "/api/z", kind = "read", applies = "", covers = ["ops"], schema = "panel.z.v1", widget = "table", danger = "low", confirm = "none", verify = "", audit = "", cas = "none" },\n]\n')),
        ("applies 漂移", good.replace('applies = "live"', 'applies = "reboot"')),
        ("id 重复", good.replace('id = "board.sys.index"', 'id = "host.sys.index"')),
        ("carrier 非法", good.replace('carrier = "board"', 'carrier = "moon"')),
        ("未知键", good.replace('kind = "static"', 'kind = "static", x = "1"', 1)),
        ("缺 covers", good.replace(' covers = ["panel"],', "", 1)),
        ("covers 为空", good.replace('covers = ["panel"]', "covers = []", 1)),
        ("widget 非法", good.replace('widget = "form"', 'widget = "moon"')),
        ("danger 非法", good.replace('danger = "medium"', 'danger = "fatal"')),
        ("写口缺 confirm", good.replace('confirm = "required"', 'confirm = "none"')),
        ("写口缺 verify", good.replace('verify = "/api/x"', 'verify = ""')),
        ("写口缺 audit", good.replace('audit = "panel.x"', 'audit = ""')),
        ("verify 悬空", good.replace('verify = "/api/x"', 'verify = "/api/z"')),
        ("audit 重复", good.replace('audit = "panel.y"', 'audit = "panel.x"')),
        ("schema 非法", good.replace('schema = "panel.x.v1"', 'schema = "Panel X"')),
        ("cas 非法", good.replace('cas = "none"', 'cas = "maybe"', 1)),
        ("非写声明 cas", good.replace('cas = "none"', 'cas = "required"', 1)),
        ("缺 audience", good.replace(', audience = "both"', "", 1)),
        ("audience 非法", good.replace('audience = "both"', 'audience = "moon"', 1)),
        ("page 非法", good.replace('page = "overview"', 'page = "moon"', 1)),
        ("order 非正", good.replace('order = 1', 'order = 0', 1)),
        ("desc 与 label 相同", good.replace('desc = "独立说明1"', 'desc = "首页"', 1)),
        ("页内 order 重复", good.replace('order = 2', 'order = 1', 1)),
        ("operator 文案含内部术语", good.replace('desc = "独立说明1"', 'desc = "调用 GET /api/x 查看"', 1)),
        ("desc 占位式模板", good.replace('desc = "独立说明1"', 'desc = "首页（sys/static）"', 1)),
    ]
    for label, text in cases:
        if not check_texts(text, host, board):
            die(f"自检负例未拒绝: {label}")
    if not cas_owner_errors([{"id": "host.mod.x", "cas": "required"}], ROOT):
        die("自检负例未拒绝: cas=required 无 owner 声明")
    for eid in CAS_OWNERS:
        errs = cas_owner_errors([{"id": eid, "cas": "required"}], ROOT)
        if errs:
            die(f"自检正例被拒: {eid}: {errs}")
    print(f"PASS  panel-catalog 自检（正例 + {len(cases) + 1} 负例）")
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
    owner_errs = cas_owner_errors(doc["entries"], ROOT)
    if owner_errs:
        for e in owner_errs:
            print(f"::error title=panel-catalog::{e}", file=sys.stderr)
        raise SystemExit(1)
    host_n = sum(1 for e in doc["entries"] if e["carrier"] == "host")
    board_n = sum(1 for e in doc["entries"] if e["carrier"] == "board")
    print(
        f"PASS  面板能力清单 schema v4（双模字段）：host {host_n} 条 + board {board_n} 条与路由申报逐条一致"
    )
if __name__ == "__main__":
    main()
