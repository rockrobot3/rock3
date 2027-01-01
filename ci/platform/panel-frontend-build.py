#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""面板前端确定性构建门（S36/P-02 + R4-e 双载体）：共享源码 `www/shared/` 与
载体目录（host=`www/src/`，board=`www/board/`）按文件名排序确定性拼接：

- host：`www/app.js` + `www/app.css`（CSP 外链，首页 `www/index.html`）
- board：`rock3-tools/firmware/esp32-periph-base/web/{index.html,app.js,app.css}`
  （只编入 panel-catalog 中 carrier=board 条目 + 共享组件/写闭环；体积预算
  ≤24KB gzip；无外部依赖/CDN；无 raw JSON 首屏；会话/CSRF 契约对表）

用法：
  python3 ci/platform/panel-frontend-build.py [--carrier host|board|both]
  python3 ci/platform/panel-frontend-build.py --write [--carrier ...]
  python3 ci/platform/panel-frontend-build.py --self-test
退出码：0 = 一致；1 = 漂移/缺源/超预算/自检失败。
"""

import argparse
import gzip
import json
import pathlib
import re
import sys
import tempfile
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[2]
WWW = ROOT / "rock3-modules" / "rr3-interact" / "src" / "adapters" / "panel" / "www"
SHARED = WWW / "shared"
HOST_SRC = WWW / "src"
BOARD_SRC = WWW / "board"
OUT_JS, OUT_CSS = WWW / "app.js", WWW / "app.css"
CATALOG = ROOT / "rock3-contracts" / "capability" / "panel-catalog.toml"
BOARD_ROOT = ROOT / "rock3-tools" / "firmware" / "esp32-periph-base"
BOARD_OUT = BOARD_ROOT / "web"
BOARD_HTML_SRC = BOARD_SRC / "index.html"
BOARD_PAGE_RS = BOARD_ROOT / "src" / "httpd" / "page.rs"
BOARD_HTTPD_RS = BOARD_ROOT / "src" / "httpd.rs"
HOST_AUTH_RS = (
    ROOT
    / "rock3-modules"
    / "rr3-interact"
    / "src"
    / "adapters"
    / "panel"
    / "server"
    / "auth.rs"
)
BOARD_BUDGET = 24 * 1024
BOARD_HEADER = "X-RR3-CSRF"
TOKEN_CONST_RE = re.compile(r'RR3_PANEL_TOKEN_FILE_DEFAULT:\s*&str\s*=\s*"([^"]+)"')
TOKEN_HINT_RE = re.compile(r'id="login-token"[^>]*placeholder="输入面板令牌（([^）]+)）"')
BOARD_ROUTE_RE = re.compile(r'\("(?:GET|POST)",\s*"(/api/board/[^"]+)"')
BOARD_PAGE_PATH_RE = re.compile(r"""['"](/api/board/[^'"]+)['"]""")
BOARD_FOREIGN_RE = re.compile(r"""['"]/api/(?!board/)[a-z]""")
EXT_URL_RE = re.compile(r"https?://", re.I)
BANNER = (
    '"use strict";\n'
    "// SPDX-License-Identifier: Apache-2.0\n"
    "// 由 shared/ + 载体源确定性拼接生成（改源后运行 panel-frontend-build.py --write）\n"
)
CSS_BANNER = (
    "/* SPDX-License-Identifier: Apache-2.0 */\n"
    "/* 由 shared/ + 载体源确定性拼接生成（改源后运行 panel-frontend-build.py --write） */\n"
)

def join_sources(dirs, pattern):
    parts = []
    for d in dirs:
        if d.is_dir():
            for p in sorted(d.glob(pattern)):
                parts.append(p.read_text(encoding="utf-8").rstrip("\n"))
    return parts

def build_js(dirs, extra=None):
    parts = join_sources(dirs, "*.js")
    if extra:
        parts = [extra] + parts
    if not parts:
        raise SystemExit(f"::error title=panel-frontend::源目录无 .js: {dirs}")
    return BANNER + "\n\n".join(parts) + "\n"

def build_css(dirs):
    parts = join_sources(dirs, "*.css")
    if not parts:
        raise SystemExit(f"::error title=panel-frontend::源目录无 .css: {dirs}")
    return CSS_BANNER + "\n\n".join(parts) + "\n"

def board_catalog_js(catalog_path=CATALOG):
    try:
        doc = tomllib.loads(catalog_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise SystemExit(f"::error title=panel-frontend::能力清单不可读: {exc}")
    rows = [e for e in doc.get("entries", []) if isinstance(e, dict) and e.get("carrier") == "board"]
    rows.sort(key=lambda e: (int(e.get("order", 0)), str(e.get("id", ""))))
    projected = [
        {
            "id": str(e.get("id", "")),
            "method": str(e.get("method", "")),
            "path": str(e.get("path", "")),
            "title": str(e.get("title") or e.get("label", "")),
        }
        for e in rows
    ]
    payload = json.dumps(projected, ensure_ascii=False, separators=(",", ":"))
    return f"// 只编入 carrier=board 目录条目（{len(projected)} 条，前端渲染投影为 id/method/path/title）\nconst RR3_BOARD_CATALOG = {payload};\n"

def build_host():
    js = build_js([SHARED, HOST_SRC])
    css = build_css([SHARED, HOST_SRC])
    return js, css

def build_board(catalog_path=CATALOG):
    js = build_js([SHARED, BOARD_SRC], extra=board_catalog_js(catalog_path))
    css = build_css([SHARED, BOARD_SRC])
    html = BOARD_HTML_SRC.read_text(encoding="utf-8")
    return html, js, css

def drift_errs(label, expected, path):
    try:
        actual = path.read_text(encoding="utf-8")
    except OSError as exc:
        return [f"{label} 产物不可读 {path}: {exc}"]
    if actual != expected:
        return [f"{label} 产物与重生成不一致（改源后运行 panel-frontend-build.py --write）"]
    return []

def csp_static_errors(index_html):
    try:
        html = index_html.read_text(encoding="utf-8")
    except OSError as exc:
        return [f"首页不可读: {exc}"]
    errs = []
    if re.search(r"<style[\s>]", html, re.I):
        errs.append("首页残留内联 <style>（须外链 /app.css）")
    if re.search(r"\sstyle\s*=", html, re.I):
        errs.append("首页残留 style= 属性（CSP 禁止内联样式）")
    if re.search(r"\son[a-z]+\s*=", html, re.I):
        errs.append("首页残留内联 on* 事件属性（CSP 禁止内联脚本）")
    if re.search(r"<script(?![^>]*\bsrc\s*=)[^>]*>", html, re.I):
        errs.append("首页残留内联 <script>（须外链 /app.js）")
    if 'href="/app.css"' not in html or 'src="/app.js"' not in html:
        errs.append("首页须外链 /app.css 与 /app.js")
    return errs

def token_hint_errors(server_rs, index_html):
    try:
        rs = server_rs.read_text(encoding="utf-8")
        html = index_html.read_text(encoding="utf-8")
    except OSError as exc:
        return [f"首用提示对表不可读: {exc}"]
    m_const = TOKEN_CONST_RE.search(rs)
    m_hint = TOKEN_HINT_RE.search(html)
    if not m_const:
        return ["server.rs 缺 RR3_PANEL_TOKEN_FILE_DEFAULT 常量（对表失去真值）"]
    if not m_hint:
        return ["www/index.html 缺登录令牌提示（login-token placeholder）"]
    if m_const.group(1) != m_hint.group(1):
        return [
            f"首用提示路径与缺省常量不一致：index.html={m_hint.group(1)} server.rs={m_const.group(1)}"
        ]
    return []

def board_gzip_size(html, js, css):
    total = 0
    for text in (html, js, css):
        total += len(gzip.compress(text.encode("utf-8"), 9))
    return total

def _board_inc_errs(page):
    errs = []
    for inc in ('include_str!("../../web/index.html")',
                'include_str!("../../web/app.js")',
                'include_str!("../../web/app.css")'):
        if inc not in page:
            errs.append(f"page.rs 须 {inc}（不得内联页面/脚本/样式）")
    low = page.lower()
    if "<html" in low or "<!doctype" in low:
        errs.append("page.rs 内联 HTML 残留（单一真值应在 web/index.html）")
    return errs

def _board_route_errors(httpd, html, js):
    routes = set(BOARD_ROUTE_RE.findall(httpd))
    used = set(BOARD_PAGE_PATH_RE.findall(html + "\n" + js))
    errs = []
    if not routes:
        errs.append("RR3_BOARD_ROUTES 未解析到 /api/board 路由")
    for p in sorted(used - routes):
        errs.append(f"板载页调用了未声明路由: {p}")
    for p in sorted(routes - used):
        errs.append(f"板载路由未被页面引用: {p}")
    return errs

def _board_sec_errs(html, js, auth):
    errs = []
    if BOARD_HEADER not in js:
        errs.append(f"板载脚本未使用共享 CSRF 头 {BOARD_HEADER}")
    if "X-RR3-Token" in html + js:
        errs.append("板载页残留 X-RR3-Token（须会话 Cookie + CSRF，令牌不落页）")
    if "localStorage" in html + js:
        errs.append("板载页不得把令牌/会话写 localStorage")
    if BOARD_FOREIGN_RE.search(html) or BOARD_FOREIGN_RE.search(js):
        errs.append("板载页出现非 /api/board/ 的接口路径（越界调 host 路由）")
    if EXT_URL_RE.search(html) or EXT_URL_RE.search(js):
        errs.append("板载页出现外部 URL/CDN（须零外部依赖）")
    if "oninput" in js:
        errs.append("板载脚本残留逐字符 oninput 触发请求")
    if "setInterval" in js:
        errs.append("板载脚本残留 setInterval 永久轮询（须单请求退避）")
    if BOARD_HEADER not in auth and "X-RR3-Token" not in auth:
        errs.append("host 面板鉴权面缺共享安全头真值")
    return errs

def board_page_errors(html_path, js_path, page_rs, httpd_rs, host_auth_rs):
    try:
        html = html_path.read_text(encoding="utf-8")
        js = js_path.read_text(encoding="utf-8")
        page = page_rs.read_text(encoding="utf-8")
        httpd = httpd_rs.read_text(encoding="utf-8")
        auth = host_auth_rs.read_text(encoding="utf-8")
    except OSError as exc:
        return [f"板载页对表不可读: {exc}"]
    return (
        _board_inc_errs(page)
        + _board_route_errors(httpd, html, js)
        + _board_sec_errs(html, js, auth)
    )

def _noise(n):
    x = 12345
    out = []
    for _ in range(n):
        x = (1103515245 * x + 12345) & 0x7FFFFFFF
        out.append(chr(33 + x % 90))
    return "".join(out)

def board_budget_errors(html, js, css):
    size = board_gzip_size(html, js, css)
    if size > BOARD_BUDGET:
        return [f"板载包 gzip {size}B 超预算 {BOARD_BUDGET}B（须裁剪共享/载体源）"]
    return []

def _selftest_assets(base):
    shared, src = base / "shared", base / "src"
    shared.mkdir()
    src.mkdir()
    (shared / "00-ui.js").write_text("const u = 1;\n", encoding="utf-8")
    (shared / "00-style.css").write_text("body { margin:0; }\n", encoding="utf-8")
    (src / "20-b.js").write_text("const b = 1;\n", encoding="utf-8")
    (src / "10-a.js").write_text("const a = 1;\n", encoding="utf-8")
    out, out_css = base / "app.js", base / "app.css"
    out.write_text(build_js([shared, src]), encoding="utf-8")
    out_css.write_text(build_css([shared, src]), encoding="utf-8")
    if drift_errs("自检", build_js([shared, src]), out):
        raise SystemExit("::error title=panel-frontend::自检正例被拒")
    out.write_text(out.read_text(encoding="utf-8") + "// drift\n", encoding="utf-8")
    if not drift_errs("自检", build_js([shared, src]), out):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（漂移）")
    out_css.write_text(build_css([shared, src]) + "/* drift */\n", encoding="utf-8")
    if not drift_errs("自检", build_css([shared, src]), out_css):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（样式漂移）")
    ih = base / "idx.html"
    ih.write_text('<link rel="stylesheet" href="/app.css"><script src="/app.js"></script>\n', encoding="utf-8")
    if csp_static_errors(ih):
        raise SystemExit("::error title=panel-frontend::自检正例被拒（CSP 静态）")
    ih.write_text('<style>a{}</style><script src="/app.js"></script>\n', encoding="utf-8")
    if not csp_static_errors(ih):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（内联 style）")
    if board_budget_errors("a" * 1000, "", ""):
        raise SystemExit("::error title=panel-frontend::自检正例被拒（预算）")
    if not board_budget_errors(_noise(30000), _noise(30000), _noise(30000)):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（超预算）")
    (src / "10-a.js").unlink()
    (src / "20-b.js").unlink()
    try:
        build_js([src])
    except SystemExit:
        pass
    else:
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（空源）")
    (shared / "00-style.css").unlink()
    try:
        build_css([src])
    except SystemExit:
        pass
    else:
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（空样式源）")

def _selftest_text(base):
    srv, idx = base / "server.rs", base / "index.html"
    srv.write_text('pub const RR3_PANEL_TOKEN_FILE_DEFAULT: &str = "/etc/x/tok";\n', encoding="utf-8")
    idx.write_text('<input id="login-token" placeholder="输入面板令牌（/etc/x/tok）">\n', encoding="utf-8")
    if token_hint_errors(srv, idx):
        raise SystemExit("::error title=panel-frontend::自检正例被拒（提示对表）")
    idx.write_text('<input id="login-token" placeholder="输入面板令牌（/etc/y/tok）">\n', encoding="utf-8")
    if not token_hint_errors(srv, idx):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（提示漂移）")
    srv.write_text("// 无常量\n", encoding="utf-8")
    if not token_hint_errors(srv, idx):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（常量缺位）")
    bp, bh, bj, bd, ba = (base / "page.rs", base / "index.html",
                          base / "app.js", base / "httpd.rs", base / "auth.rs")
    bp.write_text(
        'pub(crate) const P: &str = include_str!("../../web/index.html");\n'
        'pub(crate) const J: &str = include_str!("../../web/app.js");\n'
        'pub(crate) const C: &str = include_str!("../../web/app.css");\n',
        encoding="utf-8",
    )
    bh.write_text('<script src="/app.js"></script><link href="/app.css">\n', encoding="utf-8")
    bj.write_text("fetch('/api/board/state',{headers:{'X-RR3-CSRF':t}});\n", encoding="utf-8")
    bd.write_text('    ("GET", "/api/board/state", &[], "", h),\n', encoding="utf-8")
    ba.write_text("// X-RR3-Token\n", encoding="utf-8")
    if board_page_errors(bh, bj, bp, bd, ba):
        raise SystemExit("::error title=panel-frontend::自检正例被拒（板载页对表）")
    bj.write_text("fetch('/api/board/state');fetch('/api/board/ghost');\n", encoding="utf-8")
    if not board_page_errors(bh, bj, bp, bd, ba):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（未声明路由）")
    bj.write_text("fetch('/api/board/state');fetch('/api/state');\n", encoding="utf-8")
    if not board_page_errors(bh, bj, bp, bd, ba):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（越界 host 路由）")
    bj.write_text("fetch('/api/board/state');setInterval(st,3000);\n", encoding="utf-8")
    if not board_page_errors(bh, bj, bp, bd, ba):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（永久轮询）")

def self_test():
    with tempfile.TemporaryDirectory() as td:
        base = pathlib.Path(td)
        _selftest_assets(base)
        _selftest_text(base)
    print("PASS  panel-frontend 自检（正例 + 漂移/排序/空源/预算/提示对表/板载页对表负例）")

def check_host():
    js, css = build_host()
    return (
        drift_errs("host", js, OUT_JS)
        + drift_errs("host", css, OUT_CSS)
        + csp_static_errors(WWW / "index.html")
        + token_hint_errors(WWW.parent / "server.rs", WWW / "index.html")
    )

def check_board():
    html, js, css = build_board()
    errs = (
        drift_errs("board", html, BOARD_OUT / "index.html")
        + drift_errs("board", js, BOARD_OUT / "app.js")
        + drift_errs("board", css, BOARD_OUT / "app.css")
        + csp_static_errors(BOARD_OUT / "index.html")
        + board_page_errors(
            BOARD_OUT / "index.html",
            BOARD_OUT / "app.js",
            BOARD_PAGE_RS,
            BOARD_HTTPD_RS,
            HOST_AUTH_RS,
        )
        + board_budget_errors(html, js, css)
    )
    return errs, board_gzip_size(html, js, css)

def write_assets(carrier):
    if carrier in ("host", "both"):
        js, css = build_host()
        OUT_JS.write_text(js, encoding="utf-8")
        OUT_CSS.write_text(css, encoding="utf-8")
        print(f"WROTE host  {OUT_JS.relative_to(ROOT)} / {OUT_CSS.relative_to(ROOT)}")
    if carrier in ("board", "both"):
        html, js, css = build_board()
        BOARD_OUT.mkdir(parents=True, exist_ok=True)
        (BOARD_OUT / "index.html").write_text(html, encoding="utf-8")
        (BOARD_OUT / "app.js").write_text(js, encoding="utf-8")
        (BOARD_OUT / "app.css").write_text(css, encoding="utf-8")
        size = board_gzip_size(html, js, css)
        print(f"WROTE board {BOARD_OUT.relative_to(ROOT)}/{{index.html,app.js,app.css}} gzip={size}B/{BOARD_BUDGET}B")

def main():
    ap = argparse.ArgumentParser(description="面板前端确定性构建门")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--carrier", choices=("host", "board", "both"), default="both")
    args = ap.parse_args()
    if args.self_test:
        self_test()
        return
    if args.write:
        write_assets(args.carrier)
        return
    errs = []
    if args.carrier in ("host", "both"):
        errs += check_host()
    size = 0
    if args.carrier in ("board", "both"):
        b_errs, size = check_board()
        errs += b_errs
    if errs:
        for e in errs:
            print(f"::error title=panel-frontend::{e}", file=sys.stderr)
        raise SystemExit(1)
    print("PASS  面板前端确定性构建：共享源 + 载体源重生成逐字一致")
    print("PASS  CSP 静态面：首页无内联 style/script/on* 事件，外链 /app.css + /app.js")
    if args.carrier in ("host", "both"):
        print("PASS  首用提示对表：login-token placeholder == RR3_PANEL_TOKEN_FILE_DEFAULT")
    if args.carrier in ("board", "both"):
        print(f"PASS  板载页对表：web 产物 ↔ RR3_BOARD_ROUTES 双向等值 + CSRF/会话 + 零外部依赖")
        print(f"PASS  板载包体积预算：gzip {size}B ≤ {BOARD_BUDGET}B（共享源 + board 载体）")

if __name__ == "__main__":
    main()
