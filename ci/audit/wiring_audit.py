#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""判据脚本接线审计：每个判据脚本都必须能从门禁入口"走得到"，否则它只是文件。

判据（静态，不执行任何门禁）：
- 入口（ENTRIES，策略数据）：`ci/check.sh` 与 `.github/workflows/*.yml`；
- 候选（可被引用的文件）：`ci/**/*.sh`、`ci/**/*.py` 与入口；
- 边：A 的正文里出现 B 的模块名（词边界），即"A 调到 / 导入 / 转调了 B"；
- 从入口做可达闭包；`NODES` 里的判据面只要不可达即红（逐条点名）。
- 叶名册 ↔ 叶门禁：`.gitmodules` 每个子模块必须有 `ci/leaves/<名>.sh`——聚合器
  按 `*.sh` 通配执行，少配一个门禁等于那个仓的独立判据静默不跑（分母来自名册）。
- 判据件名册 ↔ `ci/README.md`（批1081）：`ci/lib/*.sh|*.py` 每件都要按名登记——
  实测十件漏登（全是拆件产物：拆出来就没回头入册），同型"名册漏项"盲区。

为什么需要：判据脚本"没人跑"不会让任何现有门变红——它与"被判据删掉"在门禁
输出里长得一模一样。2026-12-10 批857 就是这么找到 `ci/platform/arm64-cross-check.sh`
的（机制已收归 cross-artifacts.sh，只剩一层转调，调用方只有一句提示文本）。

豁免表（ALLOW）只收"静态看不见的调用"，每条必须写清为什么看不见；理由为空即红。
豁免只能减不能留：已可达的条目算过期豁免，同批删掉（否则表会变成第二个真值）。

用法：
    wiring_audit.py [--root .]
    wiring_audit.py --self-test
退出码：0 = 全部可达；1 = 有孤儿 / 豁免失效 / 入口缺失。
"""

import argparse
import fnmatch
import pathlib
import re
import sys
import tempfile

# 判据面：这些文件"看起来在守"，跑不到就是静默失效。
NODES = (
    "ci/audit/*.py",
    "ci/lib/*.sh",
    "ci/lib/*.py",
    "ci/steps/*.sh",
    "ci/platform/*.sh",
    "ci/leaves/*.sh",
)
# 入口：只认真正"会被执行"的两个面。状态工具（ci-status.sh）不在此列，它由
# check.sh 的 ⑲ 段调用，属可达节点而非入口。
ENTRIES = ("ci/check.sh", ".github/workflows/*.yml")
# 静态看不见的调用：通配执行、矩阵拼名。理由必须写清"为什么看不见"。
ALLOW = {
    "ci/leaves/docs-rock.sh": "由 ci/lib/leaves.sh 按 ci/leaves/*.sh 通配执行，正文里没有逐文件名",
    "ci/leaves/rr3-sdk.sh": "由 ci/lib/leaves.sh 按 ci/leaves/*.sh 通配执行，正文里没有逐文件名",
    "ci/platform/esp32-periph-base-check.sh": "workflows 用 ${{ matrix.chip }}-periph-base-check.sh 拼名（esp32/esp32s3 共用一条腿）",
    "ci/platform/esp32s3-periph-base-check.sh": "workflows 用 ${{ matrix.chip }}-periph-base-check.sh 拼名（esp32/esp32s3 共用一条腿）",
    "ci/platform/blegatt001.sh": "真机 GATT 自检须已部署 BlueZ/rrd 与系统 D-Bus，root 执行，无门禁入口；壳语法与基线由 ⑬o shell-lint 全量 glob 覆盖",
}
REF_SUFFIX = ("*.sh", "*.py")
# 本文件持有全部检测模式（豁免表里写着被豁免的文件名），拿它自己的正文做"谁引用了谁"
# 会把两条豁免瞬间变成"已可达"。与伞仓 ⑬ 排除 self 同口径：检测器不参与被扫描面，
# 但仍可作为被引用对象（check.sh 引用了它，它自己在候选里，故不会被判孤儿）。
SELF = "wiring_audit.py"


def _strip_hash_code(text):
    """Python/YAML：去 # 注释与字符串字面量（保留换行与代码骨架）。"""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c == "#":
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif text.startswith(('"""', "'''"), i):
            q = text[i:i + 3]
            j = text.find(q, i + 3)
            i = n if j < 0 else j + 3
            out.append(" ")
        elif c in "\"'":
            i += 1
            while i < n and text[i] != c:
                i += 2 if text[i] == "\\" and i + 1 < n else 1
            i += 1
            out.append(" ")
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _strip_sh_comment(line):
    """Shell 行去 # 注释（引号内的 # 保留）。"""
    out, quote, i = [], None, 0
    while i < len(line):
        c = line[i]
        if quote:
            out.append(c)
            if c == "\\" and quote == '"' and i + 1 < len(line):
                out.append(line[i + 1])
                i += 2
                continue
            if c == quote:
                quote = None
        elif c in "\"'":
            quote = c
            out.append(c)
        elif c == "#" and (i == 0 or line[i - 1] in " \t\n;|&("):
            if line.find("\n", i) >= 0:
                out.append("\n")
            break
        else:
            out.append(c)
        i += 1
    return "".join(out)


def _strip_shell(text):
    """Shell：去注释/串；含 $/反引号的引号内容保留（source/命令替换路径仍算引用）。"""
    out = []
    for line in text.splitlines(True):
        t = _strip_sh_comment(line)
        if "$" in t or "`" in t:
            t = re.sub(r"'[^']*'", " ", t)
        else:
            t = re.sub(r'"[^"\n]*"', " ", t)
            t = re.sub(r"'[^'\n]*'", " ", t)
        out.append(t)
    return "".join(out)


def rr3_code(path, text):
    """按语言剥注释/串：接线判据只看代码面引用，注释与字面量不算可达。"""
    if path.suffix in (".py", ".yml"):
        return _strip_hash_code(text)
    if path.suffix == ".sh":
        return _strip_shell(text)
    return text


def rr3_candidates(root):
    """可被引用的文件全集：ci 下的 .sh/.py + 入口 glob。"""
    out = []
    for pat in REF_SUFFIX:
        out.extend((root / "ci").rglob(pat))
    for pat in ENTRIES:
        out.extend(root.glob(pat))
    return sorted({p for p in out if p.is_file()})


def rr3_nodes(root):
    out = []
    for pat in NODES:
        out.extend(root.glob(pat))
    return sorted({p for p in out if p.is_file()})


def rr3_refers(text, name):
    """正文是否引用了 name（词边界；`docs-rock` 这类带连字符的名字按整名匹配）。"""
    return re.search(r"(?<![A-Za-z0-9_-])" + re.escape(name) + r"(?![A-Za-z0-9_-])", text) is not None


def rr3_reach(root):
    """从入口做可达闭包；返回 (入口缺失清单, 候选集合, 可达集合)。"""
    cands = rr3_candidates(root)
    text = {}
    for p in cands:
        try:
            text[p] = rr3_code(p, p.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            text[p] = ""
    entries = [p for pat in ENTRIES for p in root.glob(pat)]
    missing = [e for e in ENTRIES if not any(root.glob(e))]
    seen = set(entries)
    pending = list(entries)
    while pending:
        cur = pending.pop()
        body = "" if cur.name == SELF else text.get(cur, "")
        for other in cands:
            if other in seen:
                continue
            if rr3_refers(body, other.stem):
                seen.add(other)
                pending.append(other)
    return missing, set(cands), seen


def rr3_leaf_gaps(root):
    """叶名册 ↔ 叶门禁：`.gitmodules` 里每个子模块都必须有 `ci/leaves/<名>.sh`。

    聚合器（`ci/lib/leaves.sh`）按 `ci/leaves/*.sh` 通配执行——新叶子忘了配门禁
    不会让任何现有门变红，那个仓的独立判据从此**静默不跑**（与"判据不可达"同一类
    盲区，只是分母来自名册而非引用）。反向不判：`rr3-*` 模块叶与 docs 两叶的门禁
    不是伞仓子模块条目，多出来的门禁是合法的。
    """
    mods = root / ".gitmodules"
    if not mods.is_file():
        return ["伞仓 .gitmodules 缺失（叶名册是门禁分母，缺分母即无从判定）"]
    names = [
        line.split("=", 1)[1].strip()
        for line in mods.read_text(encoding="utf-8", errors="replace").splitlines()
        if line.strip().startswith("path") and "=" in line
    ]
    return [
        f"叶门禁缺失 ci/leaves/{n}.sh（子模块 {n} 没有独立门禁，通配聚合会静默跳过它）"
        for n in names
        if not (root / "ci/leaves" / f"{n}.sh").is_file()
    ]


def rr3_roster_gaps(root):
    """判据件名册 ↔ 实体（批1081 立 `ci/lib`，批1082 扩 `ci/audit`）：
    两片的判据件都要在 `ci/README.md` 里可查——按名，或按 `前缀*.py` 归族登记。

    与"叶名册 ↔ 叶门禁"同型：名册漏项不会让任何判据变红，只让那个件在
    文档面"不存在"——实测 `ci/lib` 漏登十件、`ci/audit` 漏登六件，共同形态
    都是**拆件产物**（拆出来就没回头入册）。归族登记（`metrics*.py`）是
    既定写法，故通配 token 也认；反向不判：README 可以描述别的东西。
    """
    doc = root / "ci" / "README.md"
    if not doc.is_file():
        return ["缺 ci/README.md（判据件名册分母缺失，无从对表）"]
    text = doc.read_text(encoding="utf-8", errors="replace")
    wild = [t for t in re.findall(r"`([A-Za-z0-9_.*-]+\.(?:sh|py))`", text) if "*" in t]
    files = [
        p
        for p in sorted((root / "ci" / "lib").glob("*"))
        if p.is_file() and p.suffix in (".sh", ".py")
    ]
    files += [p for p in sorted((root / "ci" / "audit").glob("*.py")) if p.is_file()]
    return [
        f"{p.relative_to(root)} 未在 ci/README.md 登记"
        "（名册漏项：判据件拆出即须同批入册，或用 `前缀*.py` 归族登记）"
        for p in files
        if p.name not in text and not any(fnmatch.fnmatch(p.name, w) for w in wild)
    ]


def audit(root, allow=None):
    """返回失败清单（空 = 全绿）。allow 由自检注入，生产用 ALLOW。"""
    table = ALLOW if allow is None else allow
    miss, _, seen = rr3_reach(root)
    bad = [f"入口缺失 {m}（无入口即无从接线，fail-closed）" for m in miss]
    bad.extend(rr3_leaf_gaps(root))
    bad.extend(rr3_roster_gaps(root))
    for node in rr3_nodes(root):
        if node in seen or str(node.relative_to(root)) in table:
            continue
        bad.append(f"判据脚本不可达 {node.relative_to(root)}（没有任何门禁入口链引用它）")
    for rel, why in table.items():
        path = root / rel
        if not path.is_file():
            bad.append(f"豁免条目指向不存在的文件 {rel}")
        elif not why.strip():
            bad.append(f"豁免条目无理由 {rel}（豁免必须写清为什么静态看不见）")
        elif path in seen:
            bad.append(f"豁免条目已过期 {rel}（现在可达，删掉这一条）")
    return bad


def self_test():
    """七例：干净 / 孤儿点名 / 空理由豁免 / 过期豁免 / 入口缺失 / 叶门禁缺失 / 补齐转绿。"""
    ok = True

    def check(root, allow, want, note):
        nonlocal ok
        got = audit(root, allow)
        hit = all(any(w in line for line in got) for w in want) if want else not got
        print(f"{'PASS' if hit else 'FAIL'}  自检：{note}（命中 {len(got)} 条）")
        for line in got:
            print(f"      {line}")
        ok = ok and hit

    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        (root / "ci/audit").mkdir(parents=True)
        (root / "ci/lib").mkdir(parents=True)
        (root / "ci/leaves").mkdir(parents=True)
        (root / ".github/workflows").mkdir(parents=True)
        (root / ".github/workflows/w.yml").write_text("jobs: {}\n", encoding="utf-8")
        (root / "ci/check.sh").write_text(
            "python3 ci/audit/good.py\nbash ci/leaves/rock3-leaf.sh\n", encoding="utf-8"
        )
        (root / "ci/audit/good.py").write_text("print(1)\n", encoding="utf-8")
        # 判据件名册分母（批1081/1082）：基线名册登记好夹具件，两片此时无缺口。
        (root / "ci/README.md").write_text("# ci\n\n`good.py`\n", encoding="utf-8")
        (root / ".gitmodules").write_text(
            '[submodule "rock3-leaf"]\n\tpath = rock3-leaf\n\turl = x\n', encoding="utf-8"
        )
        gate = root / "ci/leaves/rock3-leaf.sh"
        gate.write_text("#!/bin/sh\n", encoding="utf-8")
        check(root, {}, [], "接线完整零误报")
        orphan = root / "ci/audit/orphan.py"
        orphan.write_text("print(2)\n", encoding="utf-8")
        base_sh = "python3 ci/audit/good.py\nbash ci/leaves/rock3-leaf.sh\n"
        (root / "ci/check.sh").write_text(base_sh + "# orphan.py\n", encoding="utf-8")
        check(root, {}, ["orphan.py"], "注释引用不算可达")
        (root / "ci/check.sh").write_text(base_sh + 'echo "orphan.py"\n', encoding="utf-8")
        check(root, {}, ["orphan.py"], "Shell 串引用不算可达")
        (root / "ci/check.sh").write_text(base_sh, encoding="utf-8")
        (root / "ci/audit/good.py").write_text('print("orphan.py")\n', encoding="utf-8")
        check(root, {}, ["orphan.py"], "Python 串引用不算可达")
        (root / "ci/audit/good.py").write_text("print(1)\n", encoding="utf-8")
        check(root, {}, ["orphan.py"], "孤儿判据点名")
        check(root, {"ci/audit/orphan.py": "  "}, ["无理由"], "豁免空理由即红")
        check(root, {"ci/audit/good.py": "以为看不见"}, ["已过期"], "过期豁免即红")
        orphan.unlink()
        gate.unlink()
        check(root, {}, ["叶门禁缺失 ci/leaves/rock3-leaf.sh"], "子模块缺门禁点名")
        gate.write_text("#!/bin/sh\n", encoding="utf-8")
        check(root, {}, [], "补齐门禁后转绿")
        loose = root / "ci/lib/loose.sh"
        loose.write_text("#!/bin/sh\n", encoding="utf-8")
        check(root, {}, ["未在 ci/README.md 登记"], "判据件名册漏项点名")
        (root / "ci/README.md").write_text("# ci\n\n`good.py`\n`loose.sh`\n", encoding="utf-8")
        got = audit(root, {})
        roster_ok = not any("未在 ci/README.md 登记" in line for line in got)
        print(f"{'PASS' if roster_ok else 'FAIL'}  自检：名册补齐后不再点名（命中 {len(got)} 条）")
        ok = ok and roster_ok
        loose.unlink()
        # 审计片同判（批1082）+ 归族登记：`probe*.py` 覆盖 probe_a.py
        probe = root / "ci/audit/probe_a.py"
        probe.write_text("print(3)\n", encoding="utf-8")
        check(root, {}, ["ci/audit/probe_a.py 未在 ci/README.md 登记"], "审计件名册漏项点名")
        (root / "ci/README.md").write_text(
            "# ci\n\n`good.py`\n\n`probe*.py`\n", encoding="utf-8"
        )
        got = audit(root, {})
        glob_ok = not any("未在 ci/README.md 登记" in line for line in got)
        print(f"{'PASS' if glob_ok else 'FAIL'}  自检：归族登记放行（命中 {len(got)} 条）")
        ok = ok and glob_ok
        probe.unlink()
        (root / "ci/check.sh").unlink()
        check(root, {"ci/audit/orphan.py": "临时豁免"}, ["入口缺失"], "入口缺失 fail-closed")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    bad = audit(pathlib.Path(a.root))
    for b in bad:
        print("FAIL  " + b)
    if bad:
        print(f"FAIL  判据脚本接线缺口 {len(bad)} 处（修法见本文件头注）")
        return 1
    print(
        "PASS  判据脚本接线审计通过（入口 → 可达闭包覆盖全部判据面；"
        "叶名册逐个有叶门禁；判据件逐件在 ci/README 登记）"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
