#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""语义重复扫描门（质量项 3/下一批）：W=5 跨文件同构片段棘轮。

口径：
- 复用度量核归一化（`metrics_scan`：去注释/字符串折占位符/生产面摘测试），
  对 `rock3-base`/`rock3-tools`/`rock3-modules` 生产面 Rust 做 W=5 滑窗哈希；
- 同一文件相邻偏移（间距 < W）连成连续区；仅统计**跨文件**且落在不同连续区
  的重复窗口，按 (文件A, 文件B) 聚合窗口数；
- 台账 `ci/baseline/semdup-baseline.txt` 行形
  `<A> <-> <B> <窗口数> | <说明>`；源码与台账逐对精确相等：新克隆对、
  窗口数上涨、陈旧项均红（整改下降须同批下调台账）。
- 与 ⑫ 的 W=10 全零门互补：本门抓 5–9 行的同构逻辑片段（跨件克隆），
  不把同文件里的数据表当克隆（连续区排除）。

用法：semdup.py [--root .] [--write] [--self-test]
"""

import argparse
import hashlib
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from metrics_scan import production_part, significant, strip_code  # noqa: E402
from workspace_files import iter_files  # noqa: E402

W = 5
ROOTS = ("rock3-base/", "rock3-tools/", "rock3-modules/")
LEDGER = "ci/baseline/semdup-baseline.txt"
ROW_RE = re.compile(r"^(\S+)\s+<->\s+(\S+)\s+(\d+)\s*\|\s*(.+)$")


def _prod_lines(text):
    if "自动生成" in text[:400]:
        return None
    head = "\n".join(text.splitlines()[:5])
    if "@generated" in head:
        return None
    return significant(production_part(strip_code(text)).splitlines())


def _pairs(items):
    """items: [(rel, text)] → {(a,b): 窗口数}（仅跨文件克隆）。"""
    occ = {}
    for rel, text in items:
        lines = _prod_lines(text)
        if not lines:
            continue
        for i in range(len(lines) - W + 1):
            w = "\n".join(lines[i : i + W])
            h = hashlib.md5(w.encode()).hexdigest()
            occ.setdefault(h, []).append((rel, i))

    out = {}
    for o in occ.values():
        # 同文件相邻滑窗是连续区（表行/长表达式），只有跨文件的窗口才算克隆；
        # 按去重文件集枚举两两文件对——每个窗口对每对文件只计一次。
        files = sorted({rel for rel, _ in o})
        for i, a in enumerate(files):
            for b in files[i + 1 :]:
                out[(a, b)] = out.get((a, b), 0) + 1
    return out


def _scan(root, rels=None):
    items = []
    walk = iter_files(root, ("*.rs",)) if rels is None else rels
    for rel in walk:
        if not rel.startswith(ROOTS):
            continue
        if "/tests/" in "/" + rel or rel.endswith("tests.rs"):
            continue
        if "test_support.rs" in rel or "test_fixtures.rs" in rel or "/target/" in "/" + rel:
            continue
        p = root / rel
        if p.is_file():
            items.append((rel, p.read_text(encoding="utf-8", errors="ignore")))
    return _pairs(items)


def _ledger(root):
    p = root / LEDGER
    if not p.is_file():
        return {}, [f"缺台账 {LEDGER}"]
    out, errs = {}, []
    for no, raw in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        m = ROW_RE.match(s)
        if not m:
            errs.append(f"{LEDGER}:{no}: 行形坏（需 `<A> <-> <B> <n> | <说明>`）")
            continue
        a, b, n = m.group(1), m.group(2), int(m.group(3))
        k = (a, b) if a <= b else (b, a)
        if k in out:
            errs.append(f"{LEDGER}:{no}: 重复项 {a} <-> {b}")
        out[k] = n
    return out, errs


def _cmp(got, want):
    msgs = []
    for k in sorted(set(got) | set(want)):
        g, w = got.get(k, 0), want.get(k, 0)
        if g == w:
            continue
        tag = f"{k[0]} <-> {k[1]}"
        if w == 0:
            msgs.append(f"新增跨件克隆 {tag}（{g} 窗口）——合公共件或登记理由")
        elif g == 0:
            msgs.append(f"台账陈旧 {tag}（账 {w}，源码已无）——同批删账")
        else:
            msgs.append(f"窗口数漂移 {tag}：源码 {g} / 台账 {w}")
    return msgs


def _write(root):
    got = _scan(root)
    lines = [
        "# 跨文件语义重复台账（W=5 同构窗口；门 ⑪ 执法）",
        "# 口径：生产面 Rust 跨件克隆片段按 (A,B) 窗口数逐对入账；新克隆/上涨/陈旧均红，",
        "#       整改下降须同批下调。说明列记归类或整改方向。",
        "# 行形：<A> <-> <B> <窗口数> | <说明>",
        "",
    ]
    for (a, b), n in sorted(got.items(), key=lambda kv: (-kv[1], kv[0])):
        same_crate = a.split("/")[:2] == b.split("/")[:2]
        note = "同 crate 可抽公共件" if same_crate else "跨 crate/层（核对共享边界后评估）"
        lines.append(f"{a} <-> {b} {n} | {note}")
    p = root / LEDGER
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


def _fixture(d, n=5):
    body = "\n".join(f"let x{i} = work_{i}(a, b);" for i in range(n))
    (d / "rock3-base").mkdir(parents=True, exist_ok=True)
    (d / "rock3-tools").mkdir(parents=True, exist_ok=True)
    (d / "rock3-base/a.rs").write_text(f"fn f() {{\n{body}\n}}\n", encoding="utf-8")
    (d / "rock3-tools/b.rs").write_text(f"fn g() {{\n{body}\n}}\n", encoding="utf-8")


def _twin_case(d):
    """同文件两段相离 + 另一文件一处：跨文件对必须记成 (a.rs, b.rs) 而不是自对。"""
    body = "\n".join(f"let x{i} = work_{i}(a, b);" for i in range(5))
    (d / "rock3-base/twin.rs").write_text(
        f"fn f() {{\n{body}\n}}\nfn g() {{\n{body}\n}}\n", encoding="utf-8"
    )
    got = _scan(d, ["rock3-base/a.rs", "rock3-base/twin.rs", "rock3-tools/b.rs"])
    if not got.get(("rock3-base/a.rs", "rock3-tools/b.rs"), 0):
        return f"同文件两段 + 跨文件一处被误记成自对 {got}"
    if any(a == b for a, b in got):
        return f"出现自对 (A, A) {got}"
    return ""


def _self_test():
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        d = pathlib.Path(td)
        _fixture(d)
        rels = ["rock3-base/a.rs", "rock3-tools/b.rs"]
        got = _scan(d, rels)
        if not got or got.get(("rock3-base/a.rs", "rock3-tools/b.rs"), 0) == 0:
            print("FAIL  self-test 跨件克隆未识别", got)
            return 1
        if _cmp(got, got):
            print("FAIL  self-test 好例误报")
            return 1
        if not any("新增跨件克隆" in m for m in _cmp(got, {})):
            print("FAIL  self-test 新克隆未拦住")
            return 1
        drift = {k: v + 1 for k, v in got.items()}
        if not any("窗口数漂移" in m for m in _cmp(drift, got)):
            print("FAIL  self-test 漂移未拦住")
            return 1
        if not any("陈旧" in m for m in _cmp({}, got)):
            print("FAIL  self-test 陈旧未拦住")
            return 1
        why = _twin_case(d)
        if why:
            print("FAIL  self-test " + why)
            return 1
    print("PASS  self-test 跨件克隆识别 + 新克隆/漂移/陈旧必红 + 好例零误报")
    return 0


def main():
    ap = argparse.ArgumentParser(description="W=5 跨文件语义重复门")
    ap.add_argument("--root", default=".")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    root = pathlib.Path(args.root)
    if args.self_test:
        return _self_test()
    if args.write:
        print(f"WROTE  {_write(root)}")
        return 0
    got = _scan(root)
    want, errs = _ledger(root)
    msgs = errs + _cmp(got, want)
    if msgs:
        for m in msgs:
            print("FAIL  " + m)
        return 1
    wins = sum(want.values())
    print(f"PASS  semdup: {len(want)} 对 / {wins} 窗口跨件克隆与台账一致（W={W}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
