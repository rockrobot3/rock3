#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""协议契约门公共 CLI 骨架（U12）：面板/终端协议门共用的 --self-test 分派与退出码。"""

import argparse


def rr3_proto_main(check_all, self_test, label, neg_count):
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        if not self_test():
            return 1
        print(f"PASS {label} 自检（非法 schema/词表漂移/负例 {neg_count}）")
        return 0
    return 0 if check_all() else 1
