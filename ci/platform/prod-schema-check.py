#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""S47-1/S48 产线契约校验：provisioning/factory-tests/fleet/unit-record/station/cohort/rma/upgrade/audit/stats/backup/yield/batch/packing/label/aging/aging-report 的 schema 合法性 + 正负例。"""

import copy
import json
import pathlib
import sys
import tomllib

from jsonschema import Draft202012Validator

ROOT = pathlib.Path(__file__).resolve().parents[2]
PROD = ROOT / "rock3-contracts" / "prod"


def load(name):
    schema = json.loads((PROD / f"{name}.schema.json").read_text(encoding="utf-8"))
    valid = json.loads((PROD / "examples" / f"{name}-valid.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema), valid


def make(valid, patch):
    doc = copy.deepcopy(valid)
    patch(doc)
    return doc


def provision_cases(v):
    def cal(doc, key, value):
        doc["calibration"][key] = value

    return [
        ("缺 sn", make(v, lambda d: d.pop("sn"))),
        ("MAC 小写", make(v, lambda d: d.__setitem__("wifi_mac", "aa:bb:cc:dd:ee:01"))),
        ("未知渠道", make(v, lambda d: d.__setitem__("channel", "canary"))),
        ("夹带密钥明文", make(v, lambda d: d.__setitem__("private_key", "BEGIN PRIVATE KEY"))),
        ("schema 版本不符", make(v, lambda d: d.__setitem__("schema", "rock3.provisioning.v0"))),
        ("对比度越界", make(v, lambda d: cal(d, "oled_contrast", 256))),
    ]


def factory_cases(v):
    def item(doc, key, value):
        doc["items"][0][key] = value

    return [
        ("测试项为空", make(v, lambda d: d.__setitem__("items", []))),
        ("总判定非法", make(v, lambda d: d.__setitem__("overall", "ok"))),
        ("人工项缺操作员", make(v, lambda d: d["items"][1].pop("operator"))),
        ("自动项缺名称", make(v, lambda d: d["items"][0].pop("name"))),
        ("错误码非法", make(v, lambda d: item(d, "error_code", "bad code"))),
        ("跳过项缺授权", make(v, lambda d: item(d, "verdict", "skip"))),
        ("备注为空", make(v, lambda d: d["items"][1].__setitem__("note", ""))),
    ]


def packing_cases(v):
    def item(doc, key, value):
        doc["items"][0][key] = value

    return [
        ("清单为空", make(v, lambda d: d.__setitem__("items", []))),
        ("数量为 0", make(v, lambda d: d.__setitem__("count", 0))),
        ("未知渠道", make(v, lambda d: item(d, "channel", "canary"))),
        ("MAC 小写", make(v, lambda d: item(d, "wifi_mac", "aa:bb:cc:dd:ee:01"))),
        ("夹带字段", make(v, lambda d: d["items"][0].__setitem__("label_qr", "x"))),
    ]


def verify(label, validator, valid, cases):
    errs = list(validator.iter_errors(valid))
    if errs:
        print(f"FAIL {label} 示例被拒: {errs[0].message}")
        return False
    for name, doc in cases:
        if not list(validator.iter_errors(doc)):
            print(f"FAIL {label} 负例未拒: {name}")
            return False
    print(f"PASS {label}（示例 1 + 负例 {len(cases)}）")
    return True


def fleet_cases(v):
    def entry(doc, idx, key, value):
        doc["entries"][idx][key] = value

    return [
        ("清单为空", make(v, lambda d: d.__setitem__("entries", []))),
        ("未知状态", make(v, lambda d: entry(d, 0, "status", "lost"))),
        ("未知渠道", make(v, lambda d: entry(d, 0, "channel", "canary"))),
        ("固件版本非法", make(v, lambda d: entry(d, 0, "firmware_version", "v1"))),
        ("夹带密钥明文", make(v, lambda d: entry(d, 0, "secret", "x"))),
    ]


def fleet_unique(entries):
    sns = [e.get("sn") for e in entries]
    return len(sns) == len(set(sns))


def unit_cases(v):
    def ev(doc, key, value):
        doc["events"][0][key] = value

    return [
        ("缺 sn", make(v, lambda d: d.pop("sn"))),
        ("未知状态", make(v, lambda d: d.__setitem__("status", "lost"))),
        ("事件为空", make(v, lambda d: d.__setitem__("events", []))),
        ("未知事件类型", make(v, lambda d: ev(d, "kind", "burned"))),
        ("清单摘要非法", make(v, lambda d: d.__setitem__("manifest_digest", "md5:abc"))),
        ("夹带密钥明文", make(v, lambda d: d.__setitem__("private_key", "BEGIN PRIVATE KEY"))),
    ]


def station_cases(v):
    return [
        ("缺 station", make(v, lambda d: d.pop("station"))),
        ("未知 SKU", make(v, lambda d: d.__setitem__("sku", "unknown-sku"))),
        ("允许动作为空", make(v, lambda d: d.__setitem__("allowed_actions", []))),
        ("未知网络策略", make(v, lambda d: d.__setitem__("network_policy", "wan"))),
        ("未知角色", make(v, lambda d: d.__setitem__("role", "admin"))),
        ("夹带密钥明文", make(v, lambda d: d.__setitem__("token", "secret"))),
    ]


def cohort_cases(v):
    def dev(doc, key, value):
        doc["devices"][0][key] = value

    return [
        ("缺 devices", make(v, lambda d: d.pop("devices"))),
        ("selector 为空", make(v, lambda d: d.__setitem__("selector", {}))),
        ("devices 为空", make(v, lambda d: d.__setitem__("devices", []))),
        ("total 为 0", make(v, lambda d: d.__setitem__("total", 0))),
        ("设备夹带密钥明文", make(v, lambda d: dev(d, "secret", "x"))),
        ("selector 未知字段", make(v, lambda d: d["selector"].__setitem__("region", "cn"))),
    ]


def rma_cases(v):
    return [
        ("缺 rma_id", make(v, lambda d: d.pop("rma_id"))),
        ("未知状态", make(v, lambda d: d.__setitem__("status", "lost"))),
        ("未知原因", make(v, lambda d: d.__setitem__("reason", "cosmetic"))),
        ("历史为空", make(v, lambda d: d.__setitem__("history", []))),
        ("换板 SN 非法", make(v, lambda d: d["swap"].__setitem__("new_sn", "bad sn"))),
        ("夹带密钥明文", make(v, lambda d: d.__setitem__("private_key", "BEGIN PRIVATE KEY"))),
    ]


def upgrade_cases(v):
    def step(doc, key, value):
        doc["steps"][0][key] = value

    return [
        ("缺 plan_id", make(v, lambda d: d.pop("plan_id"))),
        ("未知步骤状态", make(v, lambda d: step(d, "status", "skipped"))),
        ("步骤为空", make(v, lambda d: d.__setitem__("steps", []))),
        ("步骤设备数为 0", make(v, lambda d: step(d, "devices", 0))),
        ("缺健康门字段", make(v, lambda d: d["health_gate"].pop("smoke"))),
        ("夹带密钥明文", make(v, lambda d: d.__setitem__("private_key", "BEGIN PRIVATE KEY"))),
    ]


def audit_cases(v):
    return [
        ("缺 actor", make(v, lambda d: d.pop("actor"))),
        ("未知角色", make(v, lambda d: d.__setitem__("role", "admin"))),
        ("未知动作", make(v, lambda d: d.__setitem__("action", "delete"))),
        ("未知结果", make(v, lambda d: d.__setitem__("result", "ok"))),
        ("对象为空", make(v, lambda d: d.__setitem__("target", ""))),
        ("夹带密钥明文", make(v, lambda d: d.__setitem__("token", "secret"))),
    ]


def stats_cases(v):
    return [
        ("缺 total", make(v, lambda d: d.pop("total"))),
        ("total 为零", make(v, lambda d: d.__setitem__("total", 0))),
        ("跨度倒挂", make(v, lambda d: d.__setitem__("span_s", -1))),
        ("汇总为空", make(v, lambda d: d.__setitem__("by_action", {}))),
        ("汇总值非整数", make(v, lambda d: d["by_sku"].__setitem__("pi4b-solo", "2"))),
        ("缺工位跨度", make(v, lambda d: d.pop("by_station_span_s"))),
        ("工位跨度为负", make(v, lambda d: d["by_station_span_s"].__setitem__("ft-01", -1))),
        ("夹带额外字段", make(v, lambda d: d.__setitem__("token", "secret"))),
        ("产能缺工位数", make(v, lambda d: d["capacity"].pop("stations_needed"))),
        ("产能工位数为零", make(v, lambda d: d["capacity"].__setitem__("stations_needed", 0))),
    ]


def backup_cases(v):
    return [
        ("缺 line_count", make(v, lambda d: d.pop("line_count"))),
        ("计数为零", make(v, lambda d: d.__setitem__("line_count", 0))),
        ("行数组为空", make(v, lambda d: d.__setitem__("lines", []))),
        ("行含空串", make(v, lambda d: d["lines"].__setitem__(0, ""))),
        ("schema 版本不符", make(v, lambda d: d.__setitem__("schema", "rock3.backup.v0"))),
        ("夹带密钥明文", make(v, lambda d: d.__setitem__("token", "secret"))),
    ]


def yield_cases(v):
    return [
        ("缺 total", make(v, lambda d: d.pop("total"))),
        ("total 为零", make(v, lambda d: d.__setitem__("total", 0))),
        ("FPY 超万分比", make(v, lambda d: d.__setitem__("fpy_bp", 10001))),
        ("Pareto 项缺计数", make(v, lambda d: d["pareto"].__setitem__(0, ["AUDIO_LOOP"]))),
        ("schema 版本不符", make(v, lambda d: d.__setitem__("schema", "rock3.yield.v0"))),
        ("夹带密钥明文", make(v, lambda d: d.__setitem__("token", "secret"))),
        ("校准版本计数为零", make(v, lambda d: d["calibration"]["versions"].__setitem__("1.0.0", 0))),
        ("校准偏差跨度为负", make(v, lambda d: d["calibration"]["deviation"]["mic_rms"].__setitem__("span", -1))),
        ("校准块夹带字段", make(v, lambda d: d["calibration"].__setitem__("secret", "x"))),
    ]


def batch_cases(v):
    return [
        ("缺 items", make(v, lambda d: d.pop("items"))),
        ("items 为空", make(v, lambda d: d.__setitem__("items", []))),
        ("非法状态", make(v, lambda d: d["items"][0].__setitem__("status", "done"))),
        ("SN 小写", make(v, lambda d: d["items"][0].__setitem__("sn", "rk3a0001"))),
        ("attempts 负数", make(v, lambda d: d["items"][0].__setitem__("attempts", -1))),
        ("夹带密钥明文", make(v, lambda d: d["items"][0].__setitem__("token", "secret"))),
    ]


def label_cases(v):
    def item(doc, key, value):
        doc["labels"][0][key] = value

    return [
        ("缺 labels", make(v, lambda d: d.pop("labels"))),
        ("labels 为空", make(v, lambda d: d.__setitem__("labels", []))),
        ("未知 SKU", make(v, lambda d: item(d, "sku", "unknown-sku"))),
        ("固件版本非法", make(v, lambda d: item(d, "firmware_version", "v1"))),
        ("夹带密钥明文", make(v, lambda d: item(d, "private_key", "BEGIN PRIVATE KEY"))),
        ("二维码载荷非法", make(v, lambda d: item(d, "qr_payload", "x"))),
    ]


def aging_cases(v):
    def sample(doc, key, value):
        doc["samples"][0][key] = value

    return [
        ("缺 samples", make(v, lambda d: d.pop("samples"))),
        ("samples 为空", make(v, lambda d: d.__setitem__("samples", []))),
        ("未知 SKU", make(v, lambda d: d.__setitem__("sku", "unknown-sku"))),
        ("跳过样本缺授权", make(v, lambda d: sample(d, "verdict", "skip"))),
        ("样本指标名非法", make(v, lambda d: d["samples"][0]["metrics"][0].__setitem__("name", "Bad Name"))),
        ("夹带密钥明文", make(v, lambda d: d.__setitem__("private_key", "BEGIN PRIVATE KEY"))),
    ]


def aging_report_cases(v):
    return [
        ("缺 total", make(v, lambda d: d.pop("total"))),
        ("通过率超万分比", make(v, lambda d: d.__setitem__("pass_bp", 10001))),
        ("失败样本数为负", make(v, lambda d: d.__setitem__("sample_fail", -1))),
        ("SKU 分布夹带零计数", make(v, lambda d: d["by_sku"].__setitem__("pi4b-solo", 0))),
    ]


def sku_check(provision_schema, factory_schema, aging_schema):
    matrix = tomllib.loads((PROD / "sku-matrix.toml").read_text(encoding="utf-8"))
    rows = matrix.get("sku", [])
    ids = [r.get("id") for r in rows]
    if len(ids) != len(set(ids)):
        print("FAIL sku-matrix 存在重复 id")
        return False
    want = set(provision_schema["properties"]["sku"]["enum"])
    aging = set(aging_schema["properties"]["sku"]["enum"])
    if set(ids) != want or set(ids) != set(factory_schema["properties"]["sku"]["enum"]) or set(ids) != aging:
        print(f"FAIL sku-matrix 与 schema 枚举不一致: {sorted(ids)}")
        return False
    for r in rows:
        if not r.get("factory_profile") or not r.get("test_limits_profile"):
            print(f"FAIL sku {r.get('id')} 缺默认档/测试限值档")
            return False
        if r.get("factory_channel") != "factory" or r.get("default_channel") not in ("stable", "beta"):
            print(f"FAIL sku {r.get('id')} 渠道约束不符")
            return False
    print(f"PASS sku-matrix（{len(rows)} SKU 与三契约枚举同源）")
    return True


def main():
    table = [
        ("provisioning", provision_cases),
        ("factory-tests", factory_cases),
        ("fleet", fleet_cases),
        ("unit-record", unit_cases),
        ("station", station_cases),
        ("cohort", cohort_cases),
        ("rma", rma_cases),
        ("upgrade", upgrade_cases),
        ("audit", audit_cases),
        ("stats", stats_cases),
        ("backup", backup_cases),
        ("yield", yield_cases),
        ("batch", batch_cases),
        ("packing", packing_cases),
        ("label", label_cases),
        ("aging", aging_cases),
        ("aging-report", aging_report_cases),
    ]
    ok = True
    docs, schemas = {}, {}
    for name, cases in table:
        schema, doc = load(name)
        docs[name], schemas[name] = doc, schema
        ok = verify(name, schema, doc, cases(doc)) and ok
    if not fleet_unique(docs["fleet"]["entries"]):
        print("FAIL fleet 示例存在重复 SN")
        ok = False
    ok = sku_check(schemas["provisioning"].schema, schemas["factory-tests"].schema, schemas["aging"].schema) and ok
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
