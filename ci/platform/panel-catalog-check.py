#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""面板能力清单门（S36-1 / P-03 schema v5）：CLI 与正负例自检；校验库住
panel_catalog_lib.py（条目形状/枚举/闭环/flow 元数据/路由对账/协议词表同源）。
用法：
  python3 ci/platform/panel-catalog-check.py
  python3 ci/platform/panel-catalog-check.py --self-test
退出码：0 = 全过；1 = 任一判据失败。
"""
import argparse
import re
import sys
import tomllib

from panel_cas_owners import CAS_OWNERS, cas_owner_errors
from panel_catalog_lib import (
    BOARD_SRC,
    CATALOG,
    HOST_SRC,
    ROOT,
    check_texts,
    die,
    vocab_errs,
)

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
        "schema_version = 5\nentries = [\n"
        '{ id = "host.sys.index", group = "sys", label = "首页", carrier = "host", method = "GET", path = "/", kind = "static", applies = "", covers = ["panel"], schema = "panel.index.v1", widget = "console", danger = "low", confirm = "none", verify = "", audit = "", cas = "none" },\n'
        '{ id = "host.mod.xr", group = "mod", label = "读口", carrier = "host", method = "GET", path = "/api/x", kind = "read", applies = "", covers = ["ops"], schema = "panel.xr.v1", widget = "table", danger = "low", confirm = "none", verify = "", audit = "", cas = "none" },\n'
        '{ id = "host.mod.x", group = "mod", label = "写口", carrier = "host", method = "POST", path = "/api/x", kind = "write", applies = "live", covers = ["ops"], schema = "panel.x.v1", widget = "form", danger = "medium", confirm = "required", verify = "/api/x", audit = "panel.x", cas = "required" },\n'
        '{ id = "host.mod.y", group = "mod", label = "写口2", carrier = "host", method = "POST", path = "/api/y", kind = "write", applies = "live", covers = ["ops"], schema = "panel.y.v1", widget = "form", danger = "medium", confirm = "required", verify = "/api/x", audit = "panel.y", cas = "required" },\n'
        '{ id = "board.sys.index", group = "board", label = "板首页", carrier = "board", method = "GET", path = "/", kind = "static", applies = "", covers = ["panel"], schema = "board.index.v1", widget = "console", danger = "low", confirm = "none", verify = "", audit = "", cas = "none" },\n'
        "]\n"
    )
    flow_txt = ', flow = { id = "model_config", precheck = ["auth", "role", "fields", "conflict"], result = "status", reconnect = "none" }'
    for wid in ("host.mod.x", "host.mod.y"):
        good = re.sub(
            rf'(\{{ id = "{wid}".*?)( \}},)',
            lambda m: m.group(1) + flow_txt + m.group(2),
            good,
        )
    if check_texts(good, host, board):
        die(f"自检正例被拒: {check_texts(good, host, board)}")
    if vocab_errs():
        die(f"自检词表漂移: {vocab_errs()}")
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
        ("写口缺 flow", good.replace(flow_txt, "", 1)),
        ("flow id 非法", good.replace('flow = { id = "model_config"', 'flow = { id = "unknown"', 1)),
        ("flow precheck 为空", good.replace('precheck = ["auth", "role", "fields", "conflict"]', "precheck = []", 1)),
        ("flow precheck 非法", good.replace('precheck = ["auth", "role", "fields", "conflict"]', 'precheck = ["auth", "moon"]', 1)),
        ("flow result 非法", good.replace('result = "status"', 'result = "moon"', 1)),
        ("flow reconnect 非法", good.replace('reconnect = "none"', 'reconnect = "jump"', 1)),
        ("非写带 flow", good.replace('order = 2 },', 'order = 2, flow = { id = "ota", precheck = ["auth"], result = "status", reconnect = "none" } },', 1)),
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
    errs = vocab_errs() + check_texts(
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
        f"PASS  面板能力清单 schema v5（双模字段 + flow 元数据）：host {host_n} 条 + board {board_n} 条与路由申报逐条一致"
    )
if __name__ == "__main__":
    main()
