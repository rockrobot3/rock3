#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""判据件自检判定环（批1006，机制单点）：try-call 判等 + 逐例点名。

`call_fn(arg)` 抛 ValueError 即记 "raise" 哨兵，否则取返回值与期望判等；
逐例 PASS/FAIL（前缀进行首），全过回 0。只收真同构件——命中数型
（gate_entry.run_scan_cases）与预计算型（ci_busy，cases 已含 got）各自
另有形状，按批983 复用边界裁定不并。
"""


def run_raise_cases(call_fn, cases, prefix):
    """表驱动自检判定环：cases 每例 `(名字, 参数, 期望)`。"""
    ok = True
    for name, arg, expect in cases:
        try:
            got = call_fn(arg)
        except ValueError:
            got = "raise"
        passed = got == expect
        ok = ok and passed
        print(("PASS  " if passed else "FAIL  ") + prefix + "：" + name)
    return 0 if ok else 1
