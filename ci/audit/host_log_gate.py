#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""宿主/Rust 日志门（C3/C4）：统一行契约、脱敏清洗、失败卡点字段与负例自检。

判据：
1. 共享契约 `rr-periph-proto/src/log_fmt.rs` 提供 component=/boot= 行形制、统一脱敏
   （rr3_redact_secrets）、标签/字段清洗（rr3_kv_token）与失败字段构造（rr3_fail_fields）；
   单测须含标签脱敏/注入与失败字段用例。
2. 宿主 facade `rrd/src/log/fmt.rs` 与 ESP facade `log.rs` 必须经共享行形制组装。
3. 失败卡点字段：supervisor / OTA / 云端 brain / 面板 panel 的失败日志须带
   `scope=`、`stage=`、`code=` 结构化字段（防回退为无法定位的无字段文案）。

用法：host_log_gate.py [--root .] [--self-test]
"""

import pathlib
import sys
import tempfile

def _tbl(raw):
    out = []
    for row in raw:
        cells = row.split("|")
        out.append((cells[0], tuple(cells[1:])))
    return out


def _facades(raw):
    out = []
    for row in raw:
        cells = row.split("|")
        out.append((cells[0], cells[1], tuple(cells[2:])))
    return out


SHARED = _tbl([
    "rock3-base/runtime/protocols/rr-periph-proto/src/log_fmt.rs|component=|boot=|rr3_redact_secrets|rr3_kv_token|rr3_fail_fields",
])[0]
TESTS = _tbl([
    "rock3-base/runtime/protocols/rr-periph-proto/src/log_fmt/tests.rs|tags_redact_and_sanitize_injection|fail_fields_shape_and_sanitize",
])[0]
FACADES = _facades([
    "rrd|rock3-base/runtime/services/rrd/src/log/fmt.rs|rr3_log_line|RR3_COMPONENT|rr3_boot_id",
    "esp|rock3-tools/firmware/esp32-periph-base/src/log.rs|rr3_log_line|rr3_level_ok|rr3_log_ring_add",
])
C4 = _tbl([
    "rock3-base/runtime/services/rrd/src/supervisor/spawn.rs|scope=supervisor|stage=spawn_hold|code=low_power",
    "rock3-base/runtime/services/rrd/src/supervisor/reap.rs|scope=supervisor|stage=|code=",
    "rock3-base/runtime/services/rrd/src/supervisor/schedule.rs|scope=supervisor|stage=exit|code=crash",
    "rock3-base/runtime/services/rrd/src/conn/ctl/ota.rs|scope=ota|stage=confirm|code=permission",
    "rock3-base/runtime/services/rrd/src/conn/ctl/ota/watch.rs|scope=ota|stage=watch_stage|code=stage_fail",
    "rock3-base/runtime/services/rrd/src/conn/ctl/ota/check.rs|scope=ota_check|stage=result|code=error",
    "rock3-modules/rr3-brain/src/app/dispatch/turn.rs|scope=cloud|stage=asr|code=fail",
    "rock3-modules/rr3-brain/src/app/dispatch/turn_llm.rs|scope=cloud|stage=wake|code=ignore",
    "rock3-modules/rr3-brain/src/app/dispatch/tts.rs|scope=cloud|stage=tts_presynth|code=presynth_fail",
    "rock3-modules/rr3-brain/src/adapters/cloud/payload.rs|scope=cloud|stage=config|code=fallback",
    "rock3-modules/rr3-brain/src/app/dispatch/say.rs|scope=cloud|stage=say|code=interact_fail",
    "rock3-modules/rr3-interact/src/adapters/panel/exec.rs|scope=panel|stage=auth|code=401",
    "rock3-modules/rr3-interact/src/adapters/panel/exec/confirm.rs|scope=panel|stage=confirm|code=403",
    "rock3-modules/rr3-interact/src/adapters/panel/exec/scope.rs|scope=panel|stage=unlock|code=500",
    "rock3-modules/rr3-interact/src/adapters/panel/exec/async_job.rs|scope=panel|stage=async|code=upstream_fail",
    "rock3-modules/rr3-interact/src/adapters/panel/server/serve.rs|scope=panel|stage=serve|code=exit",
])


def _req(root, rel, toks, rule):
    p = root / rel
    if not p.is_file():
        return [f"{rule}: 缺 {rel}"]
    txt = p.read_text(encoding="utf-8", errors="ignore")
    return [f"{rule}: {rel} 缺 {t}" for t in toks if t not in txt]


def _check(root):
    errs = _req(root, *SHARED, "共享日志契约") + _req(root, *TESTS, "日志契约负例")
    errs += [m for name, rel, toks in FACADES for m in _req(root, rel, toks, f"facade契约/{name}")]
    errs += [m for rel, toks in C4 for m in _req(root, rel, toks, "失败卡点字段")]
    return errs


def _fixture(d):
    rows = [(SHARED[0], SHARED[1]), (TESTS[0], TESTS[1])]
    rows += [(rel, toks) for _, rel, toks in FACADES]
    rows += list(C4)
    for rel, toks in rows:
        p = d / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("\n".join(toks) + "\n", encoding="utf-8")


def _case(d, rel, tok, rule):
    _fixture(d)
    p = d / rel
    p.write_text(p.read_text(encoding="utf-8").replace(tok, ""), encoding="utf-8")
    msgs = _check(d)
    return any(rule in m for m in msgs)


def _self_test():
    cases = [
        (SHARED[0], "component=", "共享日志契约", "共享契约缺 component"),
        (SHARED[0], "rr3_redact_secrets", "共享日志契约", "共享契约缺脱敏"),
        (TESTS[0], "tags_redact_and_sanitize_injection", "日志契约负例", "契约负例缺脱敏注入"),
        (FACADES[0][1], "rr3_boot_id", "facade契约/rrd", "rrd facade 缺 boot 组装"),
        (C4[3][0], "scope=ota", "失败卡点字段", "OTA 失败日志缺 scope"),
        (C4[11][0], "stage=auth", "失败卡点字段", "面板失败日志缺 stage"),
    ]
    for rel, tok, rule, label in cases:
        with tempfile.TemporaryDirectory() as td:
            if not _case(pathlib.Path(td), rel, tok, rule):
                print(f"FAIL  self-test {label} 未拦住")
                return 1
    with tempfile.TemporaryDirectory() as td:
        d = pathlib.Path(td)
        _fixture(d)
        if _check(d):
            print(f"FAIL  self-test 好例误报: {_check(d)[:2]}")
            return 1
        (d / SHARED[0]).unlink()
        if not any("缺" in m for m in _check(d)):
            print("FAIL  self-test 缺文件未拦住")
            return 1
    print("PASS  self-test 好例零误报 + 缺字段/脱敏/负例/缺文件必红")
    return 0


def main():
    args = sys.argv[1:]
    if "--self-test" in args:
        return _self_test()
    root = pathlib.Path(args[args.index("--root") + 1]) if "--root" in args else pathlib.Path(".")
    errs = _check(root)
    if errs:
        for m in errs:
            print("FAIL  " + m)
        return 1
    print("PASS  host_log_gate: 统一行契约/脱敏清洗/失败卡点字段通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
