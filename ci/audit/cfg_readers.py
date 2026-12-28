#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""配置键读者面门（批1089，check.sh ⑨-ac）：配置里的每个键都必须有读者。

判据：`rock3-modules/*/config.toml` 的每个键，要么被模块生产源按名取用
（字面量 `"<键名>"` 出现在非测试代码里），要么被装配槽 `src_key` 点中
（`atoms/*/assemble.toml`）。两者皆无 = **声明未生效**：配置里摆着一个
"看起来能调"的旋钮，改了没反应，卡住时也查不出来。

为什么需要：本仓真实缺陷——`rr3-brain/config.toml` 的 `[rr3-brain] log_level`
自 0.0.5 起无任何读者（同批 rr3-power 的同名键已按"被读或删除，选删除"删除，
brain 这行漏了）。这条纪律此前只有人工复核，没有机器门。

读者面口径与既有门同源：测试面按路径（`tests.rs` / `/tests/`）与 `#[cfg(test)]`
块裁除——夹具里提到键名不算读者（否则死键会靠测试自证存活）。

用法：cfg_readers.py [--self-test]
"""

import re
import sys
import tempfile
from pathlib import Path

TEST_ATTR = re.compile(r"#\[cfg\(test\)\]")
SECT = re.compile(r"^\[([^\[\]]+)\]$")
KEY = re.compile(r"^([A-Za-z0-9_-]+)\s*=")
LIT = re.compile(r'"((?:[^"\\]|\\.)*)"')


def _skip_line_comment(src, j):
    nl = src.find("\n", j)
    return len(src) if nl < 0 else nl + 1


def _skip_raw_string(src, j):
    k = j + 1
    hashes = 0
    while k < len(src) and src[k] == "#":
        hashes += 1
        k += 1
    if k >= len(src) or src[k] != '"':
        return None
    end = src.find('"' + "#" * hashes, k + 1)
    return len(src) if end < 0 else end + 1 + hashes


def _skip_quoted(src, j):
    k = j + 1
    while k < len(src):
        if src[k] == "\\":
            k += 2
            continue
        if src[k] == '"':
            return k + 1
        k += 1
    return len(src)


def _skip_str_or_comment(src, j):
    """若 `j` 位于字符串/注释起点，返回跳过后的下标；否则 None。

    括号配对须忽略字面量与注释内的花括号，否则测试块里的 JSON 样本会
    让裁除边界错位，把测试字面量漏进生产读者面（或反向误裁生产代码）。
    """
    n = len(src)
    if src[j] == "/" and j + 1 < n and src[j + 1] == "/":
        return _skip_line_comment(src, j)
    if src[j] == "r" and j + 1 < n and src[j + 1] in '#"':
        return _skip_raw_string(src, j)
    if src[j] == '"':
        return _skip_quoted(src, j)
    return None


def strip_tests(src):
    """摘掉 `#[cfg(test)]` 门控项（块或单项）——读者面只认生产代码。

    括号配对不解析字符串：多摘/少摘的后果是"键被判无读者"或"误认读者"，
    两侧都由自检夹具与真仓零误报兜住；本件只做读者存在性，不做度量。
    """
    out, pos = [], 0
    while True:
        m = TEST_ATTR.search(src, pos)
        if not m:
            out.append(src[pos:])
            return "".join(out)
        out.append(src[pos : m.start()])
        j = m.end()
        while j < len(src) and src[j] not in "{;":
            j += 1
        if j >= len(src):
            return "".join(out)
        if src[j] == ";":
            pos = j + 1
            continue
        depth = 0
        while j < len(src):
            nxt = _skip_str_or_comment(src, j)
            if nxt is not None:
                j = nxt
                continue
            if src[j] == "{":
                depth += 1
            elif src[j] == "}":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        pos = min(j + 1, len(src))


def cfg_keys(text):
    """[(点路径, 行号)]——`[段]` 头 + `key =` 行；注释与空行跳过。

    行号是 `config.toml` 里的真行号：点名要能直接跳到出错那行。
    """
    sect, out = "", []
    for i, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        m = SECT.match(s)
        if m:
            sect = m.group(1).strip()
            continue
        k = KEY.match(s)
        if k and sect:
            out.append((f"{sect}.{k.group(1)}", i))
    return out


def mod_readers(root, mod):
    """模块读者集（生产源字面量 ∪ 装配槽 src_key 末段）。"""
    mod_dir = Path(root) / "rock3-modules" / mod
    src = []
    for p in sorted(mod_dir.joinpath("src").rglob("*.rs")):
        rel = p.relative_to(mod_dir).as_posix()
        if rel.endswith("tests.rs") or "/tests/" in rel:
            continue
        src.append(strip_tests(p.read_text(encoding="utf-8")))
    lits = set(LIT.findall("\n".join(src)))
    slots = set()
    for asm in sorted(mod_dir.glob("atoms/*/assemble.toml")):
        for m in re.finditer(r'src_key\s*=\s*"([^"]+)"', asm.read_text(encoding="utf-8")):
            slots.add(m.group(1).split(".")[-1])
    return lits, slots


def scan_root(root):
    """返回 (config.toml 份数, [(相对路径, 行号, 点路径)])。"""
    cfgs = sorted((Path(root) / "rock3-modules").glob("*/config.toml"))
    hits = []
    for cfg in cfgs:
        lits, slots = mod_readers(root, cfg.parent.name)
        for key, line in cfg_keys(cfg.read_text(encoding="utf-8")):
            if key.rsplit(".", 1)[-1] in lits or key.rsplit(".", 1)[-1] in slots:
                continue
            hits.append((cfg.relative_to(root).as_posix(), line, key))
    return len(cfgs), hits


def _write_case(base, text, src):
    mod = base / "rock3-modules" / "demo"
    mod.joinpath("src").mkdir(parents=True)
    (mod / "config.toml").write_text(text, encoding="utf-8")
    (mod / "src" / "boot.rs").write_text(src, encoding="utf-8")


def self_test():
    """四例：生产读者放行 / 仅夹具读者必红 / 装配槽引用放行 / 键行号点名。"""
    cases = [
        ("生产字面量读者", '[rr3-demo.s]\nperiod_ms = 5\n', 'let v = s.get("period_ms");', 0),
        ("仅 cfg(test) 读者必红",
         '[rr3-demo.s]\ndead_ms = 5\n',
         'fn f() {}\n#[cfg(test)]\nmod tests { #[test] fn t() { s.get("dead_ms"); } }',
         1),
        ("装配槽引用放行",
         '[rr3-demo.s]\nlow_mv = 3300\n',
         'fn f() {}\n',
         0),
    ]
    ok = True
    for name, text, src, want in cases:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            _write_case(base, text, src)
            if name == "装配槽引用放行":
                atoms = base / "rock3-modules" / "demo" / "atoms" / "x"
                atoms.mkdir(parents=True)
                atoms.joinpath("assemble.toml").write_text(
                    '[assemble]\nops = [{ slot = "low_mv", src_key = "rr3-demo.s.low_mv" }]\n',
                    encoding="utf-8",
                )
            total, hits = scan_root(base)
            got = len(hits)
            good = total == 1 and got == want
            ok = ok and good
            print(f"{'PASS' if good else 'FAIL'}  ⑨-ac 自检：{name}（应 {want}，实得 {got}）")
    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        _write_case(base, "[rr3-demo.s]\nghost_ms = 5\n", "fn f() {}\n")
        _, hits = scan_root(base)
        good = bool(hits) and hits[0][1] == 2 and "ghost_ms" in hits[0][2]
        ok = ok and good
        print(f"{'PASS' if good else 'FAIL'}  ⑨-ac 自检：键行号与点路径点名（实得 {hits}）")
    return 0 if ok else 1


def main():
    from gate_entry import audit_cli

    return audit_cli(
        scan_root,
        self_test,
        "FAIL  ⑨-ac 扫面打空（未找到 rock3-modules/*/config.toml，门禁失效）",
        lambda h: (
            f"FAIL  ⑨-ac 配置键无读者（声明未生效） {h[0]}:{h[1]} key={h[2]}"
            "（生产源不按名取用、装配槽未点中——被读或删除，选删除）"
        ),
        lambda n: f"PASS  ⑨-ac 配置键读者面 0（{n} 份 config.toml，每个键都有生产读者或装配槽）",
    )


if __name__ == "__main__":
    sys.exit(main())
