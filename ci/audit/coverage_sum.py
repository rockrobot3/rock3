#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""覆盖率汇总（质量项 2）：读 cargo-llvm-cov JSON，按 crate 汇总行覆盖并可选写基线。

口径：
- 只统计行覆盖（lines.covered / lines.count）；按文件路径截到 `/src/` 之前定位
  crate 根（如 rock3-base/runtime/protocols/rr-ipc），测试文件（/tests/、tests.rs）
  已由 cargo-llvm-cov 排除。
- 基线只做“先出基线、不设死线”：`--write-baseline <file>` 落 JSON，不参与门禁红判；
  供后续棘轮与季度趋势对照。
- 输出每 crate 行覆盖与合计；无覆盖率数据即退出 1（fail-closed）。

用法：
  coverage_sum.py --json <cov.json> [--root .] [--write-baseline <path>] [--check <baseline.json>]
  coverage_sum.py --self-test
"""

import argparse
import json
import pathlib
import sys


def _crate(rel):
    for key in ("/src/", "/tests/", "/benches/"):
        if key in rel:
            return rel.split(key, 1)[0]
    return rel.rsplit("/", 1)[0]


def _agg(data, root):
    files = data["data"][0]["files"]
    out = {}
    for f in files:
        name = f["filename"]
        try:
            rel = pathlib.Path(name).resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            rel = name
        if "/tests/" in rel or rel.endswith("tests.rs"):
            continue
        crate = _crate(rel)
        lines = f["summary"]["lines"]
        cur = out.setdefault(crate, {"lines": 0, "covered": 0})
        cur["lines"] += lines["count"]
        cur["covered"] += lines["covered"]
    for v in out.values():
        v["pct"] = round(100.0 * v["covered"] / v["lines"], 2) if v["lines"] else 0.0
    return out


def _total(crates):
    lines = sum(c["lines"] for c in crates.values())
    covered = sum(c["covered"] for c in crates.values())
    return {
        "lines": lines,
        "covered": covered,
        "pct": round(100.0 * covered / lines, 2) if lines else 0.0,
    }


def _low(crates, total, base):
    msgs = []
    for name, b in base.get("crates", {}).items():
        if name not in crates:
            msgs.append(f"缺 crate {name}")
            continue
        if crates[name]["pct"] + 1e-9 < b["pct"]:
            msgs.append(f"{name} {crates[name]['pct']}% < 基线 {b['pct']}%")
    bt = base.get("total", {})
    if bt and total["pct"] + 1e-9 < bt.get("pct", 0):
        msgs.append(f"TOTAL {total['pct']}% < 基线 {bt['pct']}%")
    return msgs


def self_test():
    crates = {"a": {"pct": 90.0}, "b": {"pct": 80.0}}
    total = {"pct": 85.0}
    base = {"crates": {"a": {"pct": 90.0}, "b": {"pct": 80.0}}, "total": {"pct": 85.0}}
    if _low(crates, total, base):
        print("FAIL  self-test 好例误报")
        return 1
    drop = {"a": {"pct": 89.9}, "b": {"pct": 80.0}}
    if not any("a 89.9" in m for m in _low(drop, total, base)):
        print("FAIL  self-test 单 crate 下降未拦住")
        return 1
    lowt = {"a": {"pct": 90.0}, "b": {"pct": 80.0}}
    if not any("TOTAL" in m for m in _low(lowt, {"pct": 84.9}, base)):
        print("FAIL  self-test TOTAL 下降未拦住")
        return 1
    miss = {"a": {"pct": 90.0}}
    if not any("缺 crate b" in m for m in _low(miss, total, base)):
        print("FAIL  self-test 缺 crate 未拦住")
        return 1
    print("PASS  self-test 好例零误报 + 单 crate/TOTAL 下降/缺 crate 必红")
    return 0


def main():
    ap = argparse.ArgumentParser(description="cargo-llvm-cov JSON 汇总")
    ap.add_argument("--json", default="")
    ap.add_argument("--check", default="")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--root", default=".")
    ap.add_argument("--scope", default="rock3-base/runtime workspace")
    ap.add_argument("--write-baseline", default="")
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    if not args.json:
        print("FAIL  coverage_sum: 缺 --json")
        return 2
    raw = pathlib.Path(args.json).read_text(encoding="utf-8")
    data = json.loads(raw)
    crates = _agg(data, pathlib.Path(args.root))
    if not crates:
        print("FAIL  coverage_sum: 无覆盖率数据")
        return 1
    total = _total(crates)
    for name in sorted(crates):
        c = crates[name]
        print(f"COV  {c['pct']:6.2f}%  {c['covered']:6d}/{c['lines']:<6d}  {name}")
    print(f"COV  {total['pct']:6.2f}%  {total['covered']:6d}/{total['lines']:<6d}  TOTAL")
    if args.check:
        base = json.loads(pathlib.Path(args.check).read_text(encoding="utf-8"))
        msgs = _low(crates, total, base)
        if msgs:
            for m in msgs:
                print("FAIL  coverage_sum: " + m)
            return 1
        print(f"PASS  coverage_sum: 棘轮达标（{len(base.get('crates', {}))} crate，TOTAL {total['pct']}% ≥ {base.get('total', {}).get('pct', 0)}%）")
    if args.write_baseline:
        doc = {
            "note": "覆盖率基线（质量项2：先出基线不设死线；cargo-llvm-cov 行覆盖）",
            "tool": "cargo-llvm-cov 0.9.4",
            "scope": args.scope,
            "total": total,
            "crates": dict(sorted(crates.items())),
        }
        p = pathlib.Path(args.write_baseline)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"WROTE  {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
