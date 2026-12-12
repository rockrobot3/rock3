#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""生产面桩标记门（批960，check.sh ⑨-ab）：生产源禁 todo!/unimplemented!。

判据：工程纪律"严禁桩函数、桩实现"的静态面执法——这两个宏是 Rust 的
语言级桩原语（编译能过/测试能跳过，桩却进了制品）。TODO/FIXME/XXX 注释
约定**由 ⑪ 待办账执法**（批706：allow_ledger 逐项登记，独立词匹配防
占位符误伤）——批960 首版把 FIXME 说成"不在门"是错读，批965 订正。
生产源集与 metrics 同源（测试面按路径裁除，`#[cfg(test)]` 块与字符串
字面量同归一化剥除：文案里提到 todo! 不算命中，夹具里的 todo! 不算
生产面）。

用法：stub_scan.py [--self-test]
"""

import os
import re
import subprocess
import sys

from metrics_core import TEST_ONLY_FILES, _src_of
from metrics_scan import production_part, strip_code
from workspace_files import iter_files

STUB = re.compile(r"\btodo!\s*\(|\bunimplemented!\s*\(")


def excluded(rel):
    """测试面与生成物路径（与 metrics measure 同一排除口径）。"""
    base = os.path.basename(rel)
    return (
        "/tests/" in rel
        or rel.startswith("tests/")
        or base == "tests.rs"
        or base in TEST_ONLY_FILES
        or "/testdata/" in rel
        or "/target/" in rel
        or "/build/" in rel
    )


def scan_src(src):
    """生产面桩标记行号列表（注释/字符串已剥，cfg(test) 块已摘）。"""
    body = production_part(strip_code(src))
    return sorted(
        body.count("\n", 0, m.start()) + 1 for m in STUB.finditer(body)
    )


def scoped_files(root):
    return [f for f in iter_files(root, ("*.rs",)) if not excluded(f)]


def scan_root(root):
    """返回 (生产源份数, [(相对路径, 行号)])。"""
    files = scoped_files(root)
    hits = []
    for rel in files:
        src = _src_of(root, rel)
        if src is None:
            continue
        hits.extend((rel, line) for line in scan_src(src))
    return len([f for f in files if _src_of(root, f) is not None]), hits


def self_test():
    """自检五例：两桩宏命中必红；注释/字符串/cfg(test) 不误报。"""
    cases = [
        ("todo! 命中", "fn f() -> u8 { todo!(\"x\") }", 1),
        ("unimplemented! 命中", "fn g() -> u8 { unimplemented!() }", 1),
        ("注释放行", "// TODO 后续补\n// FIXME 待办\nfn f() {}\n", 0),
        ("字符串放行", 'const S: &str = "FIXME todo!";\nfn f() {}\n', 0),
        (
            "cfg(test) 块放行",
            "fn f() {}\n#[cfg(test)]\nmod tests { #[test] fn t() { todo!() } }",
            0,
        ),
    ]
    ok = True
    for name, src, want in cases:
        got = len(scan_src(src))
        good = got == want
        ok = ok and good
        print(f"{'PASS' if good else 'FAIL'}  ⑨-ab 自检：{name}（应 {want}，实得 {got}）")
    return 0 if ok else 1


def main():
    if "--self-test" in sys.argv[1:]:
        return self_test()
    root = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True
    ).stdout.strip()
    total, hits = scan_root(root)
    if not total:
        print("FAIL  ⑨-ab 扫面打空（生产源为零，门禁失效）", file=sys.stderr)
        return 1
    if hits:
        for rel, line in hits:
            print(
                f"FAIL  ⑨-ab 生产面桩标记 {rel}:{line}"
                "（严禁桩实现：落成真实现或删除调用面；测试面请放 tests/ 或 cfg(test) 块）",
                file=sys.stderr,
            )
        return 1
    print(f"PASS  ⑨-ab 生产面桩标记 0（{total} 份生产源，todo!/unimplemented! 零命中）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
