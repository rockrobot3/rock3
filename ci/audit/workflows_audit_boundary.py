#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""流水线结构审计自检·S24 边界面负例（越权/浮动 SHA/未校验下载/注入/取消/PR 触发）。

与 workflows_audit_bads.py 同型：只造最小文本夹具并直接调用边界面判据，
每条都是"坏例红 + 修复例绿"成对出现，红→绿留痕。
"""

import pathlib

from workflow_boundary import (
    checkout_cred_bads,
    concurrency_problems,
    download_problems,
    injection_problems,
    login_registry_bads,
    pr_trigger_problems,
    privilege_problems,
)
from workflow_policy import uses_problems

REL = pathlib.Path("x.yml")
GOOD_SHA = "3d3c42e5aac5ba805825da76410c181273ba90b1"


def _privilege_cases():
    """越权与取消面：坏例必点名、修复例零误报。"""
    pr_target = (
        "on:\n  pull_request_target:\npermissions:\n  contents: read\n"
        "jobs:\n  a:\n    runs-on: ubuntu-latest\n    steps:\n      - run: echo hi\n"
    )
    pr_ok = pr_target.replace("pull_request_target", "pull_request")
    esc = (
        "on:\n  pull_request:\npermissions:\n  contents: read\n"
        "jobs:\n  a:\n    permissions:\n      contents: write\n"
        "    steps:\n      - run: echo hi\n"
    )
    esc_ok = esc.replace("  a:\n", "  a:\n    if: github.event_name == 'push'\n")
    tag_bad = (
        'on:\n  push:\n    tags: ["v*"]\n'
        "concurrency:\n  group: x\n  cancel-in-progress: true\n"
    )
    tag_false = tag_bad.replace("true", "false")
    tag_cond = tag_bad.replace("true", "${{ github.ref_type != 'tag' }}")
    return [
        ("越权：pull_request_target 被抓",
         any("pull_request_target" in b for b in privilege_problems(pr_target, REL))),
        ("越权：普通 pull_request 零误报", not privilege_problems(pr_ok, REL)),
        ("越权：PR 触发面写权限 job 无门被抓",
         any("无门" in b and "写权限" in b for b in privilege_problems(esc, REL))),
        ("越权：写权限 job 加可信门后零误报", not privilege_problems(esc_ok, REL)),
        ("取消：tag 构建 cancel-in-progress=true 被抓",
         any("tag 构建不得被取消" in b for b in concurrency_problems(tag_bad, REL))),
        ("取消：tag 构建 cancel-in-progress=false 零误报",
         not concurrency_problems(tag_false, REL)),
        ("取消：tag 构建按 ref 条件化零误报",
         not concurrency_problems(tag_cond, REL)),
    ]


def _pr_trigger_cases():
    """覆盖率/审计必须在 PR 运行（S24-5）。"""
    miss = "on:\n  push:\n    branches: [main]\n"
    ok = miss + "  pull_request:\n"
    return [
        ("PR：覆盖率/审计缺 pull_request 触发被抓",
         any("pull_request" in b for b in pr_trigger_problems(miss, pathlib.Path("coverage.yml")))),
        ("PR：覆盖率/审计有 pull_request 触发零误报",
         not pr_trigger_problems(ok, pathlib.Path("coverage.yml"))),
    ]


def _supply_cases():
    """供应链两面：浮动 SHA 与未校验下载；注入面。"""
    float_bad = "      - uses: actions/checkout@v7\n"
    float_ok = f"      - uses: actions/checkout@{GOOD_SHA}\n"
    wrong_sha = "      - uses: actions/checkout@" + "0" * 40 + "\n"
    dl_bad = (
        "jobs:\n  a:\n    steps:\n      - run: |\n"
        "          curl -fsSL --retry 3 -o /tmp/x.zip https://example.invalid/x.zip\n"
    )
    dl_ok = dl_bad + '          echo "deadbeef  /tmp/x.zip" | sha256sum -c -\n'
    inj_bad = (
        "on:\n  workflow_dispatch:\n    inputs:\n      tag:\n        required: true\n"
        "jobs:\n  a:\n    steps:\n      - run: |\n"
        '          bash ci/lib/release-tag.sh "${{ inputs.tag }}"\n'
    )
    inj_ok = (
        "on:\n  workflow_dispatch:\n    inputs:\n      tag:\n        required: true\n"
        "jobs:\n  a:\n    steps:\n"
        "      - env:\n          INPUT_TAG: ${{ inputs.tag }}\n"
        "        run: |\n"
        '          bash ci/lib/release-tag.sh "${INPUT_TAG}"\n'
    )
    return [
        ("供应链：浮动 tag SHA 被抓",
         any("未固定完整 SHA" in b for b in uses_problems(float_bad, "x.yml"))),
        ("供应链：完整 SHA 零误报", not uses_problems(float_ok, "x.yml")),
        ("供应链：未登记 SHA 版本漂移被抓",
         any("版本漂移" in b for b in uses_problems(wrong_sha, "x.yml"))),
        ("供应链：未校验下载被抓",
         any("未校验 sha256" in b for b in download_problems(dl_bad, REL))),
        ("供应链：sha256sum -c 校验后零误报", not download_problems(dl_ok, REL)),
        ("注入：run 直接插值 inputs.tag 被抓",
         any("inputs.*" in b for b in injection_problems(inj_bad, REL))),
        ("注入：经 env 传递零误报", not injection_problems(inj_ok, REL)),
    ]


def _cred_cases():
    """checkout 凭据不落盘（S49-232）：缺省 token 写 .git/config，必须显式关。"""
    bad = (
        "jobs:\n  a:\n    steps:\n"
        f"      - uses: actions/checkout@{GOOD_SHA}\n"
        "        with:\n          submodules: false\n"
    )
    ok = bad.replace(
        "          submodules: false\n",
        "          submodules: false\n          persist-credentials: false\n",
    )
    return [
        ("凭据：checkout 缺 persist-credentials: false 被抓",
         any("persist-credentials" in b for b in checkout_cred_bads(bad, REL))),
        ("凭据：checkout 显式关凭据落盘零误报",
         not checkout_cred_bads(ok, REL)),
    ]


def _registry_cases():
    """镜像仓库登录面（S49-245）：缺 registry 落 docker.io，须显式 ghcr.io。"""
    bad = (
        "jobs:\n  a:\n    steps:\n"
        f"      - uses: docker/login-action@{GOOD_SHA}\n"
        "        with:\n          username: x\n          password: y\n"
    )
    ok = bad.replace(
        "          username: x\n",
        "          registry: ghcr.io\n          username: x\n",
    )
    foreign = ok.replace("registry: ghcr.io", "registry: docker.io")
    return [
        ("仓库：docker/login-action 缺 registry 被抓",
         any("registry: ghcr.io" in b for b in login_registry_bads(bad, REL))),
        ("仓库：docker/login-action 钉 ghcr.io 零误报",
         not login_registry_bads(ok, REL)),
        ("仓库：registry 指向他库被抓",
         any("只许 ghcr.io" in b for b in login_registry_bads(foreign, REL))),
    ]


def boundary_cases():
    """S24 自检用例总装。"""
    return (_privilege_cases() + _pr_trigger_cases() + _supply_cases()
            + _cred_cases() + _registry_cases())
