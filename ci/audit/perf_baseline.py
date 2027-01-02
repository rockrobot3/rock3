#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""性能基线门（质量项 6 雏形）：sim-chain 稳态摘要 ↔ 基线上限对账。

口径：
- 读 sim-chain 日志里的 `稳态摘要：` 行（`k=v`，数值可带 ms/us 后缀，取整数）；
- 读 `ci/baseline/perf-baseline.toml` 的 `[sim_chain.ceiling]`，逐键判
  `实测 ≤ 上限`；`since_max_ms/peak_max_ms/boot_max_ms` 与摘要键名
  `since_max/peak_max/boot_max` 一一映射；缺摘要、缺键、越界一律 fail-closed 红；
- 同时打印与 `observed` 的差值（只观测提示，不改变判据），用于趋势对账；
- 自检覆盖：达标 PASS、峰值越界必红、缺摘要必红、缺键必红。

用法：perf_baseline.py --log <sim-chain.log> --baseline <toml> | --self-test
"""

import pathlib
import re
import sys
import tempfile
import tomllib

KEYMAP = {
    "since_max_ms": "since_max",
    "peak_max_ms": "peak_max",
    "boot_max_ms": "boot_max",
    "fd": "fd",
    "wr": "wr",
    "slow": "slow",
}
LINE_RE = re.compile(r"^稳态摘要：\s*(.*)$")
TOKEN_RE = re.compile(r"([a-z_]+)=([0-9]+)(?:ms|us)?")


def _summary(text):
    """从日志文本取最后一条稳态摘要 → {k: int} 或 None。"""
    found = None
    for raw in text.splitlines():
        m = LINE_RE.match(raw.strip())
        if m:
            found = {k: int(v) for k, v in TOKEN_RE.findall(m.group(1))}
    return found


def _base(path):
    data = tomllib.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    sc = data.get("sim_chain", {})
    return sc.get("observed", {}), sc.get("ceiling", {})


def _check(text, path):
    obs, ceil = _base(path)
    got = _summary(text)
    if not got:
        return ["缺稳态摘要行（fail-closed：没测不算健康）"], {}
    if not ceil:
        return ["基线缺 [sim_chain.ceiling]"], {}
    msgs, deltas = [], {}
    for ck, sk in KEYMAP.items():
        if ck not in ceil:
            msgs.append(f"基线缺上限键 {ck}")
            continue
        if sk not in got:
            msgs.append(f"摘要缺键 {sk}")
            continue
        if got[sk] > int(ceil[ck]):
            msgs.append(f"{sk}={got[sk]} 超上限 {ceil[ck]}")
        if ck in obs:
            deltas[f"{sk}(obs={obs[ck]})"] = got[sk] - int(obs[ck])
    return msgs, deltas


def _run(path, baseline):
    if not pathlib.Path(baseline).is_file():
        print(f"FAIL  perf-baseline: 缺基线 {baseline}")
        return 1
    text = pathlib.Path(path).read_text(encoding="utf-8", errors="ignore")
    msgs, deltas = _check(text, baseline)
    if msgs:
        for m in msgs:
            print("FAIL  perf-baseline: " + m)
        return 1
    d = " ".join(f"{k}={v:+d}" for k, v in deltas.items())
    print(f"PASS  perf-baseline: sim-chain 稳态摘要达标（相对观测基线 {d or '无变化'}）")
    return 0


def self_test():
    with tempfile.TemporaryDirectory() as td:
        b = pathlib.Path(td) / "b.toml"
        b.write_text(
            """[sim_chain]
[sim_chain.observed]
since_max_ms = 200
peak_max_ms = 233
boot_max_ms = 54
fd = 0
wr = 0
slow = 0
[sim_chain.ceiling]
since_max_ms = 300
peak_max_ms = 300
boot_max_ms = 500
fd = 0
wr = 0
slow = 0
""",
            encoding="utf-8",
        )
        good = "稳态摘要：tick=200ms since_max=200ms peak_max=233ms fd=0 wr=0 slow=0 boot_max=54\n"
        if _check(good, b)[0]:
            print("FAIL  self-test 好例误报", _check(good, b)[0])
            return 1
        bad = good.replace("peak_max=233ms", "peak_max=301ms")
        if not any("超上限" in m for m in _check(bad, b)[0]):
            print("FAIL  self-test 越界未拦住")
            return 1
        if not any("缺稳态摘要" in m for m in _check("no line\n", b)[0]):
            print("FAIL  self-test 缺摘要未拦住")
            return 1
        miss = "稳态摘要：tick=200ms since_max=200ms fd=0 wr=0 slow=0 boot_max=54\n"
        if not any("缺键 peak_max" in m for m in _check(miss, b)[0]):
            print("FAIL  self-test 缺键未拦住")
            return 1
    print("PASS  self-test 好例零误报 + 越界/缺摘要/缺键必红")
    return 0


def main():
    argv = sys.argv[1:]
    if "--self-test" in argv:
        return self_test()
    if "--log" not in argv or "--baseline" not in argv:
        print("FAIL  perf_baseline 用法：--log <log> --baseline <toml> | --self-test")
        return 2
    log = argv[argv.index("--log") + 1]
    base = argv[argv.index("--baseline") + 1]
    return _run(log, base)


if __name__ == "__main__":
    raise SystemExit(main())
