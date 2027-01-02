#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""门 d v3 面板覆盖 3.0（S36/P-03 + N-07）：以 catalog 为分母逐条核对五面闭环——
后端路由、前端渲染（去注释后调用点字面量键查找，非子串）、自动化测试证据（测试函数
含断言且命中路径字面量或其引用表）、写/动作确认与回读/审计声明、危险级约束
（danger=high ↔ confirmWrite/askConfirm 弹窗联动）；未渲染/无测试条目须有带 reason
与 until 的在册豁免，过期或已恢复覆盖即红。自带正例 + 17 负例自检。
用法：`python3 ci/platform/panel-gate-d2.py [--self-test]`；退出码 0=全过，1=失败。
"""

import argparse
import datetime
import pathlib
import re
import sys
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[2]
CATALOG = ROOT / "rock3-contracts" / "capability" / "panel-catalog.toml"
WWW = ROOT / "rock3-modules" / "rr3-interact" / "src" / "adapters" / "panel" / "www"
PANEL = WWW.parent
HOST_TESTS = PANEL / "server" / "tests"
BOARD_SRC = ROOT / "rock3-tools" / "firmware" / "esp32-periph-base" / "src" / "httpd.rs"
BOARD_DIR = BOARD_SRC.parent
BOARD_HTML = BOARD_DIR.parent / "web" / "index.html"

# 板载页对齐（S36-5/R4-e）已落地：无渲染/测试豁免；新增须 reason+until 否则红。
RENDER_ALLOW = {}
TEST_ALLOW = {}

def die(msg):
    print(f"::error title=panel-gate-d2::{msg}", file=sys.stderr)
    raise SystemExit(1)

_JS_TOK = re.compile(
    r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\\n])*\'|`(?:\\.|[^`\\])*`|//[^\n]*|/\*[\s\S]*?\*/'
)
_RUST_TOK = re.compile(
    r'r(#*)"[\s\S]*?"\1|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\\n])\'|//[^\n]*|/\*[\s\S]*?\*/'
)

def strip_code(s, rust=False):
    tok = _RUST_TOK if rust else _JS_TOK
    return tok.sub(
        lambda m: "" if m.group(0).startswith(("//", "/*")) else m.group(0), s
    )

def strip_html(s):
    return re.sub(r"<!--.*?-->", "", s, flags=re.S)

def board_page_text():
    """板载页正文单一真值：web/index.html（P-08 批1829 收敛，page.rs 只许 include_str!）。"""
    page = None
    for p in sorted(BOARD_DIR.rglob("*.rs")):
        text = p.read_text(encoding="utf-8")
        if "const RR3_BOARD_INDEX_HTML" in text:
            page = text
            break
    if page is None:
        die("板侧源码缺 RR3_BOARD_INDEX_HTML 常量")
    if 'include_str!("../../web/index.html")' not in page:
        die("板侧 RR3_BOARD_INDEX_HTML 须 include_str! 共享 web/index.html（P-08）")
    if not BOARD_HTML.is_file():
        die("板侧页面源缺 web/index.html")
    return BOARD_HTML.read_text(encoding="utf-8")

def load_faces():
    js_parts = []
    for d in (WWW / "shared", WWW / "src"):
        if d.is_dir():
            js_parts += [p.read_text(encoding="utf-8") for p in sorted(d.glob("*.js"))]
    js = "\n".join(js_parts)
    html = (WWW / "index.html").read_text(encoding="utf-8")
    host_src = "\n".join(p.read_text(encoding="utf-8") for p in sorted(HOST_TESTS.rglob("*.rs")))
    board_srcs = "\n".join(p.read_text(encoding="utf-8") for p in sorted(BOARD_DIR.rglob("*.rs")))
    board_js = ""
    app_js = BOARD_DIR.parent / "web" / "app.js"
    if app_js.is_file():
        board_js = app_js.read_text(encoding="utf-8")
    return {
        "host_render": strip_code(js) + "\n" + strip_html(html),
        "host_test": strip_code(host_src, True)
        + "\n"
        + strip_code((PANEL / "server.rs").read_text(encoding="utf-8"), True),
        "board_render": strip_code(board_page_text() + "\n" + board_js),
        "board_test": strip_code(board_srcs, True),
    }

def render_keys(text):
    keys = set()
    for m in re.finditer(r'"([^"\n\\]+)"|\'([^\'\n\\]+)\'', text):
        s = m.group(1) or m.group(2)
        if s.startswith("/"):
            keys.add(s)
            if "?" in s:
                keys.add(s.split("?", 1)[0])
    if text:
        keys.add("/")
    return keys

def confirm_paths(text):
    return set(re.findall(r'confirmWrite\(\s*"([^"]+)"', text))

def _skip_quote(s, i, q):
    j, n = i + 1, len(s)
    while j < n and s[j] != q:
        j += 2 if s[j] == "\\" else 1
    return j + 1

def _body_end(text, i):
    depth, n = 1, len(text)
    while i < n and depth:
        c = text[i]
        if c == '"':
            i = _skip_quote(text, i, '"')
            continue
        if c == "r" and i + 1 < n and text[i + 1] == "#":
            mm = re.match(r'r(#*)"', text[i:])
            if mm:
                close = '"' + mm.group(1)
                j = text.find(close, i + len(mm.group(0)))
                i = n if j < 0 else j + len(close)
                continue
        depth += (c == "{") - (c == "}")
        i += 1
    return i - 1

def test_fns(text):
    pat = r"#\[test\]\s*(?:#\[[^\]]*\]\s*)*fn\s+(\w+)\s*\([^)]*\)[^{]*\{"
    return [(m.group(1), text[m.end() : _body_end(text, m.end())])
            for m in re.finditer(pat, text)]

def table_index(text):
    tables = {}
    for m in re.finditer(r"const\s+(\w+)[^=;]*=\s*&\[(.*?)\];", text, re.S):
        tables[m.group(1)] = set(re.findall(r'"([^"\n]*)"', m.group(2)))
    return tables

def test_covered(text, path):
    tables = table_index(text)
    lit = re.compile(r'"' + re.escape(path) + r'(?:\?[^"]*)?"')
    for _name, body in test_fns(text):
        if "assert" not in body:
            continue
        if lit.search(body):
            return True
        if any(
            path in ps and re.search(rf"\b{re.escape(t)}\b", body)
            for t, ps in tables.items()
        ):
            return True
    return False

def field_errors(e, write):
    eid, verify, audit = e.get("id"), e.get("verify", ""), e.get("audit", "")
    need_audit = write or (e.get("kind") == "auth" and e.get("method") == "POST")
    rules = [
        (write, e.get("confirm") != "required", "写/动作未声明确认"),
        (not write, e.get("confirm") != "none", "非写/动作不得要求确认"),
        (write, not verify, "写/动作缺回读路径"),
        (not write, bool(verify), "非写/动作不得声明回读"),
        (need_audit, not audit, "写/动作/登录缺审计事件"),
        (not need_audit, bool(audit), "非写/动作不得声明审计"),
    ]
    errs = []
    for on, bad, msg in rules:
        if on and bad:
            errs.append(f"{eid} {msg}")
    return errs

def high_errors(e, faces, carrier):
    if e.get("danger") != "high" or e.get("kind") not in {"write", "action"}:
        return []
    path, eid = e.get("path", ""), e.get("id")
    render = faces.get(f"{carrier}_render", "")
    if carrier == "host":
        if path not in confirm_paths(render):
            return [f"{eid} danger=high 未走 confirmWrite 弹窗联动"]
        ok = re.search(r'danger\s*===\s*"high"', render) and "askConfirm(" in render
        return [] if ok else [f"{eid} confirmWrite 未按 danger=high 驱动确认词"]
    if path in render_keys(render) and "confirm(" not in render:
        return [f"{eid} 板侧 danger=high 未接确认弹窗"]
    return []

def loop_errors(e, faces, carrier):
    write = e.get("kind") in {"write", "action"}
    errs = field_errors(e, write) + high_errors(e, faces, carrier)
    if e.get("danger") == "high" and not write:
        errs.append(f"{e.get('id')} 非写/动作不得标 high 危险级")
    return errs

def face_errors(e, faces, render_allow, test_allow):
    carrier, eid, path = e.get("carrier"), e.get("id"), e.get("path", "")
    errs = []
    render = faces.get(f"{carrier}_render", "")
    if path in render_keys(render):
        if eid in render_allow:
            errs.append(f"{eid} 渲染豁免已过期（已渲染，删豁免）")
    elif eid not in render_allow:
        errs.append(f"{eid} 前端未渲染 {path}（缺豁免理由即红）")
    if test_covered(faces.get(f"{carrier}_test", ""), path):
        if eid in test_allow:
            errs.append(f"{eid} 测试豁免已过期（已有测试，删豁免）")
    elif eid not in test_allow:
        errs.append(f"{eid} 无自动化测试证据 {path}")
    return errs

def allow_errors(allow, key, seen):
    errs = []
    for eid, row in allow.items():
        if eid not in seen:
            errs.append(f"{key} 条目不在 catalog: {eid}")
        elif not isinstance(row, dict) or not row.get("reason") or not row.get("until"):
            errs.append(f"{key} 条目 {eid} 豁免须带 reason 与 until")
        else:
            try:
                until = datetime.date.fromisoformat(str(row["until"]))
                if until < datetime.date.today():
                    errs.append(f"{key} 条目 {eid} 豁免已过期（until {until}）")
            except ValueError:
                errs.append(f"{key} 条目 {eid} until 非 ISO 日期: {row['until']}")
    return errs

def check_doc(doc, faces, render_allow, test_allow):
    entries = doc.get("entries")
    if not isinstance(entries, list) or not entries:
        return ["entries 必须是非空数组"], {}
    errs = []
    seen = set()
    counts = {"host": 0, "board": 0, "write": 0, "render_allow": 0, "test_allow": 0}
    for e in entries:
        if not isinstance(e, dict):
            errs.append("条目非表")
            continue
        eid = e.get("id")
        if eid in seen:
            errs.append(f"id 重复: {eid}")
        seen.add(eid)
        carrier = e.get("carrier")
        if carrier not in counts:
            errs.append(f"{eid} carrier 非法: {carrier}")
            continue
        counts[carrier] += 1
        if e.get("kind") in {"write", "action"}:
            counts["write"] += 1
        if eid in render_allow:
            counts["render_allow"] += 1
        if eid in test_allow:
            counts["test_allow"] += 1
        errs += loop_errors(e, faces, carrier)
        errs += face_errors(e, faces, render_allow, test_allow)
    errs += allow_errors(render_allow, "render_allow", seen)
    errs += allow_errors(test_allow, "test_allow", seen)
    return errs, counts

def nav_errs(doc, html):
    tabs = set(re.findall(r'data-tab="([^"]+)"', html))
    errs = []
    for e in doc.get("entries", []):
        if e.get("carrier") != "host":
            continue
        pg = e.get("page")
        if pg not in tabs:
            errs.append(f"{e.get('id')} 所属页 {pg} 不在导航")
    return errs

def cap_errs():
    httpd = BOARD_SRC.read_text(encoding="utf-8")
    cloud = set(re.findall(
        r'#\[cfg\(feature = "cloud"\)\]\s*\n\s*\("(?:GET|POST)",\s*"([^"]+)"', httpd))
    acts = (WWW / "board" / "20-actions.js").read_text(encoding="utf-8")
    m = re.search(r"const BOARD_CLOUD_PATHS = \[(.*?)\];", acts, re.S)
    paths = set(re.findall(r'"(/api/board/[^"]+)"', m.group(1))) if m else set()
    errs = []
    if cloud != paths:
        errs.append(f"板侧能力裁剪解释与 cfg(cloud) 路由不一致: gate={sorted(cloud)} ui={sorted(paths)}")
    if "该板型不支持" not in acts:
        errs.append("板侧缺「该板型不支持」如实点名")
    return errs

def a11y_errs():
    host = (WWW / "index.html").read_text(encoding="utf-8")
    board = (BOARD_DIR.parent / "web" / "index.html").read_text(encoding="utf-8")
    ui = (WWW / "shared" / "00-ui.js").read_text(encoding="utf-8")
    errs = []
    for name, html in (("host", host), ("board", board)):
        for need in ("<main", "<header", "<section", 'role="dialog"', 'aria-modal="true"'):
            if need not in html:
                errs.append(f"{name} 首页缺无障碍基线 {need}")
    if "<nav" not in host:
        errs.append("host 首页缺语义化 <nav>")
    for need in ("aria-live", "rr3A11yInit", "aria-label"):
        if need not in ui:
            errs.append(f"共享 UI 缺无障碍基线 {need}")
    return errs

def entry(**kw):
    base = dict(id="host.a", carrier="host", method="GET", path="/api/a", kind="read",
                danger="low", confirm="none", verify="", audit="")
    base.update(kw)
    return base

def self_test():
    good = {
        "entries": [
            entry(),
            entry(
                id="host.w",
                method="POST",
                path="/api/w",
                kind="write",
                danger="high",
                confirm="required",
                verify="/api/a",
                audit="panel.w",
            ),
            entry(id="board.b", carrier="board", path="/api/board/b"),
        ]
    }
    host_render = (
        'api("/api/a"); confirmWrite("/api/w");'
        'function confirmWrite(p){return askConfirm(p,{word:danger==="high"?"确认":""})}'
    )
    w_only = 'confirmWrite("/api/w"); function f(){askConfirm(1,{word:danger==="high"?1:2})}'
    faces = {
        "host_render": host_render,
        "host_test": '#[test]\nfn t_a(){assert!(api("/api/a"));}\n'
        '#[test]\nfn t_w(){assert!(api("/api/w"));}',
        "board_render": "fetch('/api/board/b');",
        "board_test": '#[test]\nfn t_b(){assert!(api("/api/board/b"));}',
    }
    if check_doc(good, faces, {}, {})[0]:
        die(f"自检正例被拒: {check_doc(good, faces, {}, {})[0]}")
    cases = [
        ("前端未渲染", faces | {"host_render": w_only}),
        ("无测试证据", faces | {"host_test": '#[test]\nfn t_a(){assert!(1);}'}),
        ("板侧未渲染", faces | {"board_render": ""}),
        ("路径仅在注释", faces | {"host_render": strip_code('// api("/api/a")') + w_only}),
        ("high 无弹窗联动", faces | {"host_render": host_render.replace('confirmWrite("/api/w")', 'api("/api/w")')}),
        ("high 无确认词联动", faces | {"host_render": host_render.replace('danger==="high"', 'danger==="low"')}),
        ("测试仅注释", faces | {"host_test": strip_code('// #[test] fn t_a(){assert!(api("/api/a"));}', True)}),
    ]
    for label, f in cases:
        if not check_doc(good, f, {}, {})[0]:
            die(f"自检负例未拒绝: {label}")
    bad_docs = [
        ("写口缺确认", good["entries"][1] | {"confirm": "none"}),
        ("写口缺回读", good["entries"][1] | {"verify": ""}),
        ("写口缺审计", good["entries"][1] | {"audit": ""}),
        ("读口声明审计", good["entries"][0] | {"audit": "x"}),
        ("读口标 high", good["entries"][0] | {"danger": "high"}),
    ]
    for label, row in bad_docs:
        doc = {"entries": [row, good["entries"][2]]}
        if not check_doc(doc, faces, {}, {})[0]:
            die(f"自检负例未拒绝: {label}")
    allow_ok = {"host.a": {"reason": "理由", "until": "2099-12-31"}}
    if check_doc(good, faces | {"host_render": w_only}, allow_ok, {})[0]:
        die("自检正例被拒: 在册渲染豁免")
    if not check_doc(good, faces, allow_ok, {})[0]:
        die("自检负例未拒绝: 过期渲染豁免")
    if not check_doc(good, faces | {"host_render": w_only},
                     {"host.a": {"reason": "理由", "until": "2000-01-01"}}, {})[0]:
        die("自检负例未拒绝: 豁免过期")
    if not check_doc(good, faces | {"host_render": w_only},
                     {"host.a": {"reason": "理由"}}, {})[0]:
        die("自检负例未拒绝: 豁免缺 until")
    if not check_doc(good, faces, {"host.ghost": {"reason": "理由", "until": "2099-12-31"}}, {})[0]:
        die("自检负例未拒绝: 豁免条目不在 catalog")
    if not nav_errs({"entries": [{"carrier": "host", "page": "ghost", "id": "x"}]}, '<button data-tab="overview">'):
        raise SystemExit("::error title=panel-gate-d2::自检负例未拒绝: 导航缺页")
    print("PASS  panel-gate-d2 自检（正例 + 17 负例）")

def main():
    ap = argparse.ArgumentParser(description="门 d v3 面板覆盖 3.0")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        self_test()
        return
    doc = tomllib.loads(CATALOG.read_text(encoding="utf-8"))
    errs, counts = check_doc(doc, load_faces(), RENDER_ALLOW, TEST_ALLOW)
    host_html = (WWW / "index.html").read_text(encoding="utf-8")
    errs += nav_errs(doc, host_html) + cap_errs() + a11y_errs()
    if errs:
        for e in errs:
            print(f"::error title=panel-gate-d2::{e}", file=sys.stderr)
        raise SystemExit(1)
    print(
        "PASS  门 d v3 面板覆盖：catalog {} 条（host {} + board {}）前端渲染/测试证据逐条在册；"
        "写/动作 {} 条闭环声明完整（渲染豁免 {}、测试豁免 {}）".format(
            counts["host"] + counts["board"], counts["host"], counts["board"],
            counts["write"], counts["render_allow"], counts["test_allow"],
        )
    )

if __name__ == "__main__":
    main()
