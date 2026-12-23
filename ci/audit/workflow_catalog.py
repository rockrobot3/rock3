# SPDX-License-Identifier: Apache-2.0
"""流水线结构判据的锚定数据（2026-12-02 批582 自 workflow_rules 下沉）。

这些表是"哪条腿、哪个 job、哪条步骤必须存在"的契约数据：改表 = 结构性评审，
规则核（workflow_rules.py）只消费、不自带第二份。消费方：workflow_rules（结构
判据）、workflows_audit_selftest（自检钉数）、workflows_audit_fixtures（上限夹具）。
真源叙述见 rock3-docs/docs-closed/process/ci-workflows.md。
"""

# action 引用矩阵（升级 = 显式提交改本表；值 = 允许的完整 commit SHA）。
# S24-2：全部固定 40 位 commit SHA（注释保留原版本标签），浮动 tag/分支由
# workflow_policy.uses_problems 直接判红；升级走人工改本表，不静默回浮动 tag。
ACTION_MATRIX = {
    # v7
    "actions/checkout": {"3d3c42e5aac5ba805825da76410c181273ba90b1"},
    # v7
    "actions/upload-artifact": {"cf430e030ddbb5b0abf93d22962f4752f3646cd9"},
    # v8
    "actions/download-artifact": {"9000827ccba6bdab643e8b6fd33ac0654aef8333"},
    # v5
    "actions/cache": {"caa296126883cff596d87d8935842f9db880ef25"},
    # v2
    "Swatinem/rust-cache": {"d1527c8f67ef9af357290475d4af4b0fab8f12e0"},
    # stable 分支（2026-12-19 解析）
    "dtolnay/rust-toolchain": {"e3de266d830a87de7ef0d2a8fd0427848d6e58f1"},
    # v4
    "docker/setup-qemu-action": {"99012661954931238ded8c8b007157a8430204e1"},
    # v4
    "docker/setup-buildx-action": {"f87e5991a6d7451dcb8d9637bfbc97413f497069"},
    # v4
    "docker/login-action": {"8aa5831fb8d48d8f76594c7ddde61ae58019f550"},
    # v2
    "taiki-e/install-action": {"8ec25d6ca4de8cb6c8261af8377a9b9bab4fa112"},
    # v3
    "softprops/action-gh-release": {"76df9a0d4636bcedaa4271df5a97749b18adabf5"},
    # v2
    "oras-project/setup-oras": {"7aaaa39a92a58d993bf61fb110ec1fe52ce4b965"},
    # v3
    "sigstore/cosign-installer": {"398d4b0eeef1380460a10c8013a76f728fb906ac"},
}

# action 版本标签（S34 文档复述对表用）：键与 ACTION_MATRIX 同集，值 = 文档可复述的
# 版本标签；升级 action 时与 ACTION_MATRIX 的 SHA 同批改本表，文档复述对表机械取数。
ACTION_TAGS = dict((
    ("actions/checkout", "v7"),
    ("actions/upload-artifact", "v7"),
    ("actions/download-artifact", "v8"),
    ("actions/cache", "v5"),
    ("Swatinem/rust-cache", "v2"),
    ("dtolnay/rust-toolchain", "stable"),
    ("docker/setup-qemu-action", "v4"),
    ("docker/setup-buildx-action", "v4"),
    ("docker/login-action", "v4"),
    ("taiki-e/install-action", "v2"),
    ("softprops/action-gh-release", "v3"),
    ("oras-project/setup-oras", "v2"),
    ("sigstore/cosign-installer", "v3"),
))

# 工具链基线与作业上限（结构真源 = rock3-docs/docs-closed/process/ci-workflows.md；升级走显式提交）
# 2026-12-12 批936：1.100.0 → 1.100.1（stable patch，2026-11-25；全 yml 同批对表）。
TOOLCHAIN = "1.100.1"
MAX_JOBS = 10
# ESP 工具链消费者的镜像钉版（批574）：esp-toolchain 装 espup + ESP-IDF v5.2.2，
# Python 依赖面固定在 ≤3.12；ubuntu-latest 已漂到 3.14，漂移会让构建红在
# esp-idf-sys build script（归因跨三层）。任何引用该 action 的 job 必须显式钉
# ESP_IMAGE——2026-12-02 的复盘中 platforms 三条腿钉了、integration.matrix 漏了。
ESP_ACTION = "./.github/actions/esp-toolchain"
ESP_IMAGE = "ubuntu-24.04"
# Rust 缓存唯一入口（批1115）：机制面（引用已登记版本、按需缓存 target 落点、
# 打印 cache-probe 读数）收在复合动作里，调用方只给策略输入（workspaces /
# all-crates / extra-dirs）。workflow 直接引用 Swatinem/rust-cache 即红——
# 直接引用 = 每处各抄一份参数，漏 extra-dirs 时缓存静默空转（批1114 实测 12 处
# 全漏，公开 API 体积 38–40MB = 每拍冷编）。
CACHE_ACTION = "./.github/actions/rust-cache"
# 跨多清单共写仓根 target-dir 的作业：rust-cache 必须全量缓存共享依赖
CACHE_ALL_JOBS = {
    "conventions", "sim-assemble", "sim-chain", "matrix", "install-smoke",
    "arm64-deb", "arm64-install", "pi64-arm",
}

# 五芯片验证面（platforms.yml）：每条矩阵腿都是独立开发板环境的回执，
# 删除/改名任何一条即"某芯片不再被流水线验证"——用显式清单钉住。
# S32：K3 与树莓派 64-bit 各补真实消费腿（读芯片表/装配档），通用 riscv64/
# aarch64 腿不冒充芯片覆盖。
CHIP_MATRIX = {
    "cross-artifacts": [
        "x86_64-unknown-linux-gnu",       # 英特尔 / AMD
        "aarch64-unknown-linux-musl",     # 瑞芯微 RK3566/RK3588
        "riscv64gc-unknown-linux-gnu",    # 进迭时空 SpacemiT K1/K3
    ],
    "esp32-gates": ["chip: esp32", "chip: esp32s3"],
    # RISC-V 发布镜像构建门：腿与脚本都钉住，删掉即"镜像路径不再被验证"。
    "riscv-image": ["build-riscv-image.sh"],
    # K3 真实消费腿（S32）：读 spacemit-k3 表与装配档；改档路径/删腿即红。
    "k3-profile": [
        "spacemit-k3",
        "rock3-profiles/reference/spacemit-k3.toml",
    ],
    # 树莓派 64-bit 专属腿（S32）：原生 arm64 宿主 + Pi 表/装配档真实消费；
    # 改 triple/runner/芯片档路径即红。
    "pi64-arm": [
        "raspberry-pi-4",
        "rock3-profiles/rigs/pi4b-host.toml",
        "aarch64-unknown-linux-gnu",
        "ubuntu-24.04-arm",
    ],
}

# 矩阵腿的验证步骤（脚本名即判据锚）：腿在而步骤被删，等于覆盖名存实亡。
# 集成腿的验证脚本（批289）：job 名在场不等于腿活着——step 被换成 echo 时，
# 名与超时全都还在，流水线照样绿。与 JOB_STEPS 同型，只是载体是 integration.yml。
INTEGRATION_STEPS = {
    # 归因包装（批1178）：两条宿主腿（x86_64 / aarch64）共用同一份注解机制，
    # 钉住它就钉住了"红时注解里一定有 FAIL 行与末段"。
    "distro-smoke": ["distro-smoke-run.sh"],
    "distro-smoke-arm": ["distro-smoke-run.sh"],
    "install-smoke": ["install-smoke.sh"],
    "ota-sign": ["ota-sign-smoke.sh"],
    "rk3566-onboard": ["rk3566-onboard-check.sh"],
    "buildroot-assembly": ["buildroot-assembly-smoke.sh"],
    "sim-assemble": ["sim-assemble.sh"],
    "sim-chain": ["sim-chain.sh"],
    # 烧录工具链/清单自检（S42-3/5）：容器镜像 doctor + 旧脚本映射 + 清单签名自检。
    "flash-toolchain": ["flash-toolchain.sh", "flash-legacy-check.sh", "image-manifest-gen.py", "rk-image-check.sh", "rk-image-assert.py", "pi-image-check.sh", "spacemit-image-check.sh", "panel-catalog-check.py", "panel-gate-d2.py", "prod-schema-check.py"],
    # 点验矩阵出数（批947）：job 名在 REQUIRED_JOBS，但验证步此前无步级钉——
    # 步被换成 echo 时 job 依旧绿，五列矩阵的出数回执静默消失。
    "matrix": ["matrix.sh"],
}
# 门禁主线各 job 的判据入口（批291）：conventions 若不再跑 check.sh、scripts 若不再
# 跑三个审计，job 名与超时全在而门禁整体静默——这是比单腿失效更彻底的空转形态。
GATE_STEPS = {
    "conventions": ["ci/check.sh"],
    "release": ["cargo test --locked --release --workspace"],
    "supply": ["ci/platform/supply-audit.sh --strict"],
    "alsa": ["-p rr-hal --features alsa"],
    "ota-bundle": ["rock3-tools/deploy/ota-bundle.sh"],
    "scripts": [
        # 逐件自检入口（批491 补全）：原先只钉四个主审计，其余自检被删后 job 依旧
        # 绿——删一条 `--self-test` 步骤 = 该判据件从此无人守，与本清单目的相反。
        # 新增判据自检须同批登记（README 台账同纪律）。批942 对称补课：此表
        # 只防删不防加——批557/923/926 加步时漏登记四条，补齐防删保护。
        "ci/audit/workflows_audit.py",
        "ci/audit/metrics.py",
        "ci/audit/release_sets.py",
        "ci/audit/gate_steps_audit.py",
        # 工作区枚举器自检（批1123）：六条判据共用它，底座坏了会一起静默缩水。
        "ci/audit/workspace_files.py",
        "ci/audit/unsafe_audit.py",
        "ci/audit/baselines_audit.py",
        "ci/audit/commit_msg_audit.py",
        "ci/audit/path_scan.py",
        "ci/audit/lockio_audit.py",
        "ci/audit/cfg_readers.py",
        "ci/audit/file_head.py",
        "ci/audit/machine_map.py",
        # 两件判据本体不在门禁（⑬ 与巡检面），但自检离线可跑——批1134 补入，
        # 免得"判定环本身坏了"只有本地才知道。
        "ci/audit/py_undef.py",
        "ci/audit/image_tags.py",
        # 同族补齐（批1136）：三件自检此前只在本地跑过，判据本体住各自调用方。
        "ci/audit/ci_dur.py",
        "ci/audit/openitems_render.py",
        "ci/audit/status_view.py",
        "ci/audit/cargo_deps.py",
        "ci/lib/skip.sh",
        "ci/lib/release-tag.sh",
        "ci/lib/release-verify.sh",
        "ci/lib/log-digest.sh",
        "ci/ci-status.sh",
        "ci/platform/docs_gate_selftest.sh",
        "ci/platform/bundle-contract.sh",
        "ci/platform/manifest-platforms.py",
        "ci/platform/buildroot-scope.sh",
        "ci/platform/buildroot-boot-check.sh",
        "rock3-tools/deploy/boot-verify.sh",
        "actionlint",
        "rock3-base/os/buildroot/board/radxa-zero3/rrd-supervise.sh",
    ],
}
# 覆盖率观测面（批293）：两个 job 的产物靠 upload-artifact 落地，而该 action 默认
# if-no-files-found=warn——把 llvm-cov 那步换成 echo，job 依旧绿、覆盖率数据静默消失。
# 批1142 补两半：① 两条 **upload 步本身**入锚（此前只钉命令，删掉上传步仍绿）；
# ② `if-no-files-found` 收紧为 error（数据文件缺失必须红，不是 warn）。
COVERAGE_STEPS = {
    "workspace": ["cargo llvm-cov --locked --workspace", "coverage-summary"],
    "independent": ["cargo llvm-cov --locked --manifest-path", "coverage-${{ matrix.name }}"],
}
JOB_STEPS = {
    "cross-artifacts": [
        # 构建与 golden：腿的最小存在面。
        "cross-artifacts.sh",
        "ipct003_dump",
        # 目标 ISA 单测（批538）：矩阵腿里唯一"真跑测试"的步骤（native 腿不参与）。
        # 此前只钉构建与 golden 对拍——删掉它或把条件改成 native-only，腿名仍在、
        # 流水线仍绿，而"交叉腿跑过单测"没有任何回执。条件一并与脚本同钉。
        "cross-tests.sh",
        "matrix.mode != 'native'",
        # 其余五条判据步骤（批539）：golden 逐字节对拍 / aarch64 包契约 / 装机器
        # 负例 / 目标 ISA 执行冒烟 / 七件产物上传。这些步骤此前只活在 workflow 文本
        # 里，删掉任一条 run 仍绿而对应证据消失；逐条入锚，删一即点名。
        "rock3-contracts/wire/golden/event-header-128.hex",
        "bundle-contract.sh",
        # 板上原生件覆盖（批1179）：R13 的覆盖目录是板侧真实路径，此前零执行。
        "bundle-native-check.sh",
        "install-bundle.sh",
        # 包生产端（批947）：此前只钉契约断言端，生产步靠断言运行时失败传递保护——
        # 显式入册使生产/断言两端自足，删任一步即点名。
        "pack-bundle.sh",
        "用法: rrd",
        "name: artifacts-${{ matrix.triple }}",
    ],
    "arm64-deb": ["arm64-deb-check.sh"],
    # aarch64 装机运行面（批1171）：结构门之外的另一半——同一份资格脚本在
    # 原生 arm64 宿主上真装（deb→systemd→换树→回滚）。锚钉脚本名，腿名在而
    # 入口被换成 echo 时仍红。
    "arm64-install": ["install-smoke.sh"],
    # K3 真实消费腿（S32）：入口与两项既有装载门测试逐条钉住，换 echo/删测试即红。
    "k3-profile": [
        "soc-profile-check.sh",
        "spacemit_k3_shape",
        "spacemit_k3_drill",
    ],
    # 树莓派 64-bit 专属腿（S32）：Pi 表/档装载 + 原生 arm64 真装两步入锚。
    "pi64-arm": [
        "soc-profile-check.sh",
        "pi4b_",
        "install-smoke.sh",
    ],
    "esp32-gates": [
        "periph-base-check.sh",
        # 上板入口的干跑面（批1184）：flash-artifact.sh 是发布件上板的唯一入口，
        # 五条输入校验此前零执行；入口钉脚本名，腿名在而判据被换成 echo 时仍红。
        "flash-artifact-check.sh",
        # classic 的三门已随批728 迁到 esp32-classic-aux；本腿只剩 S3 档的
        # act-sense（脚本参数为 matrix.chip=esp32s3）。
        "rr3-act-sense-espidf-check.sh",
        # 可部署件入锚（批1139）：esp32 是五芯片面里唯一"产物即烧录件"的平台，
        # 而六条 upload-artifact 此前一条都没入锚——删掉"整片烧录镜像"那一步，
        # job 依旧绿而产线/esptool 直烧件静默消失（与批539 矩阵腿"产物上传"入锚
        # 同一理由，那边钉的是 cross 腿的 name 针）。
        "esp32s3-solo-firmware-release",
        "esp32s3-solo-firmware",
        "esp32-classic-solo-firmware",
        "esp32-classic-nohttp-firmware",
        "esp32-classic-merged-image",
        "esp32s3-merged-image",
    ],
    # classic 辅助腿（批511 拆出 uart-echo，批728 再平衡）：uart-echo + espidf-std /
    # 哨兵 / act-sense(classic)。入口按 job 名钉住，删/换即红。
    "esp32-classic-aux": [
        "esp-uart-echo-check.sh",
        "espidf-std-check.sh",
        "espidf-sentinel-check.sh",
        "rr3-act-sense-espidf-check.sh",
    ],
    # 自治/对拍腿（批493 补钉）：此前只有 job 名在场，判据命令换成 `echo` 不会红——
    # 跨架构对拍是"非 Linux 平台也真跑"的唯一回执，入口不可静默消失。
    "autonomy-face": ["ci/platform/autonomy-face.sh"],
    "ipct003": ["ci/platform/ipct003.sh --strict"],
}

# 辅助/治理工作流步级入口（S29-1）：job 名在 REQUIRED_JOBS，步级判据入口同表钉住——
# 删 job / 改名 / 把步骤换成 echo 都点名到 job 与入口。hosts 两腿自 JOB_STEPS 归并，
# 与 audit / release-anon / cache-prune 共用同一张契约表。
# 写权限按 job 最小授权（S30-2）：(workflow 文件, job) -> {scope: 理由}。
# 顶层只许 contents: read；job 级写权限必须逐项在本表登记且理由非空，未登记即红。
WRITE_JOBS = {
    ("publish.yml", "build"): {"packages": "推送运行镜像到 ghcr"},
    ("publish.yml", "build-riscv64"): {
        "contents": "写 Release 资产（riscv64 distro bundle 与 K1/K3 清单）",
        "packages": "推送 riscv64 运行镜像与 distro bundle 到 ghcr",
        "id-token": "keyless 签名 riscv64 distro OCI",
    },
    ("publish.yml", "merge"): {
        "packages": "推送三架构合并清单到 ghcr",
        "id-token": "keyless 签名换取 OIDC token",
    },
    ("publish.yml", "firmware"): {
        "contents": "写 Release 资产",
        "packages": "推送固件到 ghcr",
        "id-token": "keyless 签名固件 OCI",
    },
    ("publish.yml", "distro-bundle"): {
        "contents": "写 Release 资产",
        "packages": "推送 distro 包到 ghcr",
        "id-token": "keyless 签名 distro OCI",
    },
    ("buildroot.yml", "release"): {"packages": "推送 OTA/buildroot 到 ghcr"},
    ("cache-prune.yml", "prune"): {"actions": "删除无生产者缓存键"},
}

# 失败显形唯一登记例外（S30-4）：只许 `uses: actions/cache` 的缓存恢复步带
# continue-on-error: true——缓存是加速面非判据面，恢复失败退回现状（fail-open）。
# 其余任何 continue-on-error 非 false 一律红；新增例外须同批评审并写明理由。
FAIL_OPEN_CACHE = {
    ".github/actions/apt-retry/action.yml": "apt 缓存是加速面非判据面，恢复失败退回现状",
}

AUX_STEPS = {
    "hosts.yml": {
        "host-macos": [
            "cargo test --locked --workspace",
            "cargo test --locked -q --manifest-path",
        ],
        # Windows L1：workspace 编译/测试 + 独立工程"中性子集"逐条入锚（批736）——
        # 数组手维护，删一行/清空数组即红，Windows 独立面不得静默缩水。
        "host-windows": [
            "cargo check --locked --workspace",
            "rock3-tools/cli/rr3-mkmod",
            "rock3-tools/libs/periph-mech",
            "rock3-tools/cli/rr3-codegen",
            "rock3-tools/cli/rr3-pack",
            "rock3-tools/cli/rr3-ctl",
        ],
    },
    "audit.yml": {
        "unsafe": ["ci/audit/unsafe_audit.py --verbose"],
        "durations": ["ci/audit/ci_dur.py --workflow"],
    },
    "release-anon.yml": {
        "anon": [
            "ci/lib/release-verify.sh --tag auto",
            "--with-signature",
            "--classes image,firmware,ota,buildroot",
        ],
    },
    "cache-prune.yml": {
        "prune": ["ci/audit/cache_prune.py"],
    },
}


