#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""覆盖率基线门（ratchet）：把周程 coverage 的 workspace 行覆盖率钉成下限。

现状是纯观测：`cargo llvm-cov --summary-only` 只出报表，掉多少都绿。本门读同一份
summary 文本，按 TOTAL 行的 `Lines / Missed Lines` 算行覆盖率，与
`ci/baseline/coverage-baseline.txt` 的 `line_pct` 比较——低于基线即红；并把实测值
以 `::notice` 发到公开注解面（匿名可回读，便于"现状−1pp"起步与逐版收紧）。

为什么按两列算而不直接读 Cover 列：llvm-cov 的表格列序随版本变动，百分比列位置
不稳定；`Lines` 与 `Missed Lines` 是相邻整数列且 TOTAL 行与表头同序，按表头里
首个 `Lines` 定位最稳。解析失败按 fail-closed 红（门自己坏掉也不放行）。

用法：coverage_gate.py --summary <文件> [--baseline <文件>] [--self-test]
退出码：0 达标 / 1 低于基线或解析失败 / 2 用法错误。
"""

import sys
from pathlib import Path

BASE = "ci/baseline/coverage-baseline.txt"


def parse_total(summary):
    """summary 文本 → 行覆盖率百分比；找不到 TOTAL/形状坏即 ValueError。

    取 TOTAL 行里第 3 个百分数列（llvm-cov 四组 Cover/Executed 依次为
    Regions/ Functions/ Lines/ Branches，百分号列计数稳定）；若该版本不输出
    百分号（13 列纯数值行），退回 Lines/Missed 数据位（第 7/8 列）。
    """
    for raw in summary.splitlines():
        cells = raw.split()
        if not cells or cells[0] != "TOTAL":
            continue
        pcts = [c for c in cells[1:] if c.endswith("%")]
        if len(pcts) == 4:
            try:
                pct = float(pcts[2].rstrip("%"))
            except ValueError as e:
                raise ValueError(f"TOTAL 行行覆盖列非数字：{pcts[2]}") from e
            if not 0.0 <= pct <= 100.0:
                raise ValueError(f"TOTAL 行行覆盖率越界：{pct}%")
            return pct
        if len(cells) == 13:
            try:
                total = int(cells[7].replace(",", ""))
                missed = int(cells[8].replace(",", ""))
            except ValueError as e:
                raise ValueError(f"TOTAL 行 Lines/Missed 非整数：{cells[7:9]}") from e
            if total <= 0 or missed < 0 or missed > total:
                raise ValueError(f"TOTAL 行数值不自洽：lines={total} missed={missed}")
            return round((total - missed) * 100.0 / total, 2)
        raise ValueError(f"TOTAL 行列形不认识（{len(cells)} 列，百分号列 {len(pcts)} 个）")
    raise ValueError("summary 缺 TOTAL 行（解析打空属门禁失效）")


def line_pct(summary):
    """行覆盖率百分比（两位小数）。"""
    return round(parse_total(summary), 2)


def load_base(path):
    """基线文件 → 百分比浮点；缺键/坏形即 ValueError（fail-closed）。"""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as e:
        raise ValueError(f"基线不可读 {path}：{e}") from e
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        key, sep, val = line.partition("=")
        if key.strip() == "line_pct" and sep:
            try:
                return float(val.strip())
            except ValueError as e:
                raise ValueError(f"基线 line_pct 非数字：{val.strip()}") from e
    raise ValueError(f"基线缺 line_pct 键：{path}")


def judge(summary_text, base):
    """比较并渲染消息；返回 (通过?, 消息, 实测百分比)。"""
    pct = line_pct(summary_text)
    ok = pct + 1e-9 >= base
    verdict = "达标" if ok else "低于基线"
    msg = (
        f"覆盖率基线门：workspace 行覆盖率 {pct:.2f}% {verdict}"
        f"（基线 {base:.2f}%）"
    )
    return ok, msg, pct


def _self_test():
    """纯判据（不触网）：表头定位 / 百分数换算 / 基线下限 / 坏档拒。"""
    ok = 0

    def case(name, cond):
        nonlocal ok
        print(("PASS  " if cond else "FAIL  ") + "coverage_gate/" + name)
        ok += 0 if cond else 1

    head = (
        "Filename  Regions Missed Regions Cover  Functions Missed Functions Executed"
        "  Lines Missed Lines Cover  Branches Missed Branches Cover"
    )
    good = f"{head}\n" + "-" * 40 + "\nTOTAL 1000 100 90.00% 100 10 90.00% 5000 1000 80.00% 200 100 50.00%\n"
    case("TOTAL 行覆盖率", line_pct(good) == 80.0)
    case("基线内达标", judge(good, 79.0)[0])
    case("低于基线即红", not judge(good, 81.0)[0])
    for name, text in (
        ("缺 TOTAL 拒", f"{head}\n"),
        ("数值坏拒", f"{head}\nTOTAL x y\n"),
        ("越界百分比拒", f"{head}\nTOTAL 100 0 0.00% 0 0 0.00% 10 0 150.00% 0 0 0.00%\n"),
    ):
        try:
            line_pct(text)
            case(name, False)
        except ValueError:
            case(name, True)
    return 0 if ok == 0 else 1


def main():
    args = sys.argv[1:]
    if "--self-test" in args:
        return _self_test()
    if "--summary" not in args:
        print("coverage_gate: 必须给 --summary <文件>", file=sys.stderr)
        return 2
    summary = Path(args[args.index("--summary") + 1])
    base_file = args[args.index("--baseline") + 1] if "--baseline" in args else BASE
    try:
        text = summary.read_text(encoding="utf-8", errors="replace")
        base = load_base(base_file)
    except (OSError, ValueError) as e:
        print(f"FAIL  覆盖率基线门：{e}", file=sys.stderr)
        return 1
    try:
        ok, msg, pct = judge(text, base)
    except ValueError as e:
        print(f"FAIL  覆盖率基线门：{e}", file=sys.stderr)
        return 1
    print(f"NOTICE  {msg}")
    print(f"::notice title=coverage-line::line={pct:.2f}% baseline={base:.2f}%")
    if not ok:
        print(f"FAIL  {msg}：掉到下限以下即红（收紧节奏见 {base_file} 头注）")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
