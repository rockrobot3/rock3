# SPDX-License-Identifier: Apache-2.0
"""判据件 CLI 入口骨架（批981，消 read_face/stub_scan 同构 main）。

self-test 分发 / 自检判定环（批985）/ 仓根定位 / 扫面打空 fail-closed /
hits 逐条点名与 PASS 行是**机制**（本件单点）；门号、判据名、修法文案是各
判据件的**策略载荷**（参数注入）。入口命令不变（`python3 ci/audit/<件>.py`），
GATE_STEPS 锚定不受影响。
"""

import pathlib
import subprocess
import sys


def repo_root():
    return subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True
    ).stdout.strip()


def run_scan_cases(scan_fn, cases, gate):
    """表驱动自检判定环（批985，消 read_face/stub_scan 同构环）。

    每例 `(名字, 源码, 期望命中数)`；`got = len(scan_fn(src))` 与期望判等，
    逐例 PASS/FAIL（门号进行首），全过回 0。只收真同构件——判定环形制
    各异的判据件不并（批983 复用边界裁定）。"""
    ok = True
    for name, src, want in cases:
        got = len(scan_fn(src))
        good = got == want
        ok = ok and good
        print(f"{'PASS' if good else 'FAIL'}  {gate} 自检：{name}（应 {want}，实得 {got}）")
    return 0 if ok else 1


def audit_cli(scan_root_fn, self_test_fn, empty_msg, line_fmt, ok_fmt):
    """可自定文案的判据件入口（批1090）：逐条原因含变量时走这里。

    [`audit_entry`] 只覆盖"命中即同一句修法"的形状；有的判据每条命中的原因
    不同（配置键点名到键、文件头点名到缺哪一项），文案须由调用方给。机制
    （自检分发 / 仓根定位 / 打空 fail-closed / 命中置 1）仍单点住本文件。
    """
    if "--self-test" in sys.argv[1:]:
        return self_test_fn()
    total, hits = scan_root_fn(repo_root())
    if not total:
        print(empty_msg, file=sys.stderr)
        return 1
    if hits:
        for hit in hits:
            print(line_fmt(hit), file=sys.stderr)
        return 1
    print(ok_fmt(total))
    return 0


def audit_entry(scan_root_fn, self_test_fn, gate, subject, fix_hint, detail):
    """判据件统一入口：<scan_root_fn>(root) -> (total, hits)。

    hits 为 (相对路径, 行号) 清单；打空扫面即红（门禁失效不放行）。"""
    if "--self-test" in sys.argv[1:]:
        return self_test_fn()
    root = repo_root()
    total, hits = scan_root_fn(root)
    if not total:
        print(f"FAIL  {gate} 扫面打空（生产源为零，门禁失效）", file=sys.stderr)
        return 1
    if hits:
        for rel, line in hits:
            print(f"FAIL  {gate} {subject} {rel}:{line}（{fix_hint}）", file=sys.stderr)
        return 1
    print(f"PASS  {gate} {subject} 0（{total} 份生产源，{detail}）")
    return 0


def plain_cli(check_root_fn, self_test_fn, ok_msg):
    """`check_root_fn(root) -> list[错误文案]` 形状判据件的统一入口（C3/D3 等）。"""
    if "--self-test" in sys.argv[1:]:
        return self_test_fn()
    errs = check_root_fn(pathlib.Path(repo_root()))
    if errs:
        for msg in errs:
            print("FAIL  " + msg)
        return 1
    print(ok_msg)
    return 0


def pipe_rows(root, ledger):
    """读 `<头> | <说明>` 台账（空行/注释跳过）→ (行清单, 错误列表)。"""
    p = root / ledger
    if not p.is_file():
        return [], [f"缺台账 {ledger}"]
    rows = []
    for i, raw in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        head, sep, why = line.partition("|")
        rows.append((i, head.strip(), why.strip(), sep))
    return rows, []


def expect_err(d, check_fn, needle, label):
    """自检反证：check_fn(d) 必须含 needle，否则打印失败并回 False。"""
    if any(needle in m for m in check_fn(d)):
        return True
    print(f"FAIL  self-test {label} 未拦住")
    return False
