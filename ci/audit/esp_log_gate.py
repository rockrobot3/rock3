#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""ESP 统一日志门（U25/T1-3）：facade 契约 + 裸打印白名单（仅启动兜底/观测行）。

1. facade：`src/log.rs` 必须走共享 `rr3_log_line`/`rr3_level_ok` 并写持久环；
2. 日志环：`src/log_ring.rs` 必须用共享槽编解码/有界环（无手写轮转副本）；
3. 裸打印白名单：仅允许
   - `src/log.rs` 的 `println!("{line}")`（facade 输出）
   - `src/boot/report.rs` 启动横幅/芯片/RAM/PSRAM 观测行（须含 RR3_BOOT_SURFACE）
   - `src/boot.rs` 的 RR3_BOOT_READY/FAIL/HALT 行
   其余 `.rs` 出现 print!/eprint! 一律红（逐条点名 file:line）。

用法：esp_log_gate.py [--root .] [--self-test]
"""

import argparse
import pathlib
import re
import tempfile

CRATE = "rock3-tools/firmware/esp32-periph-base"
FACADE = (
    "src/log.rs",
    ("rr3_log_line", "rr3_level_ok", "rr3_log_ring_add", 'println!("{line}")'),
)
RING = (
    "src/log_ring.rs",
    ("rr3_slot_put", "rr3_slot_get", "Rr3LogRing", "rr3_log_ring_add", "rr3_ring_lines"),
)
MARK_BOOT = ("RR3_BOOT_READY", "RR3_BOOT_FAIL", "RR3_BOOT_HALT")
PAT = re.compile(r"\b(?:println|eprintln|print|eprint)!\s*\(")


def _need(c, rel, toks, rule):
    p = c / rel
    if not p.is_file():
        return [f"{rule}: 缺 {rel}"]
    txt = p.read_text(encoding="utf-8", errors="ignore")
    return [f"{rule}: {rel} 缺 {tok}" for tok in toks if tok not in txt]


def _print_errs(c):
    errs = []
    for p in sorted((c / "src").rglob("*.rs")):
        rel = p.relative_to(c).as_posix()
        if rel in ("src/log.rs", "src/boot/report.rs"):
            continue
        lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
        for i, line in enumerate(lines, 1):
            if not PAT.search(line):
                continue
            if rel == "src/boot.rs" and any(m in line for m in MARK_BOOT):
                continue
            errs.append(f"{rel}:{i}: 裸打印不在白名单（改走 crate::log facade）")
    return errs


def _check(root):
    c = root / CRATE
    errs = _need(c, *FACADE, "facade契约") + _need(c, *RING, "日志环契约")
    rep = c / "src/boot/report.rs"
    if not rep.is_file() or "RR3_BOOT_SURFACE" not in rep.read_text(
        encoding="utf-8", errors="ignore"
    ):
        errs.append("白名单: src/boot/report.rs 缺 RR3_BOOT_SURFACE")
    return errs + _print_errs(c)


def _mk(d):
    c = d / CRATE
    (c / "src/boot").mkdir(parents=True, exist_ok=True)
    (c / "src/log.rs").write_text(
        "\n".join(FACADE[1]) + '\n', encoding="utf-8"
    )
    (c / "src/log_ring.rs").write_text(
        "\n".join(RING[1]) + "\n", encoding="utf-8"
    )
    (c / "src/boot/report.rs").write_text(
        "// RR3_BOOT_SURFACE\nprintln!(\"x\");\n", encoding="utf-8"
    )
    (c / "src/boot.rs").write_text(
        "println!(\"{RR3_BOOT_READY}\");\n", encoding="utf-8"
    )
    return c


def self_test():
    with tempfile.TemporaryDirectory() as td:
        d = pathlib.Path(td)
        c = _mk(d)
        if _check(d):
            print("FAIL  self-test 好例误报", _check(d))
            return 1
        (c / "src/runtime.rs").write_text('println!("[x] leaked");\n', encoding="utf-8")
        e = _check(d)
        if not any("runtime.rs" in x for x in e):
            print("FAIL  self-test 裸打印未拦住", e)
            return 1
        (c / "src/log.rs").write_text("// empty\n", encoding="utf-8")
        e = _check(d)
        if not any("缺 rr3_log_line" in x for x in e):
            print("FAIL  self-test facade 缺失未拦住", e)
            return 1
    print("PASS  self-test 好例零误报 + 裸打印/facade 缺失必红")
    return 0


def main():
    ap = argparse.ArgumentParser(description="ESP 统一日志门")
    ap.add_argument("--root", default=".")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    errs = _check(pathlib.Path(args.root))
    if errs:
        for e in errs:
            print("FAIL  " + e)
        return 1
    print("PASS  esp_log_gate: facade 契约/持久环/裸打印白名单通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
