#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# RK3566 镜像/分区契约结构门（S44-1，P19 B1 扩面）：以 rk3566-image.toml 为单一
# 真源，对账 genimage / post-image / 烧录文档 / defconfig / 内核片段 / extlinux /
# 镜像清单目标 / U-Boot 回滚链主机侧资产；任何一侧漂移在到板前静态红。
#
# 用法：bash ci/platform/rk-image-check.sh [--self-test]
# 退出码：0 = 全过；1 = 任一断言失败。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
python3 - "$ROOT" "${1:-}" <<'PY'
import pathlib, re, shutil, sys, tempfile, tomllib

ROOT = pathlib.Path(sys.argv[1])
SELFTEST = sys.argv[2] if len(sys.argv) > 2 else ""

CFG_TEXT = """
BR2_aarch64=y
BR2_INIT_BUSYBOX=y
BR2_ROOTFS_POST_BUILD_SCRIPT=board/radxa-zero3/post-build.sh
BR2_ROOTFS_POST_IMAGE_SCRIPT=board/radxa-zero3/post-image.sh support/scripts/genimage.sh
BR2_ROOTFS_POST_SCRIPT_ARGS=-c $(BUILD_DIR)/genimage-rock3.cfg
BR2_LINUX_KERNEL_CUSTOM_VERSION_VALUE=6.6
BR2_LINUX_KERNEL_PATCH=board/radxa-zero3/patches
BR2_LINUX_KERNEL_INTREE_DTS_NAME=rockchip/rk3566-radxa-zero-3w rockchip/rk3566-radxa-zero-3e
BR2_LINUX_KERNEL_CONFIG_FRAGMENT_FILES=board/radxa-zero3/kernel.fragment
BR2_TARGET_UBOOT_BOARD_DEFCONFIG=radxa-zero-3-rk3566
BR2_TARGET_UBOOT_FORMAT_CUSTOM_NAME=idbloader.img u-boot.itb
BR2_PACKAGE_ROCKCHIP_RKBIN=y
BR2_TARGET_UBOOT_NEEDS_ROCKCHIP_RKBIN=y
BR2_PACKAGE_HOST_GENIMAGE=y
BR2_PACKAGE_HOST_DOSFSTOOLS=y
BR2_PACKAGE_HOST_MTOOLS=y
BR2_PACKAGE_ALSA_UTILS=y
BR2_PACKAGE_I2C_TOOLS=y
"""


def need(errs, cond, msg):
    if not cond:
        errs.append(msg)


def kv_lines(text):
    out = {}
    for line in text.splitlines():
        m = re.match(r"^([A-Za-z0-9_]+)=(.*)$", line.strip())
        if m:
            v = m.group(2).strip()
            if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
                v = v[1:-1]
            out[m.group(1)] = v
    return out


def img_blocks(gt):
    blocks, cur = {}, None
    for line in gt.splitlines():
        m = re.match(r"^\s*image\s+(\S+)\s*\{", line)
        if m:
            cur = m.group(1)
            blocks[cur] = []
        if cur is not None:
            blocks[cur].append(line)
    return blocks


def part_blocks(gt):
    blocks, cur = {}, None
    for line in gt.splitlines():
        m = re.match(r"^\s*partition\s+(\S+)\s*\{", line)
        if m:
            cur, blocks[m.group(1)] = m.group(1), []
        elif cur and re.match(r"^\s*\}", line):
            cur = None
        elif cur:
            blocks[cur].append(line)
    return blocks


def doc_load(r, errs):
    cp = r / "rock3-contracts/deploy/rk3566-image.toml"
    if not cp.is_file():
        errs.append("契约缺失: rock3-contracts/deploy/rk3566-image.toml")
        return None
    doc = tomllib.loads(cp.read_text(encoding="utf-8"))
    need(errs, doc.get("schema_version") == 1 and doc.get("schema") == "rk3566-image",
         "契约 schema 非法")
    for key in ("genimage", "post_build", "s99_init", "post_image", "flash_doc", "defconfig",
                "kernel_fragment", "extlinux", "board_doc"):
        p = r / doc.get(key, "")
        need(errs, bool(doc.get(key)) and p.is_file(), f"契约文件缺失（{key}）: {p}")
    return doc


def part_checks(r, doc, errs):
    gen = r / doc["genimage"]
    post = r / doc["post_image"]
    flash = r / doc["flash_doc"]
    gt = gen.read_text(encoding="utf-8")
    pt = post.read_text(encoding="utf-8")
    ft = flash.read_text(encoding="utf-8")
    parts = doc.get("partition", [])
    need(errs, bool(parts), "分区为空")
    need(errs, doc.get("gpt") is True, "契约 gpt 须为 true")
    pb = part_blocks(gt)
    for part in parts:
        for k in ("name", "image", "kind"):
            need(errs, bool(part.get(k)), f"分区缺字段: {part}")
        name, img = part.get("name", ""), part.get("image", "")
        blk = "\n".join(pb.get(name, []))
        need(errs, name in pb, f"genimage 缺分区: {name}")
        need(errs, f'image = "{img}"' in blk, f"genimage 分区 {name} 未指向镜像 {img}")
        off = part.get("offset")
        if off:
            need(errs, f"offset = {off}" in blk, f"genimage 分区 {name} 缺偏移 {off}")
    merged = doc.get("merged_image")
    need(errs, bool(merged) and merged in gt, f"genimage 缺整盘镜像: {merged}")
    patches = gen.parent / "patches"
    ptxt = "\n".join(p.read_text(encoding="utf-8", errors="ignore")
                     for p in patches.glob("*.patch")) if patches.is_dir() else ""
    dtbs = doc.get("dtb", [])
    need(errs, bool(dtbs), "契约缺 dtb 声明")
    for b in dtbs:
        need(errs, b.endswith(".dtb"), f"dtb 名称非法: {b}")
        if b.endswith(".dtb"):
            need(errs, b[:-4] + ".dts" in ptxt, f"板级 patch 未注册 dts: {b}")
    for art in doc.get("artifact", []):
        need(errs, bool(art.get("name")) and bool(art.get("kind")), f"artifact 字段不全: {art}")
        need(errs, art.get("name", "") in gt, f"genimage 未产出制品: {art.get('name')}")
    for ph in sorted(set(re.findall(r"@([A-Z_]+)@", gt))):
        if ph == "TARGET_DIR":
            need(errs, "TARGET_DIR" in pt, "post-image 未处理 TARGET_DIR")
        else:
            need(errs, f"inject {ph}" in pt, f"post-image 未注入占位符: {ph}")
    need(errs, "rr3-flash" in ft, "flash-maskrom.md 未指向 rr3-flash 入口")
    need(errs, "真板" in ft, "flash-maskrom.md 未标注真板待验")
    need(errs, "rkdeveloptool rd" in ft, "flash-maskrom.md 缺 rkdeveloptool rd 复位命令")
    need(errs, "rkdeveloptool rd 3" in ft,
         "flash-maskrom.md 缺 maskrom 复位子码（rkdeveloptool rd 3；无子码 rd 只回正常引导）")
    need(errs, "bcdUSB" in ft,
         "flash-maskrom.md 缺 maskrom/loader 判定口径（sysfs bcdUSB 奇偶，非 PID）")
    need(errs, "rkdeveloptool reset" not in ft, "flash-maskrom.md 仍写无效的 rkdeveloptool reset")
    need(errs, "rkdeveloptool gpt" not in ft, "flash-maskrom.md 仍含冗余 gpt 步（wl 0 已含 GPT）")
    pbt = (r / doc["post_build"]).read_text(encoding="utf-8")
    need(errs, re.search(r"LABEL=boot\s+/boot\s+vfat", pbt) is not None, "post-build fstab 缺 boot 分区挂载（LABEL=boot /boot vfat；OTA 改不到 extlinux.conf）")
    need(errs, "S99rrd.sh" in pbt,
         "post-build 未安装 S99rrd.sh（镜像缺 /etc/init.d/S99rrd，开机不起 rrd）")
    s99t = (r / doc["s99_init"]).read_text(encoding="utf-8")
    for tok in ("RR3_OTA_TRUST_BOOTCONF=/boot/extlinux", "RR3_OTA_TRUST_SLOT_DEV=/dev",
                "/data/rockrobot3/rrd-trust.env"):
        need(errs, tok in s99t, f"S99rrd 缺 OTA 信任表注入 {tok}（ctl.ota 恒拒）")
    for tok in ("restart 失败", "未启动新实例"):
        need(errs, tok in s99t, f"S99rrd restart 超时未判红（缺 {tok}；旧实现落双启防抖 exit 0 假成功）")
    need(errs, re.search(r"守护壳启动失败[^\n]*\n\s*exit 1", s99t) is not None, "S99rrd start-stop-daemon 失败未判红（缺 exit 1；旧实现只点名照返 0，restart 假成功）")
    bd = (r / doc["board_doc"]).read_text(encoding="utf-8")
    for tok, why in (
        ("export RR3_OTA_TRUST_SLOT_DEV=/dev", "作业卡行 7 直调 CLI 缺信任前缀注入"),
        ("rr3-ota-ctl rollback ok --env /etc/fw_env.config",
         "作业卡行 7 缺升级后解除回滚链（bootlimit 到点会被 altbootcmd 回滚）"),
        ("占位文本不可执行", "作业卡行 7 未警示 altcmd 占位不可执行"),
        ("ext4 卷标", "作业卡行 7 未说明 --slot-dev 卷标归属门（防填错分区覆盖运行槽）"),
    ):
        need(errs, tok in bd, f"rk3566-zero3.md {why}（缺 {tok}）")
    return gt


def boot_checks(r, doc, gt, errs):
    blocks = img_blocks(gt)
    boot = "\n".join(blocks.get("boot.vfat", []))
    dtbs = doc.get("dtb", [])
    need(errs, '"Image"' in boot, "genimage boot.vfat 未装入 Image")
    need(errs, re.search(r'label\s*=\s*"boot"', boot) is not None,
         "genimage boot.vfat 缺卷标 boot（与 fstab LABEL=boot 挂载联动）")
    for b in dtbs:
        need(errs, f'"{b}"' in boot,
             f"genimage boot.vfat 未装入 {b}（换变体 fdt 即板上 Missing FDT）")
    xt = (r / doc["extlinux"]).read_text(encoding="utf-8")
    m = re.search(r"^\s*fdt\s+/?(.+\.dtb)\s*$", xt, re.M)
    need(errs, m is not None, "extlinux.conf 缺 fdt 行")
    if m:
        need(errs, m.group(1) in dtbs, f"extlinux fdt 不在契约 dtb 清单: {m.group(1)}")
    am = re.search(r"^\s*append\s+(.+)$", xt, re.M)
    need(errs, am is not None, "extlinux.conf 缺 append 行")
    if am:
        need(errs, "root=LABEL=rr_a" in am.group(1),
             "extlinux append 缺默认 A 槽 root=LABEL=rr_a")
    for part in doc.get("partition", []):
        if part.get("kind") not in ("rootfs", "factory", "staging", "data"):
            continue
        want = "rr_data" if part.get("name") == "data" else part.get("name")
        blk = "\n".join(blocks.get(part.get("image", ""), []))
        need(errs, bool(re.search(rf'label\s*=\s*"{re.escape(want)}"', blk)),
             f"genimage {part.get('image')} 缺卷标 {want}")
    return xt


def cfg_checks(r, doc, errs):
    cfg = kv_lines((r / doc["defconfig"]).read_text(encoding="utf-8"))
    for k, v in kv_lines(CFG_TEXT).items():
        need(errs, cfg.get(k) == v, f"defconfig {k} 应为 {v}（实得 {cfg.get(k)!r}）")
    for k in ("BR2_PACKAGE_ROCKCHIP_RKBIN_TPL_FILENAME",
              "BR2_PACKAGE_ROCKCHIP_RKBIN_BL31_FILENAME"):
        need(errs, bool(cfg.get(k)), f"defconfig 缺 {k}（rkbin TPL/BL31 文件名）")
    need(errs, cfg.get("BR2_PACKAGE_PYTHON3") != "y",
         "defconfig 重新选入 PYTHON3（目标侧零 python 消费者）")
    ftxt = (r / doc["kernel_fragment"]).read_text(encoding="utf-8")
    active = {ln.strip() for ln in ftxt.splitlines()
              if ln.strip() and not ln.lstrip().startswith("#")}
    for k in ("CONFIG_DEVTMPFS=y", "CONFIG_DEVTMPFS_MOUNT=y"):
        need(errs, k in active, f"kernel.fragment 缺生效行 {k}")


def man_checks(r, xt, errs):
    mp = r / "rock3-contracts/deploy/image-manifest.toml"
    need(errs, mp.is_file(), "image-manifest.toml 缺失")
    if not mp.is_file():
        return
    mdoc = tomllib.loads(mp.read_text(encoding="utf-8"))
    tg = next((t for t in mdoc.get("target", []) if t.get("id") == "rk3566"), None)
    need(errs, tg is not None, "image-manifest.toml 缺 rk3566 目标")
    if not tg:
        return
    need(errs, tg.get("family") == "rockchip", f"清单 rk3566 family 应为 rockchip（实得 {tg.get('family')}）")
    need(errs, tg.get("chip") == "rk3566", "清单 rk3566 chip 不符")
    need(errs, tg.get("verify_boot") == "serial-ssh", "清单 rk3566 verify_boot 应为 serial-ssh")
    need(errs, {"full", "erase"} <= set(tg.get("modes", [])), "清单 rk3566 modes 缺 full/erase")
    need(errs, "Linux version" in tg.get("boot_markers", []), "清单 rk3566 缺启动标记 Linux version")
    need(errs, "Kernel panic" in tg.get("negative_markers", []), "清单 rk3566 缺负向标记 Kernel panic")
    cb = re.search(r"console=ttyS2,(\d+)", xt)
    baud = int(cb.group(1)) if cb else 0
    need(errs, baud > 0, "extlinux.conf 缺 console=ttyS2,<波特率>")
    need(errs, tg.get("verify_baud") == baud,
         f"清单 verify_baud {tg.get('verify_baud')} 与 extlinux console {baud} 不一致")


def roll_checks(r, errs):
    benv = r / "rock3-base/runtime/protocols/rr-ota/src/bootenv.rs"
    need(errs, benv.is_file(), "rr-ota bootenv.rs 缺失（回滚链主机侧）")
    if benv.is_file():
        btxt = benv.read_text(encoding="utf-8")
        for tok in ("bootcount", "bootlimit", "altbootcmd", "upgrade_available"):
            need(errs, f'rr3_env_set("{tok}"' in btxt, f"bootenv.rs 缺回滚变量写口 {tok}")
        need(errs, "(0x20..=0x7e)" in btxt,
             "bootenv.rs 缺 altbootcmd 可打印 ASCII 上膛门（中文占位/控制符须拒）")
    sl = r / "rock3-base/runtime/protocols/rr-ota/src/slot.rs"
    sdv = r / "rock3-base/runtime/protocols/rr-ota/src/slot/dev.rs"
    need(errs, sl.is_file(), "rr-ota slot.rs 缺失（槽位写入面）")
    need(errs, sdv.is_file(), "rr-ota slot/dev.rs 缺失（设备打开与归属核验面）")
    if sl.is_file() and sdv.is_file():
        stxt = sl.read_text(encoding="utf-8") + sdv.read_text(encoding="utf-8")
        need(errs, "rr3_label_chk" in stxt and "0xEF53" in stxt,
             "slot 缺块设备 ext4 卷标归属门（--slot-dev 填错分区会覆盖另一槽）")
    cli = r / "rock3-base/ota/rr3-ota-ctl/src/bootconf_cmd.rs"
    need(errs, cli.is_file(), "rr3-ota-ctl bootconf_cmd.rs 缺失")
    if cli.is_file():
        ct = cli.read_text(encoding="utf-8")
        for tok in ('"rollback"', 'Some("arm")', 'Some("ok")'):
            need(errs, tok in ct, f"rr3-ota-ctl 缺回滚子命令分派 {tok}")


def check(r):
    errs = []
    doc = doc_load(r, errs)
    if doc is None:
        return errs
    if errs:
        return errs
    gt = part_checks(r, doc, errs)
    xt = boot_checks(r, doc, gt, errs)
    cfg_checks(r, doc, errs)
    man_checks(r, xt, errs)
    roll_checks(r, errs)
    return errs


FIXTURE = [
    "rock3-contracts/deploy/rk3566-image.toml",
    "rock3-contracts/deploy/image-manifest.toml",
    "rock3-base/os/buildroot/configs/rock3_zero3_defconfig",
    "rock3-base/os/buildroot/board/radxa-zero3/kernel.fragment",
    "rock3-base/os/buildroot/board/radxa-zero3/extlinux.conf",
    "rock3-base/os/buildroot/board/radxa-zero3/genimage.cfg",
    "rock3-base/os/buildroot/board/radxa-zero3/post-build.sh",
    "rock3-base/os/buildroot/board/radxa-zero3/S99rrd.sh",
    "rock3-base/os/buildroot/board/radxa-zero3/post-image.sh",
    "rock3-base/os/buildroot/board/radxa-zero3/flash-maskrom.md",
    "rock3-base/os/distro/boards/rk3566-zero3.md",
    "rock3-base/runtime/protocols/rr-ota/src/bootenv.rs",
    "rock3-base/runtime/protocols/rr-ota/src/slot.rs",
    "rock3-base/runtime/protocols/rr-ota/src/slot/dev.rs",
    "rock3-base/ota/rr3-ota-ctl/src/bootconf_cmd.rs",
]


def copy_fixture(tmp):
    for rel in FIXTURE:
        dst = tmp / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, dst)
    shutil.copytree(ROOT / "rock3-base/os/buildroot/board/radxa-zero3/patches",
                    tmp / "rock3-base/os/buildroot/board/radxa-zero3/patches")


def mut_case(tmp, label, rel, old, new, needle):
    p = tmp / rel
    orig = p.read_text(encoding="utf-8")
    if old not in orig:
        print(f"FAIL  自检夹具锚失配: {label}（找不到 {old!r}）", file=sys.stderr)
        sys.exit(1)
    p.write_text(orig.replace(old, new), encoding="utf-8")
    got = check(tmp)
    p.write_text(orig, encoding="utf-8")
    if not any(needle in e for e in got):
        print(f"FAIL  自检负例未拒绝: {label}（{got}）", file=sys.stderr)
        sys.exit(1)
    print(f"PASS  rk-image-check 自检负例拒绝: {label}")


def self_test():
    with tempfile.TemporaryDirectory(prefix="rr3-rk-chk-") as td:
        tmp = pathlib.Path(td)
        copy_fixture(tmp)
        errs = check(tmp)
        if errs:
            print("FAIL  自检夹具基线未过: " + "；".join(errs), file=sys.stderr)
            sys.exit(1)
        print("PASS  rk-image-check 自检正例（真实文件副本全过）")
        cases = [
            ("defconfig 丢 POST_SCRIPT_ARGS", "rock3-base/os/buildroot/configs/rock3_zero3_defconfig",
             'BR2_ROOTFS_POST_SCRIPT_ARGS="-c $(BUILD_DIR)/genimage-rock3.cfg"', "",
             "BR2_ROOTFS_POST_SCRIPT_ARGS"),
            ("boot.vfat 漏 3e dtb", "rock3-base/os/buildroot/board/radxa-zero3/genimage.cfg",
             '"rk3566-radxa-zero-3e.dtb",', "", "rk3566-radxa-zero-3e.dtb"),
            ("内核片段丢 devtmpfs_mount", "rock3-base/os/buildroot/board/radxa-zero3/kernel.fragment",
             "CONFIG_DEVTMPFS=y\nCONFIG_DEVTMPFS_MOUNT=y", "CONFIG_DEVTMPFS=y",
             "CONFIG_DEVTMPFS_MOUNT"),
            ("清单波特率漂移", "rock3-contracts/deploy/image-manifest.toml",
             "verify_baud = 1500000", "verify_baud = 115200", "verify_baud"),
            ("extlinux 默认槽漂移", "rock3-base/os/buildroot/board/radxa-zero3/extlinux.conf",
             "append root=LABEL=rr_a", "append root=LABEL=rr_b", "root=LABEL=rr_a"),
            ("回滚链变量缺失", "rock3-base/runtime/protocols/rr-ota/src/bootenv.rs",
             '"altbootcmd"', '"altboot"', "altbootcmd"),
            ("回滚链丢 altcmd ASCII 门", "rock3-base/runtime/protocols/rr-ota/src/bootenv.rs",
             "(0x20..=0x7e)", "(0x20..=0x7f)", "可打印 ASCII"),
            ("boot.vfat 丢卷标 boot", "rock3-base/os/buildroot/board/radxa-zero3/genimage.cfg",
             'label = "boot"', 'label = "BOOT"', "卷标 boot"),
            ("slot 丢卷标归属门", "rock3-base/runtime/protocols/rr-ota/src/slot/dev.rs",
             "0xEF53", "0xEF54", "卷标归属门"),
            ("作业卡漏 slot-dev 卷标门", "rock3-base/os/distro/boards/rk3566-zero3.md",
             "ext4 卷标", "分区号", "ext4 卷标"),
            ("defconfig 丢 i2c-tools", "rock3-base/os/buildroot/configs/rock3_zero3_defconfig",
             "BR2_PACKAGE_I2C_TOOLS=y", "", "BR2_PACKAGE_I2C_TOOLS"),
            ("烧录文档复位命令回退 reset", "rock3-base/os/buildroot/board/radxa-zero3/flash-maskrom.md", "rkdeveloptool rd", "rkdeveloptool reset", "reset"),
            ("烧录文档 maskrom 复位漏子码 3", "rock3-base/os/buildroot/board/radxa-zero3/flash-maskrom.md", "rkdeveloptool rd 3", "rkdeveloptool rd", "rd 3"),
            ("烧录文档模式判定回退 PID", "rock3-base/os/buildroot/board/radxa-zero3/flash-maskrom.md",
             "bcdUSB", "PID 表", "bcdUSB"),
            ("烧录文档回退冗余 gpt", "rock3-base/os/buildroot/board/radxa-zero3/flash-maskrom.md",
             "rkdeveloptool wl 0", "rkdeveloptool gpt rock3-zero3.img\nrkdeveloptool wl 0",
             "gpt"),
            ("post-build 丢 boot 挂载", "rock3-base/os/buildroot/board/radxa-zero3/post-build.sh",
             "LABEL=boot", "LABEL=root", "LABEL=boot"),
            ("post-build 丢 S99rrd 安装", "rock3-base/os/buildroot/board/radxa-zero3/post-build.sh",
             'install -m 0755 "$SCRIPT_DIR/S99rrd.sh"', 'install -m 0755 "$SCRIPT_DIR/S99old.sh"',
             "S99rrd.sh"),
            ("S99rrd 丢 OTA 信任表", "rock3-base/os/buildroot/board/radxa-zero3/S99rrd.sh", "RR3_OTA_TRUST_BOOTCONF=/boot/extlinux", "RR3_OTA_TRUST_BOOTCONF=/boot", "RR3_OTA_TRUST_BOOTCONF=/boot/extlinux"),
            ("作业卡漏回滚解除 rollback ok", "rock3-base/os/distro/boards/rk3566-zero3.md",
             "rr3-ota-ctl rollback ok --env /etc/fw_env.config", "rr3-ota-ctl rollback ok",
             "rollback ok --env /etc/fw_env.config"),
            ("作业卡漏直调信任前缀", "rock3-base/os/distro/boards/rk3566-zero3.md",
             "export RR3_OTA_TRUST_SLOT_DEV=/dev", "export RR3_OTA_TRUST_SLOT_DEV=",
             "RR3_OTA_TRUST_SLOT_DEV=/dev"),
            ("作业卡丢 altcmd 占位警示", "rock3-base/os/distro/boards/rk3566-zero3.md",
             "占位文本不可执行", "占位", "占位文本不可执行"),
            ("rr_b 分区指错镜像", "rock3-base/os/buildroot/board/radxa-zero3/genimage.cfg",
             'partition rr_b {\n\t\timage = "rr_b.ext4"', 'partition rr_b {\n\t\timage = "rr_a.ext4"',
             "分区 rr_b 未指向镜像 rr_b.ext4"),
            ("S99rrd restart 超时未判红", "rock3-base/os/buildroot/board/radxa-zero3/S99rrd.sh", "restart 失败", "restart 跳过", "restart 超时未判红"),
            ("S99rrd start-stop-daemon 失败未判红", "rock3-base/os/buildroot/board/radxa-zero3/S99rrd.sh", "日志路径见下\" >&2\n\t\t\texit 1", "日志路径见下\" >&2\n\t\t\ttrue", "start-stop-daemon 失败未判红"),
        ]
        for c in cases:
            mut_case(tmp, *c)
        print(f"PASS  rk-image-check 自检（正例 + {len(cases)} 负例）")


if SELFTEST == "--self-test":
    self_test()
    sys.exit(0)
ERR = check(ROOT)
if ERR:
    for e in ERR:
        print(f"FAIL  {e}", file=sys.stderr)
    sys.exit(1)
DOC = tomllib.loads((ROOT / "rock3-contracts/deploy/rk3566-image.toml").read_text(encoding="utf-8"))
print(f"PASS  RK3566 镜像契约：{len(DOC.get('partition', []))} 分区 / "
      f"{len(DOC.get('artifact', []))} 制品与 genimage/post-image/烧录文档/"
      f"defconfig/引导/清单/回滚主机侧一致")
PY
