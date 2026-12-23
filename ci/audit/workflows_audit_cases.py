#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""流水线结构审计自检的断言族（批1147 自 `workflows_audit_selftest.py` 按职责拆出）：
逐条"哪条判据该抓什么"的用例都在这里，入口文件只建夹具、取审计结果、汇总打印。

拆出理由：入口文件当时 397 行，离 ⑯ 的 400 管理档只剩 3 行——再加一条用例就得紧急
拆分。本件与 `workflows_audit_bads.py`（注入违约并回采结果）分工不变：**那边造负例，
这边判读负例**，入口文件只做编排。

条数以 `workflows_audit.py --self-test` 的输出为准（不在此处维护数字）。
"""

import pathlib

from workflow_catalog import JOB_STEPS
from workflow_common import jobs_of
from workflow_filter import (
    gate_full_problems,
    self_path_problems,
    skip_doc_problems,
)
from workflow_policy import dispatch_problems, esp_image_problems, step_problems
from workflow_release import distro_problems, riscv_problems
from workflow_rules import chip_problems
from workflows_audit_fixtures import _chip_leg


def _cases(bad):
    """返回常备断言用例表（其余由负例夹具追加）：表驱动（批744），每行 = (名字, 必现子串元组)。"""
    rows = [
        ("缺 concurrency 被抓", ("concurrency",)),
        ("缺 timeout 被抓", ("timeout-minutes",)),
        ("版本漂移被抓", ("版本漂移",)),
        ("needs 悬空被抓", ("不存在的 job",)),
        ("needs 成环被抓", ("成环",)),
        ("push 无范围被抓", ("branches/tags",)),
        ("工具链未钉版被抓", ("工具链未显式钉",)),
        ("缓存缺 workspaces 被抓", ("缺 workspaces",)),
        ("paths-ignore 缺失被抓", ("paths-ignore",)),
        ("hosts 缺 paths-ignore 被抓", ("hosts.yml", "纯文档应跳过")),
        ("publish 可取消被抓", ("cancel-in-progress: false",)),
        ("job 超限被抓", ("> 上限",)),
        ("continue-on-error 被抓", ("continue-on-error",)),
        ("缺 permissions 被抓", ("缺顶层 permissions",)),
        ("芯片矩阵缩水被抓", ("五芯片覆盖不得缩水",)),
        ("芯片 job 缺失被抓", ("缺 job esp32-gates",)),
        ("芯片验证步骤缺失被抓", ("验证步骤",)),
        ("riscv 镜像腿缺失被抓", ("缺 job riscv-image",)),
        ("发布面缺腿被抓", ("缺发布 job",)),
        ("发布矩阵缺 arm64 被抓", ("build 矩阵缺",)),
        ("发布镜像冒烟缺失被抓", ("stage-image.sh",)),
        ("发布运行面缺模块被抓", ("运行面缺模块 sense",)),
        ("门禁 job 缩水被抓", ("缺 job conventions",)),
        ("固件缺 S3 被抓", ("未构建 S3 目标",)),
        ("发布包腿未托管被抓", ("未推 rockrobot3-distro",)),
        ("发布总账腿缺失被抓", ("未复用 ci/lib/release-verify.sh",)),
        ("匿名回读 workflow 缺失被抓", ("缺 workflow release-anon.yml",)),
        ("制品面缺齐套巡检被抓", ("未接 release-verify.sh",)),
        ("制品面缺名被抓", ("未推 rockrobot3-buildroot",)),
        ("集成腿缺验证脚本被抓", ("缺验证脚本 distro-smoke-run.sh",)),
        # 发布面反向对表收官（批948）：判据单点与生产端此前只活在 workflow 文本里。
        ("固件判据单点被抓", ("缺 fw-set.sh",)),
        ("整片装配端被抓", ("缺 image-esp32.sh",)),
        ("发布腿版本同源被抓", ("缺版本同源入口 release-tag.sh",)),
        ("distro 生产端被抓", ("distro-bundle 缺 cross-artifacts.sh",)),
        ("镜像面 ota 入口被抓", ("job release 缺判据入口 ota-bundle.sh",)),
    ]
    cases = [(name, any(all(s in b for s in must) for b in bad))
             for name, must in rows]
    # 子模块检出必须走重试动作（批1095）：recursive 一次超时就把整腿判死。
    cases.append(("子模块递归检出被抓",
                  any("submodules: recursive" in b and "actions/submodules" in b for b in bad)))
    cases.append(("好例零误报", not any("good.yml" in b for b in bad)))
    return cases


def _extra_cases(bads):
    """bad2..bad11 的追加断言（批284–493、批947）：每条负例必须被点名，
    好例不得误报。表驱动（批748）：(见 bads 的键, 名字, 必现子串元组)；
    反向判据（"不得出现"）单列在表尾。原实现 13 条逐条展开的 `any(...)`
    是 Python CC 次高点（16）。"""
    rows = [
        ("tags", "制品标签漏 v 被抓", ("标签必须 v<VER>",)),
        ("anon", "匿名回读丢签名被抓", ("缺 --with-signature",)),
        ("anon", "匿名回读类别被削被抓", ("类别必须 image,firmware",)),
        ("anon", "匿名回读固定 tag 被抓", ("必须 --tag auto",)),
        ("sched", "匿名回读缺周程被抓", ("缺 schedule",)),
        # push 触发面（批1077）：push 在但 paths 未覆盖判据单点——判据改坏只等
        # 周程的形态必须被点名（另一支"push 整段被删"由 bad3/bad4 夹具覆盖）。
        ("anon_push", "匿名回读 push 面未覆盖判据单点被抓",
         ("push 触发缺 paths:", "ci/lib/release-verify")),
        # push 整段被删：bad3 夹具只有 schedule——判据改动退回"等周程"。
        ("anon", "匿名回读 push 触发被删被抓", ("缺 push 触发",)),
        # 文档作业表对表（批1080）：workflow 文件在、文档缺行必须点名；补行后零误报。
        ("doc_miss", "文档作业表缺行被抓", ("gate.yml 未在 process/ci-workflows.md",)),
        # 反向对表（批1091）：文档行指向已删 workflow 必须点名（单向门抓不到）。
        ("doc_miss", "文档作业表过期行被抓", ("`other.yml` 在 .github/workflows/",)),
        # 芯片覆盖账（批1085）：平台表在、账缺行必须点名；补行后零误报。
        ("soc_miss", "芯片表未入覆盖账被抓", ("demo.toml 未入芯片覆盖账",)),
        # 行形收紧（批1086/1087）：腿名不存在、旧豁免行形都必须点名——自由文本抓不到。
        ("soc_leg", "覆盖腿不存在被抓",
         ("覆盖腿 no-such-leg 在流水线里不存在（job 已删或改名，台账过期）",)),
        ("soc_blank", "旧豁免行形被判非法被抓",
         ("行形须 `<芯片> | jobs:", "豁免不写自由文本")),
        ("soc_gen", "通用面作业冒充芯片覆盖被抓",
         ("覆盖腿 host-macos 是通用面", "不构成芯片覆盖")),
        # S20 真消费面：作业存在且非通用面，但步骤/脚本不读该芯片表或装配单 → 误挂。
        ("soc_mis", "覆盖腿未读芯片表/装配单被抓",
         ("覆盖腿 other-leg 未读取芯片表/装配单 demo", "误挂")),
        ("soc_stale", "覆盖行指向缺表被抓", ("指向不存在的平台表 ghost.toml",)),
        ("gate", "门禁主线入口被削被抓", ("缺判据入口 ci/check.sh",)),
        ("unreg", "自检步未入册被抓",
         ("未入 GATE_STEPS", "fake-selftest")),
        ("cov", "覆盖率入口被削被抓",
         ("缺覆盖率入口 cargo llvm-cov --locked --workspace",)),
        ("image", "镜像面 paths 多于 scope 被抓", ("镜像面清单失配", "未覆盖")),
        ("refs", "镜像面 job 引用脚本未列 paths 被抓",
         ("job 引用 rock3-tools/deploy/ota-bundle.sh",)),
        # 镜像面准入 job 未钉反例（批490）：buildroot 夹具只有 release，scope 缺席——
        # scope 是"漏 marker 必红"的唯一执法点，删掉它必须被结构审计点名。
        ("image", "buildroot 缺 scope 被抓", ("缺 job scope",)),
        # 自检步骤被删反例（批491）：bad5 的 scripts 只跑四个主审计，缺 ci-status 等
        # 逐件自检——扩表后必须被点名（删一条 --self-test 步骤 = 判据件无人守）。
        ("gate", "自检步骤被删被抓", ("缺判据入口 ci/ci-status.sh",)),
        # 镜像面 job 判据入口被换反例（批492）：bad8 的 buildroot 夹具只有 release 且
        # 内跑 ota-bundle，缺 release-tag / oras / release-verify 三个入口。
        ("refs", "镜像面 job 判据入口被削被抓", ("job release 缺判据入口",)),
        # 平台腿判据入口（批493）：只点名被换掉的那条，其余三腿入口正确不误报。
        ("plat", "平台腿判据入口被削被抓",
         ("job autonomy-face 缺验证步骤 ci/platform/autonomy-face.sh",)),
        # 平台/集成腿反向防漏（批947）：加验证步忘了登记，被删/被换时无人知。
        ("integ_unreg", "集成腿未登记验证步被抓",
         ("未入 INTEGRATION_STEPS", "ghost-smoke.sh")),
        ("plat_unreg", "平台腿未登记验证步被抓",
         ("未入步表", "ghost-check.sh")),
    ]
    cases = [
        (name, any(all(s in b for s in must) for b in bads[key]))
        for key, name, must in rows
    ]
    cases.append(("平台腿入口正确不误报",
                  not any("job ipct003 缺验证步骤" in b for b in bads["plat"])))
    # 芯片覆盖账补成合法行后不得再点名（批1085/1086/1087）：否则判据是"永远红"的假门。
    cases.append(("芯片覆盖账补行后不误报",
                  not any(
                      ("未入芯片覆盖账" in b) or ("覆盖腿" in b) or ("行形须" in b)
                      for b in bads["soc_ok"]
                  )))
    # 文档作业表补行后不得再点名（批1080）。
    cases.append(("文档作业表补行后不误报",
                  not any("未在 process/ci-workflows.md" in b
                          for b in bads["doc_ok"])))
    cases.append(("自检面漏跑件被抓", any("带 --self-test" in b for b in bads["cert"][0])))
    # 文档里的工具链复述必须等于真值（批1124）：漂移即点名、对齐零误报。
    cases.append(("文档工具链复述对表",
                  any("工具链复述" in b for b in bads["doc_tc"][0])
                  and not bads["doc_tc"][1]))
    # gitlink 别名正例零误报（结构迁移）：paths 只列 `rock3-base`、判定面列叶仓内
    # 路径，两侧必须判同源——结构修复不应被清单判等反咬。
    cases.append(("gitlink 别名不误报",
                  not any("镜像面清单失配" in b for b in bads["image_alias"])))
    return cases


def _pin_cases():
    """矩阵腿验证步骤逐针（批539）：完整腿零误报，每一根针删了都必须红。"""
    triples = [
        "x86_64-unknown-linux-gnu",
        "aarch64-unknown-linux-musl",
        "riscv64gc-unknown-linux-gnu",
    ]
    pins = JOB_STEPS["cross-artifacts"]
    full = _chip_leg(triples + pins)
    cases = [("完整矩阵腿零步骤误报",
               not any("缺验证步骤" in b
                       for b in chip_problems(full, pathlib.Path("platforms.yml"))))]
    for pin in pins:
        errs = chip_problems(full.replace(pin, "REMOVED"), pathlib.Path("platforms.yml"))
        cases.append((f"矩阵腿步骤被删被抓：{pin}",
                      any(f"缺验证步骤 {pin}" in b for b in errs)))
    return cases


def _live_line_cases():
    """注释掉的步骤/路径/出包不算在场（批540/541）：只认活行。"""
    triples = ["x86_64-unknown-linux-gnu"]
    full = _chip_leg(triples + JOB_STEPS["cross-artifacts"])
    pin = "cross-tests.sh"
    commented = full.replace(f"      - run: echo {pin}", f"      # - run: echo {pin}")
    errs = chip_problems(commented, pathlib.Path("platforms.yml"))
    cases = [(f"注释掉的步骤不算在场：{pin}",
              any(f"缺验证步骤 {pin}" in b for b in errs))]
    trig = (
        "on:\n  push:\n"
        "    # paths-ignore: [\"rock3-docs/**\", \"**.md\"]\n"
        "  pull_request:\n    # paths-ignore: [\"rock3-docs/**\", \"**.md\"]\n"
    )
    perr = skip_doc_problems(trig, pathlib.Path("hosts.yml"))
    cases.append(("注释掉的 paths-ignore 不算跳过面",
                  any("push 触发缺 paths-ignore" in b for b in perr)))
    # 子模块化后的新洞（批1097）：只有 `rock3-docs/**` 而缺裸 gitlink 行时，
    # 纯文档推送会照样拉起 19 分钟芯片腿——必须点名。
    old_list = (
        "on:\n  push:\n"
        '    paths-ignore: ["rock3-docs/**", "**.md"]\n'
        "  pull_request:\n"
        '    paths-ignore: ["rock3-docs/**", "**.md"]\n'
    )
    gerr = skip_doc_problems(old_list, pathlib.Path("platforms.yml"))
    cases.append(("缺 gitlink 跳过行被抓",
                  any('"rock3-docs"（子模块 gitlink' in b for b in gerr)))
    # publish 的 push 面也收进纯文档跳过表（批1102）：tag 面不评估 paths，发版不受影响；
    # 缺了不会让任何门变红，只会每拍白烧一轮镜像构建。
    pub = 'on:\n  push:\n    tags: ["v*"]\n    branches: [main]\n'
    cases.append(("publish 缺纯文档跳过被抓",
                  any("paths-ignore" in b for b in skip_doc_problems(pub, pathlib.Path("publish.yml")))))
    pub_ok = pub + '    paths-ignore: ["rock3-docs/**", "rock3-docs", "**.md"]\n'
    cases.append(("publish 纯文档跳过齐备零误报",
                  not skip_doc_problems(pub_ok, pathlib.Path("publish.yml"))))
    # gate 的相反方向（批1106）：跳过关在别的流水线是省时，在 gate 是文档门失守。
    gate_bad = 'on:\n  push:\n    branches: [main]\n    paths-ignore: ["**.md"]\n'
    cases.append(("gate 设路径过滤被抓",
                  any("不得设 paths-ignore" in b
                      for b in gate_full_problems(gate_bad, pathlib.Path("gate.yml")))))
    gate_ok = 'on:\n  push:\n    branches: [main]\n  pull_request:\n'
    cases.append(("gate 全量零误报",
                  not gate_full_problems(gate_ok, pathlib.Path("gate.yml"))))
    # 路径白名单流水线必须列自身（批1107）：改了定义没人跑 = 判据改坏要等下次才验证。
    wf_miss = 'on:\n  push:\n    paths:\n      - "rock3-base"\n'
    cases.append(("路径白名单缺自身被抓",
                  any("未含自身" in b
                      for b in self_path_problems(wf_miss, pathlib.Path("buildroot.yml")))))
    wf_ok = 'on:\n  push:\n    paths: ["rock3-base", ".github/workflows/buildroot.yml"]\n'
    cases.append(("路径白名单含自身零误报",
                  not self_path_problems(wf_ok, pathlib.Path("buildroot.yml"))))
    # 手动 dispatch 是恢复面唯一人工入口（批1109）：少了它，取消恢复指引与补拍都失效。
    no_dispatch = 'on:\n  push:\n    branches: [main]\n'
    cases.append(("缺 workflow_dispatch 被抓",
                  any("dispatch" in b
                      for b in dispatch_problems(no_dispatch, pathlib.Path("x.yml")))))
    with_dispatch = no_dispatch + '  workflow_dispatch:\n'
    cases.append(("有 workflow_dispatch 零误报",
                  not dispatch_problems(with_dispatch, pathlib.Path("x.yml"))))
    blk = [
        "    runs-on: ubuntu-latest",
        "    steps:",
        "      # - run: bash rock3-tools/deploy/pack-bundle.sh",
        "      - run: bash ci/platform/bundle-contract.sh",
        "      - run: oras push ghcr.io/o/rockrobot3-distro:v${VER}",
        "      - run: echo rockrobot3-distro distro-sha256.txt",
        "    permissions:",
        "      packages: write",
        "      contents: write",
        "    if: startsWith(github.ref, 'refs/tags/v')",
    ]
    derr = distro_problems(blk, pathlib.Path("publish.yml"))
    cases.append(("注释掉的发布步骤不算在场",
                  any("pack-bundle.sh" in b for b in derr)))
    rblk = ["    steps:", "      - run: bash rock3-tools/deploy/build-riscv-image.sh --push"]
    cases.append(("riscv 发布清单未接线被抓",
                  any("K1/K3 发布清单未接线" in b
                      for b in riscv_problems(rblk, pathlib.Path("publish.yml")))))
    rok = rblk + [
        "      - run: bash rock3-tools/deploy/pack-bundle.sh riscv64gc-unknown-linux-gnu a.tar.gz",
        "      - run: echo image-manifest-k1.toml image-manifest-k3.toml",
    ]
    cases.append(("riscv 清单接线齐全零误报",
                  not riscv_problems(rok, pathlib.Path("publish.yml"))))
    return cases


def _esp_image_cases():
    """ESP 工具链消费者的镜像钉版（批574）：好例零误报，漂移/缺失/注释三向判定。"""
    good = (
        "jobs:\n"
        "  esp:\n"
        "    runs-on: ubuntu-24.04\n"
        "    timeout-minutes: 5\n"
        "    steps:\n"
        "      - uses: ./.github/actions/esp-toolchain\n"
        "  plain:\n"
        "    runs-on: ubuntu-latest\n"
        "    timeout-minutes: 5\n"
        "    steps:\n"
        "      - run: echo hi\n"
    )
    drift = good.replace("runs-on: ubuntu-24.04", "runs-on: ubuntu-latest")
    missing = good.replace("    runs-on: ubuntu-24.04\n", "")
    commented = (
        "jobs:\n"
        "  esp:\n"
        "    runs-on: ubuntu-latest\n"
        "    timeout-minutes: 5\n"
        "    steps:\n"
        "      # - uses: ./.github/actions/esp-toolchain\n"
        "      - run: echo hi\n"
    )
    return [
        ("ESP 腿钉版零误报",
         not esp_image_problems(good, pathlib.Path("platforms.yml"))),
        ("ESP 腿镜像漂移被抓",
         any("runs-on: ubuntu-latest" in b
             for b in esp_image_problems(drift, pathlib.Path("x.yml")))),
        ("ESP 腿缺镜像被抓",
         any("缺 runs-on" in b
             for b in esp_image_problems(missing, pathlib.Path("x.yml")))),
        ("注释掉的 ESP 消费不算",
         not esp_image_problems(commented, pathlib.Path("x.yml"))),
    ]


def _scope_cases():
    """S19/S20 消费面自检：叶仓别名零误报、消费路径缺 paths 必红、缺目录 fail-closed。"""
    import tempfile

    import image_scope
    import soc_ledger

    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        yml = root / ".github" / "workflows"
        yml.mkdir(parents=True)
        (root / "ci" / "platform").mkdir(parents=True)
        paths = (
            '    paths:\n      - "rock3-base"\n      - "rock3-modules"\n'
            '      - "rock3-profiles"\n      - "rock3-contracts"\n'
            '      - "rock3-hardware"\n      - "rock3-tools"\n'
            '      - ".github/workflows/buildroot.yml"\n'
        )
        scope = (
            "#!/usr/bin/env bash\nrr3_scope_hit() {\n"
            "  printf '%s\\n' \"$1\" | grep -qE "
            "'^(rock3-base/os/buildroot/|rock3-modules/|"
            "rock3-profiles/variants/distro\\.toml$|rock3-contracts/|"
            "rock3-hardware/|rock3-tools/cli/rr3-pack/|"
            "\\.github/workflows/buildroot\\.yml$)'\n}\n"
        )
        body = (
            "name: br\non:\n  push:\n    tags: [\"v*\"]\n" + paths +
            "permissions:\n  contents: read\nconcurrency:\n  group: br\njobs:\n"
            "  image:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
            "    steps:\n      - run: |\n"
            "          cat rock3-modules/rr3-act/module.toml\n"
            "          cat rock3-profiles/variants/distro.toml\n"
            "          cat rock3-hardware/soc/rk3566.toml\n"
            "          bash ci/platform/buildroot-scope.sh\n"
            "          bash ci/lib/log-digest.sh\n"
            "          bash ci/lib/release-verify.sh\n"
        )
        (yml / "buildroot.yml").write_text(body, encoding="utf-8")
        (root / "ci" / "platform" / "buildroot-scope.sh").write_text(scope, encoding="utf-8")
        ok = image_scope.problems(root)
        (yml / "buildroot.yml").write_text(
            body.replace('      - "rock3-modules"\n', ""), encoding="utf-8")
        miss = image_scope.problems(root)
    with tempfile.TemporaryDirectory() as td:
        nodir = soc_ledger.soc_ledger_problems(pathlib.Path(td))
    return [
        ("镜像面消费面别名/前缀零误报", not ok),
        ("镜像面消费路径缺 paths 被抓",
         any("job 引用 rock3-modules/" in b for b in miss)),
        ("芯片覆盖账缺目录 fail-closed",
         any("fail-closed" in b for b in nodir)),
    ]


def _cache_cases():
    """缓存入口单点（批1115）：合规零误报 / 缺 workspaces / 缺 all-crates / 直接引用。"""
    rel = pathlib.Path("x.yml")
    ok = (
        "jobs:\n  a:\n    steps:\n"
        "      - uses: ./.github/actions/rust-cache\n"
        "        with:\n          workspaces: rock3-base/runtime\n"
    )
    no_ws = "jobs:\n  a:\n    steps:\n      - uses: ./.github/actions/rust-cache\n"
    no_all = (
        "jobs:\n  conventions:\n    steps:\n"
        "      - uses: ./.github/actions/rust-cache\n"
        "        with:\n          workspaces: rock3-base/runtime\n"
    )
    direct = (
        "jobs:\n  a:\n    steps:\n"
        "      - uses: Swatinem/rust-cache@d1527c8f67ef9af357290475d4af4b0fab8f12e0\n"
        "        with:\n          workspaces: rock3-base/runtime\n"
    )
    return [
        ("缓存入口合规零误报", not step_problems(rel, jobs_of(ok))),
        ("缓存缺 workspaces 被抓",
         any("缺 workspaces" in b for b in step_problems(rel, jobs_of(no_ws)))),
        ("跨清单缺 all-crates 被抓",
         any("缺 all-crates" in b for b in step_problems(rel, jobs_of(no_all)))),
        ("直接引用 rust-cache 被抓",
         any("唯一入口" in b for b in step_problems(rel, jobs_of(direct)))),
    ]
