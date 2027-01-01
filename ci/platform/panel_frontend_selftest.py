# SPDX-License-Identifier: Apache-2.0
"""面板前端确定性构建门的自检夹具（由 panel-frontend-build.py --self-test 调用）。"""

import pathlib
import tempfile


def _selftest_assets(m, base):
    shared, src = base / "shared", base / "src"
    shared.mkdir()
    src.mkdir()
    (shared / "00-ui.js").write_text("const u = 1;\n", encoding="utf-8")
    (shared / "00-style.css").write_text("body { margin:0; }\n", encoding="utf-8")
    (src / "20-b.js").write_text("const b = 1;\n", encoding="utf-8")
    (src / "10-a.js").write_text("const a = 1;\n", encoding="utf-8")
    out, out_css = base / "app.js", base / "app.css"
    out.write_text(m.build_js([shared, src]), encoding="utf-8")
    out_css.write_text(m.build_css([shared, src]), encoding="utf-8")
    if m.drift_errs("自检", m.build_js([shared, src]), out):
        raise SystemExit("::error title=panel-frontend::自检正例被拒")
    out.write_text(out.read_text(encoding="utf-8") + "// drift\n", encoding="utf-8")
    if not m.drift_errs("自检", m.build_js([shared, src]), out):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（漂移）")
    out_css.write_text(m.build_css([shared, src]) + "/* drift */\n", encoding="utf-8")
    if not m.drift_errs("自检", m.build_css([shared, src]), out_css):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（样式漂移）")
    ih = base / "idx.html"
    ih.write_text('<link rel="stylesheet" href="/app.css"><script src="/app.js"></script>\n', encoding="utf-8")
    if m.csp_static_errors(ih):
        raise SystemExit("::error title=panel-frontend::自检正例被拒（CSP 静态）")
    ih.write_text('<style>a{}</style><script src="/app.js"></script>\n', encoding="utf-8")
    if not m.csp_static_errors(ih):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（内联 style）")
    if m.board_budget_errors("a" * 1000, "", ""):
        raise SystemExit("::error title=panel-frontend::自检正例被拒（预算）")
    if not m.board_budget_errors(m._noise(30000), m._noise(30000), m._noise(30000)):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（超预算）")
    (src / "10-a.js").unlink()
    (src / "20-b.js").unlink()
    try:
        m.build_js([src])
    except SystemExit:
        pass
    else:
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（空源）")
    (shared / "00-style.css").unlink()
    try:
        m.build_css([src])
    except SystemExit:
        pass
    else:
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（空样式源）")


def _selftest_text(m, base):
    srv, idx = base / "server.rs", base / "index.html"
    srv.write_text('pub const RR3_PANEL_TOKEN_FILE_DEFAULT: &str = "/etc/x/tok";\n', encoding="utf-8")
    idx.write_text('<input id="login-token" placeholder="输入面板令牌（/etc/x/tok）">\n', encoding="utf-8")
    if m.token_hint_errors(srv, idx):
        raise SystemExit("::error title=panel-frontend::自检正例被拒（提示对表）")
    idx.write_text('<input id="login-token" placeholder="输入面板令牌（/etc/y/tok）">\n', encoding="utf-8")
    if not m.token_hint_errors(srv, idx):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（提示漂移）")
    srv.write_text("// 无常量\n", encoding="utf-8")
    if not m.token_hint_errors(srv, idx):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（常量缺位）")
    idx.write_text('<section id="tab-overview"><h2>设备概览</h2><input id="v" placeholder="音量（%）"></section>\n<section id="tab-debug"><h2>GET /api/x ctl.x</h2></section>\n', encoding="utf-8")
    if m.operator_copy_errors(idx):
        raise SystemExit("::error title=panel-frontend::自检正例被拒（操作员文案）")
    idx.write_text('<section id="tab-overview"><h2>GET /api/overview</h2></section>\n', encoding="utf-8")
    if not m.operator_copy_errors(idx):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（操作员文案内部术语）")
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
    if m.board_page_errors(bh, bj, bp, bd, ba):
        raise SystemExit("::error title=panel-frontend::自检正例被拒（板载页对表）")
    bj.write_text("fetch('/api/board/state');fetch('/api/board/ghost');\n", encoding="utf-8")
    if not m.board_page_errors(bh, bj, bp, bd, ba):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（未声明路由）")
    bj.write_text("fetch('/api/board/state');fetch('/api/state');\n", encoding="utf-8")
    if not m.board_page_errors(bh, bj, bp, bd, ba):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（越界 host 路由）")
    bj.write_text("fetch('/api/board/state');setInterval(st,3000);\n", encoding="utf-8")
    if not m.board_page_errors(bh, bj, bp, bd, ba):
        raise SystemExit("::error title=panel-frontend::自检负例未拒绝（永久轮询）")


def run(m):
    with tempfile.TemporaryDirectory() as td:
        base = pathlib.Path(td)
        _selftest_assets(m, base)
        _selftest_text(m, base)
    print("PASS  panel-frontend 自检（正例 + 漂移/排序/空源/预算/提示对表/操作员文案/板载页对表负例）")
