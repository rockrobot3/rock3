#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""unsafe 台账门（质量项 4）：按面登记生产面 unsafe 出现次数，机制核面必须为 0。

口径：
- 扫描 rock3-base / rock3-tools / rock3-modules 下 `.rs` 生产面（跳过 tests 路径、
  tests.rs、test_support.rs、target/.embuild/node_modules）；按 `unsafe` 关键字
  出现次数（标识符名不算）归入面（crate 级路径）。
- 台账 `ci/baseline/unsafe-ledger.txt` 逐面记录次数与归属说明；源码与台账逐面
  精确相等（新增/漂移/陈旧均红，下降须同批改账——只降不升的账面一致形态）。
- 机制核面（`rock3-base/runtime/mechanisms`、`rock3-base/runtime/kernel`、
  `rock3-modules/*/atoms`）必须零 unsafe：出现任何一处即红（质量目标立项）。
- 自检：好例零误报、机制核 unsafe 必红、计数漂移必红、未入账面必红。

用法：unsafe_ledger.py [--root .] [--write] [--self-test]
"""

import argparse
import pathlib
import re

KEY = re.compile(r"(?<![A-Za-z0-9_])unsafe(?![A-Za-z0-9_])")
SKIP = ("/tests/", "/target/", "/.embuild/", "/node_modules/", "/.git/")
SKIP_NAME = ("tests.rs", "test_support.rs", "tests_session.rs")
LEDGER = "ci/baseline/unsafe-ledger.txt"
REASONS = {
    "rock3-base/runtime/platform": "平台 HAL/FFI 适配层（真实硬件与 sys 调用边界）",
    "rock3-base/runtime/protocols": "协议侧 sys/FFI（uds/uart/持久化边界）",
    "rock3-base/runtime/services": "服务侧 sys/FFI（rrd/看门狗/信号边界）",
    "rock3-modules/rr3-interact": "面板适配层 linux fd/sys 调用（exec/audit 自检）",
    "rock3-tools/cli/rr3-flash": "烧录工具平台调用（块设备/分区 ioctl）",
    "rock3-tools/cli/rr3-prod": "产线工具平台调用",
    "rock3-tools/firmware/esp32-periph-base": "ESP-IDF FFI 适配层（NVS/httpd/I2S/日志环）",
    "rock3-tools/firmware/espidf-sentinel": "哨兵探针 FFI 适配",
    "rock3-tools/firmware/espidf-std-hello": "IDF std 示例 FFI",
    "rock3-tools/firmware/pi-periph-base": "Pi 档平台适配",
    "rock3-tools/services/rr3-bridge": "桥接平台调用",
}


def _area(rel):
    p = rel.split("/")
    if p[0] == "rock3-modules" and len(p) >= 2:
        return "/".join(p[:2])
    if p[0] == "rock3-tools":
        if len(p) >= 3 and p[1] in ("firmware", "libs", "services", "sim", "cli", "probes"):
            return "/".join(p[:3])
        return "/".join(p[:2])
    if p[0] == "rock3-base" and p[1] == "runtime" and len(p) >= 3:
        return "/".join(p[:3])
    return "/".join(p[:2])


def _is_mech(rel):
    return (
        rel.startswith("rock3-base/runtime/mechanisms/")
        or rel.startswith("rock3-base/runtime/kernel/")
        or "/atoms/" in rel
    )


def _scan(root):
    """返回 ({面: 次数}, 机制核违规行列表)。"""
    areas, mech = {}, []
    for top in ("rock3-base", "rock3-tools", "rock3-modules"):
        base = root / top
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*.rs")):
            rel = p.relative_to(root).as_posix()
            if any(k in "/" + rel for k in SKIP) or p.name in SKIP_NAME:
                continue
            n = len(KEY.findall(p.read_text(encoding="utf-8", errors="ignore")))
            if not n:
                continue
            if _is_mech(rel):
                mech.append(f"{rel}: {n} 处 unsafe（机制核必须 0）")
            a = _area(rel)
            areas[a] = areas.get(a, 0) + n
    return areas, mech


def _ledger(root):
    p = root / LEDGER
    if not p.is_file():
        return {}, [f"缺台账 {LEDGER}"]
    out, errs = {}, []
    for i, raw in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        head, sep, why = line.partition("|")
        parts = head.split()
        if not sep or not why.strip() or len(parts) != 2 or not parts[1].isdigit():
            errs.append(f"{LEDGER}:{i}: 行形坏（需 `<面> <次数> | <说明>`）")
            continue
        out[parts[0]] = int(parts[1])
    return out, errs


def _check(root):
    got, mech = _scan(root)
    led, errs = _ledger(root)
    msgs = errs + mech
    for a in sorted(set(got) | set(led)):
        g, l = got.get(a, 0), led.get(a, 0)
        if g == l:
            continue
        if l == 0:
            msgs.append(f"未入账面 {a}：{g} 处 unsafe（同批改 unsafe-ledger.txt）")
        elif g == 0:
            msgs.append(f"台账陈旧 {a}：记 {l} 处，源码已无（同批删账）")
        else:
            msgs.append(f"计数漂移 {a}：源码 {g} / 台账 {l}")
    return msgs, got, led


def _write(root):
    got, _ = _scan(root)
    lines = [
        "# unsafe 台账（质量项4；门 ⑪ 执法）",
        "# 口径：生产面 `unsafe` 出现次数按面精确入账（测试面/构建面不计）；",
        "# 机制核面（mechanisms/kernel/atoms）必须为 0，由门禁硬判。",
        "# 行形：<面> <次数> | <归属说明>",
        "",
    ]
    for a in sorted(got):
        lines.append(f"{a} {got[a]} | {REASONS.get(a, '平台/FFI 适配边界')}")
    p = root / LEDGER
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


def _mk(root, with_mech=False, bad_area=False):
    p = root / "rock3-base/runtime/platform"
    p.mkdir(parents=True, exist_ok=True)
    (p / "a.rs").write_text("fn f() { unsafe { } }\n", encoding="utf-8")
    if with_mech:
        m = root / "rock3-base/runtime/mechanisms"
        m.mkdir(parents=True, exist_ok=True)
        (m / "m.rs").write_text("fn f() { unsafe { } }\n", encoding="utf-8")
    if bad_area:
        q = root / "rock3-tools/cli/x"
        q.mkdir(parents=True, exist_ok=True)
        (q / "b.rs").write_text("fn f() { unsafe { } }\n", encoding="utf-8")
    (root / LEDGER).parent.mkdir(parents=True, exist_ok=True)
    (root / LEDGER).write_text(
        "rock3-base/runtime/platform 1 | 平台适配\n", encoding="utf-8"
    )


def self_test():
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        d = pathlib.Path(td)
        _mk(d)
        if _check(d)[0]:
            print("FAIL  self-test 好例误报", _check(d)[0])
            return 1
        _mk(d / "m", with_mech=True)
        msgs = _check(d / "m")[0]
        if not any("机制核必须 0" in x for x in msgs):
            print("FAIL  self-test 机制核 unsafe 未拦住", msgs)
            return 1
        _mk(d / "u", bad_area=True)
        msgs = _check(d / "u")[0]
        if not any("未入账面" in x for x in msgs):
            print("FAIL  self-test 未入账面未拦住", msgs)
            return 1
        _mk(d / "c")
        (d / "c/rock3-base/runtime/platform/a.rs").write_text(
            "fn f() { unsafe { } unsafe { } }\n", encoding="utf-8"
        )
        msgs = _check(d / "c")[0]
        if not any("计数漂移" in x for x in msgs):
            print("FAIL  self-test 计数漂移未拦住", msgs)
            return 1
    print("PASS  self-test 好例零误报 + 机制核/未入账/漂移必红")
    return 0


def main():
    ap = argparse.ArgumentParser(description="unsafe 台账门")
    ap.add_argument("--root", default=".")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    root = pathlib.Path(args.root)
    if args.self_test:
        return self_test()
    if args.write:
        p = _write(root)
        print(f"WROTE  {p}")
        return 0
    msgs, got, led = _check(root)
    if msgs:
        for m in msgs:
            print("FAIL  " + m)
        return 1
    print(
        f"PASS  unsafe_ledger: {len(led)} 面 / {sum(led.values())} 处已入账；"
        f"机制核面 0 unsafe（mechanisms/kernel/atoms）"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
