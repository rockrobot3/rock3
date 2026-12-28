#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""面板前端确定性构建门（S36/P-02）：`www/src/*.js` 按文件名排序确定性拼接为
`www/app.js`；`--write` 重生成，默认/`--check` 校验仓库产物与重生成逐字一致，
`--self-test` 跑正反例自检。

另含首用提示对表（N-24，批1823）：登录页 `placeholder` 里的令牌路径须与服务端
缺省常量 `RR3_PANEL_TOKEN_FILE_DEFAULT`（server.rs）逐字一致——两处各写一份
曾漂成 `/etc/robot3` 与 `/etc/rockrobot3`，按页面提示找不到令牌。

另含板载页对表（P-08，批1829）：板载配网页正文单一真值在
`rock3-tools/firmware/esp32-periph-base/web/index.html`（`page.rs` 只许
`include_str!` 引用，禁内联 HTML）；页面调用的 `/api/board/*` 路径须与
`RR3_BOARD_ROUTES` 双向等值；共享令牌头名 `X-RR3-Token` 须与 host 面板鉴权面
一致；板载页不得越界调用 host 面板路由。

用法：
  python3 ci/platform/panel-frontend-build.py            # 校验
  python3 ci/platform/panel-frontend-build.py --write    # 重新生成
  python3 ci/platform/panel-frontend-build.py --self-test
退出码：0 = 一致；1 = 漂移/缺源/自检失败。
"""

import argparse
import pathlib
import re
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
WWW = ROOT / "rock3-modules" / "rr3-interact" / "src" / "adapters" / "panel" / "www"
SRC_DIR = WWW / "src"
OUT = WWW / "app.js"
OUT_CSS = WWW / "app.css"
CSS_BANNER = (
    "/* SPDX-License-Identifier: Apache-2.0 */\n"
    "/* 由 www/src/*.css 确定性拼接生成（改源后运行 ci/platform/panel-frontend-build.py --write） */\n"
)
SERVER_RS = WWW.parent / "server.rs"
INDEX_HTML = WWW / "index.html"
TOKEN_CONST_RE = re.compile(r'RR3_PANEL_TOKEN_FILE_DEFAULT:\s*&str\s*=\s*"([^"]+)"')
TOKEN_HINT_RE = re.compile(r'id="login-token"[^>]*placeholder="输入面板令牌（([^）]+)）"')
BOARD_ROOT = ROOT / "rock3-tools" / "firmware" / "esp32-periph-base"
BOARD_HTML = BOARD_ROOT / "web" / "index.html"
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
BOARD_HEADER = "X-RR3-Token"
BOARD_ROUTE_RE = re.compile(r'\("(?:GET|POST)",\s*"(/api/board/[^"]+)"')
BOARD_PAGE_PATH_RE = re.compile(r"""['"](/api/board/[^'"]+)['"]""")
BOARD_FOREIGN_RE = re.compile(r"""['"]/api/(?!board/)[a-z]""")

BANNER = (
    '"use strict";\n'
    "// SPDX-License-Identifier: Apache-2.0\n"
    "// 由 www/src/*.js 确定性拼接生成（改源后运行 ci/platform/panel-frontend-build.py --write）\n"
)


def build(src_dir):
    files = sorted(src_dir.glob("*.js"))
    if not files:
        raise SystemExit(f"::error title=panel-frontend::源目录无 .js: {src_dir}")
    parts = [p.read_text(encoding="utf-8").rstrip("\n") for p in files]
    return BANNER + "\n\n".join(parts) + "\n"


def build_css(src_dir):
    files = sorted(src_dir.glob("*.css"))
    if not files:
        raise SystemExit(f"::error title=panel-frontend::源目录无 .css: {src_dir}")
    parts = [p.read_text(encoding="utf-8").rstrip("\n") for p in files]
    return CSS_BANNER + "\n\n".join(parts) + "\n"


def check(src_dir, out, out_css):
    built = build(src_dir)
    try:
        actual = out.read_text(encoding="utf-8")
    except OSError as exc:
        return [f"产物不可读 {out}: {exc}"]
    if actual != built:
        return [
            "www/app.js 与 www/src/*.js 重生成不一致（改源后运行 panel-frontend-build.py --write）"
        ]
    built_css = build_css(src_dir)
    try:
        actual_css = out_css.read_text(encoding="utf-8")
    except OSError as exc:
        return [f"产物不可读 {out_css}: {exc}"]
    if actual_css != built_css:
        return [
            "www/app.css 与 www/src/*.css 重生成不一致（改源后运行 panel-frontend-build.py --write）"
        ]
    return []


def csp_static_errors(index_html):
    """CSP 静态面：首页无内联 style/script 与 on* 事件属性，样式/脚本均外链。"""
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
    """首用提示对表：页面 placeholder 的令牌路径 == 服务端缺省常量。"""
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


def board_page_errors(html_path, page_rs, httpd_rs, auth_rs):
    """板载页对表（P-08）：单一真值文件、路由双向等值、共享令牌头、禁越界。"""
    try:
        html = html_path.read_text(encoding="utf-8")
        page = page_rs.read_text(encoding="utf-8")
        httpd = httpd_rs.read_text(encoding="utf-8")
        auth = auth_rs.read_text(encoding="utf-8")
    except OSError as exc:
        return [f"板载页对表不可读: {exc}"]
    errs = []
    if 'include_str!("../../web/index.html")' not in page:
        errs.append("page.rs 须 include_str! 共享 web/index.html（不得内联页面）")
    low = page.lower()
    if "<html" in low or "<!doctype" in low:
        errs.append("page.rs 内联 HTML 残留（单一真值应在 web/index.html）")
    routes = set(BOARD_ROUTE_RE.findall(httpd))
    used = set(BOARD_PAGE_PATH_RE.findall(html))
    if not routes:
        errs.append("RR3_BOARD_ROUTES 未解析到 /api/board 路由")
    for p in sorted(used - routes):
        errs.append(f"板载页调用了未声明路由: {p}")
    for p in sorted(routes - used):
        errs.append(f"板载路由未被页面引用: {p}")
    if BOARD_HEADER not in html:
        errs.append(f"板载页未使用共享令牌头 {BOARD_HEADER}")
    if BOARD_HEADER not in auth:
        errs.append(f"host 面板鉴权面未使用共享令牌头 {BOARD_HEADER}")
    if BOARD_FOREIGN_RE.search(html):
        errs.append("板载页出现非 /api/board/ 的接口路径（越界调 host 路由）")
    return errs


def _selftest_assets(base):
    src = base / "src"
    src.mkdir()
    (src / "20-b.js").write_text("const b = 1;\n", encoding="utf-8")
    (src / "10-a.js").write_text("const a = 1;\n", encoding="utf-8")
    (src / "00-style.css").write_text("body { margin:0; }\n", encoding="utf-8")
    out, out_css = base / "app.js", base / "app.css"
    out.write_text(build(src), encoding="utf-8")
    out_css.write_text(build_css(src), encoding="utf-8")
    if check(src, out, out_css):
        raise SystemExit("::error title=panel-frontend::自检正例被拒")
    out.write_text(out.read_text(encoding="utf-8") + "// drift\n", encoding="utf-8")
    if not check(src, out, out_css):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（漂移）")
    out.write_text(build(src), encoding="utf-8")
    out_css.write_text(build_css(src) + "/* drift */\n", encoding="utf-8")
    if not check(src, out, out_css):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（样式漂移）")
    ih = base / "idx.html"
    ih.write_text('<link rel="stylesheet" href="/app.css"><script src="/app.js"></script>\n', encoding="utf-8")
    if csp_static_errors(ih):
        raise SystemExit("::error title=panel-frontend::自检正例被拒（CSP 静态）")
    ih.write_text('<style>a{}</style><script src="/app.js"></script>\n', encoding="utf-8")
    if not csp_static_errors(ih):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（内联 style）")
    built = build(src)
    if built.index("const a") > built.index("const b"):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（排序）")
    (src / "10-a.js").unlink()
    (src / "20-b.js").unlink()
    try:
        build(src)
    except SystemExit:
        pass
    else:
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（空源）")
    (src / "00-style.css").unlink()
    try:
        build_css(src)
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
    bp, bh, bd, ba = base / "page.rs", base / "index.html", base / "httpd.rs", base / "auth.rs"
    bp.write_text('pub(crate) const P: &str = include_str!("../../web/index.html");\n', encoding="utf-8")
    bh.write_text("fetch('/api/board/state',{headers:{'X-RR3-Token':t}})\n", encoding="utf-8")
    bd.write_text('    ("GET", "/api/board/state", &[], "", h),\n', encoding="utf-8")
    ba.write_text("// X-RR3-Token\n", encoding="utf-8")
    if board_page_errors(bh, bp, bd, ba):
        raise SystemExit("::error title=panel-frontend::自检正例被拒（板载页对表）")
    bp.write_text('pub(crate) const P: &str = "<!doctype html>";\n', encoding="utf-8")
    if not board_page_errors(bh, bp, bd, ba):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（内联 HTML 残留）")
    bp.write_text('pub(crate) const P: &str = include_str!("../../web/index.html");\n', encoding="utf-8")
    bh.write_text("fetch('/api/board/state');fetch('/api/board/ghost');\n", encoding="utf-8")
    if not board_page_errors(bh, bp, bd, ba):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（未声明路由）")
    bh.write_text("fetch('/api/board/state');fetch('/api/state');\n", encoding="utf-8")
    if not board_page_errors(bh, bp, bd, ba):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（越界 host 路由）")


def self_test():
    with tempfile.TemporaryDirectory() as td:
        base = pathlib.Path(td)
        _selftest_assets(base)
        _selftest_text(base)
    print("PASS  panel-frontend 自检（正例 + 漂移/排序/空源/提示对表/板载页对表负例）")


def main():
    ap = argparse.ArgumentParser(description="面板前端确定性构建门")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        self_test()
        return
    if args.write:
        OUT.write_text(build(SRC_DIR), encoding="utf-8")
        OUT_CSS.write_text(build_css(SRC_DIR), encoding="utf-8")
        print(f"WROTE {OUT.relative_to(ROOT)} / {OUT_CSS.relative_to(ROOT)}")
        return
    errs = (
        check(SRC_DIR, OUT, OUT_CSS)
        + csp_static_errors(INDEX_HTML)
        + token_hint_errors(SERVER_RS, INDEX_HTML)
        + board_page_errors(BOARD_HTML, BOARD_PAGE_RS, BOARD_HTTPD_RS, HOST_AUTH_RS)
    )
    if errs:
        for e in errs:
            print(f"::error title=panel-frontend::{e}", file=sys.stderr)
        raise SystemExit(1)
    n = len(list(SRC_DIR.glob("*.js")))
    nc = len(list(SRC_DIR.glob("*.css")))
    print(f"PASS  面板前端确定性构建：{n} 脚本 + {nc} 样式重生成 == www/app.js + www/app.css")
    print("PASS  CSP 静态面：首页无内联 style/script/on* 事件，外链 /app.css + /app.js")
    print("PASS  首用提示对表：login-token placeholder == RR3_PANEL_TOKEN_FILE_DEFAULT")
    print("PASS  板载页对表：web/index.html ↔ RR3_BOARD_ROUTES 双向等值 + 共享令牌头")


if __name__ == "__main__":
    main()
