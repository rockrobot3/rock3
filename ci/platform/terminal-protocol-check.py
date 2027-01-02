#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""终端协议契约门（U12/U20 / §0.23.3）：Terminal API v1 schema 合法性 + 正例 +
词表同源（错误码/轮次状态/取消原因取自 chain-contract.toml；next.kind 与 error 字段与
Panel Protocol v1 对拍）+ 负例自检。
用法：python3 ci/platform/terminal-protocol-check.py [--self-test]；退出码 0=全过，1=失败。
"""

import copy
import json
import pathlib
import sys
import tomllib

from jsonschema import Draft202012Validator, SchemaError
from protocol_gate import rr3_proto_main

ROOT = pathlib.Path(__file__).resolve().parents[2]
TERM = ROOT / "rock3-contracts" / "terminal"
CHAIN = ROOT / "rock3-contracts" / "capability" / "chain-contract.toml"
PANEL = ROOT / "rock3-contracts" / "panel" / "protocol.schema.json"
METHODS = [
    "terminal.turn.start",
    "terminal.turn.cancel",
    "terminal.status",
    "terminal.capabilities",
]
EVENTS = [
    "turn.delta.text",
    "turn.delta.audio",
    "turn.done",
    "turn.error",
    "terminal.status",
]


def load_schema():
    schema = json.loads((TERM / "protocol.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return schema, Draft202012Validator(schema)


def load_examples():
    out = {}
    for p in sorted((TERM / "examples").glob("*.json")):
        out[p.name] = json.loads(p.read_text(encoding="utf-8"))
    return out


def vocab_errs(schema, chain, panel):
    errs = []
    codes = sorted(e["code"] for e in chain["errors"])
    t_codes = sorted(schema["$defs"]["error"]["properties"]["code"]["enum"])
    if codes != t_codes:
        errs.append("error.code 词表与 chain-contract.toml 不一致")
    states = sorted(chain["states"]["all"])
    t_states = sorted(schema["$defs"]["terminal_status"]["properties"]["state"]["enum"])
    if states != t_states:
        errs.append("terminal_status.state 与 chain-contract states.all 不一致")
    reasons = sorted(chain["cancel"]["reasons"])
    t_reasons = sorted(schema["$defs"]["cancel_params"]["properties"]["reason"]["enum"])
    if reasons != t_reasons:
        errs.append("cancel reason 与 chain-contract cancel.reasons 不一致")
    p_next = sorted(panel["$defs"]["next"]["properties"]["kind"]["enum"])
    t_next = sorted(schema["$defs"]["next"]["properties"]["kind"]["enum"])
    if p_next != t_next:
        errs.append("next.kind 词表与 Panel Protocol v1 不一致")
    p_err = sorted(panel["$defs"]["error"]["required"])
    t_err = sorted(schema["$defs"]["error"]["required"])
    if p_err != t_err:
        errs.append("error 必填字段与 Panel Protocol v1 不一致")
    if schema["$defs"]["request"]["properties"]["method"]["enum"] != METHODS:
        errs.append(f"method 词表须为 {METHODS}")
    if schema["$defs"]["event"]["properties"]["event"]["enum"] != EVENTS:
        errs.append(f"event 词表须为 {EVENTS}")
    return errs


def check_doc(val, caps_val, doc):
    errs = [e.message for e in val.iter_errors(doc)]
    res = doc.get("result")
    if doc.get("kind") == "response" and isinstance(res, dict) and "capabilities" in res:
        errs += [f"capabilities: {e.message}" for e in caps_val.iter_errors(res["capabilities"])]
    return errs


def mutations():
    return [
        ("未知 method", "terminal-request-turn-text-valid.json",
         lambda d: d.__setitem__("method", "terminal.turn.echo")),
        ("缺 idempotency_key", "terminal-request-turn-text-valid.json",
         lambda d: d["params"].pop("idempotency_key")),
        ("text 缺 text", "terminal-request-turn-text-valid.json",
         lambda d: d["params"]["input"].pop("text")),
        ("请求夹带额外字段", "terminal-request-turn-text-valid.json",
         lambda d: d["params"].__setitem__("extra", 1)),
        ("未知 schema", "terminal-request-turn-text-valid.json",
         lambda d: d.__setitem__("schema", "rock3.terminal.protocol.v0")),
        ("消息 id 非法", "terminal-request-turn-text-valid.json",
         lambda d: d.__setitem__("id", "REQ BAD")),
        ("音频编码非法", "terminal-request-turn-audio-valid.json",
         lambda d: d["params"]["input"].__setitem__("encoding", "opus")),
        ("音频 base64 非法", "terminal-request-turn-audio-valid.json",
         lambda d: d["params"]["input"].__setitem__("chunk_b64", "not base64!")),
        ("音频声道非法", "terminal-request-turn-audio-valid.json",
         lambda d: d["params"]["input"].__setitem__("channels", 2)),
        ("取消原因未知", "terminal-request-cancel-valid.json",
         lambda d: d["params"].__setitem__("reason", "panic")),
        ("turn_id 非法", "terminal-request-cancel-valid.json",
         lambda d: d["params"].__setitem__("turn_id", "7f3a91c2")),
        ("status 参数非空", "terminal-request-status-valid.json",
         lambda d: d["params"].__setitem__("verbose", True)),
        ("ok=false 缺 next.error", "terminal-response-turn-valid.json",
         lambda d: d.__setitem__("ok", False)),
        ("ok=true 带 next.error", "terminal-response-turn-valid.json",
         lambda d: d["next"].__setitem__(
             "error", {"code": "network_timeout", "message": "x", "cause": "y", "recoverable": True})),
        ("响应夹带额外字段", "terminal-response-turn-valid.json",
         lambda d: d.__setitem__("extra", 1)),
        ("未知 next.kind", "terminal-response-turn-valid.json",
         lambda d: d["next"].__setitem__("kind", "jump")),
        ("能力缺 tts", "terminal-response-caps-valid.json",
         lambda d: d["result"]["capabilities"].pop("tts")),
        ("transports 为空", "terminal-response-caps-valid.json",
         lambda d: d["result"]["capabilities"].__setitem__("transports", [])),
        ("panel 裁剪值非法", "terminal-response-caps-valid.json",
         lambda d: d["result"]["capabilities"].__setitem__("panel", "half")),
        ("未知 error.code", "terminal-response-error-valid.json",
         lambda d: d["next"]["error"].__setitem__("code", "oops")),
        ("error 缺 cause", "terminal-response-error-valid.json",
         lambda d: d["next"]["error"].pop("cause")),
        ("未知 event", "terminal-event-delta-text-valid.json",
         lambda d: d.__setitem__("event", "turn.delta.vision")),
        ("delta.text 缺 seq", "terminal-event-delta-text-valid.json",
         lambda d: d.pop("seq")),
        ("delta.text 缺 text", "terminal-event-delta-text-valid.json",
         lambda d: d.pop("text")),
        ("delta.audio 缺 audio", "terminal-event-delta-audio-valid.json",
         lambda d: d.pop("audio")),
        ("audio 编码非法", "terminal-event-delta-audio-valid.json",
         lambda d: d["audio"].__setitem__("encoding", "mp3")),
        ("turn.done 缺 result", "terminal-event-done-valid.json",
         lambda d: d.pop("result")),
        ("turn.error 缺 error", "terminal-event-error-valid.json",
         lambda d: d.pop("error")),
        ("未知轮次状态", "terminal-event-status-valid.json",
         lambda d: d["status"].__setitem__("state", "Sleeping")),
        ("未知后端", "terminal-event-status-valid.json",
         lambda d: d["status"].__setitem__("backend", "local_llm")),
        ("degraded 项非法", "terminal-event-status-valid.json",
         lambda d: d["status"].__setitem__("degraded", ["Vision"])),
    ]


def valid_errs(val, caps_val, examples):
    errs = []
    for name, doc in examples.items():
        errs += [f"{name}: {e}" for e in check_doc(val, caps_val, doc)]
    return errs


def mutate(base, fn):
    doc = copy.deepcopy(base)
    fn(doc)
    return doc


def negative_errs(val, caps_val, examples):
    errs = []
    for label, name, fn in mutations():
        if not check_doc(val, caps_val, mutate(examples[name], fn)):
            errs.append(f"负例未拒: {label}")
    return errs


def caps_validator(schema):
    return Draft202012Validator({"$ref": "#/$defs/capabilities", "$defs": schema["$defs"]})


def check_all(verbose=True):
    schema, val = load_schema()
    chain = tomllib.loads(CHAIN.read_text(encoding="utf-8"))
    panel = json.loads(PANEL.read_text(encoding="utf-8"))
    examples = load_examples()
    caps_val = caps_validator(schema)
    errs = vocab_errs(schema, chain, panel)
    errs += valid_errs(val, caps_val, examples)
    errs += negative_errs(val, caps_val, examples)
    if errs:
        for e in errs:
            print(f"::error title=terminal-protocol::{e}", file=sys.stderr)
        return False
    if verbose:
        print(f"PASS terminal-protocol 正例 {len(examples)} + 负例 {len(mutations())}"
              "（错误码/状态/取消原因与 chain-contract 同源，next/error 与面板协议对拍）")
    return True


def self_test():
    try:
        Draft202012Validator.check_schema({"type": "bogus"})
        print("FAIL self-test 非法 schema 未被拒")
        return False
    except SchemaError:
        pass
    schema, _ = load_schema()
    chain = tomllib.loads(CHAIN.read_text(encoding="utf-8"))
    panel = json.loads(PANEL.read_text(encoding="utf-8"))
    bad_chain = copy.deepcopy(chain)
    bad_chain["errors"].pop()
    bad_panel = copy.deepcopy(panel)
    bad_panel["$defs"]["next"]["properties"]["kind"]["enum"] = ["none"]
    if not vocab_errs(schema, bad_chain, panel):
        print("FAIL self-test 错误码漂移未被拒")
        return False
    if not vocab_errs(schema, chain, bad_panel):
        print("FAIL self-test next.kind 漂移未被拒")
        return False
    return check_all(verbose=False)


def main():
    return rr3_proto_main(check_all, self_test, "terminal-protocol", len(mutations()))


if __name__ == "__main__":
    sys.exit(main())
