#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""流水线时长观测（周程 audit 的 durations 腿）：把"最近 N 拍跑了多久"变成可读读数。

为什么单独一件：job 日志匿名不可读（403 已实证），而"全量构建又变慢了"这类退化
只能靠 run 元数据看出来（created/started/updated）。本脚本只读取数、只打印，
不设阈值——时长随缓存与 runner 负载波动，拿一次极值当门就是假红；退化靠周程
notice 的回读趋势判断（与 `ci_steady.py` 同一"只观测不判"纪律，判据另行定稿）。

用法：
    ci_dur.py --workflow buildroot.yml            # 最近 8 拍（默认）
    ci_dur.py --workflow buildroot.yml --limit 12 --notice
    ci_dur.py --self-test                         # 纯函数自检（不读网）

退出码：0 = 打印成功；2 = 取数/解析失败（fail-closed，不把"没取到"当"很快"）。
环境：`GITHUB_TOKEN` / `GH_TOKEN` / `RR3_GH_TOKEN` 任一在位即带 Authorization
（周程里用仓内 token 免匿名限额）；都不在位按匿名取数。
"""

import argparse
import json
import os
import statistics
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
DEFAULT_REPO = "rockrobot3/rockrobot3"


def token():
    for key in ("RR3_GH_TOKEN", "GITHUB_TOKEN", "GH_TOKEN"):
        val = os.environ.get(key)
        if val:
            return val
    return ""


def api(url):
    req = urllib.request.Request(url)
    req.add_header("Accept", "application/vnd.github+json")
    tok = token()
    if tok:
        req.add_header("Authorization", f"Bearer {tok}")
    with urllib.request.urlopen(req, timeout=25) as resp:  # noqa: S310 —— 固定 https 域
        return json.loads(resp.read().decode("utf-8"))


def minutes_of(run):
    """单拍时长（分钟，一位小数）；缺 started/updated 回 None 而不是 0。"""
    import datetime as dt

    def parse(text):
        return dt.datetime.fromisoformat(text.replace("Z", "+00:00")) if text else None

    started = parse(run.get("run_started_at") or run.get("created_at"))
    ended = parse(run.get("updated_at"))
    if started is None or ended is None or ended < started:
        return None
    return round((ended - started).total_seconds() / 60.0, 1)


def rows_of(runs, limit):
    """run 列表 → 观测行（新→旧）；缺时长的拍保留但标 None。"""
    rows = []
    for run in runs[:limit]:
        rows.append(
            {
                "id": run.get("id"),
                "sha": (run.get("head_sha") or "")[:7],
                "event": run.get("event") or "-",
                "conclusion": run.get("conclusion") or run.get("status") or "-",
                "minutes": minutes_of(run),
            }
        )
    return rows


def stat_line(rows):
    """中位/最短/最长（只算有读数的拍）；空表回 None。"""
    vals = [r["minutes"] for r in rows if r["minutes"] is not None]
    if not vals:
        return None
    return (
        f"中位 {statistics.median(vals):.1f} min / 最短 {min(vals):.1f} / "
        f"最长 {max(vals):.1f}（{len(vals)} 拍有读数）"
    )


def render(name, rows, notice):
    """逐拍一行 + 统计一行；notice 档加 `::notice` 前缀（公开注解面可回读）。"""
    prefix = "::notice title=ci-duration::" if notice else ""
    stat = stat_line(rows)
    lines = [f"{prefix}{name}: {stat}" if stat else f"{prefix}{name}: 无有效读数"]
    for r in rows:
        mins = "无读数" if r["minutes"] is None else f"{r['minutes']:.1f} min"
        lines.append(
            f"{prefix}{name} {r['sha']} [{r['event']}] {r['conclusion']} {mins}"
        )
    return lines


def self_test():
    """三例：中位/极值、缺 started 回 None、空表回 None。"""
    cases = (
        ("统计行", [{"minutes": 40.0}, {"minutes": 80.0}, {"minutes": 44.0}],
         "中位 44.0 min / 最短 40.0 / 最长 80.0（3 拍有读数）"),
        ("缺 started", [{"minutes": None}], None),
        ("空表", [], None),
    )
    ok = True
    for label, rows, want in cases:
        got = stat_line(rows)
        passed = got == want
        ok = ok and passed
        print(("PASS  " if passed else "FAIL  ") + f"ci_dur 自检：{label}（{got!r}）")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workflow", default="buildroot.yml")
    ap.add_argument("--repo", default=DEFAULT_REPO)
    ap.add_argument("--limit", type=int, default=8)
    ap.add_argument("--notice", action="store_true", help="输出 ::notice 注解行")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    url = f"{API}/repos/{a.repo}/actions/workflows/{a.workflow}/runs?per_page={a.limit}"
    try:
        data = api(url)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
        print(f"ci_dur: 取数失败 {url}: {e}", file=sys.stderr)
        return 2
    runs = data.get("workflow_runs") or []
    if not runs:
        print(f"ci_dur: {a.workflow} 尚无 run（新入册或从未触发）")
        return 0
    for line in render(a.workflow, rows_of(runs, a.limit), a.notice):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
