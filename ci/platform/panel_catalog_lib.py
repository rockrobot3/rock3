#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""面板能力清单校验库（S36-1 / P-03 schema v5）：常量词表、条目形状/枚举/闭环/flow
元数据校验、与路由申报对账与面板协议词表同源检查。CLI 与自检住 panel-catalog-check.py。
"""
import json
import pathlib
import re
import sys
import tomllib

from panel_cas_owners import CAS_OWNERS, cas_owner_errors

ROOT = pathlib.Path(__file__).resolve().parents[2]
CATALOG = ROOT / "rock3-contracts" / "capability" / "panel-catalog.toml"
PROTOCOL = ROOT / "rock3-contracts" / "panel" / "protocol.schema.json"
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
FLOWS = {
    "first_setup",
    "wifi_onboard",
    "ble_onboard",
    "panel_session",
    "dialog_turn",
    "model_config",
    "ota",
    "module_update",
    "diagnostics",
    "backup_restore",
    "hardware_ctl",
    "board_act",
}
PRECHECKS = {"auth", "role", "capability", "fields", "conflict"}
RESULTS = {"status", "summary", "table", "audit", "text"}
RECONNECTS = {"none", "reconnect", "reboot_wait", "refresh"}
FLOW_KEYS = {"id", "precheck", "result", "reconnect"}
PROTOCOL = ROOT / "rock3-contracts" / "panel" / "protocol.schema.json"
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
def flow_errors(e, i, write):
    if not write:
        if "flow" in e:
            return [f"条目 #{i} 非写/动作不得声明 flow: {e['id']}"]
        return []
    f = e.get("flow")
    if not isinstance(f, dict) or set(f) != FLOW_KEYS:
        return [f"条目 #{i} 写/动作 flow 元数据缺件或键集漂移: {e['id']}"]
    errs = []
    if f["id"] not in FLOWS:
        errs.append(f"条目 #{i} flow.id 非法: {f['id']!r}")
    pre = f["precheck"]
    if not isinstance(pre, list) or not pre or any(p not in PRECHECKS for p in pre):
        errs.append(f"条目 #{i} flow.precheck 非法: {pre!r}")
    elif len(set(pre)) != len(pre):
        errs.append(f"条目 #{i} flow.precheck 重复: {pre!r}")
    if f["result"] not in RESULTS:
        errs.append(f"条目 #{i} flow.result 非法: {f['result']!r}")
    if f["reconnect"] not in RECONNECTS:
        errs.append(f"条目 #{i} flow.reconnect 非法: {f['reconnect']!r}")
    return errs


def row_errors(e, i, seen_ids, seen_paths):
    if not isinstance(e, dict):
        return [f"条目 #{i} 非表"]
    write = e.get("kind") in {"write", "action"}
    want = KEYS | ({"flow"} if write else set())
    if set(e) != want:
        miss = sorted(want - set(e))
        extra = sorted(set(e) - want)
        return [f"条目 #{i} 键集漂移（缺={miss} 多={extra}）"]
    str_keys = KEYS - {"covers", "order"}
    if not all(isinstance(e[k], str) for k in str_keys):
        return [f"条目 #{i} 存在非字符串字段"]
    errs = cover_errors(e, i)
    if errs:
        return errs
    errs = enum_errors(e, i) + closed_errors(e, i) + operator_errors(e, i) + flow_errors(e, i, write)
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
def vocab_errs():
    proto = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    flows = set(proto["properties"]["flow_id"]["enum"])
    nexts = set(proto["$defs"]["next"]["properties"]["kind"]["enum"])
    errs = []
    if FLOWS != flows:
        errs.append("catalog flow 词表与 panel/protocol.schema.json 不一致")
    if not RECONNECTS <= nexts:
        errs.append("catalog reconnect 词表超出面板协议 next.kind")
    return errs
def check_texts(cat_text, host_text, board_text):
    try:
        doc = tomllib.loads(cat_text)
    except Exception as exc:  # noqa: BLE001 —— 解析失败即判红
        return [f"清单 TOML 解析失败: {exc}"]
    if doc.get("schema_version") != 5:
        return [f"schema_version 必须为 5，收到 {doc.get('schema_version')!r}"]
    entries = doc.get("entries")
    if not isinstance(entries, list) or not entries:
        return ["entries 必须是非空数组"]
    errs, maps = catalog_maps(entries)
    src_host = source_map(host_routes(host_text), "host", errs)
    src_board = source_map(board_routes(board_text), "board", errs)
    errs += cross_errors("host", maps["host"], src_host)
    errs += cross_errors("board", maps["board"], src_board)
    return errs
