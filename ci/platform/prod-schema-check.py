#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""S47-1 产线供给契约校验：schema 自身合法 + 示例通过 + 关键负例被拒。"""

import copy
import json
import pathlib
import sys

from jsonschema import Draft202012Validator

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCHEMA = ROOT / "rock3-contracts" / "prod" / "provisioning.schema.json"
EXAMPLE = ROOT / "rock3-contracts" / "prod" / "examples" / "provisioning-valid.json"


def negative_cases(valid):
    def make(patch):
        doc = copy.deepcopy(valid)
        patch(doc)
        return doc

    def set_cal(doc, key, value):
        doc["calibration"][key] = value

    return [
        ("缺 sn", make(lambda d: d.pop("sn"))),
        ("MAC 小写", make(lambda d: d.__setitem__("wifi_mac", "aa:bb:cc:dd:ee:01"))),
        ("未知渠道", make(lambda d: d.__setitem__("channel", "canary"))),
        ("夹带密钥明文", make(lambda d: d.__setitem__("private_key", "BEGIN PRIVATE KEY"))),
        ("schema 版本不符", make(lambda d: d.__setitem__("schema", "rock3.provisioning.v0"))),
        ("对比度越界", make(lambda d: set_cal(d, "oled_contrast", 256))),
    ]


def main():
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    valid = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    v = Draft202012Validator(schema)
    errs = list(v.iter_errors(valid))
    if errs:
        print(f"FAIL 示例被拒: {errs[0].message}")
        return 1
    for name, doc in negative_cases(valid):
        if not list(v.iter_errors(doc)):
            print(f"FAIL 负例未拒: {name}")
            return 1
    print("PASS provisioning schema（示例 1 + 负例 6）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
