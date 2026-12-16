# SPDX-License-Identifier: Apache-2.0
"""GitHub 流水线结构审计·策略面判据：触发范围 / action 版本矩阵 / job 超时与
缓存参数 / ESP 镜像钉版 / 权限与失败显形。

判据（文本扫描，不做 YAML 解析——workflow 由本仓独占维护，形状稳定）：
- `uses:` 的第三方 action 必须落在 ACTION_MATRIX 登记的引用上——版本升级
  走显式提交改本表，与 rust-toolchain 钉版同一纪律；本地 action（`./`）不查。
- push 触发必须收窄到 branches/tags（全分支推送白烧 CI）；publish 必须吃 tag。
- 触发面的路径过滤（`paths`/`paths-ignore` 的解析、活性、跳过面、gate 反向）
  住 `workflow_filter.py`——批1106 按职责拆出，本文件只答引用/权限/缓存参数。
- 工具链显式钉版（with.toolchain）与缓存入口：workflow 只能用复合动作
  `./.github/actions/rust-cache`（直接引用 Swatinem/rust-cache 即红），调用方必须
  给 workspaces（缺参跨清单构建冷编/扫仓库根空转），CACHE_ALL_JOBS 另须
  all-crates: "true"。参数判据随入口单点迁移（批1115）。
- ESP 工具链消费者（`uses: ./.github/actions/esp-toolchain`）必须显式钉
  `runs-on: ubuntu-24.04`：IDF v5.2.2 的 Python 依赖面固定在 ≤3.12，ubuntu-latest
  已漂到 3.14（2026-12-02 真红，先漏了 integration.matrix，靠护栏才抓到）。
- 每个 workflow 必须有顶层 `permissions:`（最小权限显式化）：含
  `contents: read`，不得 `write-all`；job 级额外授权另写，不在本门范围。
- 任何 `continue-on-error` 非 false 即红：失败必须显形，不能把红掩成绿
  （漂红巡检与门禁都靠退出码，掩码等于把治理面掏空）。

批947 从 workflow_rules.py 按职责拆出（步表对表判据与调度留原文件）：
行数门（400 管理档只降不升）要求规则核保持小文件。
"""

import re

from workflow_common import (
    has_key,
    jobs_of,
    live_needle,
    step_block,
    top_block,
    trigger_block,
)
from workflow_catalog import (
    ACTION_MATRIX,
    CACHE_ACTION,
    CACHE_ALL_JOBS,
    ESP_ACTION,
    ESP_IMAGE,
    TOOLCHAIN,
)

USES = re.compile(r"^\s*-?\s*uses:\s*(\S+)")
STEP_USES = re.compile(r"^\s*-\s*uses:\s*(\S+)")
CONTINUE_ON_ERROR = re.compile(r"^\s*continue-on-error:\s*(.*)$")

def step_problems(rel, jobs):
    """工具链钉版与缓存入口：缺参即红（新结构政策）。

    缓存面（批1115）：唯一入口是复合动作 CACHE_ACTION，workflow 直接引用
    `Swatinem/rust-cache` 即红——每个调用方各抄一份参数时，漏一个（如 target
    落点 extra-dirs）就静默空转，且新加的腿不会有人提醒（批1114 实证 12 处全漏）。
    参数判据随迁移改到动作输入（`workspaces` / `all-crates`），与旧面同口径。
    """
    bad = []
    for name, block in jobs:
        for i, line in enumerate(block):
            m = STEP_USES.match(line)
            if not m:
                continue
            ref = m.group(1)
            if ref.startswith("dtolnay/rust-toolchain") and not has_key(
                step_block(block, i), "toolchain", TOOLCHAIN
            ):
                bad.append(f"{rel} job {name} 工具链未显式钉 {TOOLCHAIN}（with.toolchain 缺失或漂移）")
            if ref.startswith("Swatinem/rust-cache"):
                bad.append(
                    f"{rel} job {name} 直接引用 {ref}（唯一入口是 {CACHE_ACTION}："
                    "机制单点，漏参数不会有门变红）"
                )
            if ref != CACHE_ACTION:
                continue
            sb = step_block(block, i)
            if not has_key(sb, "workspaces"):
                bad.append(f"{rel} job {name} rust-cache 缺 workspaces（扫仓库根=空转）")
            if name in CACHE_ALL_JOBS and not has_key(sb, "all-crates", "true"):
                bad.append(f"{rel} job {name} 跨清单构建缺 all-crates: \"true\"")
    return bad


def esp_image_problems(text, rel):
    """ESP 工具链消费者必须钉受支持镜像（批574）。

    只认活行（注释掉的 `uses` 不算消费）；缺 runs-on 或值不是 ESP_IMAGE 都红
    （fail-closed）：`${{ matrix.os }}` 之类间接写法无法在文本扫描里证明落在受
    支持镜像，按漂移处理。
    """
    bad = []
    for name, block in jobs_of(text):
        if not live_needle(block, ESP_ACTION):
            continue
        runs = [l for l in block
                if re.match(r"^\s{4}runs-on:", l) and not l.lstrip().startswith("#")]
        if not runs:
            bad.append(f"{rel} job {name} 用 esp-toolchain 但缺 runs-on（镜像不可判）")
            continue
        value = runs[0].split(":", 1)[1].strip().strip('"').strip("'")
        if value != ESP_IMAGE:
            bad.append(
                f"{rel} job {name} 用 esp-toolchain 但 runs-on: {value}"
                f"（须钉 {ESP_IMAGE}；ubuntu-latest 已漂到 Python 3.14，"
                "IDF v5.2.2 构建会红在 esp-idf-sys）"
            )
    return bad


def uses_problems(text, where):
    """逐行核对 action 引用（本地 action 跳过）。"""
    bad = []
    for i, line in enumerate(text.splitlines(), 1):
        m = USES.match(line)
        if not m or m.group(1).startswith(("./", "docker://")):
            continue
        ref = m.group(1)
        if "@" not in ref:
            bad.append(f"{where}:{i} action 未钉版本: {ref}")
            continue
        name, ver = ref.rsplit("@", 1)
        allowed = ACTION_MATRIX.get(name)
        if allowed is None:
            bad.append(f"{where}:{i} action 未在矩阵登记: {ref}")
        elif ver not in allowed:
            bad.append(f"{where}:{i} action 版本漂移: {ref}（允许 {'/'.join(sorted(allowed))}）")
    return bad


def trigger_problems(text, rel):
    """触发面：必须有 on:；push 必须收窄到 branches/tags；publish 必须吃 tag。"""
    bad = []
    if not re.search(r"^on:\s*$", text, re.M):
        bad.append(f"{rel} 缺顶层 on: 触发面")
        return bad
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.rstrip() != "  push:":
            continue
        block = trigger_block(lines, i)
        if not any(re.match(r"^\s+(branches|tags):", b) for b in block):
            bad.append(f"{rel} push 触发缺 branches/tags 范围（全分支推送会白烧 CI）")
        if rel.name == "publish.yml" and not any(
            re.match(r"^\s+tags:", b) for b in block
        ):
            bad.append(f"{rel} 发布面必须由 tag 触发（push.tags 缺失）")
    return bad


def dispatch_problems(text, rel):
    """每条流水线必须可手动 dispatch（批1109）：抢修与复验的唯一人工入口。

    `ci-status` 的取消恢复面（"对下面点名的流水线手动 dispatch"）与人工补拍都依赖
    它；删掉不会有任何门变红，只会让恢复指引少一条腿——或让整条流水线只能等下一次
    触碰其路径。
    """
    block = top_block(text.splitlines(), "on")
    if not block:
        return [f"{rel} 缺顶层 on: 触发面"]
    if live_needle(block, "workflow_dispatch:"):
        return []
    return [
        f"{rel} 缺 workflow_dispatch（门禁腿必须可手动 dispatch："
        "ci-status 的取消恢复面与人工补拍都靠它）"
    ]


def policy_problems(text, rel):
    """权限与失败显形：最小权限面 + 不得掩码失败 + 子模块检出须走重试动作。"""
    bad = []
    for i, line in enumerate(text.splitlines(), 1):
        if re.match(r"^\s*submodules:\s*recursive\s*$", line):
            bad.append(
                f"{rel}:{i} submodules: recursive（外部可达性无重试：一次超时整腿即死）"
                "——改用 `submodules: false` + `- uses: ./.github/actions/submodules`（批1094/1095）"
            )
        m = CONTINUE_ON_ERROR.match(line)
        if not m:
            continue
        value = m.group(1).strip().strip('"').strip("'").lower()
        if value != "false":
            bad.append(
                f"{rel}:{i} continue-on-error 掩盖失败（{m.group(1).strip() or '空值'}）——红必须显形"
            )
    if not re.search(r"^permissions:\s*$", text, re.M):
        bad.append(f"{rel} 缺顶层 permissions（最小权限面必须显式）")
        return bad
    joined = "\n".join(top_block(text.splitlines(), "permissions"))
    if "write-all" in joined:
        bad.append(f"{rel} permissions 不得 write-all（按需最小授权）")
    if not re.search(r"^\s+contents:\s*read\s*$", joined, re.M):
        bad.append(f"{rel} permissions 缺 contents: read（checkout 最小面）")
    return bad
