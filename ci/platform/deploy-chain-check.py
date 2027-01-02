#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""部署链规格门（U12 / §0.22.6）：deploy/deploy-chain.toml 形状/词表 + 八环节顺序与
rr3-flash 落地命令在册对账 + 七目标集与 ota-targets/image-manifest 同集 + 负例自检。
用法：python3 ci/platform/deploy-chain-check.py [--self-test]；退出码 0=全过，1=失败。
"""

import argparse
import copy
import pathlib
import re
import sys
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[2]
CHAIN = ROOT / "rock3-contracts" / "deploy" / "deploy-chain.toml"
OTA = ROOT / "rock3-contracts" / "deploy" / "ota-targets.toml"
MANIFEST = ROOT / "rock3-contracts" / "deploy" / "image-manifest.toml"
MAIN = ROOT / "rock3-tools" / "cli" / "rr3-flash" / "src" / "main.rs"
STAGES = ["bootstrap", "detect", "fetch", "flash", "verify-boot", "connect", "logs", "build"]
STAGE_KEYS = {"id", "order", "entry", "backing", "status", "acceptance", "failure_hint"}
TARGET_KEYS = {"id", "class", "flash", "update", "note"}
CLASSES = {"safe", "terminal", "distro", "cognition"}
FLASHES = {"serial", "block", "bundle"}
UPDATES = {"line-only", "ota-push", "ota-or-module", "module-update"}
CLASS_OF = {
    "esp32-classic": "safe",
    "esp32-s3": "terminal",
    "k1": "cognition",
    "k3": "cognition",
    "rk3566": "distro",
    "pi4b": "distro",
    "host-distro": "distro",
}
FLASH_OF = {
    "esp32-classic": "serial",
    "esp32-s3": "serial",
    "host-distro": "bundle",
    "rk3566": "block",
    "pi4b": "block",
    "k1": "block",
    "k3": "block",
}


def rr3_flash_cmds(text):
    m = re.search(r"const RR3_CMDS:[^=]*=\s*\[(.*?)\];", text, re.S)
    if not m:
        return set()
    return set(re.findall(r'\("([a-z0-9-]+)",\s*(?:cmds::|rr3_cmd_)\w+\)', m.group(1)))


def header_errs(doc, contract_version):
    errs = []
    if doc.get("schema_version") != 1 or doc.get("schema") != "deploy-chain":
        errs.append("schema_version/schema 不符（须 1 / deploy-chain）")
    if doc.get("contract_version") != contract_version:
        errs.append(f"contract_version 与 image-manifest 不一致: {doc.get('contract_version')!r}")
    ent = doc.get("entry") or {}
    if ent.get("tool") != "rr3-flash" or ent.get("family") != "rr3-flash dev":
        errs.append(f"entry 入口约定不符: {ent!r}")
    return errs


def stage_back_errs(sid, s, cmds):
    back = s["backing"]
    errs = []
    if not isinstance(back, list) or any(b not in cmds for b in back):
        errs.append(f"stage {sid} backing 含不在册命令: {back!r}")
    if s["status"] == "landed" and not back:
        errs.append(f"stage {sid} 标 landed 但无落地命令")
    return errs


def stage_text_errs(sid, s):
    errs = []
    for key in ("acceptance", "failure_hint"):
        if not isinstance(s[key], str) or not s[key].strip():
            errs.append(f"stage {sid} {key} 不得为空")
    return errs


def stage_row_errs(s, i, cmds):
    if not isinstance(s, dict) or set(s) != STAGE_KEYS:
        return [f"stage #{i} 键集漂移"]
    sid = s["id"]
    errs = []
    if s["order"] != i + 1:
        errs.append(f"stage {sid} order 须为 {i + 1}: {s['order']!r}")
    if s["entry"] != f"rr3-flash dev {sid}":
        errs.append(f"stage {sid} entry 须为 rr3-flash dev {sid}: {s['entry']!r}")
    if s["status"] not in {"landed", "planned"}:
        errs.append(f"stage {sid} status 非法: {s['status']!r}")
    return errs + stage_back_errs(sid, s, cmds) + stage_text_errs(sid, s)


def stage_errs(doc, cmds):
    stages = doc.get("stage")
    if not isinstance(stages, list) or len(stages) != len(STAGES):
        return [f"stage 须为 {len(STAGES)} 环节"]
    errs, ids = [], []
    for i, s in enumerate(stages):
        errs += stage_row_errs(s, i, cmds)
        if isinstance(s, dict):
            ids.append(s.get("id"))
    if ids != STAGES:
        errs.append(f"stage 顺序/命名须为 {STAGES}")
    return errs


def target_row_errs(t, i):
    if not isinstance(t, dict) or set(t) != TARGET_KEYS:
        return [f"target #{i} 键集漂移"]
    tid = t["id"]
    errs = []
    if t["class"] not in CLASSES or CLASS_OF.get(tid) != t["class"]:
        errs.append(f"target {tid} class 非法或漂移: {t['class']!r}")
    if t["flash"] not in FLASHES or FLASH_OF.get(tid) != t["flash"]:
        errs.append(f"target {tid} flash 非法或漂移: {t['flash']!r}")
    if t["update"] not in UPDATES:
        errs.append(f"target {tid} update 非法: {t['update']!r}")
    if not isinstance(t["note"], str) or not t["note"].strip():
        errs.append(f"target {tid} note 不得为空")
    return errs


def target_errs(doc, ota_ids, man_ids):
    targets = doc.get("target")
    if not isinstance(targets, list):
        return ["target 缺失"]
    errs, ids = [], []
    for i, t in enumerate(targets):
        errs += target_row_errs(t, i)
        if isinstance(t, dict):
            ids.append(t.get("id"))
    if len(ids) != len(set(ids)):
        errs.append("target id 重复")
    if set(ids) != ota_ids or set(ids) != man_ids:
        errs.append(f"target 集与 ota-targets/image-manifest 不同集: {sorted(set(ids))}")
    return errs


def check_doc(doc, cmds, ota_ids, man_ids, contract_version):
    return (
        header_errs(doc, contract_version)
        + stage_errs(doc, cmds)
        + target_errs(doc, ota_ids, man_ids)
    )


def load_ctx():
    chain = tomllib.loads(CHAIN.read_text(encoding="utf-8"))
    ota = tomllib.loads(OTA.read_text(encoding="utf-8"))
    man = tomllib.loads(MANIFEST.read_text(encoding="utf-8"))
    cmds = rr3_flash_cmds(MAIN.read_text(encoding="utf-8"))
    ota_ids = {t["id"] for t in ota.get("target", [])}
    man_ids = {t["id"] for t in man.get("target", [])}
    return chain, cmds, ota_ids, man_ids, man.get("contract_version")


def mutations(chain):
    def st(d, i, k, v):
        d["stage"][i][k] = v

    return [
        ("schema 不符", lambda d: d.__setitem__("schema", "deploy-chain-x")),
        ("contract_version 漂移", lambda d: d.__setitem__("contract_version", "0.0.9")),
        ("环节数不足", lambda d: d["stage"].pop()),
        ("环节顺序错", lambda d: st(d, 0, "order", 2)),
        ("入口命令漂移", lambda d: st(d, 0, "entry", "rr3-flash bootstrap")),
        ("状态非法", lambda d: st(d, 0, "status", "done")),
        ("落地环节缺 backing", lambda d: st(d, 3, "backing", [])),
        ("backing 命令不在册", lambda d: st(d, 0, "backing", ["ghost"])),
        ("验收文案为空", lambda d: st(d, 0, "acceptance", " ")),
        ("目标缺行", lambda d: d["target"].pop()),
        ("目标 class 漂移", lambda d: d["target"][0].__setitem__("class", "terminal")),
        ("目标 flash 漂移", lambda d: d["target"][0].__setitem__("flash", "block")),
        ("目标 update 非法", lambda d: d["target"][0].__setitem__("update", "auto")),
        ("目标 id 重复", lambda d: d["target"].append(copy.deepcopy(d["target"][0]))),
        ("目标夹带字段", lambda d: d["target"][0].__setitem__("extra", True)),
    ]


def self_test():
    chain, cmds, ota_ids, man_ids, ver = load_ctx()
    if check_doc(chain, cmds, ota_ids, man_ids, ver):
        print("FAIL self-test 正例被拒")
        return False
    for label, fn in mutations(chain):
        d = copy.deepcopy(chain)
        fn(d)
        if not check_doc(d, cmds, ota_ids, man_ids, ver):
            print(f"FAIL self-test 负例未拒: {label}")
            return False
    if not check_doc(chain, cmds - {"flash"}, ota_ids, man_ids, ver):
        print("FAIL self-test 命令表漂移未被拒")
        return False
    if not check_doc(chain, cmds, ota_ids | {"ghost"}, man_ids, ver):
        print("FAIL self-test 目标集漂移未被拒")
        return False
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    chain, cmds, ota_ids, man_ids, ver = load_ctx()
    if args.self_test:
        if not self_test():
            return 1
        print(f"PASS deploy-chain 自检（正例 + 负例 {len(mutations(chain))} + 命令表/目标集漂移）")
        return 0
    errs = check_doc(chain, cmds, ota_ids, man_ids, ver)
    if errs:
        for e in errs:
            print(f"::error title=deploy-chain::{e}", file=sys.stderr)
        return 1
    print(
        f"PASS deploy-chain：{len(chain['stage'])} 环节 / {len(chain['target'])} 目标"
        "（与 ota-targets/image-manifest 同集，落地命令在册）"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
