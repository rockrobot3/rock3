#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""面板应答构造单点门（§0.15.13 设计审查 A4，2026-12-27 建门）。

判据：`rock3-modules/rr3-interact/src/adapters/panel/` 生产面（测试面按度量门
同口径裁除，`exec.rs` 是语义构造器唯一定义点）不得新增 `Rr3PanelReply::json(` /
`Rr3PanelReply::err(` 裸构造；存量逐文件逐 API 计数钉在
`ci/baseline/panel-reply-baseline.txt`，**只降不升**——新写一处即红，收紧后必须
同批下调基线（否则基线会放过回弹）。语义构造器（rr3_ok/rr3_bad_req/rr3_unauth/
rr3_forbid/rr3_conflict 等）统一在 `exec.rs` 收口，跨模块只能经它们出应答。

用法：panel_reply.py [--self-test]
"""

import collections
import os
import re
import sys

from metrics_scan import production_part, strip_code
from workspace_files import iter_files

PREFIX = "rock3-modules/rr3-interact/src/adapters/panel/"
EXEMPT = PREFIX + "exec.rs"
BASELINE = "ci/baseline/panel-reply-baseline.txt"
CALL = re.compile(r"Rr3PanelReply::(json|err)\s*\(")
LITERAL = re.compile(r"\bRr3PanelReply\s*\{\s*(?:status|reason|body|headers)\s*:")


def scan_text(rel, src):
    """单文件裸构造计数（{api: 次数}）；测试面/豁免单点/域外文件恒空。"""
    if not rel.startswith(PREFIX) or rel == EXEMPT:
        return {}
    if "/tests/" in rel or rel.endswith("tests.rs"):
        return {}
    body = production_part(strip_code(src))
    counts = collections.Counter(m.group(1) for m in CALL.finditer(body))
    lit = len(LITERAL.findall(body))
    if lit:
        counts["literal"] += lit
    return {api: n for api, n in counts.items() if n}


def load_baseline(path):
    base = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            n, rel, api = line.split()
            base[(rel, api)] = int(n)
    return base


def scan_root(root):
    cur = collections.Counter()
    for rel in iter_files(root, ("*.rs",)):
        if not rel.startswith(PREFIX) or rel == EXEMPT:
            continue
        path = os.path.join(root, rel)
        src = open(path, encoding="utf-8", errors="ignore").read()
        for api, n in scan_text(rel, src).items():
            cur[(rel, api)] += n
    return cur


def compare(cur, base):
    """返回 (FAIL 列表, 收紧列表)：新增/回弹必红，收紧也必须同批下调基线。"""
    bad, shrink = [], []
    for key in sorted(set(cur) | set(base)):
        rel, api = key
        now, pinned = cur.get(key, 0), base.get(key, 0)
        if now > pinned:
            bad.append(f"{rel}::{api} 现 {now} 处 > 基线 {pinned} 处（新增裸构造，改走 exec.rs 语义构造器）")
        elif now < pinned:
            shrink.append(f"{rel}::{api} 现 {now} 处 < 基线 {pinned} 处（已收紧，同批下调基线）")
    return bad, shrink


def self_test():
    cases = [
        ("生产面裸 json 必红", PREFIX + "exec/read.rs", "fn f() { Rr3PanelReply::json(200, \"OK\", v); }", 1),
        ("生产面裸 err 必红", PREFIX + "exec/proto.rs", "fn f() { Rr3PanelReply::err(404, \"Not Found\", \"x\"); }", 1),
        ("exec.rs 语义单点豁免", EXEMPT, "fn f() { Rr3PanelReply::err(500, \"x\", \"y\"); }", 0),
        ("cfg(test) 块放行", PREFIX + "exec/read.rs", "#[cfg(test)]\nmod tests { fn t() { Rr3PanelReply::json(200, \"OK\", v); } }", 0),
        ("注释放行", PREFIX + "exec/read.rs", "// Rr3PanelReply::json(200, \"OK\", v)\nfn f() {}\n", 0),
        ("结构体字面量绕过必红", PREFIX + "exec/read.rs",
         "fn f() { let _ = Rr3PanelReply { status: 200, reason: \"OK\", body: v, headers: vec![] }; }", 1),
        ("域外文件放行", "rock3-modules/rr3-interact/src/other.rs", "fn f() { Rr3PanelReply::json(200, \"OK\", v); }", 0),
    ]
    bad = []
    for name, rel, src, want in cases:
        got = sum(scan_text(rel, src).values())
        if got != want:
            bad.append(f"{name}: 期望 {want} 实得 {got}")
    base = {("a.rs", "json"): 1}
    if compare({("a.rs", "json"): 2}, base)[0] == []:
        bad.append("新增未红")
    if compare({("a.rs", "json"): 1}, base)[0] != []:
        bad.append("持平误红")
    if compare({("a.rs", "json"): 0}, base)[1] == []:
        bad.append("收紧未提示")
    if bad:
        for item in bad:
            print(f"FAIL  ⑨-af 自检 {item}", file=sys.stderr)
        return 1
    print(f"PASS  ⑨-af 自检 {len(cases) + 4} 例")
    return 0


def main():
    if "--self-test" in sys.argv:
        return self_test()
    root = "."
    cur = scan_root(root)
    base = load_baseline(os.path.join(root, BASELINE))
    bad, shrink = compare(cur, base)
    for item in shrink:
        print(f"FAIL  ⑨-af {item}", file=sys.stderr)
    for item in bad:
        print(f"FAIL  ⑨-af {item}", file=sys.stderr)
    if bad or shrink:
        return 1
    total = sum(cur.values())
    print(f"PASS  ⑨-af 面板应答构造单点（{total} 处存量白名单未增未减；语义构造器仅在 exec.rs）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
