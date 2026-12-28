#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""N-33 ESP 构建计划与分区表门（宿主侧，不依赖 xtensa 工具链）。

判据：
1. `fw_plan.env` 的 feature 集与分区文件名/标签 = 装配单 `[enabled_slots]` 推导值
   （classic safe：esp32,voice-local,face 无 spool；S3 full：全五轴 + OTA 双槽）；
2. 两份分区表几何合法（4KB/64KB 对齐、不重叠、不越界）且标签按芯片形态齐备；
3. sdkconfig / .cargo GLOB / 构建烧录脚本消费计划单点（防回退手抄）。

用法：
    esp_plan_check.py [--root .]   # 仓模式：全过退出 0，否则点名退出 1
    esp_plan_check.py --self-test  # 反证自检：好例零误报 + 四类坏例必红
"""

import argparse
import pathlib
import sys
import tomllib

CRATE = "rock3-tools/firmware/esp32-periph-base"
TAGS = ("classic", "s3")
CHIP = {"classic": "esp32", "s3": "esp32s3"}
FLASH = {"classic": 4 * 1024 * 1024, "s3": 16 * 1024 * 1024}
PROFILE = {
    "classic": "rock3-profiles/variants/esp32-mini.toml",
    "s3": "rock3-profiles/products/esp32s3-mini.toml",
}
REQUIRED = {"classic": ("factory",), "s3": ("factory", "ota_0", "ota_1", "spool")}
FORBIDDEN = {"classic": ("spool",), "s3": ()}


def _slots(doc):
    groups = doc.get("enabled_slots", {}).values()
    return {s for arr in groups for s in arr}


def _axes(slots):
    has = slots.__contains__
    cog = any(s.startswith("cognition.") for s in slots)
    return [
        ("voice-local", has("audio.capture") or has("audio.vad")),
        ("face", has("ui.face")),
        ("playout", has("audio.playback")),
        ("autonomy", has("net.wifi") or cog),
        ("cloud", cog),
    ]


def _feats(tag, doc):
    return [CHIP[tag]] + [name for name, on in _axes(_slots(doc)) if on]


def _parts(text):
    rows = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        cells = [c.strip() for c in line.split(",")]
        if len(cells) < 5:
            raise ValueError(f"列数不足: {raw}")
        rows.append((cells[0], cells[1], int(cells[3], 0), int(cells[4], 0)))
    return rows


def _geom(tag, rows):
    errs, prev = [], 0
    for i, (name, ptype, off, size) in enumerate(rows):
        if i > 0 and off < prev:
            errs.append(f"{tag} 分区 {name} 重叠（off={off:#x}）")
        if off % 0x1000 or size == 0 or size % 0x1000:
            errs.append(f"{tag} 分区 {name} 未按 4KB 对齐")
        if ptype == "app" and (off % 0x10000 or size % 0x10000):
            errs.append(f"{tag} app 分区 {name} 未按 64KB 对齐")
        prev = off + size
    if prev > FLASH[tag]:
        errs.append(f"{tag} 分区表越界 end={prev:#x} > {FLASH[tag]:#x}")
    return errs


def _labels(tag, rows):
    names = {r[0] for r in rows}
    errs = [f"{tag} 缺 {n}" for n in REQUIRED[tag] if n not in names]
    errs += [f"{tag} 不应含 {n}" for n in FORBIDDEN[tag] if n in names]
    ota = {r[0]: r[3] for r in rows if r[0] in ("ota_0", "ota_1")}
    if len(ota) == 2 and ota["ota_0"] != ota["ota_1"]:
        errs.append(f"{tag} ota_0/ota_1 尺寸不等")
    return errs


def _read_env(text):
    env = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, val = line.partition("=")
        if not sep:
            raise ValueError(f"env 行坏形: {raw}")
        env[key] = val
    return env


def _need(root, rel, needle):
    path = root / rel
    if not path.is_file() or needle not in path.read_text(encoding="utf-8"):
        return [f"{rel} 缺 {needle}"]
    return []


def _check_one(root, env, tag):
    up = tag.upper()
    errs = []
    doc = tomllib.loads((root / PROFILE[tag]).read_text(encoding="utf-8"))
    want_feat = ",".join(_feats(tag, doc))
    if env.get(f"RR3_FW_FEATURES_{up}") != want_feat:
        errs.append(f"{tag} feature 集不符：{env.get(f'RR3_FW_FEATURES_{up}')} ≠ {want_feat}")
    if env.get(f"RR3_FW_PART_{up}") != f"partitions_{tag}.csv":
        errs.append(f"{tag} 分区文件名不符")
    rows = _parts((root / CRATE / f"partitions_{tag}.csv").read_text(encoding="utf-8"))
    errs += _geom(tag, rows) + _labels(tag, rows)
    labels = ",".join(r[0] for r in rows)
    if env.get(f"RR3_FW_LABELS_{up}") != labels:
        errs.append(f"{tag} 标签串不符：{env.get(f'RR3_FW_LABELS_{up}')} ≠ {labels}")
    return errs


def _check_repo(root):
    env = _read_env((root / CRATE / "fw_plan.env").read_text(encoding="utf-8"))
    errs = []
    for tag in TAGS:
        errs += _check_one(root, env, tag)
    errs += _need(root, f"{CRATE}/sdkconfig.defaults", 'partitions_classic.csv')
    errs += _need(root, f"{CRATE}/sdkconfig.defaults.esp32s3", 'partitions_s3.csv')
    errs += _need(root, f"{CRATE}/sdkconfig.defaults.esp32s3", 'BOOTLOADER_APP_ROLLBACK_ENABLE=y')
    errs += _need(root, f"{CRATE}/.cargo/config.toml", 'partitions_*.csv')
    for rel in ("rock3-tools/deploy/flash-esp32.sh", "rock3-tools/deploy/image-esp32.sh"):
        errs += _need(root, rel, "ci/lib/esp-plan.sh")
    for rel in ("rock3-tools/deploy/fw-set.sh", "ci/lib/release-verify.firmware.sh"):
        errs += _need(root, rel, "rr3-partitions-classic.csv")
        errs += _need(root, rel, "rr3-partitions-s3.csv")
    errs += _need(root, ".github/workflows/publish.yml", "esp-plan.sh")
    errs += _need(root, ".github/workflows/publish.yml", "rr3_fw_features")
    errs += _need(root, f"{CRATE}/src/ota.rs", "esp_ota_set_boot_partition")
    errs += _need(
        root,
        f"{CRATE}/src/ota_gate.rs",
        "esp_ota_mark_app_valid_cancel_rollback",
    )
    errs += _need(root, f"{CRATE}/src/boot.rs", "rr3_ota_gate_start")
    errs += _need(root, f"{CRATE}/src/ota_gate.rs", "Rr3OtaGate")
    errs += _need(
        root,
        "rock3-base/runtime/protocols/rr-periph-proto/src/ota_gate.rs",
        "RR3_OTA_CONFIRM_STABLE_MS",
    )
    errs += _need(root, f"{CRATE}/src/commands.rs", "rr3_ota_exec")
    errs += _need(root, "rock3-tools/cli/rr3-flash/src/main.rs", "ota-push")
    return errs


def _selftest():
    good_c = [("nvs", "data", 0x9000, 0x6000), ("factory", "app", 0x10000, 0x3F0000)]
    good_s = [
        ("nvs", "data", 0x9000, 0x6000),
        ("factory", "app", 0x10000, 0x300000),
        ("ota_0", "app", 0x310000, 0x500000),
        ("ota_1", "app", 0x810000, 0x500000),
        ("spool", "data", 0xD10000, 0x100000),
    ]
    cases = [
        ("classic 好例", "classic", good_c, False),
        ("S3 好例", "s3", good_s, False),
        ("classic 含 spool", "classic", good_c + [("spool", "data", 0x400000, 0x1000)], True),
        ("S3 缺 ota_1", "s3", good_s[:3] + good_s[4:], True),
        ("S3 重叠", "s3", good_s[:3] + [("ota_1", "app", 0x700000, 0x500000)], True),
    ]
    ok = 0
    for name, tag, rows, want_bad in cases:
        errs = _geom(tag, rows) + _labels(tag, rows)
        hit = bool(errs) == want_bad
        print(("PASS  " if hit else "FAIL  ") + "esp_plan/" + name)
        ok += 0 if hit else 1
    return 0 if ok == 0 else 1


def main():
    ap = argparse.ArgumentParser(description="ESP 构建计划与分区表门（N-33）")
    ap.add_argument("--root", default=".")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        return _selftest()
    errs = _check_repo(pathlib.Path(args.root).resolve())
    for e in errs:
        print("FAIL  esp_plan: " + e)
    if errs:
        return 1
    print("PASS  esp_plan: 装配单→feature 集/分区表/配置/脚本消费全链一致（N-33）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
