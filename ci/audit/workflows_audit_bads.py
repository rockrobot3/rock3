#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""流水线结构审计自检的负例轮次（批1080 自 `workflows_audit_fixtures.py` 按职责
拆出：那一半只"写夹具"，这一半"逐轮注入违约并回采 audit 结果"）。
同目录平铺 import，不单独执行；断言仍在 workflows_audit_selftest.py。"""

import pathlib

from workflow_catalog import TOOLCHAIN
from workflow_cover import cert_cover_problems
from workflow_policy import (
    apt_retry_problems,
    curl_retry_problems,
    policy_problems,
    upload_problems,
)
from workflow_rules import audit, doc_ver_problems


def _policy_cases():
    """策略面派生判据两族（批1143/1145）：产物缺件策略，与子模块远端改写单点。

    产物族替代"逐名入锚"：锚只护已登记的名字，新加的腿照抄 upload 步而不写缺件
    策略时 action 缺省 warn，没产出也绿。远端族收口"10 条流水线各抄一份 GIT_CONFIG_*"：
    策略只许住复合动作，workflow 自带同类键即红。
    """
    rel = pathlib.Path("x.yml")
    good = (
        "jobs:\n  a:\n    steps:\n"
        "      - uses: actions/upload-artifact@v7\n"
        "        with:\n          name: art-a\n          if-no-files-found: error\n"
        "  b:\n    steps:\n      - uses: actions/download-artifact@v8\n"
        "        with:\n          name: art-a\n"
    )
    no_policy = good.replace("          if-no-files-found: error\n", "")
    warn = good.replace("if-no-files-found: error", "if-no-files-found: warn")
    diag = (
        "jobs:\n  a:\n    steps:\n"
        "      - name: 上传构建日志（失败时）\n"
        "        if: failure()\n"
        "        uses: actions/upload-artifact@v7\n"
        "        with:\n          name: logs\n          if-no-files-found: ignore\n"
    )
    broken = (
        "jobs:\n  a:\n    steps:\n"
        "      - uses: actions/upload-artifact@v7\n"
        "        with:\n          name: art-a\n          if-no-files-found: error\n"
        "  b:\n    steps:\n      - uses: actions/download-artifact@v8\n"
        "        with:\n          name: art-b\n"
    )
    cfg = (
        "permissions:\n  contents: read\n"
        "jobs:\n  a:\n    steps:\n      - run: echo hi\n"
    )
    cfg_line = cfg.replace(
        "jobs:", 'env:\n  GIT_CONFIG_KEY_0: url.https://atomgit.com/.insteadOf\njobs:'
    )
    # 外部下载面三例（批1192）：裸 curl 必点名；`--retry` 写在续行里的合规写法零误报
    # （续行拼接若失效，这条会从"放行"变成"点名"，判据的执法面歪掉能当场看见）。
    curl_bare = "      - run: curl -fsSL -o /tmp/x.zip https://example.invalid/x.zip\n"
    curl_ok = (
        "      - run: |\n"
        "          curl -fsSL -o /tmp/x.zip \\\n"
        "            --retry 3 --retry-delay 3 https://example.invalid/x.zip\n"
    )
    # 包管理面（批1197）：裸调 apt-get 的写法（含"缺了才装"的内联条件）与走动作的合规写法。
    apt_bare = (
        "      - run: |\n"
        "          if ! command -v qemu-aarch64-static >/dev/null 2>&1; then\n"
        "            sudo apt-get install -y -qq qemu-user-static\n"
        "          fi\n"
    )
    apt_ok = (
        "      - uses: ./.github/actions/apt-retry\n"
        "        with:\n"
        "          packages: qemu-user-static\n"
        "          title: br-qemu\n"
        "          log: br-qemu\n"
    )
    return [
        ("产物面合规零误报", not upload_problems(good, rel)),
        ("产物缺件策略缺声明被抓",
         any("未声明 if-no-files-found" in b for b in upload_problems(no_policy, rel))),
        ("产物缺件策略降到 warn 被抓",
         any("缺件策略为 warn" in b for b in upload_problems(warn, rel))),
        ("失败路径诊断上传可 ignore", not upload_problems(diag, rel)),
        ("下载产物无生产端被抓",
         any("没有生产端 upload" in b for b in upload_problems(broken, rel))),
        ("远端改写策略单点：workflow 自带即红",
         any("GIT_CONFIG_KEY 远端改写" in b
             for b in policy_problems(cfg_line, rel))),
        ("远端改写策略单点：动作内落地零误报",
         not policy_problems(cfg, rel)),
        ("外部下载面：裸 curl 必点名",
         any("curl 缺 --retry" in b for b in curl_retry_problems(curl_bare, rel))),
        ("外部下载面：--retry 在续行里零误报",
         not curl_retry_problems(curl_ok, rel)),
        ("外部下载面：合规写法不改变其它策略面判据",
         not policy_problems(cfg + "\n" + curl_ok, rel)),
        # 包管理面两例（批1197）：workflow 里裸调 apt-get 必点名（机制在 apt-retry
        # 动作里：有界重试 + 索引自愈 + 末轮归因）；走动作的合规写法零误报。
        ("包管理面：裸调 apt-get 必点名",
         any("裸调 apt-get" in b for b in apt_retry_problems(apt_bare, rel))),
        ("包管理面：走 apt-retry 动作零误报",
         not apt_retry_problems(apt_ok, rel)),
    ]


def _doc_toolchain_bads(root):
    """文档复述对表两例（批1124）：README 写 9.9.9 → 点名；写 TOOLCHAIN → 零误报。

    这条判据的由来是一次真实的文档漂移：批936 升到 1.100.1，README 停 1.100.0，
    六个批次里没人发现——游客照文档写会被门禁判红，而门禁当时只核 workflow。
    """
    doc = root / "ci" / "README.md"
    doc.parent.mkdir(parents=True, exist_ok=True)
    doc.write_text('必须 `with.toolchain: "9.9.9"` 且不得漂移\n', encoding="utf-8")
    drift = doc_ver_problems(root)
    doc.write_text(f'必须 `with.toolchain: "{TOOLCHAIN}"` 且不得漂移\n', encoding="utf-8")
    aligned = doc_ver_problems(root)
    doc.unlink()
    return drift, aligned


def _soc_bads(root):
    """芯片覆盖账五例（批1085 立账，1086 收紧行形，1087 收口豁免，1088 收口通用
    面）：账缺行 → 点名；腿名不存在 → 点名（自由文本时代抓不到）；旧 `exempt:`
    行形 → 判非法；通用面作业（host-macos）→ 判非芯片覆盖；补成合法行 → 不误报。"""
    sub = root / "soccase"
    wf = sub / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "gate.yml").write_text(
        "name: g\non:\n  push:\n    branches: [main]\n"
        "concurrency:\n  group: g\njobs:\n"
        "  demo-leg:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: echo hi\n"
        "  host-macos:\n    runs-on: macos-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: echo hi\n",
        encoding="utf-8",
    )
    soc = sub / "rock3-hardware" / "soc"
    soc.mkdir(parents=True)
    (soc / "demo.toml").write_text("schema_version = 1\nplatform = \"demo\"\n", encoding="utf-8")
    base = sub / "ci" / "baseline"
    base.mkdir(parents=True)
    led = base / "soc-coverage.txt"
    led.write_text("# 空账\n", encoding="utf-8")
    miss = audit(sub)
    led.write_text("demo | jobs: no-such-leg\n", encoding="utf-8")
    stale = audit(sub)
    led.write_text("demo | exempt: 某理由（写了不存在的钻取也照过）\n", encoding="utf-8")
    ex = audit(sub)
    led.write_text("demo | jobs: host-macos\n", encoding="utf-8")
    gen = audit(sub)
    led.write_text("demo | jobs: demo-leg\n", encoding="utf-8")
    return miss, stale, ex, gen, audit(sub)


def _doc_table_bads(root):
    """文档作业表双向对表（批1080 表向 / 批1091 反向）：文档在但缺行 → 点名；
    文档行指向已删 workflow（`other.yml`）→ 点名；补成一一对应 → 零误报。

    独立子根：文档一旦落在共享夹具根，后面每一轮 `audit` 都会因缺行而误红。
    """
    sub = root / "doccase"
    wf = sub / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "gate.yml").write_text(
        "name: g\non:\n  push:\n    branches: [main]\n", encoding="utf-8"
    )
    doc = sub.joinpath("rock3-docs", "docs-closed", "process")
    doc.mkdir(parents=True)
    md = doc / "ci-workflows.md"
    md.write_text("| `other.yml` | x | y |\n", encoding="utf-8")
    missing = audit(sub)
    md.write_text("| `gate.yml` | x | y |\n", encoding="utf-8")
    return missing, audit(sub)


def _tag_anon_sched_bads(root, wf):
    """bad2..bad4：制品标签口径、匿名回读命令、周程触发（顺序覆盖同一文件）。"""
    # 标签口径负例（批284）：同一 job 把 v<VER> 改回 <VER>，必须被当场点名。
    (wf / "buildroot.yml").write_text(
        "name: br\non:\n  push:\n    tags: [\"v*\"]\n"
        "    paths:\n"
        '      - "rock3-base/os/buildroot/**"\n'
        '      - ".github/workflows/buildroot.yml"\n'
        "permissions:\n  contents: read\n"
        "concurrency:\n  group: br\njobs:\n"
        "  release:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    if: startsWith(github.ref, 'refs/tags/v')\n"
        "    permissions:\n      contents: read\n      packages: write\n"
        "    steps:\n      - run: oras push ghcr.io/o/rockrobot3-ota:${VER}\n",
        encoding="utf-8",
    )
    bad2 = audit(root)
    # 匿名回读命令负例（批286）：丢签名、砍类别、固定 tag——三者都必须被点名。
    (wf / "release-anon.yml").write_text(
        "name: release-anon\non:\n  schedule:\n    - cron: \"0 3 * * 1\"\n"
        "permissions:\n  contents: read\nconcurrency:\n  group: a\n"
        "  cancel-in-progress: true\njobs:\n"
        "  anon:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: bash ci/lib/release-verify.sh --tag v0.0.8 --classes image\n",
        encoding="utf-8",
    )
    bad3 = audit(root)
    # 周程触发负例（批287）：删 schedule 只剩手动，必须点名（runs 永远 0 的隐蔽失效）。
    (wf / "release-anon.yml").write_text(
        "name: release-anon\non:\n  workflow_dispatch:\n"
        "permissions:\n  contents: read\nconcurrency:\n  group: a\n"
        "  cancel-in-progress: true\njobs:\n"
        "  anon:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: bash ci/lib/release-verify.sh --tag auto "
        "--with-signature --classes image,firmware\n",
        encoding="utf-8",
    )
    bad4 = audit(root)
    # push 触发面负例（批1077）：周程在、push 也在，但 paths 未覆盖判据单点——
    # 判据脚本改坏照旧只能等周程（12-11 改钉 → 12-14 周程红的实证形态）。
    (wf / "release-anon.yml").write_text(
        "name: release-anon\non:\n  schedule:\n    - cron: \"0 3 * * 1\"\n"
        "  push:\n    branches: [main]\n"
        "permissions:\n  contents: read\nconcurrency:\n  group: a\n"
        "  cancel-in-progress: true\njobs:\n"
        "  anon:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: bash ci/lib/release-verify.sh --tag auto "
        "--with-signature --classes image,firmware\n",
        encoding="utf-8",
    )
    bad5 = audit(root)
    return bad2, bad3, bad4, bad5


def _gate_cov_bads(root, wf):
    """bad5..bad6：门禁主线入口与覆盖率入口被换，各只点名被换的那条。"""
    # 门禁主线入口负例（批291）：conventions 换成 echo，其余 job 保留判据入口。
    (wf / "gate.yml").write_text(
        "name: g\non:\n  push:\n    branches: [main]\n"
        "permissions:\n  contents: read\nconcurrency:\n  group: g\njobs:\n"
        "  conventions:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: echo no-op\n"
        "  release:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: cargo test --locked --release --workspace\n"
        "  supply:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: bash ci/platform/supply-audit.sh --strict\n"
        "  alsa:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: cargo check -p rr-hal --features alsa\n"
        "  ota-bundle:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: bash rock3-tools/deploy/ota-bundle.sh\n"
        "  scripts:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: |\n"
        "          python3 ci/audit/workflows_audit.py\n"
        "          python3 ci/audit/metrics.py\n"
        "          python3 ci/audit/release_sets.py\n"
        "          python3 ci/audit/gate_steps_audit.py\n",
        encoding="utf-8",
    )
    bad5 = audit(root)
    # 覆盖率入口负例（批293）：workspace 换成 echo，independent 保留——只该点名前者。
    (wf / "coverage.yml").write_text(
        "name: coverage\non:\n  push:\n    branches: [main]\n"
        "permissions:\n  contents: read\nconcurrency:\n  group: cov\njobs:\n"
        "  workspace:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: echo no-op\n"
        "  independent:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: cargo llvm-cov --locked --manifest-path rock3-tools/x/Cargo.toml\n",
        encoding="utf-8",
    )
    bad6 = audit(root)
    # 防漏负例（批945）：scripts 里加了含 --self-test 的步但未入 GATE_STEPS
    # ——双向对表反向必须点名（批942 补的四条漏册即此形态）。
    (wf / "gate.yml").write_text(
        "name: g\non:\n  push:\n    branches: [main]\n"
        "permissions:\n  contents: read\nconcurrency:\n  group: g\njobs:\n"
        "  scripts:\n    runs-on: ubuntu-latest\n    timeout-minutes: 20\n"
        "    steps:\n"
        "      - run: bash ci/audit/workflows_audit.py --self-test\n"
        "      - run: bash ci/fake-selftest.sh --self-test\n",
        encoding="utf-8",
    )
    bad6b = audit(root)
    return bad5, bad6, bad6b


def _image_platform_bads(root, wf):
    """bad7/bad7b/bad8/bad9：镜像面清单/引用面与平台腿判据入口（顺序覆盖，不可重排）。"""
    # 镜像面清单失配负例（批480）：scope 正则只剩 workflow 文件一项，paths 仍两项
    # ——必须点名"paths 有而 scope 未覆盖"（该路径改动将不触发镜像面判定）。
    (root / "ci" / "platform" / "buildroot-scope.sh").write_text(
        "#!/usr/bin/env bash\nrr3_scope_hit() {\n"
        "  printf '%s\\n' \"$1\" | grep -qE "
        "'^(\\.github/workflows/buildroot\\.yml$)'\n}\n",
        encoding="utf-8",
    )
    bad7 = audit(root)
    # gitlink 别名正例（结构迁移）：伞仓只能按 `rock3-base` 指针触发，判定面是叶仓内
    # `rock3-base/os/buildroot/`——别名覆盖必须零误报，否则结构修复被判成清单漂移。
    (wf / "buildroot.yml").write_text(
        "name: br\non:\n  push:\n    tags: [\"v*\"]\n"
        "    paths:\n"
        '      - "rock3-base"\n'
        '      - ".github/workflows/buildroot.yml"\n'
        "permissions:\n  contents: read\n"
        "concurrency:\n  group: br\njobs:\n"
        "  release:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    if: startsWith(github.ref, 'refs/tags/v')\n"
        "    permissions:\n      contents: read\n      packages: write\n"
        "    steps:\n      - run: oras push ghcr.io/o/rockrobot3-ota:v${VER}\n",
        encoding="utf-8",
    )
    (root / "ci" / "platform" / "buildroot-scope.sh").write_text(
        "#!/usr/bin/env bash\nrr3_scope_hit() {\n"
        "  printf '%s\\n' \"$1\" | grep -qE "
        "'^(rock3-base/os/buildroot/|\\.github/workflows/buildroot\\.yml$)'\n}\n",
        encoding="utf-8",
    )
    bad7b = audit(root)
    # 镜像面引用面负例（批481）：paths/scope 已同集，但 job 引用了
    # rock3-tools/deploy/ota-bundle.sh 而 paths 未列——脚本改了不触发镜像。
    (wf / "buildroot.yml").write_text(
        "name: br\non:\n  push:\n    tags: [\"v*\"]\n"
        "    paths:\n"
        '      - "rock3-base/os/buildroot/**"\n'
        "permissions:\n  contents: read\n"
        "concurrency:\n  group: br\njobs:\n"
        "  release:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    if: startsWith(github.ref, 'refs/tags/v')\n"
        "    permissions:\n      contents: read\n      packages: write\n"
        "    steps:\n      - run: bash rock3-tools/deploy/ota-bundle.sh\n",
        encoding="utf-8",
    )
    (root / "ci" / "platform" / "buildroot-scope.sh").write_text(
        "#!/usr/bin/env bash\nrr3_scope_hit() {\n"
        "  printf '%s\\n' \"$1\" | grep -qE '^(rock3-base/os/buildroot/)'\n}\n",
        encoding="utf-8",
    )
    bad8 = audit(root)
    # 平台腿判据入口被换反例（批493）：autonomy-face 换成 echo，其余三腿入口
    # 正确——只该点名它（宿主/自治/对拍腿此前只有 job 名在场）。
    (wf / "platforms.yml").write_text(
        "name: platforms\non:\n  push:\n    branches: [main]\n"
        "permissions:\n  contents: read\n"
        "concurrency:\n  group: p\njobs:\n"
        "  host-macos:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: cargo test --locked --workspace\n"
        "      - run: cargo test --locked -q --manifest-path rock3-tools/sim/rr3-sim/Cargo.toml\n"
        "  host-windows:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: cargo check --locked --workspace\n"
        "  autonomy-face:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: echo no-op\n"
        "  ipct003:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: bash ci/platform/ipct003.sh --strict\n",
        encoding="utf-8",
    )
    bad9 = audit(root)
    return bad7, bad7b, bad8, bad9


def _unreg_bads(root, wf):
    """bad10/bad11：平台/集成腿反向防漏负例（批947）——加验证步忘了登记，
    被删/被换时无人知（matrix 腿与 pack-bundle 即此实证）。"""
    (wf / "integration.yml").write_text(
        "name: integ\non:\n  push:\n    branches: [main]\n"
        "permissions:\n  contents: read\n"
        "concurrency:\n  group: i\njobs:\n"
        "  ghost-leg:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: bash ci/platform/ghost-smoke.sh\n",
        encoding="utf-8",
    )
    bad10 = audit(root)
    (wf / "platforms.yml").write_text(
        "name: platforms\non:\n  push:\n    branches: [main]\n"
        "permissions:\n  contents: read\n"
        "concurrency:\n  group: p\njobs:\n"
        "  ghost-chip:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: bash ci/platform/ghost-check.sh\n",
        encoding="utf-8",
    )
    bad11 = audit(root)
    return bad10, bad11


def _cert_cover_bads(root):
    """自检面反向对表（批1136）：漏跑件点名；补豁免后转绿。"""
    d = root / "ci" / "audit"
    d.mkdir(parents=True, exist_ok=True)
    f = d / "zz_selftest.py"
    f.write_text('import sys\nif "--self-test" in sys.argv:\n    pass\n', encoding="utf-8")
    wf = root / ".github" / "workflows"
    miss = cert_cover_problems(root, wf)
    base = root / "ci" / "baseline"
    base.mkdir(parents=True, exist_ok=True)
    cover = base / "selftest-cover.txt"
    cover.write_text("ci/audit/zz_selftest.py | 夹具件，由调用方间接执行\n", encoding="utf-8")
    ok = cert_cover_problems(root, wf)
    f.unlink()
    cover.unlink()
    return miss, ok
