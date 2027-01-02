#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""面板协议契约门（U12 / §0.22.4）：Panel Protocol v1 信封与能力裁剪声明 schema 合法性 +
正例 + 语义不变量 + 词表同源（两 schema 的 next.kind 等值、flow 十二流程、capability 条目
命中 panel-catalog.toml）+ 负例自检。
用法：python3 ci/platform/panel-protocol-check.py [--self-test]；退出码 0=全过，1=失败。
"""

import copy
import json
import pathlib
import re
import sys
import tomllib

from jsonschema import Draft202012Validator, SchemaError
from protocol_gate import rr3_proto_main

ROOT = pathlib.Path(__file__).resolve().parents[2]
PANEL = ROOT / "rock3-contracts" / "panel"
CATALOG = ROOT / "rock3-contracts" / "capability" / "panel-catalog.toml"
PROTO_EXAMPLES = (
    "protocol-succeeded-valid.json",
    "protocol-reconnect-valid.json",
    "protocol-failed-valid.json",
)
CAP_EXAMPLES = ("capability-valid.json",)
FLOW_COUNT = 12
FLOW_SRC = ROOT / "rock3-base" / "runtime" / "services" / "rrd" / "src" / "flow" / "model.rs"


def rr3_const_list(text, name):
    m = re.search(rf"const {name}: \[&str; \d+\] = \[(.*?)\];", text, re.S)
    return sorted(re.findall(r'"([^"]+)"', m.group(1))) if m else None


def flow_src_errs(schema):
    if not FLOW_SRC.is_file():
        return [f"流程账本词表源缺失: {FLOW_SRC.name}"]
    text = FLOW_SRC.read_text(encoding="utf-8")
    errs = []
    flows = rr3_const_list(text, "RR3_FLOW_IDS")
    if flows != sorted(schema["properties"]["flow_id"]["enum"]):
        errs.append("rrd RR3_FLOW_IDS 与协议 flow_id 词表不一致")
    codes = rr3_const_list(text, "RR3_FLOW_ERR_CODES")
    if codes != sorted(schema["$defs"]["error"]["properties"]["code"]["enum"]):
        errs.append("rrd RR3_FLOW_ERR_CODES 与协议 error.code 词表不一致")
    return errs


def load_schema(name):
    schema = json.loads((PANEL / f"{name}.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return schema, Draft202012Validator(schema)


def load_json(rel):
    return json.loads((PANEL / "examples" / rel).read_text(encoding="utf-8"))


def semantic_errs(doc, catalog_ids):
    errs = []
    if "steps" in doc:
        ids = [s.get("id") for s in doc["steps"]]
        if len(ids) != len(set(ids)):
            errs.append("steps 存在重复步骤 id")
        if doc.get("step") not in ids:
            errs.append(f"step={doc.get('step')!r} 不在 steps 中")
        if doc.get("phase") == "succeeded":
            st = next((s.get("status") for s in doc["steps"] if s.get("id") == doc.get("step")), None)
            if st != "done":
                errs.append("phase=succeeded 但当前步骤状态不是 done")
    if "entries" in doc:
        ids = [e.get("id") for e in doc["entries"]]
        if len(ids) != len(set(ids)):
            errs.append("entries 存在重复能力 id")
        for eid in ids:
            if eid not in catalog_ids:
                errs.append(f"能力条目 id={eid!r} 不在 panel-catalog.toml 在册集")
    return errs


def check_doc(validator, doc, catalog_ids):
    errs = [e.message for e in validator.iter_errors(doc)]
    return errs + semantic_errs(doc, catalog_ids)


def proto_mutations():
    return [
        ("未知 flow_id", 0, lambda d: d.__setitem__("flow_id", "unknown_flow")),
        ("未知 phase", 0, lambda d: d.__setitem__("phase", "done")),
        ("steps 为空", 0, lambda d: d.__setitem__("steps", [])),
        ("step 不在 steps", 0, lambda d: d.__setitem__("step", "no_such_step")),
        ("步骤 id 重复", 0, lambda d: d["steps"].append({"id": "write_slot", "status": "pending"})),
        ("ok=true 却 phase=failed", 0, lambda d: d.__setitem__("phase", "failed")),
        ("ok=false 缺 next.error", 0, lambda d: d.__setitem__("ok", False)),
        ("ok=true 带 next.error", 0, lambda d: d["next"].__setitem__(
            "error", {"code": "internal", "message": "x", "cause": "y", "recoverable": True})),
        ("error 缺 cause", 2, lambda d: d["next"]["error"].pop("cause")),
        ("未知 error.code", 2, lambda d: d["next"]["error"].__setitem__("code", "oops")),
        ("未知 next.kind", 0, lambda d: d["next"].__setitem__("kind", "jump")),
        ("未知步骤状态", 0, lambda d: d["steps"][0].__setitem__("status", "paused")),
        ("夹带额外字段", 0, lambda d: d.__setitem__("debug", True)),
        ("waiting_reconnect 缺 operation_id", 1, lambda d: d.pop("operation_id")),
        ("succeeded 但步骤未完成", 0, lambda d: d["steps"][-1].__setitem__("status", "running")),
        ("ok=true 含 failed 步骤", 0, lambda d: d["steps"][0].__setitem__("status", "failed")),
    ]


def cap_mutations():
    return [
        ("未知 target", lambda d: d.__setitem__("target", "k3")),
        ("未知 state", lambda d: d["entries"][0].__setitem__("state", "hidden")),
        ("unsupported 缺 reason", lambda d: d["entries"].append(
            {"id": "host.sys.logs", "state": "unsupported"})),
        ("unsupported next.kind=none", lambda d: d["entries"][2]["next"].__setitem__("kind", "none")),
        ("id 不在 catalog", lambda d: d["entries"][0].__setitem__("id", "host.sys.ghost")),
        ("条目重复", lambda d: d["entries"].append({"id": "board.sys.state", "state": "supported"})),
        ("夹带额外字段", lambda d: d["entries"][0].__setitem__("hidden", True)),
    ]


def vocab_check(proto_schema, cap_schema):
    errs = []
    p_next = proto_schema["$defs"]["next"]["properties"]["kind"]["enum"]
    c_next = cap_schema["$defs"]["next"]["properties"]["kind"]["enum"]
    if sorted(p_next) != sorted(c_next):
        errs.append("protocol 与 capability 的 next.kind 词表不一致")
    flows = proto_schema["properties"]["flow_id"]["enum"]
    if len(flows) != FLOW_COUNT or len(flows) != len(set(flows)):
        errs.append(f"flow_id 词表须为 {FLOW_COUNT} 个不重复流程，实得 {len(flows)}")
    return errs


def load_examples():
    catalog = tomllib.loads(CATALOG.read_text(encoding="utf-8"))
    catalog_ids = {e.get("id") for e in catalog.get("entries", [])}
    p_valid = [load_json(n) for n in PROTO_EXAMPLES]
    c_valid = [load_json(n) for n in CAP_EXAMPLES]
    return catalog_ids, p_valid, c_valid


def valid_errs(p_val, c_val, p_valid, c_valid, catalog_ids):
    errs = []
    for name, doc in zip(PROTO_EXAMPLES, p_valid):
        errs += [f"{name}: {e}" for e in check_doc(p_val, doc, catalog_ids)]
    for name, doc in zip(CAP_EXAMPLES, c_valid):
        errs += [f"{name}: {e}" for e in check_doc(c_val, doc, catalog_ids)]
    return errs


def negative_errs(p_val, c_val, p_valid, c_valid, catalog_ids):
    errs = []
    for label, idx, fn in proto_mutations():
        doc = copy.deepcopy(p_valid[idx])
        fn(doc)
        if not check_doc(p_val, doc, catalog_ids):
            errs.append(f"protocol 负例未拒: {label}")
    for label, fn in cap_mutations():
        doc = copy.deepcopy(c_valid[0])
        fn(doc)
        if not check_doc(c_val, doc, catalog_ids):
            errs.append(f"capability 负例未拒: {label}")
    return errs


def check_all(verbose=True):
    p_schema, p_val = load_schema("protocol")
    c_schema, c_val = load_schema("capability")
    errs = vocab_check(p_schema, c_schema) + flow_src_errs(p_schema)
    catalog_ids, p_valid, c_valid = load_examples()
    errs += valid_errs(p_val, c_val, p_valid, c_valid, catalog_ids)
    errs += negative_errs(p_val, c_val, p_valid, c_valid, catalog_ids)
    if errs:
        for e in errs:
            print(f"::error title=panel-protocol::{e}", file=sys.stderr)
        return False
    if verbose:
        total = len(proto_mutations()) + len(cap_mutations())
        print(f"PASS panel-protocol 正例 {len(p_valid) + len(c_valid)} + 负例 {total}"
              "（信封/能力裁剪词表与 catalog 同源）")
    return True


def self_test():
    try:
        Draft202012Validator.check_schema({"type": "bogus"})
        print("FAIL self-test 非法 schema 未被拒")
        return False
    except SchemaError:
        pass
    p_schema, _ = load_schema("protocol")
    c_schema, _ = load_schema("capability")
    broken = copy.deepcopy(c_schema)
    broken["$defs"]["next"]["properties"]["kind"]["enum"] = ["none"]
    if not vocab_check(p_schema, broken):
        print("FAIL self-test 词表漂移未被拒")
        return False
    return check_all(verbose=False)


def main():
    n = len(proto_mutations()) + len(cap_mutations())
    return rr3_proto_main(check_all, self_test, "panel-protocol", n)


if __name__ == "__main__":
    sys.exit(main())
