#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""豁免账（批699/700 立、批706 扩 todo、质量项3 扩 clippy，门 ⑪）：
`#[allow(dead_code)]`、`#[allow(unused_imports)]`、`#[allow(clippy::…)]` 与源码里的
待办标记必须逐项有理由与解除条件。

为什么要一条门：这两种 allow 是唯一能把"没人用"合法化的写法，一旦随手加上，
编译器再也帮不了读者判断"这是骨架、是共享件、还是忘了删"。批688 的人工审计
结论（12 处全保留）没有机器载体，下一个人再加一处不会有任何提示。
批706 把同一条思路用在待办面：全仓源码"无待办标记"的正向结论此前只存在于
会话记忆里，现在由扫面兜底——新增标记必须同批入账（给理由与解除条件）或删掉。

口径：
- allow 两类只记**无条件**豁免。`cfg_attr(not(...), allow(dead_code))` 是平台条件
  编译（非 unix 目标上字段不可达），不是死码，不进账。
- `todo` 类按**独立词**匹配 `TODO` / `FIXME` / `XXX`：`mktemp … XXXXXX`、
  `@XXX_SIZE@`、`usbserial-XXXX` 里的 XXX 与相邻字词粘连，是占位符不是待办标记。
- 扫面排除文档面（`rock3-docs/**`、`*.md`）与判据词形本体件（本工具/账本自身、
  `stub_scan.py`）：它们按名字引用这些标记——计划册写着本门的名字、桩标记门的
  `todo!(` 是扫描正则与自检夹具的本体词形（批991）——扫面会把"引用"判成"欠账"。
- 账在 `ci/baseline/allow-ledger.txt`，行形
  `<文件> <kind> <条数> | <理由> | <解除条件>`，kind ∈ `dead_code` /
  `unused_imports` / `todo`；理由与解除条件都不许空。
- 判据是**逐文件逐 kind 条数相等**（只看总数会掩盖"这文件少一处、那文件多一处"
  的搬家）。账缺项、源码多出、条数不符任一即红；账打空即门禁失效。

用法：allow_ledger.py [--root <仓根>] [--self-test]
"""

import os
import re
import subprocess
import sys

from workspace_files import iter_files

LEDGER = "ci/baseline/allow-ledger.txt"
# 两类豁免：解析 allow(...) 参数表，组合属性/同行多属性/内层 #![allow(...)] 全覆盖；
# cfg_attr(...) 是平台条件编译，整段剥除不计。参数表内按逗号分隔的 kind 词匹配。
KIND_PATTERNS = {
    "dead_code": re.compile(r"(?:^|,)\s*dead_code\s*(?:,|$)"),
    "unused_imports": re.compile(r"(?:^|,)\s*unused_imports\s*(?:,|$)"),
    "clippy": re.compile(r"clippy::[a-z_]+"),
}
ALLOW_HEAD = re.compile(r"#!?\[\s*allow\s*\(")
CFG_HEAD = re.compile(r"cfg_attr\s*\(")
# 待办标记（批706）：独立词才算。词边界同时排除全部常见占位符写法。
TODO_MARK = re.compile(r"\b(?:TODO|FIXME|XXX)\b")
# 元数据面：本工具与账本按名字引用标记；stub_scan.py 的 todo!/FIXME 是判据
# 词形本体（⑨-ab 扫描正则与自检夹具，批991 排除——豁免账同步删行）；文档面按
# 同一理由整类排除。
TODO_SKIP = (
    "rock3-docs/",
    "ci/audit/allow_ledger.py",
    "ci/audit/stub_scan.py",
    LEDGER,
)
ROW = re.compile(
    r"^(\S+)\s+(dead_code|unused_imports|clippy|todo)\s+(\d+)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*$"
)


def _files(root, spec=None):
    # P4：跨挂载点枚举——rock3-base/tools 拆为独立叶后，伞仓索引不再列出它们的源码。
    return iter_files(root, (spec,) if spec else ())


def _lines(root, rel):
    """文本行（严格 UTF-8）；二进制解码失败返回空表——不是源文本，不扫。"""
    try:
        raw = open(os.path.join(root, rel), "rb").read()
    except OSError as e:
        print(f"FAIL  ⑪ 读取失败 {rel}: {e}", file=sys.stderr)
        sys.exit(1)
    try:
        return raw.decode("utf-8").splitlines()
    except UnicodeDecodeError:
        return []


def _strip_comment(line):
    """去掉行注释（字符串内的 // 不算）。"""
    quote, i = None, 0
    while i < len(line):
        c = line[i]
        if quote:
            if c == "\\":
                i += 2
                continue
            if c == quote:
                quote = None
        elif c in "\"'":
            quote = c
        elif line.startswith("//", i):
            return line[:i]
        i += 1
    return line


def _strip_cfg_attr(line):
    """剥除 cfg_attr(...) 整段（括号配对），保留其后的 allow 属性。"""
    out, pos = [], 0
    while True:
        m = CFG_HEAD.search(line, pos)
        if not m:
            out.append(line[pos:])
            return "".join(out)
        out.append(line[pos:m.start()])
        i, depth = m.end(), 1
        while i < len(line) and depth:
            depth += (line[i] == "(") - (line[i] == ")")
            i += 1
        pos = i


def _allow_args(line):
    """本行全部 allow(...) 的参数串（含同行多个/内层属性）。"""
    line = _strip_cfg_attr(_strip_comment(line))
    out, pos = [], 0
    while True:
        m = ALLOW_HEAD.search(line, pos)
        if not m:
            return out
        i, depth = m.end(), 1
        while i < len(line) and depth:
            depth += (line[i] == "(") - (line[i] == ")")
            i += 1
        out.append(line[m.end():i - 1])
        pos = i


def _line_counts(line):
    """单行各 kind 的 allow 条数（组合属性里每个 kind 各计一次）。"""
    counts = {kind: 0 for kind in KIND_PATTERNS}
    for args in _allow_args(line):
        for kind, pat in KIND_PATTERNS.items():
            if kind == "clippy":
                counts[kind] += len(pat.findall(args))
            elif pat.search(args):
                counts[kind] += 1
    return counts


def scan(root):
    """源码实测 → {(文件, kind): 条数}（只收 >0 的项）。"""
    got = {}
    for rel in _files(root, "*.rs"):
        counts = {kind: 0 for kind in KIND_PATTERNS}
        for ln in _lines(root, rel):
            for kind, n in _line_counts(ln).items():
                counts[kind] += n
        for kind, n in counts.items():
            if n:
                got[(rel, kind)] = n
    return got


def _skip_todo(rel):
    """文档面与元数据面（见模块头口径）。"""
    return rel.startswith(TODO_SKIP) or rel.endswith(".md")


def scan_todo(root):
    """待办标记实测 → {(文件, "todo"): 命中行数}（只收 >0 的项）。"""
    got = {}
    for rel in _files(root):
        if _skip_todo(rel):
            continue
        n = sum(1 for ln in _lines(root, rel) if TODO_MARK.search(ln))
        if n:
            got[(rel, "todo")] = n
    return got


def _row(line, no):
    """账本单行 → ((文件, kind, 条数), "") 或 (None, 问题串)。"""
    m = ROW.match(line)
    if not m:
        return None, f"{LEDGER}:{no} 行形不合（应为 <文件> <kind> <条数> | <理由> | <解除条件>）"
    rel, kind, n, why, when = m.group(1), m.group(2), int(m.group(3)), m.group(4), m.group(5)
    if not why or not when:
        return None, f"{LEDGER}:{no} 理由或解除条件为空"
    return (rel, kind, n), ""


def ledger(root):
    """账本 → ({(文件, kind): 条数}, [问题])；缺文件/坏行都进问题表（fail-closed）。"""
    path = os.path.join(root, LEDGER)
    if not os.path.isfile(path):
        return None, [f"账本缺位：{LEDGER}"]
    rows, bad = {}, []
    for no, raw in enumerate(open(path, encoding="utf-8").read().splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        item, msg = _row(line, no)
        if msg:
            bad.append(msg)
            continue
        rel, kind, n = item
        if (rel, kind) in rows:
            bad.append(f"{LEDGER}:{no} 重复登记：{rel} {kind}")
        rows[(rel, kind)] = n
    return rows, bad


def compare(got, want):
    """逐文件逐 kind 比对 → 问题行表（空 = 一致）。"""
    msgs = []
    for key in sorted(set(got) | set(want)):
        rel, kind = key
        a, b = got.get(key, 0), want.get(key, 0)
        if a == b:
            continue
        if b == 0:
            msgs.append(f"源码有豁免但账本没记：{rel} {kind}（{a} 处）——给出理由与解除条件")
        elif a == 0:
            msgs.append(f"账本记了但源码已无豁免：{rel} {kind}（账 {b} 处）——同批删账")
        else:
            msgs.append(f"条数不符：{rel} {kind} 源码 {a} / 账本 {b}")
    return msgs


def check(root):
    want, bad = ledger(root)
    if want is None:
        return False, bad
    if not want and not bad:
        return False, ["账本打空（门禁失效，不放行）"]
    got = scan(root)
    got.update(scan_todo(root))
    if not got:
        return False, ["源码零命中（豁免与待办标记都没有）——账本却非空，口径或扫描失效"]
    msgs = bad + compare(got, want)
    if msgs:
        return False, msgs
    total = sum(want.values())
    return True, [f"登记 {total} 处 / {len(want)} 项（文件×kind），逐项有理由与解除条件"]


def _self_test():
    """八例：一致 / 源码多出 / 账本多余 / 行形坏 / cfg_attr 不进账 / 待办两面 /
    占位符不算 / 文档面不算（临时目录，不触网）。"""
    import tempfile

    ok = 0

    def case(name, rs, led, want):
        nonlocal ok
        with tempfile.TemporaryDirectory() as td:
            os.makedirs(os.path.join(td, "ci/baseline"), exist_ok=True)
            for rel, text in rs.items():
                p = os.path.join(td, rel)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                open(p, "w", encoding="utf-8").write(text)
            open(os.path.join(td, LEDGER), "w", encoding="utf-8").write(led)
            subprocess.run(["git", "init", "-q"], cwd=td, check=True)
            subprocess.run(["git", "add", "-A"], cwd=td, check=True)
            got, _ = check(td)
        hit = got == want
        print(("PASS  " if hit else "FAIL  ") + "allow_ledger/" + name)
        ok += 0 if hit else 1

    src = {"src/a.rs": "#[allow(dead_code)]\nfn x() {}\n"}
    led_ok = "src/a.rs dead_code 1 | 骨架待接线 | 后端批接线后移除\n"
    case("账实一致", src, led_ok, True)
    case("源码多出", {"src/a.rs": "#[allow(dead_code)]\n#[allow(dead_code)]\nfn x() {}\n"},
         led_ok, False)
    case("账本多余", src, led_ok + "src/b.rs unused_imports 1 | r | t\n", False)
    case("行形坏", src, "src/a.rs 1 | 只有理由\n", False)
    case("cfg_attr 不进账",
         {"src/a.rs": "#[cfg_attr(not(unix), allow(dead_code))]\nfn x() {}\n"}, led_ok, False)
    case("两类分账",
         {"src/a.rs": "#[allow(unused_imports)]\npub use x::*;\n"},
         "src/a.rs unused_imports 1 | r | t\n", True)
    case("待办未入账", {"src/a.rs": "// TODO: 接线\nfn x() {}\n"}, led_ok, False)
    case("待办入账",
         {"src/a.rs": "// FIXME: 接线\nfn x() {}\n"},
         "src/a.rs todo 1 | 待接线 | 后端就绪后移除\n", True)
    case("占位符不算待办",
         {**src, "rock3-tools/a.sh": "d=$(mktemp -d /tmp/x.XXXXXX)\n"
                              "sed 's/@XXX_SIZE@/1/' \"$d\"\n"},
         led_ok, True)
    case("文档面不算待办",
         {**src, "rock3-docs/x.md": "TODO 待办标记\n", "README.md": "TODO\n"},
         led_ok, True)
    case("判据词形本体不算待办",
         {**src, "ci/audit/stub_scan.py": 'todo!("x")\n// FIXME 词形说明\n'},
         led_ok, True)
    case("组合属性覆盖两类",
         {"src/a.rs": "#[allow(dead_code, unused_imports)]\nfn x() {}\n"},
         "src/a.rs dead_code 1 | r | t\nsrc/a.rs unused_imports 1 | r | t\n", True)
    case("组合属性漏账即红",
         {"src/a.rs": "#[allow(dead_code)]\n#[allow(dead_code, unused_imports)]\nfn x() {}\n"},
         led_ok, False)
    case("同行多属性各计一次",
         {"src/a.rs": "#[allow(dead_code)] #[allow(unused_imports)]\nfn x() {}\n"},
         "src/a.rs dead_code 1 | r | t\nsrc/a.rs unused_imports 1 | r | t\n", True)
    case("组合 cfg_attr 不进账",
         {"src/a.rs": "#[cfg_attr(not(unix), allow(dead_code, unused_imports))]\nfn x() {}\n"},
         led_ok, False)
    case("clippy 未入账即红",
         {"src/a.rs": "#[allow(clippy::too_many_arguments)]\nfn x(a: u8) {}\n"},
         led_ok, False)
    case("clippy 入账一致",
         {"src/a.rs": "#[allow(clippy::too_many_arguments)]\nfn x(a: u8) {}\n"},
         "src/a.rs clippy 1 | 参数多 | 结构体化后移除\n", True)
    case("clippy 双项各计一次",
         {"src/a.rs": "#[allow(clippy::too_many_arguments, clippy::type_complexity)]\nfn x() {}\n"},
         "src/a.rs clippy 2 | 双项 | 重构后移除\n", True)
    return 0 if ok == 0 else 1


def main():
    args = sys.argv[1:]
    if "--self-test" in args:
        return _self_test()
    root = "."
    if "--root" in args:
        root = args[args.index("--root") + 1]
    ok, msgs = check(root)
    if ok:
        print(f"PASS  ⑪ {msgs[0]}")
        return 0
    for m in msgs:
        print(f"FAIL  ⑪ {m}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
