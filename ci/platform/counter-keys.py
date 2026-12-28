#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""计数键契约门（R6-b，N-49）。

判据：
1. chain-contract `[counters].keys` 非空、无重复、键名合法；
2. rr-dialog-mech 生成物含每个 `CNT_*` 常量与等长 `COUNTER_KEYS`（防漂移）；
3. 生产 Rust 中 `counter_bump("字面量")` 必须登记在契约；brain 禁止字面量，
   必须用生成常量 `rr_dialog_mech::CNT_*`；
4. ESP 上报态 JSON 用生成常量输出 rounds_replied/rounds_audible/mech_cancel/
   mech_timeout/barge_in_detected，键名与 host 对齐；
5. 面板/健康聚合源不得按平台名分叉（esp32/classic 等）。

用法：counter-keys.py [--root .] [--self-test]
"""

import argparse
import pathlib
import re
import sys
import tempfile
import tomllib

CONTRACT = "rock3-contracts/capability/chain-contract.toml"
GEN = "rock3-base/runtime/mechanisms/rr-dialog-mech/src/generated.rs"
ESP_HTTP = "rock3-tools/firmware/esp32-periph-base/src/httpd.rs"
ESP_KEYS = ("ROUNDS_REPLIED", "ROUNDS_AUDIBLE", "MECH_CANCEL", "MECH_TIMEOUT", "BARGE_IN_DETECTED")
SCAN_ROOTS = ("rock3-base", "rock3-modules", "rock3-tools")
PANEL_ROOTS = (
    "rock3-modules/rr3-interact/src/adapters/panel/www/src",
    "rock3-modules/rr3-interact/src/adapters/panel/exec",
)
LIT_RE = re.compile(r'counter_bump\("([a-z0-9_]+)"')
TEST_PARTS = ("/tests/", "/tests.rs", "/tests_session.rs", "/test/")


def _keys(root):
    doc = tomllib.loads((root / CONTRACT).read_text(encoding="utf-8"))
    keys = doc.get("counters", {}).get("keys", [])
    errs = []
    if not keys:
        errs.append("[counters].keys 为空")
    if len(keys) != len(set(keys)):
        errs.append("[counters].keys 有重复")
    for k in keys:
        if not re.fullmatch(r"[a-z0-9_]+", k):
            errs.append(f"非法键名: {k!r}")
    return keys, errs


def _gen_errs(root, keys):
    text = (root / GEN).read_text(encoding="utf-8")
    errs = []
    for k in keys:
        needle = f'pub const CNT_{k.upper()}: &str = "{k}";'
        if needle not in text:
            errs.append(f"生成物缺常量 CNT_{k.upper()}（先重跑 rr3-codegen）")
    if f"pub const COUNTER_KEYS: [&str; {len(keys)}]" not in text:
        errs.append("生成物 COUNTER_KEYS 长度与契约不一致（先重跑 rr3-codegen）")
    return errs


def _prod(src):
    src = src.split("#[cfg(test)]", 1)[0]
    out, skip, depth, opened = [], False, 0, False
    for line in src.splitlines():
        if not skip and line.strip() in ("#[test]", "#[test]"):
            skip, depth, opened = True, 0, False
            continue
        if skip:
            depth += line.count("{") - line.count("}")
            opened = opened or "{" in line
            if opened and depth <= 0:
                skip = False
            continue
        out.append(line)
    return "\n".join(out)


def _scan_rs(root, keys):
    errs = []
    allowed = set(keys)
    for base in SCAN_ROOTS:
        for f in sorted((root / base).rglob("*.rs")):
            rel = f.relative_to(root).as_posix()
            if any(p in rel for p in TEST_PARTS):
                continue
            src = _prod(f.read_text(encoding="utf-8", errors="ignore"))
            for key in LIT_RE.findall(src):
                if key not in allowed:
                    errs.append(f"{rel}: 计数键 {key!r} 未登记在 chain-contract")
                if "rr3-brain/src/app/dispatch" in rel:
                    errs.append(f"{rel}: brain 计数键 {key!r} 仍为字面量（用 CNT_*）")
    return errs


def _esp_errs(root, keys):
    errs = []
    src = (root / ESP_HTTP).read_text(encoding="utf-8")
    for suffix in ESP_KEYS:
        if f"CNT_{suffix}" not in src:
            errs.append(f"ESP 上报缺生成键 CNT_{suffix}")
        if suffix.lower() not in keys:
            errs.append(f"契约缺 ESP 对齐键 {suffix.lower()}")
    return errs


def _panel_errs(root):
    errs = []
    for rel in PANEL_ROOTS:
        base = root / rel
        if not base.exists():
            continue
        for f in base.rglob("*"):
            if f.suffix not in (".js", ".rs"):
                continue
            text = f.read_text(encoding="utf-8", errors="ignore").lower()
            if "esp32" in text or "classic" in text:
                errs.append(f"{f.relative_to(root).as_posix()}: 面板聚合不得按平台名分叉")
    return errs


def scan_root(root):
    root = pathlib.Path(root)
    keys, errs = _keys(root)
    errs += _gen_errs(root, keys)
    errs += _scan_rs(root, keys)
    errs += _esp_errs(root, keys)
    errs += _panel_errs(root)
    return keys, errs


def _case(base, mutate=None):
    files = {
        CONTRACT: '[counters]\nkeys = ["tts_fail", "rounds_replied", "rounds_audible", "mech_cancel", "mech_timeout", "barge_in_detected"]\n',
        GEN: 'pub const CNT_TTS_FAIL: &str = "tts_fail";\n'
             'pub const CNT_ROUNDS_REPLIED: &str = "rounds_replied";\n'
             'pub const CNT_ROUNDS_AUDIBLE: &str = "rounds_audible";\n'
             'pub const CNT_MECH_CANCEL: &str = "mech_cancel";\n'
             'pub const CNT_MECH_TIMEOUT: &str = "mech_timeout";\n'
             'pub const CNT_BARGE_IN_DETECTED: &str = "barge_in_detected";\n'
             'pub const COUNTER_KEYS: [&str; 6] = [];\n',
        ESP_HTTP: "CNT_ROUNDS_REPLIED CNT_ROUNDS_AUDIBLE CNT_MECH_CANCEL CNT_MECH_TIMEOUT CNT_BARGE_IN_DETECTED\n",
        "rock3-base/src/a.rs": 'fn a(){ bus.counter_bump("tts_fail", 1); }\n',
        "rock3-modules/rr3-brain/src/app/dispatch/a.rs": 'fn a(){ bus.counter_bump(rr_dialog_mech::CNT_TTS_FAIL, 1); }\n',
    }
    for rel, text in files.items():
        p = base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    if mutate:
        mutate(base)


def _bad_key(base):
    (base / "rock3-base/src/a.rs").write_text('fn a(){ bus.counter_bump("ghost", 1); }\n', encoding="utf-8")


def _bad_lit(base):
    (base / "rock3-modules/rr3-brain/src/app/dispatch/a.rs").write_text(
        'fn a(){ bus.counter_bump("tts_fail", 1); }\n', encoding="utf-8")


def _bad_esp(base):
    (base / ESP_HTTP).write_text("nothing\n", encoding="utf-8")


def _bad_panel(base):
    p = base / "rock3-modules/rr3-interact/src/adapters/panel/www/src/a.js"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("if (platform === 'esp32') {}\n", encoding="utf-8")


def self_test():
    items = [
        ("正例", None, 0),
        ("表外键必红", _bad_key, 1),
        ("brain 字面量必红", _bad_lit, 1),
        ("ESP 缺对齐键必红", _bad_esp, 1),
        ("面板平台分叉必红", _bad_panel, 1),
    ]
    fails = 0
    for label, fn, exp in items:
        with tempfile.TemporaryDirectory() as td:
            _case(pathlib.Path(td), fn)
            _, errs = scan_root(td)
            got = 1 if errs else 0
            if got != exp:
                fails += 1
            print(f"{'PASS' if got == exp else 'FAIL'}  counter-keys 自检：{label}（errs={errs[:1]}）")
    return 1 if fails else 0


def main():
    ap = argparse.ArgumentParser(description="计数键契约门（R6-b）")
    ap.add_argument("--root", default=".")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    if self_test():
        return 1
    keys, errs = scan_root(pathlib.Path(args.root).resolve())
    for e in errs:
        print("FAIL  counter-keys: " + e)
    if errs:
        return 1
    print(f"PASS  counter-keys: {len(keys)} 键契约/生成/brain 常量/ESP 对齐/面板通用通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
