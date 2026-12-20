# SPDX-License-Identifier: Apache-2.0
"""S30 负例与加固判据自检族：供应链 / 权限 / 缓存 / 失败显形 / 取消语义。

每条都是"坏例红 + 修复例绿"成对出现，直接调用规则核；夹具自带，不读真仓。
"""

import pathlib

from workflow_boundary import (
    concurrency_problems,
    injection_problems,
    mask_problems,
    privilege_problems,
    write_perm_problems,
)
from workflow_cache import cache_key_problems, esp_cache_problems
from workflow_common import jobs_of
from workflow_policy import matrix_sha_problems, policy_problems, uses_problems
from workflow_rules import _layout_problems

SHA = "3d3c42e5aac5ba805825da76410c181273ba90b1"
REL = pathlib.Path("x.yml")
BASE_JOB = "jobs:\n  a:\n    steps:\n      - run: echo hi\n"


def _hit(bad, needle):
    """问题列表里是否有一条命中关键字（表驱动断言共用）。"""
    return needle in "\n".join(bad)


def _inject_cases():
    """注入面：inputs.tag 与 secrets 直接进 run 均被拒，经 env 传递零误报。"""
    inj = (
        "on:\n  workflow_dispatch:\n    inputs:\n      tag:\n        required: true\n"
        "jobs:\n  a:\n    steps:\n      - run: |\n"
        '          bash ci/lib/release-tag.sh "${{ inputs.tag }}"\n'
    )
    inj_ok = (
        "on:\n  workflow_dispatch:\n    inputs:\n      tag:\n        required: true\n"
        "jobs:\n  a:\n    steps:\n      - env:\n          INPUT_TAG: ${{ inputs.tag }}\n"
        "        run: |\n"
        '          bash ci/lib/release-tag.sh "${INPUT_TAG}"\n'
    )
    sec = "jobs:\n  a:\n    steps:\n      - run: echo ${{ secrets.RR3_OTA_SIGNING_KEY }}\n"
    sec_ok = (
        "jobs:\n  a:\n    steps:\n      - env:\n"
        "          KEY: ${{ secrets.RR3_OTA_SIGNING_KEY }}\n"
        '        run: echo "$KEY"\n'
    )
    return [
        ("S30 注入：inputs.tag 直接进 run 被拒",
         _hit(injection_problems(inj, REL), "inputs.*")),
        ("S30 注入：inputs.tag 经 env 零误报", not injection_problems(inj_ok, REL)),
        ("S30 注入：secrets 直接进 run 被拒",
         _hit(injection_problems(sec, REL), "secrets.*")),
        ("S30 注入：secrets 经 env 零误报", not injection_problems(sec_ok, REL)),
    ]


def _perm_cases():
    """权限面：顶层只许 contents: read；job 写权限必须登记；PR 越权触发被拒。"""
    top_write = "permissions:\n  contents: read\n  packages: write\n" + BASE_JOB
    top_extra = "permissions:\n  contents: read\n  actions: read\n" + BASE_JOB
    top_ok = "permissions:\n  contents: read\n" + BASE_JOB
    bad_job = (
        "permissions:\n  contents: read\njobs:\n  a:\n"
        "    permissions:\n      contents: write\n"
        "    steps:\n      - run: echo hi\n"
    )
    good_job = (
        "permissions:\n  contents: read\njobs:\n  build:\n"
        "    permissions:\n      contents: read\n      packages: write\n"
        "    steps:\n      - run: echo hi\n"
    )
    pr_target = (
        "on:\n  pull_request_target:\npermissions:\n  contents: read\n"
        "jobs:\n  a:\n    steps:\n      - run: echo hi\n"
    )
    pr_ok = pr_target.replace("pull_request_target", "pull_request")
    return [
        ("S30 越权：顶层写权限被拒",
         _hit(policy_problems(top_write, REL), "顶层 permissions 不得声明写权限")),
        ("S30 越权：顶层多出只读 scope 被拒",
         _hit(policy_problems(top_extra, REL), "只许 contents: read")),
        ("S30 权限：顶层仅 contents: read 零误报", not policy_problems(top_ok, REL)),
        ("S30 权限：未登记 job 写权限被拒",
         _hit(write_perm_problems(bad_job, REL), "未登记")),
        ("S30 权限：登记 job 写权限零误报",
         not write_perm_problems(good_job, pathlib.Path("publish.yml"))),
        ("S30 越权：pull_request_target 被拒",
         _hit(privilege_problems(pr_target, REL), "pull_request_target")),
        ("S30 越权：普通 pull_request 零误报", not privilege_problems(pr_ok, REL)),
    ]


def _supply_cases():
    """供应链：浮动 tag / 矩阵外 action / 矩阵允许值非 40 位 SHA 均被拒。"""
    float_bad = "      - uses: actions/checkout@v7\n"
    float_ok = f"      - uses: actions/checkout@{SHA}\n"
    unreg = f"      - uses: evil/action@{SHA}\n"
    return [
        ("S30 供应链：浮动 action tag 被拒",
         _hit(uses_problems(float_bad, "x.yml"), "未固定完整 SHA")),
        ("S30 供应链：矩阵外 action 被拒",
         _hit(uses_problems(unreg, "x.yml"), "未在矩阵登记")),
        ("S30 供应链：完整登记 SHA 零误报", not uses_problems(float_ok, "x.yml")),
        ("S30 供应链：矩阵允许值非 40 位 SHA 被拒",
         _hit(matrix_sha_problems({"actions/checkout": {"v7"}}), "不是 40 位")),
        ("S30 供应链：矩阵全 40 位 SHA 零误报",
         not matrix_sha_problems({"actions/checkout": {SHA}})),
    ]


def _cache_cases():
    """缓存面：键含 ImageOS/禁逗号、只缓存不可变面、钉版自证、失败显形例外。"""
    esp_good = (
        "      run: |\n"
        '        image="${ImageOS:-$RUNNER_OS}"\n'
        '        echo "key=esp-tools-${image}-${TARGETS//,/-}" >> "$GITHUB_OUTPUT"\n'
        '        echo "idf_key=idf-src-${image}-v5.2.2" >> "$GITHUB_OUTPUT"\n'
        f"      - uses: actions/cache@{SHA}\n"
        "        with:\n"
        "          path: |\n"
        "            ~/.local/bin/espup\n"
        "            ~/.espressif/tools\n"
        "          key: ${{ steps.ck.outputs.key }}\n"
        f"      - uses: actions/cache@{SHA}\n"
        "        with:\n"
        "          path: ~/.espressif/frameworks/esp-idf-v5.2.2\n"
        "          key: ${{ steps.ck.outputs.idf_key }}\n"
        "      run: git clone --depth 1 -b v5.2.2 x y && "
        "git -C y describe --tags --exact-match\n"
    )
    no_image = esp_good.replace("ImageOS", "RunnerOS")
    mutable = esp_good.replace(
        "            ~/.espressif/tools\n",
        "            ~/.espressif/tools\n            ~/.espressif/python_env\n",
    )
    no_shallow = esp_good.replace("--depth 1 ", "")
    target_key = esp_good.replace(
        "${{ steps.ck.outputs.key }}", "${{ inputs.targets }}"
    )
    comma_key = "          key: esp-ubuntu24-esp32,esp32s3\n"
    clean_key = "          key: esp-ubuntu24-esp32\n"
    coe_wf = "jobs:\n  a:\n    steps:\n      - run: echo hi\n        continue-on-error: true\n"
    coe_cache = f"    - uses: actions/cache@{SHA}\n      continue-on-error: true\n"
    coe_run = "    - run: echo hi\n      continue-on-error: true\n"
    return [
        ("S30 缓存：键含逗号被拒",
         _hit(cache_key_problems(comma_key, "x.yml"), "含逗号")),
        ("S30 缓存：无逗号键零误报", not cache_key_problems(clean_key, "x.yml")),
        ("S30 缓存：esp 缓存面合规零误报", not esp_cache_problems(esp_good)),
        ("S30 缓存：esp 键缺 ImageOS 被拒",
         _hit(esp_cache_problems(no_image), "ImageOS")),
        ("S30 缓存：esp 缓存可变面被拒",
         _hit(esp_cache_problems(mutable), "非不可变面")),
        ("S30 缓存：IDF 缺浅克隆/自证被拒",
         _hit(esp_cache_problems(no_shallow), "IDF 钉版")),
        ("S30 缓存：键直接插值 targets 被拒",
         _hit(esp_cache_problems(target_key), "直接插值 targets")),
        ("S30 失败显形：workflow continue-on-error 被拒",
         _hit(mask_problems(coe_wf, REL), "continue-on-error")),
        ("S30 失败显形：登记缓存恢复例外零误报",
         not mask_problems(coe_cache, ".github/actions/apt-retry/action.yml")),
        ("S30 失败显形：未登记动作 continue-on-error 被拒",
         _hit(mask_problems(coe_cache, ".github/actions/esp-toolchain/action.yml"),
              "continue-on-error")),
        ("S30 失败显形：非缓存步例外不成立",
         _hit(mask_problems(coe_run, ".github/actions/apt-retry/action.yml"),
              "continue-on-error")),
    ]


def _cancel_cases():
    """取消语义：tag 构建条件化不取消；publish 不可中断。"""
    tag_head = 'on:\n  push:\n    tags: ["v*"]\nconcurrency:\n  group: x\n  cancel-in-progress: '
    tag_cond = tag_head + "${{ github.ref_type != 'tag' }}\n"
    tag_true = tag_head + "true\n"
    pub = (
        'on:\n  push:\n    tags: ["v*"]\n    branches: [main]\n'
        "permissions:\n  contents: read\nconcurrency:\n  group: p\n"
        "jobs:\n  build:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    steps:\n      - run: echo hi\n"
    )
    pub_ok = pub.replace("  group: p\n", "  group: p\n  cancel-in-progress: false\n")
    pub_bad = pub.replace("  group: p\n", "  group: p\n  cancel-in-progress: true\n")
    pub = pathlib.Path("publish.yml")
    return [
        ("S30 取消：tag 构建条件化不取消零误报",
         not concurrency_problems(tag_cond, REL)),
        ("S30 取消：tag 构建 cancel-in-progress=true 被拒",
         _hit(concurrency_problems(tag_true, REL), "tag 构建不得被取消")),
        ("S30 取消：publish 不取消零误报",
         not _hit(_layout_problems(pub_ok, pub, jobs_of(pub_ok)),
                  "cancel-in-progress: false")),
        ("S30 取消：publish 可取消被拒",
         _hit(_layout_problems(pub_bad, pub, jobs_of(pub_bad)),
              "cancel-in-progress: false")),
    ]


def _s30_cases():
    """S30 自检用例总装（五类负例 + 正例零误报）。"""
    return (
        _inject_cases()
        + _perm_cases()
        + _supply_cases()
        + _cache_cases()
        + _cancel_cases()
    )
