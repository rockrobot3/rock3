#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""ESP 共享核 host 侧契约/形制门（S49-233 / P-10）。

xtensa/espidf 目标编译需 esp fork 工具链，两条 esp 构建门在宿主缺工具链时整段
SKIP；共享核接线若回退（断开 rr-cloud-proto / rr-dialog-mech、本地重造重试循环、
把契约值抄回字面量常量），宿主的任何门都不会红。本件做不依赖工具链的静态形制
判据，在 esp32/esp32s3 两条构建门 preflight 之前执行：

1. Cargo.toml 依赖 rr-cloud-proto 与 rr-dialog-mech（共享核在位）；
2. cloud/http.rs、cloud/http/asr.rs、cloud/http/stream.rs 均调用 rr3_cloud_call
   （云策略/重试/取消/错误分类单点）；
3. dialog/mech.rs、dialog/turn.rs、dialog/speak.rs 消费 rr_dialog_mech 的
   Rr3TurnEvent（机制核接入）；
4. dialog/turn.rs、autonomy.rs 引用 RR3_CONTRACT_*（契约常量单源，不抄字面量）；
5. 旧重复符号/契约字面量名零命中（HTTP_TIMEOUT_MS / ASR_RETRY_DELAY_MS /
   RETRY_DELAY_MS / MAX_REPLY / RR3_LLM_MAX_TOKENS）。

用法：
    esp_contract.py [--root .]        # 仓模式：全过退出 0，否则点名退出 1
    esp_contract.py --self-test       # 反证自检：好例零误报 + 五类坏例必红
"""

import argparse
import pathlib
import re
import tempfile

CRATE = "rock3-tools/firmware/esp32-periph-base"
DEPS = ("rr-cloud-proto", "rr-dialog-mech")
POLICY_FILES = (
    "src/cloud/http.rs",
    "src/cloud/http/asr.rs",
    "src/cloud/http/stream.rs",
)
MECH_FILES = (
    "src/dialog/mech.rs",
    "src/dialog/turn.rs",
    "src/dialog/speak.rs",
    "src/dialog/local_plan.rs",
)
CONST_FILES = ("src/dialog/turn.rs", "src/autonomy.rs")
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
        rows += _need(crate, rel, ("rr3_cloud_call(",), "云策略单点缺席")
    for rel in MECH_FILES:
        rows += _need(crate, rel, ("rr_dialog_mech", "Rr3TurnEvent"), "机制核接入缺席")
    for rel in CONST_FILES:
        rows += _need(crate, rel, ("RR3_CONTRACT_",), "契约常量单源缺席")
    return rows + _old_syms(crate)


def _fixture(base: pathlib.Path) -> pathlib.Path:
    crate = base / CRATE
    files = {"Cargo.toml": "\n".join(f'{dep} = "path"' for dep in DEPS)}
    for rel in POLICY_FILES:
        files[rel] = "rr3_cloud_call(1);\n"
    for rel in MECH_FILES:
        files[rel] = files.get(rel, "") + "use rr_dialog_mech::Rr3TurnEvent;\n"
    for rel in CONST_FILES:
        files[rel] = files.get(rel, "") + "RR3_CONTRACT_HEARTBEAT_MS\n"
    files["src/dialog.rs"] = "use rr_dialog_mech::Rr3TurnEvent;\nRR3_CONTRACT_HEARTBEAT_MS\n"
    for rel, body in files.items():
        path = crate / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    return crate


def _cases():
    return (
        ("缺共享核依赖", "Cargo.toml", "", "共享核依赖缺席"),
        ("云策略单点回退", POLICY_FILES[0], "fn x() {}\n", "云策略单点缺席"),
        ("机制核断开", MECH_FILES[0], "fn x() {}\n", "机制核接入缺席"),
        ("契约字面量回潮", CONST_FILES[0], "fn x() {}\n", "契约常量单源缺席"),
        ("旧重复符号回潮", POLICY_FILES[0], "const HTTP_TIMEOUT_MS: u32 = 8_000;\n", "旧重复符号回潮"),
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
    print("PASS  esp_contract: ESP 共享核契约形制（依赖/云策略单点/机制核/契约单源/旧符号零命中）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
