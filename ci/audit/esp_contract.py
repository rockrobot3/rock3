#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""ESP 共享核 host 侧契约/形制门（S49-233 / P-10；R2-d 改运行器单轨）。

xtensa/espidf 目标编译需 esp fork 工具链，两条 esp 构建门在宿主缺工具链时整段
SKIP；共享核接线若回退（断开 rr-cloud-proto / rr-dialog-mech / rr-dialog-runner、
本地重造重试循环、把契约值抄回字面量常量），宿主的任何门都不会红。本件做不依赖
工具链的静态形制判据，在 esp32/esp32s3 两条构建门 preflight 之前执行：

1. Cargo.toml 依赖 rr-cloud-proto、rr-dialog-mech 与 rr-dialog-runner（共享核在位）；
2. cloud/http.rs、cloud/http/asr.rs、cloud/http/stream.rs 均登记租约心跳
   （rr3_cloud_lease）且不得回退调用 rr3_cloud_call（单次请求 + 运行器单轨）；
3. dialog/turn.rs、dialog/ports.rs 实现 Rr3TurnPorts 并驱动 rr3_run_turn
   （ESP 云端编排由运行器单轨决策）；
4. dialog/mech.rs 投影 rr_dialog_mech::Rr3TurnRecord、dialog/local_plan.rs 使用 Rr3ErrorCode；
5. dialog/ports_llm.rs、autonomy.rs 引用 RR3_CONTRACT_*（契约常量单源，不抄字面量）；
6. 旧重复符号/契约字面量名零命中（HTTP_TIMEOUT_MS / ASR_RETRY_DELAY_MS /
   RETRY_DELAY_MS / MAX_REPLY / RR3_LLM_MAX_TOKENS）；
7. L0 半双工与显式停播门（R1-d）：mic.rs 播放期 VAD 门控（tts_gate +
   voice.batch）、playout/thread.rs 置/清 tts_gate、dialog/speak.rs 本地取消
   标志与 50ms 收敛、httpd.rs 登记 `/api/board/stop` 显式停播口。

用法：
    esp_contract.py [--root .]        # 仓模式：全过退出 0，否则点名退出 1
    esp_contract.py --self-test       # 反证自检：好例零误报 + 坏例必红
"""

import argparse
import pathlib
import re
import tempfile

CRATE = "rock3-tools/firmware/esp32-periph-base"
DEPS = ("rr-cloud-proto", "rr-dialog-mech", "rr-dialog-runner")
POLICY_FILES = (
    "src/cloud/http.rs",
    "src/cloud/http/asr.rs",
    "src/cloud/http/stream.rs",
)
MECH_FILES = (
    ("src/dialog/mech.rs", ("rr_dialog_mech", "Rr3TurnRecord")),
    ("src/dialog/local_plan.rs", ("rr_dialog_mech", "Rr3ErrorCode")),
)
PORT_FILES = (
    ("src/dialog/turn.rs", ("rr_dialog_runner", "rr3_run_turn")),
    ("src/dialog/ports.rs", ("rr_dialog_runner", "Rr3TurnPorts")),
)
CONST_FILES = ("src/dialog/ports_llm.rs", "src/autonomy.rs")
L0_FILES = (
    ("src/mic.rs", ("tts_gate", "voice.batch")),
    ("src/playout/thread.rs", ("tts_gate",)),
    ("src/dialog/speak.rs", ("rr3_stop_flag", "rr3_wait_fail", "RR3_STOP_CONVERGE_MS")),
    ("src/httpd.rs", ("/api/board/stop",)),
)
BOOT_FILES = (
    ("src/boot/diag.rs", ("stage=", "code=", "free=", "esp_get_free_heap_size", "mic_thread_fail")),
    ("src/mic.rs", ("spawn_mic_smoke", "Result<(), String>", "mic_thread_fail")),
    ("src/boot.rs", ("spawn_audio(audio, &bus)?;", "spawn_planes(ctl, rt, bus.clone())?;")),
)
OLD_PAT = re.compile(
    r"\b(?:HTTP_TIMEOUT_MS|ASR_RETRY_DELAY_MS|RETRY_DELAY_MS|MAX_REPLY|RR3_LLM_MAX_TOKENS)\b"
)


def _text(base: pathlib.Path, rel: str) -> str:
    path = base / rel
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="ignore")


def _need(base: pathlib.Path, rel: str, tokens, rule: str) -> list[str]:
    src = _text(base, rel)
    return [f"{rule}: {rel} 缺 {tok}" for tok in tokens if tok not in src]


def _forbid(base: pathlib.Path, rel: str, token: str, rule: str) -> list[str]:
    return [f"{rule}: {rel} 出现 {token}"] if token in _text(base, rel) else []


def _old_syms(crate: pathlib.Path) -> list[str]:
    rows = []
    for path in sorted((crate / "src").rglob("*.rs")):
        src = path.read_text(encoding="utf-8", errors="ignore")
        rel = path.relative_to(crate).as_posix()
        rows += [f"旧重复符号回潮: {rel}: {sym}" for sym in OLD_PAT.findall(src)]
    return rows


def check_crate(crate: pathlib.Path) -> list[str]:
    rows = _need(crate, "Cargo.toml", DEPS, "共享核依赖缺席")
    for rel in POLICY_FILES:
        rows += _need(crate, rel, ("rr3_cloud_lease(",), "租约心跳缺席")
        rows += _forbid(crate, rel, "rr3_cloud_call(", "云重试双轨回潮")
    for rel, tokens in PORT_FILES:
        rows += _need(crate, rel, tokens, "运行器单轨缺席")
    for rel, tokens in MECH_FILES:
        rows += _need(crate, rel, tokens, "机制核接入缺席")
    for rel in CONST_FILES:
        rows += _need(crate, rel, ("RR3_CONTRACT_",), "契约常量单源缺席")
    for rel, tokens in L0_FILES:
        rows += _need(crate, rel, tokens, "L0 半双工/显式停播门缺席")
    for rel, tokens in BOOT_FILES:
        rows += _need(crate, rel, tokens, "必需启动失败结构化/停机路径缺席")
    rows += _forbid(crate, "src/mic.rs", "std::process::abort(", "采集起栈失败绕过统一停机")
    return rows + _old_syms(crate)


def _fixture(base: pathlib.Path) -> pathlib.Path:
    crate = base / CRATE
    files = {"Cargo.toml": "\n".join(f'{dep} = "path"' for dep in DEPS)}
    for rel in POLICY_FILES:
        files[rel] = files.get(rel, "") + "let _ = rr3_cloud_lease();\n"
    for rel, tokens in PORT_FILES:
        files[rel] = files.get(rel, "") + "".join(f"// {tok}\n" for tok in tokens)
    for rel, tokens in MECH_FILES:
        files[rel] = files.get(rel, "") + "".join(f"// {tok}\n" for tok in tokens)
    for rel in CONST_FILES:
        files[rel] = files.get(rel, "") + "RR3_CONTRACT_HEARTBEAT_MS\n"
    for rel, tokens in L0_FILES:
        files[rel] = files.get(rel, "") + "".join(f"// {tok}\n" for tok in tokens)
    for rel, tokens in BOOT_FILES:
        files[rel] = files.get(rel, "") + "".join(f"// {tok}\n" for tok in tokens) + "\n"
    files["src/dialog.rs"] = "use rr_dialog_mech::Rr3TurnEvent;\nRR3_CONTRACT_HEARTBEAT_MS\n"
    for rel, body in files.items():
        path = crate / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    return crate


def _cases():
    return (
        ("缺共享核依赖", "Cargo.toml", "", "共享核依赖缺席"),
        ("租约心跳回退", POLICY_FILES[0], "fn x() {}\n", "租约心跳缺席"),
        ("云重试双轨回潮", POLICY_FILES[1], "rr3_cloud_call(1);\n", "云重试双轨回潮"),
        ("运行器单轨断开", PORT_FILES[0][0], "fn x() {}\n", "运行器单轨缺席"),
        ("机制核断开", MECH_FILES[0][0], "fn x() {}\n", "机制核接入缺席"),
        ("契约字面量回潮", CONST_FILES[0], "fn x() {}\n", "契约常量单源缺席"),
        ("旧重复符号回潮", POLICY_FILES[0], "const HTTP_TIMEOUT_MS: u32 = 8_000;\n", "旧重复符号回潮"),
        ("L0 半双工门回退", L0_FILES[0][0], "fn x() {}\n", "L0 半双工/显式停播门缺席"),
        ("必需失败结构化回退", "src/boot/diag.rs", "fn x() {}\n", "必需启动失败结构化/停机路径缺席"),
        ("采集失败绕过停机", "src/mic.rs", "std::process::abort()\n", "采集起栈失败绕过统一停机"),
    )


def _selftest() -> int:
    ok = 0
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        bads = check_crate(_fixture(root / "good"))
        print(("PASS  " if not bads else "FAIL  ") + "esp_contract/好例零误报")
        ok += 0 if not bads else 1
        for name, rel, body, frag in _cases():
            crate = _fixture(root / name)
            (crate / rel).write_text(body, encoding="utf-8")
            hit = any(frag in row for row in check_crate(crate))
            print(("PASS  " if hit else "FAIL  ") + "esp_contract/" + name)
            ok += 0 if hit else 1
    return 0 if ok == 0 else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="ESP 共享核 host 侧契约/形制门")
    ap.add_argument("--root", default=".", help="仓根路径（缺省当前目录）")
    ap.add_argument("--self-test", action="store_true", help="反证自检（不读真仓）")
    args = ap.parse_args()
    if args.self_test:
        return _selftest()
    crate = pathlib.Path(args.root).resolve() / CRATE
    bads = check_crate(crate)
    for row in bads:
        print("FAIL  esp_contract: " + row)
    if bads:
        return 1
    print("PASS  esp_contract: ESP 共享核契约形制（依赖/租约单次/运行器单轨/机制核/契约单源/旧符号零命中/必需失败结构化）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
