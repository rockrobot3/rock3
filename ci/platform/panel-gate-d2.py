#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""门 d v2 面板覆盖 2.0（S36/P-03）：以 catalog 为分母，逐条核对五面闭环——
后端路由（由 ⑬h 逐条等集合）、前端渲染入口、自动化测试证据、写/动作确认与
回读/审计声明、危险级约束；未渲染/无测试的条目必须有带理由的在册豁免，豁免
过期（已恢复覆盖）即红。自带正例 + 9 负例自检。

用法：
  python3 ci/platform/panel-gate-d2.py
  python3 ci/platform/panel-gate-d2.py --self-test
退出码：0 = 全过；1 = 任一判据失败。
"""

import argparse
import pathlib
import sys
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[2]
CATALOG = ROOT / "rock3-contracts" / "capability" / "panel-catalog.toml"
WWW = ROOT / "rock3-modules" / "rr3-interact" / "src" / "adapters" / "panel" / "www"
HOST_TESTS = (
    ROOT
    / "rock3-modules"
    / "rr3-interact"
    / "src"
    / "adapters"
    / "panel"
    / "server"
    / "tests"
)
BOARD_SRC = (
    ROOT / "rock3-tools" / "firmware" / "esp32-periph-base" / "src" / "httpd.rs"
)
BOARD_DIR = BOARD_SRC.parent

# 板载页对齐（S36-5）未开工前，板侧 7 条路由只在后端/测试在册、板页未渲染；
# 豁免逐条写理由，S36-5 落地后必须删表（过期豁免会判红）。
RENDER_ALLOW = {
    "board.sys.health": "S36-5 板载面板对齐未开工：板页当前仅渲染 state/wifi/reboot",
    "board.sys.bindings": "S36-5 板载面板对齐未开工：板页当前仅渲染 state/wifi/reboot",
    "board.act.oled": "S36-5 板载面板对齐未开工：板页当前仅渲染 state/wifi/reboot",
    "board.act.play": "S36-5 板载面板对齐未开工：板页当前仅渲染 state/wifi/reboot",
    "board.cfg.cloud": "S36-5 板载面板对齐未开工：板页当前仅渲染 state/wifi/reboot",
    "board.act.say": "S36-5 板载面板对齐未开工：板页当前仅渲染 state/wifi/reboot",
    "board.act.dialog": "S36-5 板载面板对齐未开工：板页当前仅渲染 state/wifi/reboot",
}
TEST_ALLOW = {}


def die(msg):
    print(f"::error title=panel-gate-d2::{msg}", file=sys.stderr)
    raise SystemExit(1)


def board_page_text(text):
    start = text.find("const RR3_BOARD_INDEX_HTML")
    if start < 0:
        die("板侧源码缺 RR3_BOARD_INDEX_HTML 常量")
    end = text.find('"#;', start)
    if end < 0:
        die("板侧 RR3_BOARD_INDEX_HTML 常量未闭合")
    return text[start:end]


def board_tests_text(base):
    parts = []
    for p in sorted(base.rglob("*.rs")):
        text = p.read_text(encoding="utf-8")
        if "#[test]" in text or "#[cfg(test)]" in text:
            parts.append(text)
    return "\n".join(parts)


def load_faces():
    www_text = "\n".join(
        p.read_text(encoding="utf-8")
        for p in (WWW / "index.html", WWW / "app.js")
    )
    tests_text = "\n".join(
        p.read_text(encoding="utf-8") for p in sorted(HOST_TESTS.rglob("*.rs"))
    )
    board_text = BOARD_SRC.read_text(encoding="utf-8")
    return {
        "host_render": www_text,
        "host_test": tests_text,
        "board_render": board_page_text(board_text),
        "board_test": board_tests_text(BOARD_DIR),
    }


def confirm_errors(e, write):
    if write and e.get("confirm") != "required":
        return [f"{e.get('id')} 写/动作未声明确认"]
    if not write and e.get("confirm") != "none":
        return [f"{e.get('id')} 非写/动作不得要求确认"]
    return []


def verify_errors(e, write):
    verify = e.get("verify", "")
    if write and not verify:
        return [f"{e.get('id')} 写/动作缺回读路径"]
    if not write and verify:
        return [f"{e.get('id')} 非写/动作不得声明回读"]
    return []


def audit_errors(e, need):
    audit = e.get("audit", "")
    if need and not audit:
        return [f"{e.get('id')} 写/动作/登录缺审计事件"]
    if not need and audit:
        return [f"{e.get('id')} 非写/动作不得声明审计"]
    return []


def loop_errors(e):
    write = e.get("kind") in {"write", "action"}
    need_audit = write or (e.get("kind") == "auth" and e.get("method") == "POST")
    errs = confirm_errors(e, write) + verify_errors(e, write) + audit_errors(e, need_audit)
    if e.get("danger") == "high" and not write:
        errs.append(f"{e.get('id')} 非写/动作不得标 high 危险级")
    return errs


def face_errors(e, faces, render_allow, test_allow):
    carrier = e.get("carrier")
    eid = e.get("id")
    path = e.get("path", "")
    errs = []
    render = faces.get(f"{carrier}_render", "")
    if path in render:
        if eid in render_allow:
            errs.append(f"{eid} 渲染豁免已过期（已渲染，删豁免）")
    elif eid not in render_allow:
        errs.append(f"{eid} 前端未渲染 {path}（缺豁免理由即红）")
    test = faces.get(f"{carrier}_test", "")
    if path in test:
        if eid in test_allow:
            errs.append(f"{eid} 测试豁免已过期（已有测试，删豁免）")
    elif eid not in test_allow:
        errs.append(f"{eid} 无自动化测试证据 {path}")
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
        errs += loop_errors(e)
        errs += face_errors(e, faces, render_allow, test_allow)
    for key in ("render_allow", "test_allow"):
        allow = render_allow if key == "render_allow" else test_allow
        for eid in allow:
            if eid not in seen:
                errs.append(f"{key} 条目不在 catalog: {eid}")
    return errs, counts


def entry(**kw):
    base = {
        "id": "host.a",
        "carrier": "host",
        "method": "GET",
        "path": "/api/a",
        "kind": "read",
        "danger": "low",
        "confirm": "none",
        "verify": "",
        "audit": "",
    }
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
    faces = {
        "host_render": "/api/a /api/w",
        "host_test": "/api/a /api/w",
        "board_render": "/api/board/b",
        "board_test": "/api/board/b",
    }
    if check_doc(good, faces, {}, {})[0]:
        die(f"自检正例被拒: {check_doc(good, faces, {}, {})[0]}")
    cases = [
        ("前端未渲染", faces | {"host_render": "/api/a"}),
        ("无测试证据", faces | {"host_test": "/api/a"}),
        ("板侧未渲染", faces | {"board_render": ""}),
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
    if not check_doc(good, faces, {"host.a": "理由"}, {})[0]:
        die("自检负例未拒绝: 过期渲染豁免")
    if check_doc(good, faces | {"host_render": "/api/w"}, {"host.a": "理由"}, {})[0]:
        die("自检正例被拒: 在册渲染豁免")
    if not check_doc(good, faces, {"host.ghost": "理由"}, {})[0]:
        die("自检负例未拒绝: 豁免条目不在 catalog")
    print("PASS  panel-gate-d2 自检（正例 + 10 负例）")


def main():
    ap = argparse.ArgumentParser(description="门 d v2 面板覆盖 2.0")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        self_test()
        return
    doc = tomllib.loads(CATALOG.read_text(encoding="utf-8"))
    errs, counts = check_doc(doc, load_faces(), RENDER_ALLOW, TEST_ALLOW)
    if errs:
        for e in errs:
            print(f"::error title=panel-gate-d2::{e}", file=sys.stderr)
        raise SystemExit(1)
    print(
        "PASS  门 d v2 面板覆盖：catalog {} 条（host {} + board {}）"
        " 前端渲染/测试证据逐条在册；写/动作 {} 条闭环声明完整"
        "（渲染豁免 {}、测试豁免 {}）".format(
            counts["host"] + counts["board"],
            counts["host"],
            counts["board"],
            counts["write"],
            counts["render_allow"],
            counts["test_allow"],
        )
    )


if __name__ == "__main__":
    main()
