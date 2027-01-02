#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""性能基线门（质量项 6 雏形 + F1 扩展）：sim-chain 稳态/启动基线 + sim-assemble。

口径：
- sim-chain 日志：读 `稳态摘要：` 行（k=v，带 ms/us 后缀）与 `启动基线：` 行
  （模块数 + boot_ms 首/末/最大/全列），逐键与 `perf-baseline.toml` 上限比对；
- `--assemble-log`：读 `装配演练 OK：N 个 face 模块全 running + denied_publish = M`
  结论行，模块数须 ≥ 下限、denied_publish 须 ≤ 上限；
- 缺摘要/缺启动基线/缺结论行/缺键/越界一律 fail-closed 红；观测差值只提示不改判；
- 自检覆盖两模式的达标与越界/缺行/缺键反证。

用法：
  perf_baseline.py --log <sim-chain.log> --baseline <toml>
  perf_baseline.py --assemble-log <sim-assemble.log> --baseline <toml>
  perf_baseline.py --self-test
"""

import pathlib
import re
import sys
import tempfile
import time
import tomllib

_KEY_PAIRS = (
    "tick_ms:tick since_max_ms:since_max peak_max_ms:peak_max boot_max_ms:boot_max "
    "log_max_us:log_max_us rss_kb:rss_kb threads:threads fds:fds fd:fd wr:wr slow:slow"
).split()
KEYMAP = dict(p.split(":") for p in _KEY_PAIRS)
TREND_KEYS = ("tick", "since_max", "peak_max", "boot_max", "log_max_us", "rss_kb", "threads", "fds")
RES_KEYS = ("rss_kb", "threads", "fds")
LINE_RE = re.compile(r"^稳态摘要：\s*(.*)$")
TOKEN_RE = re.compile(r"([a-z_]+)=([0-9]+)(?:ms|us)?")
LAUNCH_RE = re.compile(
    r"^启动基线：注册\s*(\d+)\s*个.*?boot_ms\s*首=(\d+)\s*末=(\d+)\s*最大=(\d+)\s*全列=\[([0-9,\s]*)\]"
)
ASSEM_RE = re.compile(r"装配演练 OK：\s*(\d+)\s*个 face 模块全 running\s*\+\s*denied_publish\s*=\s*(\d+)")
RES_RE = re.compile(r"^装配资源基线：\s*rss_kb=(\d+)\s+threads=(\d+)\s+fds=(\d+)")


def _summary(text):
    found = None
    for raw in text.splitlines():
        m = LINE_RE.match(raw.strip())
        if m:
            found = {k: int(v) for k, v in TOKEN_RE.findall(m.group(1))}
    return found


def _launch(text):
    for raw in reversed(text.splitlines()):
        m = LAUNCH_RE.match(raw.strip())
        if m:
            return {
                "modules": int(m.group(1)),
                "first": int(m.group(2)),
                "last": int(m.group(3)),
                "max": int(m.group(4)),
            }
    return None


def _assemble(text):
    for raw in reversed(text.splitlines()):
        m = ASSEM_RE.search(raw)
        if m:
            return int(m.group(1)), int(m.group(2))
    return None


def _res_line(text):
    for raw in reversed(text.splitlines()):
        m = RES_RE.match(raw.strip())
        if m:
            return {k: int(m.group(i + 1)) for i, k in enumerate(RES_KEYS)}
    return None


def _check_res(got, cfg):
    if got is None:
        return ["缺装配资源基线行（F2：RSS/线程/fd 未采样）"]
    ceil = cfg.get("ceiling", {})
    msgs = []
    for k in RES_KEYS:
        if k not in ceil:
            msgs.append(f"资源基线缺上限键 {k}")
        elif got[k] > int(ceil[k]):
            msgs.append(f"资源 {k}={got[k]} 超上限 {ceil[k]}")
    return msgs


def _trend_ttl():
    return "ts=" + time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _trend_apply(path, got):
    p = pathlib.Path(path)
    rows = []
    if p.is_file():
        for raw in p.read_text(encoding="utf-8", errors="ignore").splitlines()[-10:]:
            d = {k: int(v) for k, v in re.findall(r"([a-z_]+)=([0-9]+)", raw)}
            if d:
                rows.append(d)
    line = _trend_ttl() + " " + " ".join(f"{k}={got.get(k, 0)}" for k in TREND_KEYS)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError as e:
        return None, f"趋势文件不可写 {path}: {e}"
    if not rows:
        return "首拍记账（尚无历史样本）", ""
    avg = {k: sum(r.get(k, 0) for r in rows) // len(rows) for k in TREND_KEYS}
    txt = " ".join(f"{k}={avg[k]}" for k in TREND_KEYS)
    return f"近{len(rows)}拍均值 {txt}", ""


def _base(path):
    data = tomllib.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    return data.get("sim_chain", {}), data.get("sim_assemble", {})


def _check_launch(got, launch, msgs):
    if got is None:
        msgs.append("缺启动基线行（fail-closed：没测启动不算健康）")
        return
    obs = launch.get("observed", {})
    ceil = launch.get("ceiling", {})
    if "modules_min" in ceil and got["modules"] < int(ceil["modules_min"]):
        msgs.append(f"模块数 {got['modules']} < 下限 {ceil['modules_min']}")
    if "boot_max_ms" in ceil and got["max"] > int(ceil["boot_max_ms"]):
        msgs.append(f"启动最大 {got['max']}ms 超上限 {ceil['boot_max_ms']}")
    if got["first"] > got["last"] or got["last"] > got["max"]:
        msgs.append("启动序列不自洽（首<=末<=最大 不成立）")
    if "modules" in obs and got["modules"] != int(obs["modules"]):
        msgs.append(f"启动模块数漂移：实测 {got['modules']} / 观测 {obs['modules']}")


def _check_chain(text, chain):
    obs, ceil = chain.get("observed", {}), chain.get("ceiling", {})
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
    if "launch" in chain:
        _check_launch(_launch(text), chain["launch"], msgs)
    return msgs, deltas


def _check_assemble(text, asm):
    got = _assemble(text)
    if got is None:
        return ["缺装配演练结论行（fail-closed）"]
    mods, denied = got
    ceil = asm.get("ceiling", {})
    obs = asm.get("observed", {})
    msgs = []
    if mods < int(ceil.get("modules_min", 0)):
        msgs.append(f"face 模块数 {mods} < 下限 {ceil.get('modules_min')}")
    if denied > int(ceil.get("denied_publish", 0)):
        msgs.append(f"denied_publish={denied} 超上限 {ceil.get('denied_publish')}")
    if "modules" in obs and mods != int(obs["modules"]):
        msgs.append(f"模块数漂移：实测 {mods} / 观测 {obs['modules']}")
    return msgs + _check_res(_res_line(text), asm.get("resource", {}))


def _run(log, baseline, assemble=False, trend=""):
    if not pathlib.Path(baseline).is_file():
        print(f"FAIL  perf-baseline: 缺基线 {baseline}")
        return 1
    text = pathlib.Path(log).read_text(encoding="utf-8", errors="ignore")
    chain, asm = _base(baseline)
    if assemble:
        msgs = _check_assemble(text, asm)
        if msgs:
            for m in msgs:
                print("FAIL  perf-baseline(assemble): " + m)
            return 1
        print("PASS  perf-baseline(assemble): sim-assemble 六模块 + 资源基线达标")
        return 0
    msgs, deltas = _check_chain(text, chain)
    if msgs:
        for m in msgs:
            print("FAIL  perf-baseline: " + m)
        return 1
    d = " ".join(f"{k}={v:+d}" for k, v in deltas.items())
    print(
        f"PASS  perf-baseline: sim-chain 稳态/启动/资源基线达标"
        f"（相对观测基线 {d or '无变化'}）"
    )
    if trend:
        msg, err = _trend_apply(trend, _summary(text) or {})
        if err:
            print("FAIL  perf-baseline(trend): " + err)
            return 1
        print("PASS  perf-baseline(trend): " + msg)
    return 0


BASE_TXT = """
[sim_chain]
[sim_chain.observed]
tick_ms = 200
since_max_ms = 200
peak_max_ms = 233
boot_max_ms = 54
log_max_us = 11
rss_kb = 1000
threads = 10
fds = 20
fd = 0
wr = 0
slow = 0
[sim_chain.ceiling]
tick_ms = 200
since_max_ms = 300
peak_max_ms = 300
boot_max_ms = 500
log_max_us = 50000
rss_kb = 262144
threads = 64
fds = 512
fd = 0
wr = 0
slow = 0
[sim_chain.launch]
[sim_chain.launch.observed]
modules = 4
[sim_chain.launch.ceiling]
modules_min = 4
boot_max_ms = 500
[sim_assemble]
[sim_assemble.observed]
modules = 6
denied_publish = 0
[sim_assemble.ceiling]
modules_min = 6
denied_publish = 0
[sim_assemble.resource.observed]
rss_kb = 1000
threads = 10
fds = 20
[sim_assemble.resource.ceiling]
rss_kb = 262144
threads = 64
fds = 512
"""
GOOD = (
    "稳态摘要：tick=200ms since_max=200ms peak_max=233ms fd=0 wr=0 slow=0 log_max_us=11 "
    "br=0 boot_max=54 rss_kb=1000 threads=10 fds=20\n"
    "启动基线：注册 4 个产品模块（不含观察者），boot_ms 首=6 末=54 最大=54 全列=[6,51,54,54]\n"
)
GOOD_ASM = (
    "装配演练 OK：6 个 face 模块全 running + denied_publish = 0\n"
    "装配资源基线：rss_kb=1000 threads=10 fds=20\n"
)


def _chain_bad_cases():
    return [
        (GOOD.replace("peak_max=233ms", "peak_max=301ms"), "超上限"),
        ("no line\n", "缺稳态摘要"),
        ("稳态摘要：tick=200ms since_max=200ms fd=0 wr=0 slow=0 boot_max=54\n", "缺键 peak_max"),
        (GOOD.replace(" rss_kb=1000", ""), "缺键 rss_kb"),
        (GOOD.replace("rss_kb=1000", "rss_kb=399999"), "rss_kb=399999 超上限"),
        (GOOD.replace("tick=200ms", "tick=201ms"), "tick=201 超上限"),
        (GOOD.splitlines()[0] + "\n", "缺启动基线"),
        (GOOD.replace("最大=54", "最大=600"), "启动最大"),
    ]


def _test_chain(chain):
    msgs = _check_chain(GOOD, chain)[0]
    if msgs:
        return f"好例误报 {msgs}"
    for bad, needle in _chain_bad_cases():
        if not any(needle in m for m in _check_chain(bad, chain)[0]):
            return f"未拦住: {needle}"
    return ""


def _test_asm(asm):
    if _check_assemble(GOOD_ASM, asm):
        return f"装配好例误报 {_check_assemble(GOOD_ASM, asm)}"
    bad = GOOD_ASM.replace("denied_publish = 0", "denied_publish = 2")
    if not any("denied_publish" in m for m in _check_assemble(bad, asm)):
        return "装配 denied_publish 未拦住"
    if not any("缺装配演练结论" in m for m in _check_assemble("nothing\n", asm)):
        return "装配缺行未拦住"
    if not any("缺装配资源" in m for m in _check_assemble(GOOD_ASM.splitlines()[0], asm)):
        return "装配缺资源行未拦住"
    bad_res = GOOD_ASM.replace("rss_kb=1000", "rss_kb=399999")
    if not any("超上限" in m for m in _check_assemble(bad_res, asm)):
        return "装配资源越界未拦住"
    return ""


def self_test():
    with tempfile.TemporaryDirectory() as td:
        b = pathlib.Path(td) / "b.toml"
        b.write_text(BASE_TXT, encoding="utf-8")
        chain, asm = _base(b)
        for why in (_test_chain(chain), _test_asm(asm)):
            if why:
                print("FAIL  self-test " + why)
                return 1
        got = _summary(GOOD) or {}
        tp = pathlib.Path(td) / "trend.tsv"
        m1, e1 = _trend_apply(tp, got)
        m2, e2 = _trend_apply(tp, got)
        if e1 or e2 or "首拍" not in m1 or "近1拍均值" not in m2:
            print(f"FAIL  self-test 趋势汇总异常: {m1} / {m2} / {e1}{e2}")
            return 1
    print("PASS  self-test 稳态/启动/资源/趋势 好例零误报 + 越界/缺行/缺键/漂移必红")
    return 0


def main():
    argv = sys.argv[1:]
    if "--self-test" in argv:
        return self_test()
    if "--baseline" not in argv:
        print("FAIL  perf_baseline 用法：--log/--assemble-log <log> --baseline <toml> | --self-test")
        return 2
    base = argv[argv.index("--baseline") + 1]
    if "--assemble-log" in argv:
        return _run(argv[argv.index("--assemble-log") + 1], base, assemble=True)
    if "--log" not in argv:
        print("FAIL  perf_baseline 用法：--log/--assemble-log <log> --baseline <toml> | --self-test")
        return 2
    trend = argv[argv.index("--trend") + 1] if "--trend" in argv else ""
    return _run(argv[argv.index("--log") + 1], base, trend=trend)


if __name__ == "__main__":
    raise SystemExit(main())
