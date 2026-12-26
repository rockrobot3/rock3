#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""流水线结构审计自检夹具（批553 从 workflows_audit_selftest.py 按职责拆出）：
写夹具与负例轮次，断言组装仍在自检入口。同目录平铺 import，不单独执行。"""


from workflow_catalog import MAX_JOBS


def _write_good(wf):
    """写入 good.yml 零误报夹具（含 workflow_dispatch：门禁腿须可手动补拍，批1109）。

    同时补上夹具引用的本地动作声明（批1151）：`action_io` 要求 `with:` 必须是动作
    声明过的输入——夹具若只有 workflow 没有动作，好例就会因"动作不存在"被点名。
    夹具照抄真实动作的输入面，判据才是在真形状上执法。
    """
    act = wf.parent / "actions" / "rust-cache"
    act.mkdir(parents=True, exist_ok=True)
    (act / "action.yml").write_text(
        "name: rust-cache\ninputs:\n  workspaces:\n    description: x\n"
        "  all-crates:\n    description: x\n  extra-dirs:\n    description: x\n"
        "  probe:\n    description: x\nruns:\n  using: composite\n  steps: []\n",
        encoding="utf-8",
    )
    (wf / "good.yml").write_text(
        "name: good\non:\n  push:\n    branches: [main]\n  workflow_dispatch:\n"
        "permissions:\n  contents: read\n"
        "concurrency:\n  group: g\njobs:\n"
        "  a:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1\n"
        "        with:\n          persist-credentials: false\n"
        "      - uses: dtolnay/rust-toolchain@e3de266d830a87de7ef0d2a8fd0427848d6e58f1\n"
        '        with:\n          toolchain: "1.100.1"\n'
        "      - uses: ./.github/actions/rust-cache\n"
        "        with:\n          workspaces: rock3-base/runtime\n",
        encoding="utf-8",
    )


def _write_bad(wf):
    """写入 bad.yml 常规违规夹具。"""
    (wf / "bad.yml").write_text(
        "name: bad\non:\n  push:\njobs:\n  b:\n    runs-on: ubuntu-latest\n"
        "    needs: [nope]\n"
        "    steps:\n      - uses: actions/checkout@0000000000000000000000000000000000000000\n"
        "        with:\n          submodules: recursive\n"
        "      - uses: dtolnay/rust-toolchain@e3de266d830a87de7ef0d2a8fd0427848d6e58f1\n"
        # 缓存入口负例：复合动作缺 workspaces（扫仓库根 = 空转）须点名。
        "      - uses: ./.github/actions/rust-cache\n"
        "      - run: echo hi\n        continue-on-error: true\n",
        encoding="utf-8",
    )


def _write_flows(wf):
    """写入 noperm/integration/publish 流程夹具。"""
    (wf / "noperm.yml").write_text(
        "name: noperm\non:\n  push:\n    branches: [main]\n"
        "concurrency:\n  group: n\njobs:\n"
        "  a:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1\n",
        encoding="utf-8",
    )
    (wf / "integration.yml").write_text(
        "name: integ\non:\n  push:\n    branches: [main]\n  pull_request:\n"
        "concurrency:\n  group: i\njobs:\n"
        "  a:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1\n"
        # 集成腿负例（批289）：distro-smoke 换成 echo，其余腿保留脚本——只有它该被点名。
        "  distro-smoke:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: echo no-op\n"
        "  install-smoke:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: bash ci/platform/install-smoke.sh\n"
        "  ota-sign:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: bash ci/platform/ota-sign-smoke.sh\n"
        "  rk3566-onboard:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: bash ci/platform/rk3566-onboard-check.sh\n"
        "  buildroot-assembly:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: bash ci/platform/buildroot-assembly-smoke.sh\n"
        "  sim-assemble:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: bash ci/platform/sim-assemble.sh\n"
        "  sim-chain:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: bash ci/platform/sim-chain.sh\n",
        encoding="utf-8",
    )
    (wf / "publish.yml").write_text(
        "name: pub\non:\n  push:\n    tags: [\"v*\"]\n"
        "concurrency:\n  group: p\n  cancel-in-progress: true\njobs:\n"
        "  a:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1\n"
        "  build:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    strategy:\n      matrix:\n        include:\n"
        "          - arch: amd64\n            platform: linux/amd64\n"
        "    steps:\n      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1\n"
        "      - run: |\n"
        "          cargo build -q --locked --release -p rrd\n"
        "          for m in act brain connect interact power; do\n"
        '            cargo build -q --locked --release --manifest-path "rock3-modules/rr3-$m/Cargo.toml"\n'
        "          done\n"
        "          cargo build -q --locked --release --manifest-path rock3-tools/cli/rr3-ctl/Cargo.toml\n"
        "          cargo build -q --locked --release --manifest-path rock3-base/ota/rr3-ota-ctl/Cargo.toml\n"
        "          cargo build -q --locked --release --manifest-path rock3-tools/cli/rr3-pack/Cargo.toml\n"
        "  firmware:\n    if: startsWith(github.ref, 'refs/tags/v')\n"
        "    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: echo classic\n"
        # distro 腿故意只留出包一步（缺契约断言/双载体托管/sha256）：新判据要有靶子。
        "  distro-bundle:\n    if: startsWith(github.ref, 'refs/tags/v')\n"
        "    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: bash rock3-tools/deploy/pack-bundle.sh\n"
        # 总账腿同样只留空壳（不接 release-verify.sh、不声明三类）：判据要有靶子。
        "  release-verify:\n    if: startsWith(github.ref, 'refs/tags/v')\n"
        "    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: echo no-op\n",
        encoding="utf-8",
    )


def _chip_leg(needles):
    """造一条含全部针的矩阵腿文本（chip_problems 只认 platforms.yml 的文本面）。"""
    steps = "".join(f"      - run: echo {n}\n" for n in needles)
    return (
        "jobs:\n  cross-artifacts:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n" + steps
    )


def _write_limits(wf):
    """写入 big/cycle 规模与成环夹具。"""
    many = "".join(
        f"  j{i}:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        for i in range(MAX_JOBS + 1)
    )
    (wf / "big.yml").write_text(
        "name: big\non:\n  push:\n    branches: [main]\n"
        "concurrency:\n  group: b\njobs:\n" + many,
        encoding="utf-8",
    )
    (wf / "cycle.yml").write_text(
        "name: cyc\non:\n  push:\n    branches: [main]\n"
        "concurrency:\n  group: c\njobs:\n"
        "  a:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n    needs: [b]\n"
        "  b:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n    needs: [a]\n",
        encoding="utf-8",
    )


def _write_platforms(wf, root):
    """写入 platforms/gate/buildroot 平台与门禁夹具（含镜像面 scope 脚本同源件）。"""
    (wf / "platforms.yml").write_text(
        "name: platforms\non:\n  push:\n    branches: [main]\n"
        "permissions:\n  contents: read\n"
        "concurrency:\n  group: p\njobs:\n"
        "  cross-artifacts:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: echo x86_64-unknown-linux-gnu\n",
        encoding="utf-8",
    )
    # hosts 夹具（批524）：**故意不带 paths-ignore**——纯文档跳过面必须被点名。
    # 批518 把它从 platforms 拆出时只搬了 job，没搬这条约束，删掉也不会有判据报警。
    (wf / "hosts.yml").write_text(
        "name: hosts\non:\n  push:\n    branches: [main]\n"
        "permissions:\n  contents: read\n"
        "concurrency:\n  group: h\njobs:\n"
        "  host-windows:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: echo ok\n",
        encoding="utf-8",
    )
    (wf / "gate.yml").write_text(
        "name: g\non:\n  push:\n    branches: [main]\n"
        "permissions:\n  contents: read\n"
        "concurrency:\n  group: g\njobs:\n"
        "  lint:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1\n",
        encoding="utf-8",
    )
    # 镜像面两份清单同源夹具（批480）：paths 两项与 scope 正则两项逐项对齐，
    # 缺任一侧的负例在 self_test 里另加。
    br_paths = (
        "    paths:\n"
        '      - "rock3-base/os/buildroot/**"\n'
        '      - ".github/workflows/buildroot.yml"\n'
    )
    (wf / "buildroot.yml").write_text(
        "name: br\non:\n  push:\n    tags: [\"v*\"]\n" + br_paths +
        "permissions:\n  contents: read\n"
        "concurrency:\n  group: br\njobs:\n"
        "  release:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    if: startsWith(github.ref, 'refs/tags/v')\n"
        "    permissions:\n      contents: read\n      packages: write\n"
        "    steps:\n      - run: oras push ghcr.io/o/rockrobot3-ota:v${VER}\n",
        encoding="utf-8",
    )
    platform = root / "ci" / "platform"
    platform.mkdir(parents=True)
    (platform / "buildroot-scope.sh").write_text(
        "#!/usr/bin/env bash\nrr3_scope_hit() {\n"
        "  printf '%s\\n' \"$1\" | grep -qE "
        "'^(rock3-base/os/buildroot/|\\.github/workflows/buildroot\\.yml$)'\n}\n",
        encoding="utf-8",
    )
