#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""对话核心反回归门（§0.19 R2-e）：应用层不得手写轮次事件序列，错误码/计数键
与契约对账一致。

判据：
1. 扫面（rock3-modules / rock3-tools / rock3-base 下非测试、非生成物源码）中，
   出现 `rr3_ev(` 直调或 `Rr3TurnEvent::` 手写事件序列即 FAIL；共享机制核
   `rr-dialog-runner` / `rr-dialog-mech` 是唯一合法事件序列所有者（豁免）。
2. 契约对账：`Rr3ErrorCode` 枚举名与 `ERROR_NAMES` 等长；黄金向量错误名 ⊆ 契约；
   brain 与 ESP 应用代码引用的错误码变体 ⊆ 契约且非空；brain 轮次计数键集合
   == 契约轮次计数键集合（ROUND_KEYS）；ESP 若定义计数键亦须 ⊆ 契约集合。
3. 单轨接线：brain/ESP 的 `dialog/turn.rs` 必须驱动 `rr3_run_turn`；ESP 结构化
   kind 映射必须经共享 `rr3_mech_code`。

用法：
    dialog_core_gate.py [--root .]
    dialog_core_gate.py --self-test
"""

import argparse
import json
import pathlib
import re
import tempfile

CORE = ("rr-dialog-runner", "rr-dialog-mech")
SCAN_ROOTS = ("rock3-modules", "rock3-tools", "rock3-base")
CONTRACT = "rock3-base/runtime/mechanisms/rr-dialog-mech/src/contract.rs"
GENERATED = "rock3-base/runtime/mechanisms/rr-dialog-mech/src/generated.rs"
GOLDEN = "rock3-contracts/wire/golden/dialog-turn"
BRAIN = "rock3-modules/rr3-brain/src"
ESP = "rock3-tools/firmware/esp32-periph-base/src"
BRAIN_TURN = BRAIN + "/app/dispatch/turn.rs"
ESP_TURN = ESP + "/dialog/turn.rs"
ESP_SPEAK = ESP + "/dialog/speak.rs"
ROUND_KEYS = frozenset(
    {
        "rounds_replied",
        "rounds_audible",
        "asr_ok",
        "asr_empty",
        "asr_fail",
        "llm_fail",
        "tts_fail",
        "wake_ignore",
        "mech_timeout",
        "mech_cancel",
        "tts_end_missing",
        "tts_start_missing",
        "planned_ms_clamped",
        "played_ms_clamped",
        "barge_stop_ack_ms",
        "barge_stop_ack_miss",
        "stale_play_drop",
        "barge_in_detected",
        "barge_in_ignored_guard",
    }
)
EV_CALL = re.compile(r"\brr3_ev\s*\(")
EV_TOKEN = re.compile(r"Rr3TurnEvent::")
CODE_USE = re.compile(r"Rr3ErrorCode::([A-Z]\w*)")
KEY_USE = re.compile(r'counter_bump\("([^"]+)"')
KEY_CNT = re.compile(r"counter_bump\(\s*(?:rr_dialog_mech::)?CNT_([A-Z0-9_]+)")


def _exempt(rel: str) -> bool:
    parts = rel.split("/")
    if any(p in CORE for p in parts):
        return True
    name = parts[-1]
    if "generated" in name:
        return True
    if "tests" in parts or name == "tests.rs":
        return True
    return False


def _read(root: pathlib.Path, rel: str) -> str:
    path = root / rel
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="ignore")


def _app_files(root: pathlib.Path, rel_dir: str):
    base = root / rel_dir
    if not base.is_dir():
        return
    for path in sorted(base.rglob("*.rs")):
        rel = path.relative_to(root).as_posix()
        if not _exempt(rel):
            yield rel, path.read_text(encoding="utf-8", errors="ignore")


def _strip_cfg_test(src: str) -> str:
    lines = src.splitlines(keepends=True)
    out = []
    i = 0
    while i < len(lines):
        if lines[i].lstrip().startswith("#[cfg(test)]"):
            i += 1
            depth = 0
            started = False
            while i < len(lines):
                line = lines[i]
                if not started and line.strip().startswith("#["):
                    i += 1
                    continue
                started = True
                depth += line.count("{") - line.count("}")
                i += 1
                if started and depth <= 0 and ("}" in line or ";" in line):
                    break
            continue
        out.append(lines[i])
        i += 1
    return "".join(out)


def scan_events(root: pathlib.Path) -> list[str]:
    rows = []
    for top in SCAN_ROOTS:
        base = root / top
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*.rs")):
            rel = path.relative_to(root).as_posix()
            if _exempt(rel):
                continue
            src = _strip_cfg_test(path.read_text(encoding="utf-8", errors="ignore"))
            for no, line in enumerate(src.splitlines(), 1):
                if EV_CALL.search(line) or EV_TOKEN.search(line):
                    rows.append(f"手写轮次事件/直调 rr3_ev 回潮: {rel}:{no}")
    return rows


def _contract(root: pathlib.Path):
    c = _read(root, CONTRACT)
    g = _read(root, GENERATED)
    m = re.search(r"pub enum Rr3ErrorCode \{(.*?)\}", c, re.S)
    variants = set(re.findall(r"^\s*(\w+)\s*=", m.group(1), re.M)) if m else set()
    m2 = re.search(r"const ERROR_NAMES[^=]*=\s*\[(.*?)\];", g, re.S)
    names = set(re.findall(r'"([a-z0-9_]+)"', m2.group(1))) if m2 else set()
    return variants, names


def _golden_errors(root: pathlib.Path) -> set[str]:
    out = set()
    d = root / GOLDEN
    if not d.is_dir():
        return out
    for path in sorted(d.glob("*.json")):
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            out.add("<bad-json:" + path.name + ">")
            continue
        err = (doc.get("expect") or {}).get("error")
        if isinstance(err, str):
            out.add(err)
        for step in doc.get("steps") or []:
            code = step.get("code")
            if isinstance(code, str):
                out.add(code)
    return out


def _uses(root: pathlib.Path, rel_dir: str):
    codes, keys = set(), set()
    for _, src in _app_files(root, rel_dir):
        codes |= set(CODE_USE.findall(src))
        keys |= set(KEY_USE.findall(src))
        keys |= {k.lower() for k in KEY_CNT.findall(src)}
    return codes, keys


def check(root: pathlib.Path) -> list[str]:
    rows = scan_events(root)
    variants, names = _contract(root)
    if not variants or not names:
        return rows + ["契约错误码表解析为空（contract/generated 失锚）"]
    if len(variants) != len(names):
        rows.append(f"契约错误码枚举/名称不等长: {len(variants)} vs {len(names)}")
    golden = _golden_errors(root)
    for err in sorted(golden - names):
        rows.append(f"黄金向量错误名不在契约: {err}")
    brain_codes, brain_keys = _uses(root, BRAIN)
    esp_codes, esp_keys = _uses(root, ESP)
    if not brain_codes:
        rows.append("brain 应用代码未引用任何契约错误码")
    if not esp_codes:
        rows.append("ESP 应用代码未引用任何契约错误码")
    for side, used in (("brain", brain_codes), ("ESP", esp_codes)):
        for code in sorted(used - variants):
            rows.append(f"{side} 错误码不在契约: Rr3ErrorCode::{code}")
    if brain_keys != ROUND_KEYS:
        extra = sorted(brain_keys - ROUND_KEYS)
        miss = sorted(ROUND_KEYS - brain_keys)
        rows.append(f"brain 轮次计数键与契约不一致: 多={extra} 缺={miss}")
    for key in sorted(esp_keys - ROUND_KEYS):
        rows.append(f"ESP 计数键不在契约轮次集合: {key}")
    if "rr3_run_turn" not in _read(root, BRAIN_TURN):
        rows.append("brain turn.rs 未驱动共享 rr3_run_turn")
    if "rr3_run_turn" not in _read(root, ESP_TURN):
        rows.append("ESP turn.rs 未驱动共享 rr3_run_turn")
    if "rr3_mech_code" not in _read(root, ESP_SPEAK):
        rows.append("ESP speak.rs 未走共享 rr3_mech_code 映射")
    return rows


def _write(root: pathlib.Path, rel: str, body: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def _fixture(root: pathlib.Path) -> pathlib.Path:
    _write(
        root,
        CONTRACT,
        "pub enum Rr3ErrorCode {\n    NoSpeech = 0,\n    ParseError = 1,\n}\n",
    )
    _write(
        root,
        GENERATED,
        'pub const ERROR_NAMES: [&str; 2] = [\n    "no_speech",\n    "parse_error",\n];\n',
    )
    _write(root, GOLDEN + "/failure.json", '{"expect":{"error":"no_speech"},"steps":[]}\n')
    keys = "\n".join(f'    bus.counter_bump("{k}", 1);' for k in sorted(ROUND_KEYS))
    _write(
        root,
        BRAIN_TURN,
        "fn rr3_run_turn() { let _ = Rr3ErrorCode::ParseError; }\n" + keys + "\n",
    )
    _write(root, BRAIN + "/app/dispatch/tests/turn.rs", "fn t(){ mech.rr3_ev(ev, 0); }\n")
    _write(
        root,
        ESP_TURN,
        "fn rr3_run_turn() { let _ = Rr3ErrorCode::NoSpeech; }\n",
    )
    _write(
        root,
        ESP_SPEAK,
        "fn rr3_mech_code() { let _ = Rr3ErrorCode::ParseError; }\n",
    )
    _write(root, ESP + "/dialog/tests.rs", "fn t(){ let _ = Rr3TurnEvent::AsrDone; }\n")
    _write(root, CORE[0] + "/src/run.rs", "fn t(){ mech.rr3_ev(ev, 0); Rr3TurnEvent::AsrDone; }\n")
    _write(root, CORE[1] + "/src/generated.rs", "const X: &str = \"Rr3TurnEvent::\";\n")
    return root


def _selftest() -> int:
    bad = 0
    with tempfile.TemporaryDirectory() as td:
        base = pathlib.Path(td)
        good = _fixture(base / "good")
        rows = check(good)
        print(("PASS  " if not rows else "FAIL  ") + "dialog_core_gate/好例零误报")
        bad += 0 if not rows else 1
        cases = (
            (
                "直调 rr3_ev 回潮",
                ESP + "/dialog/local.rs",
                "fn x(){ mech.rr3_ev(Rr3TurnEvent::Wake, 0); }\n",
                "手写轮次事件/直调 rr3_ev",
            ),
            (
                "手写事件序列回潮",
                BRAIN_TURN,
                "fn x(){ let _ = Rr3TurnEvent::AsrDone; }\n",
                "手写轮次事件/直调 rr3_ev",
            ),
            (
                "brain 未知错误码",
                BRAIN_TURN,
                "fn x(){ let _ = Rr3ErrorCode::Bogus; }\n",
                "brain 错误码不在契约",
            ),
            (
                "brain 计数键漂移",
                BRAIN_TURN,
                "fn x(){ let _ = Rr3ErrorCode::ParseError; }\n",
                "brain 轮次计数键与契约不一致",
            ),
            (
                "黄金向量未知错误",
                GOLDEN + "/failure.json",
                '{"expect":{"error":"bogus_code"},"steps":[]}\n',
                "黄金向量错误名不在契约",
            ),
            (
                "ESP 运行器路径断开",
                ESP_TURN,
                "fn x(){ let _ = Rr3ErrorCode::NoSpeech; }\n",
                "ESP turn.rs 未驱动共享 rr3_run_turn",
            ),
        )
        for name, rel, body, frag in cases:
            case_root = _fixture(base / name)
            _write(case_root, rel, body)
            hit = any(frag in row for row in check(case_root))
            print(("PASS  " if hit else "FAIL  ") + "dialog_core_gate/" + name)
            bad += 0 if hit else 1
    return 0 if bad == 0 else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="对话核心反回归门（R2-e）")
    ap.add_argument("--root", default=".", help="仓根路径（缺省当前目录）")
    ap.add_argument("--self-test", action="store_true", help="反证自检（不读真仓）")
    args = ap.parse_args()
    if args.self_test:
        return _selftest()
    root = pathlib.Path(args.root).resolve()
    rows = check(root)
    for row in rows:
        print("FAIL  dialog_core_gate: " + row)
    if rows:
        return 1
    print(
        "PASS  dialog_core_gate: 应用层无手写轮次事件；错误码/计数键与契约对账一致；"
        "brain/ESP 均走 rr3_run_turn 单轨"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
