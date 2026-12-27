# SPDX-License-Identifier: Apache-2.0
"""发布面与正式制品面判据（publish.yml / buildroot.yml）。

五腿完整性、merge 三架构、固件与 distro 资产集、ghcr 托管、job 覆盖契约——这些判据
只在 tag/main 暴露，故与结构面分开成篇，改动聚焦发布策略。
批948 反向对表收官：全 workflow 脚本调用逐一对表后，补钉四处此前只活在
workflow 文本里的判据/生产端（fw-set 三道判据 / 五腿版本同源 / 整片装配端 /
cross-artifacts 两处生产端 + buildroot release 的 ota-bundle）；log-digest/fetch
为管道伴生步（删除即断判据或仅为鲁棒性），有意不入册（理由见批948 计划册）。
"""

import re

from workflow_common import jobs_of, live_needle, trigger_block
from workflow_graph import needs_of

# 发布运行面十件（rrd + 六模块 + 三工具）：镜像根按名装这十件，少编任何一件
# 只在装机后才暴露——build 腿的清单按名钉住，增删须同批评审。
PUBLISH_MODULES = ("act", "brain", "connect", "interact", "sense", "power")
PUBLISH_TOOLS = (
    "rock3-tools/cli/rr3-ctl/Cargo.toml",
    "rock3-base/ota/rr3-ota-ctl/Cargo.toml",
    "rock3-tools/cli/rr3-pack/Cargo.toml",
)


def runtime_problems(block, rel):
    """发布构建清单：rrd + 六模块 + 三工具逐名在场（活行口径，批541）。"""
    bad = []
    if not live_needle(block, "-p rrd"):
        bad.append(f"{rel} build 缺 -p rrd（运行面十件之一）")
    # 模块环从活行解析：注释掉的 for 行不算模块在场，seen 为空会逐名报缺。
    m = None
    for line in block:
        if line.lstrip().startswith("#"):
            continue
        m = re.search(r"for m in ([\w ]+); do", line)
        if m:
            break
    seen = set(m.group(1).split()) if m else set()
    for mod in PUBLISH_MODULES:
        if mod not in seen:
            bad.append(f"{rel} build 运行面缺模块 {mod}（六模块清单被削）")
    for path in PUBLISH_TOOLS:
        if not live_needle(block, path):
            bad.append(f"{rel} build 缺 {path}（运行面工具件被削）")
    return bad


# 版本口径同源的五条发布腿（批948）：meta 步必须走 release-tag.sh——任一腿
# 换成硬编码版本 = 同一次发布里镜像/固件/distro 版本漂移。执法点单点在
# release-tag.sh（自检在 gate scripts job），逐腿钉住。
TAG_LEGS = ("build", "build-riscv64", "merge", "firmware", "distro-bundle")


def _tag_source_problems(jobs, rel):
    """五条发布腿的版本口径单点（批948）：缺 release-tag.sh 即版本漂移形态。"""
    return [
        f"{rel} job {job} 缺版本同源入口 release-tag.sh（发布腿版本口径漂移）"
        for job in TAG_LEGS
        if job in jobs and not live_needle(jobs[job], "release-tag.sh")
    ]


def release_problems(text, rel):
    """发布面完整性：五腿齐；逐腿判据分给下方小函数（单函数 <50 行）。"""
    if rel.name != "publish.yml":
        return []
    jobs = dict(jobs_of(text))
    bad = []
    for job in ("build", "build-riscv64", "merge", "firmware", "distro-bundle", "release-verify"):
        if job not in jobs:
            bad.append(f"{rel} 缺发布 job {job}（发布面被削）")
    bad.extend(_tag_source_problems(jobs, rel))
    for name, check in (
        ("build", build_problems),
        ("build-riscv64", riscv_problems),
        ("merge", merge_problems),
        ("firmware", firmware_problems),
        ("distro-bundle", distro_problems),
        ("release-verify", verify_problems),
    ):
        block = jobs.get(name)
        if block is not None:
            bad.extend(check(block, rel))
    return bad


def build_problems(block, rel):
    """原生双架构腿：amd64/arm64 矩阵 + 装机面两段冒烟 + 运行面十件。"""
    bad = []
    for needle in (
        "arch: amd64",
        "arch: arm64",
        "platform: linux/amd64",
        "platform: linux/arm64",
        "ubuntu-24.04-arm",
    ):
        if not live_needle(block, needle):
            bad.append(f"{rel} build 矩阵缺 {needle}（原生发布腿缩水）")
    for needle in ("stage-image.sh", "image-smoke.sh file", "image-smoke.sh run"):
        if not live_needle(block, needle):
            bad.append(f"{rel} build 缺 {needle}（发布镜像未按装机面验证）")
    bad.extend(runtime_problems(block, rel))
    return bad


def riscv_problems(block, rel):
    """riscv 腿：构建路径单点复用 + 推送机制二选一（判据是"必须真推送"）。"""
    bad = []
    if not live_needle(block, "build-riscv-image.sh"):
        bad.append(f"{rel} build-riscv64 未复用 build-riscv-image.sh（发布路径分叉）")
    if not live_needle(block, "docker push") and not live_needle(
        block, "build-riscv-image.sh --push"
    ):
        bad.append(f"{rel} build-riscv64 未推送（需 docker push 或 build-riscv-image.sh --push）")
    for needle in ("pack-bundle.sh", "image-manifest-k1.toml", "image-manifest-k3.toml"):
        if not live_needle(block, needle):
            bad.append(f"{rel} build-riscv64 缺 {needle}（K1/K3 发布清单未接线）")
    return bad


def merge_problems(block, rel):
    """合并腿：必须等两条构建腿，三架构齐全且合并清单可拉取。"""
    bad = []
    for dep in ("build", "build-riscv64"):
        if dep not in needs_of(block):
            bad.append(f"{rel} merge.needs 缺 {dep}（少一条腿就合并 = 少架构发布）")
    for arch in ("amd64", "arm64", "riscv64"):
        if not live_needle(block, f"-{arch}"):
            bad.append(f"{rel} merge 未合并 {arch} 单架构镜像")
    if not live_needle(block, "image-smoke.sh file"):
        bad.append(f"{rel} merge 缺 image-smoke（合并清单未验证可拉取）")
    return bad


def firmware_problems(block, rel):
    """固件腿：双芯片档、ghcr 托管与资产集（双 ELF/bootloader/分区表/说明/sha256）。"""
    joined = "\n".join(block)
    bad = []
    if not live_needle(block, "rockrobot3-firmware"):
        bad.append(f"{rel} firmware 未推 rockrobot3-firmware（正式制品必须进 ghcr）")
    if not re.search(r"^\s+packages:\s*write\s*$", joined, re.M):
        bad.append(f"{rel} firmware 缺 packages: write（无法推 ghcr）")
    if not live_needle(block, "xtensa-esp32s3-espidf"):
        bad.append(f"{rel} firmware 未构建 S3 目标（双芯片覆盖缺失）")
    if not live_needle(block, "MCU=esp32s3") or not live_needle(block, "rr3_fw_features"):
        bad.append(f"{rel} firmware S3 档缺 MCU/计划 feature 推导（芯片档漂移）")
    if not live_needle(block, "esp-plan.sh"):
        bad.append(f"{rel} firmware 未消费 fw_plan（构建计划单点被绕开）")
    # 判据单点与生产端（批948）：fw-set.sh 装配发布集并带三道判据（ELF 齐 /
    # 分区表含 spool / bootloader magic e9）；image-esp32.sh 是整片烧录镜像的
    # 生产端（与逐推验证面同源）。换 echo 时资产名单仍在而判据静默消失。
    for needle in ("fw-set.sh", "image-esp32.sh"):
        if not live_needle(block, needle):
            bad.append(f"{rel} firmware 缺 {needle}（发布集装配/判据单点被削）")
    # 资产契约（2026-11-22）：ELF 不内嵌 bootloader/分区表，espflash 自带的引导
    # 镜像与 app 的 IDF 版本不保证一致——发布集缺一即红。
    for asset in (
        "rr3-periph-base-esp32-safe-dev.elf",
        "rr3-periph-base-esp32s3-full-dev.elf",
        "rr3-bootloader-esp32-dev.bin",
        "rr3-bootloader-esp32s3-dev.bin",
        "rr3-partitions-classic.csv",
        "rr3-partitions-s3.csv",
        "FLASHING.md",
        "firmware-sha256.txt",
    ):
        if not live_needle(block, asset):
            bad.append(f"{rel} firmware 资产缺 {asset}（发布集不完整）")
    return bad


def verify_problems(block, rel):
    """齐套巡检腿（批179）：总账必须覆盖本流水线三类，且等三条产出腿都完成。"""
    joined = "\n".join(block)
    bad = []
    if not live_needle(block, "release-verify.sh"):
        bad.append(f"{rel} release-verify 未复用 ci/lib/release-verify.sh（判据分叉）")
    for cls in ("image", "firmware", "distro"):
        if not live_needle(block, cls):
            bad.append(f"{rel} release-verify 类别缺 {cls}（本流水线产出未进总账）")
    for dep in ("merge", "firmware", "distro-bundle"):
        if dep not in needs_of(block):
            bad.append(f"{rel} release-verify.needs 缺 {dep}（早于产出腿跑 = 假红/假绿）")
    if not re.search(r"^\s+packages:\s*(read|write)\s*$", joined, re.M):
        bad.append(f"{rel} release-verify 缺 packages 权限（私有包读不到）")
    return bad


def distro_problems(block, rel):
    """distro 腿（RK3566 快路轨）：出包判据同源 + 双载体托管 + 版本门（批174）。"""
    joined = "\n".join(block)
    bad = []
    for needle in ("pack-bundle.sh", "bundle-contract.sh"):
        if not live_needle(block, needle):
            bad.append(f"{rel} distro-bundle 缺 {needle}（发布包未按 A10 契约验证）")
    # 交叉构建生产端（批948）：distro 包内 aarch64 运行件由它产出，此前只靠
    # bundle-contract 传递保护——显式入册使生产/断言两端自足（pack-bundle 同例）。
    if not live_needle(block, "cross-artifacts.sh"):
        bad.append(f"{rel} distro-bundle 缺 cross-artifacts.sh（distro 运行件生产端被削）")
    if not live_needle(block, "rockrobot3-distro"):
        bad.append(f"{rel} distro-bundle 未推 rockrobot3-distro（正式制品必须进 ghcr）")
    if not live_needle(block, "oras push"):
        bad.append(f"{rel} distro-bundle 缺 oras push（ghcr 制品未发布）")
    if not live_needle(block, "distro-sha256.txt"):
        bad.append(f"{rel} distro-bundle 缺 sha256 清单（release 资产不完整）")
    for tgt in ("rk3566", "pi4b", "host-distro"):
        if not live_needle(block, f"image-manifest-{tgt}.toml"):
            bad.append(f"{rel} distro-bundle 缺 image-manifest-{tgt}.toml（统一清单未接线）")
    if not re.search(r"^\s+packages:\s*write\s*$", joined, re.M):
        bad.append(f"{rel} distro-bundle 缺 packages: write（无法推 ghcr）")
    if not re.search(r"^\s+contents:\s*write\s*$", joined, re.M):
        bad.append(f"{rel} distro-bundle 缺 contents: write（无法传 release 资产）")
    if not live_needle(block, "startsWith(github.ref, 'refs/tags/v')"):
        bad.append(f"{rel} distro-bundle 必须 tag 门（v* 才发布）")
    return bad


# 作业覆盖面（按名钉住）：门禁/集成/平台/发布/固件的 job 是覆盖契约的一部分，
# 删除或改名即"某类验证不再跑"——必须同批改本表，不许静默缩水。
REQUIRED_JOBS = {
    # 风格/lint 面并入 conventions（check.sh ①c/①d/④b 单点），不再单列 lint job：
    # 同一批 fmt/clippy 判据只跑一处，避免"CI 绿本地红"的双实现。
    "gate.yml": (
        "conventions", "release", "supply", "alsa", "ota-bundle", "scripts",
    ),
    "integration.yml": (
        "distro-smoke", "distro-smoke-arm", "install-smoke", "ota-sign",
        "rk3566-onboard", "buildroot-assembly", "sim-assemble", "sim-chain", "matrix",
    ),
    "platforms.yml": (
        "cross-artifacts", "riscv-image", "arm64-deb", "arm64-install",
        "k3-profile", "pi64-arm",
        "esp32-gates", "esp32-classic-aux", "autonomy-face", "ipct003",
    ),
    # 宿主等价面独立成册（批518）：不计入芯片覆盖，但两腿的判据入口同样受
    # 覆盖契约约束（删掉即"换个宿主仍成立"这条证据静默消失）。
    "hosts.yml": ("host-windows", "host-macos"),
    "publish.yml": (
        "build", "build-riscv64", "merge", "firmware", "distro-bundle", "release-verify",
    ),
    # 钉的是"覆盖契约"而不是全部 job：新增 job 不强制入册，但**承载覆盖判据的
    # job 必须入册**（删掉即覆盖面消失）。scope 是镜像面准入的唯一执法点（批351，
    # 漏 [buildroot-full] 直接红），此前未钉——删掉它审计不红，属覆盖契约缺口
    # （2026-12-01 批490 补钉）。
    "buildroot.yml": ("scope", "dtb-backport", "image", "release"),
    # 观测面同样受覆盖契约约束（2026-11-27 批90）：coverage 非阻断，但"两个 job 都消失"
    # 属于验证面静默停跑——非阻断 ≠ 可以被悄悄摘掉。
    "coverage.yml": ("workspace", "independent"),
    # 发布面匿名回读（批196 独立成文件）：只读腿，便于手动低成本复跑。
    "release-anon.yml": ("anon",),
    # 周程治理面（批853）：unsafe 复核与时长观测都是"不跑没有门会变红"的低频面
    # （判据见 ci_sched 的活性/结论两分），删 job 或改名的静默代价与门禁腿相同，
    # 故同样入册。
    "audit.yml": ("unsafe", "durations"),
    # 缓存预算治理（S29-1）：prune 是唯一删除执行点，job 名与步级入口同样入契约。
    "cache-prune.yml": ("prune",),
}

# 正式制品面（buildroot.yml）：job 名 → 必须进 ghcr 的制品名。
# 与 publish.yml 的镜像/固件同一条纪律：正式发布物只进 release asset 不算托管完成。
GHCR_ARTIFACTS = {
    "buildroot.yml": ("release", ("rockrobot3-ota", "rockrobot3-buildroot")),
}

# 镜像面三条 job 的判据入口（批492）：job 名 → 必须出现的命令片段。
# 为什么需要：`image` 把 `buildroot-image-check.sh` 换成 `echo` 时，job 名、超时、
# paths 与镜像面三源判等全都不动——镜像照样"构建成功"而内容断言消失。needle 带
# `bash ` 前缀与参数锚到命令形状；注释行由 `live_needle` 统一排除（批541）。
BUILDROOT_STEPS = {
    "scope": ("buildroot-scope.sh --self-test", "buildroot-scope.sh --base"),
    "image": (
        "bash ci/platform/buildroot-image-check.sh",
        # 实构建镜像结构断言（S44-1）：契约单一真源核对 GPT/偏移/loader/dtb。
        "ci/platform/rk-image-assert.py",
        # 交叉构建生产端（批948）：镜像内嵌的 aarch64 运行件由它产出，此前只靠
        # buildroot-image-check 的内容断言传递保护——显式入册使两端自足。
        "cross-artifacts.sh",
    ),
    "release": (
        "bash ci/lib/release-tag.sh",
        "oras push",
        "bash ci/lib/release-verify.sh --tag",
        # OTA 包发布端（批948）：镜像面的 OTA 载体由它推 ghcr，缺它 = 载体缺类。
        "ota-bundle.sh",
    ),
}


def br_steps_problems(text, rel):
    """buildroot 三条 job 的判据入口按名钉住：入口被换掉 = 镜像面判据空转。"""
    if rel.name != "buildroot.yml":
        return []
    bad = []
    for name, block in jobs_of(text):
        for needle in BUILDROOT_STEPS.get(name, ()):
            if not live_needle(block, needle):
                bad.append(f"{rel} job {name} 缺判据入口 {needle}（镜像面覆盖静默消失）")
    return bad


def anon_problems(text, rel):
    """匿名回读面：周程是"公开可下载"的唯一周期判据，命令被削弱 = 覆盖静默消失。"""
    if rel.name != "release-anon.yml":
        return []
    bad = []
    lines = text.splitlines()
    if not live_needle(lines, "release-verify.sh"):
        bad.append(f"{rel} 未复用 ci/lib/release-verify.sh（判据分叉）")
    if not live_needle(lines, "--with-signature"):
        bad.append(f"{rel} 缺 --with-signature（签名面无人验证）")
    # 类别面（批1159 收紧）：公开可下载这条承诺要按**发布端实际产出**的每一类来核。
    # OTA / buildroot 由 buildroot.yml 推送、也是公开交付件，此前只在 tag 窗口核过一次；
    # 周程不核 = 包被转私有/tag 误删/成员被改时无人知道。distro 仍不纳入（v0.0.8 时
    # 尚未入发布面，纳即真缺件），故本表就是四处：image / firmware / ota / buildroot。
    if not live_needle(lines, "--classes image,firmware,ota,buildroot"):
        bad.append(
            f"{rel} 类别必须 image,firmware,ota,buildroot"
            "（正式制品面被削：缺一类即该类无人周期核）"
        )
    if not live_needle(lines, "--tag auto"):
        bad.append(f"{rel} 必须 --tag auto（固定 tag 会随版本推进失真）")
    # 周程触发被删只剩手动：workflow 仍 active、runs 永远 0，最隐蔽的失效形态。
    if not re.search(r"^  schedule:\s*$", text, re.M):
        bad.append(f"{rel} 缺 schedule（周程失效只剩手动，公开面无人周期核）")
    elif not re.search(r"^\s*-\s*cron:\s*[\"'][^\"']+[\"']", text, re.M):
        bad.append(f"{rel} schedule 缺合法 cron 行")
    # 判据脚本改动同拍真跑（批1077）：release-verify 一族只在周程上跑时，判据
    # 自己改坏要等下一个周一才红（2026-12-11 批910 改钉 → 12-14 周程红，实证）。
    # push 触发面与判据单点两段都钉——删掉任一段，判据改动就退回"周程序列"。
    idx = next((i for i, l in enumerate(lines) if l.rstrip() == "  push:"), None)
    if idx is None:
        bad.append(
            f"{rel} 缺 push 触发（判据脚本改坏要等周程才红，不许等一周）"
        )
    else:
        block = trigger_block(lines, idx)
        missing = [k for k in ("paths:", "ci/lib/release-verify") if not live_needle(block, k)]
        if missing:
            bad.append(
                f"{rel} push 触发缺 {', '.join(missing)}"
                "（判据脚本改动须同拍真跑：release-verify 单点在触发面缺席）"
            )
    return bad


def artifacts_problems(text, rel):
    """正式制品托管面：OTA 与 buildroot 镜像必须由 tag 门作业推 ghcr。"""
    spec = GHCR_ARTIFACTS.get(rel.name)
    if spec is None:
        return []
    job, names = spec
    block = dict(jobs_of(text)).get(job)
    if block is None:
        return [f"{rel} 缺发布 job {job}（正式制品面被删）"]
    joined = "\n".join(block)
    bad = []
    for name in names:
        if not live_needle(block, name):
            bad.append(f"{rel} job {job} 未推 {name}（正式制品必须进 ghcr）")
        # 标签口径 v<VER>：v0.0.8 首发时此处曾漏 v（推成 0.0.8），发布后才发现——
        # 名字在场不等于标签合规，口径漂移必须由门当场拦。
        elif not live_needle(block, f"{name}:v${{VER}}"):
            bad.append(f"{rel} job {job} 的 {name} 标签必须 v<VER>（曾漏 v 推成无前缀）")
    if not live_needle(block, "oras push"):
        bad.append(f"{rel} job {job} 缺 oras push（ghcr 制品未发布）")
    if not live_needle(block, "release-verify.sh"):
        bad.append(f"{rel} job {job} 未接 release-verify.sh（推完无齐套判据）")
    if not re.search(r"^\s+packages:\s*write\s*$", joined, re.M):
        bad.append(f"{rel} job {job} 缺 packages: write（无法推 ghcr）")
    if not live_needle(block, "startsWith(github.ref, 'refs/tags/v')"):
        bad.append(f"{rel} job {job} 必须 tag 门（v* 才发布）")
    if not live_needle(block, "docker/login-action"):
        bad.append(f"{rel} job {job} 缺 ghcr 登录步骤")
    return bad
