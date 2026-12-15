# SPDX-License-Identifier: Apache-2.0
"""GitHub 流水线结构审计·策略面判据：触发范围 / action 版本矩阵 / job 超时与
缓存参数 / ESP 镜像钉版 / 权限与失败显形。

判据（文本扫描，不做 YAML 解析——workflow 由本仓独占维护，形状稳定）：
- `uses:` 的第三方 action 必须落在 ACTION_MATRIX 登记的引用上——版本升级
  走显式提交改本表，与 rust-toolchain 钉版同一纪律；本地 action（`./`）不查。
- push 触发必须收窄到 branches/tags（全分支推送白烧 CI）；publish 必须吃 tag。
- integration/platforms/hosts 的 push/PR 必须跳过纯文档（文档门在 gate）。
- 工具链显式钉版（with.toolchain）与 rust-cache 的 workspaces /
  cache-all-crates 参数：缺参即红（跨清单构建冷编/扫仓库根空转）。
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
    CACHE_ALL_JOBS,
    ESP_ACTION,
    ESP_IMAGE,
    TOOLCHAIN,
)

USES = re.compile(r"^\s*-?\s*uses:\s*(\S+)")
STEP_USES = re.compile(r"^\s*-\s*uses:\s*(\S+)")
CONTINUE_ON_ERROR = re.compile(r"^\s*continue-on-error:\s*(.*)$")


def step_problems(rel, jobs):
    """工具链钉版与缓存参数：缺参即红（新结构政策）。"""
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
                sb = step_block(block, i)
                if not has_key(sb, "workspaces"):
                    bad.append(f"{rel} job {name} rust-cache 缺 workspaces（扫仓库根=空转）")
                if name in CACHE_ALL_JOBS and not has_key(sb, "cache-all-crates", "true"):
                    bad.append(f"{rel} job {name} 跨清单构建缺 cache-all-crates: \"true\"")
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


def skip_doc_problems(text, rel):
    """integration/platforms/hosts 的 push/PR 必须跳过纯文档（文档门在 gate）。

    hosts 批518 从 platforms 拆出时漏进本表（批524）：拆分只搬了 job，没搬"纯文档
    不拉起宿主腿"这条约束——删掉它的 paths-ignore 不会有任何判据报警，只会让每次
    文档提交白等一轮 macOS 执行位。

    批1097 补**子模块 gitlink 那一行**：文档自 2026-12 起住 `rock3-docs` 叶仓，
    伞仓只看得见 `rock3-docs` 这一行 gitlink——`rock3-docs/**` 匹配不到它，
    纯文档推送照样拉起 19 分钟的芯片腿（2026-12-16 实证：计划册落册头跑了五线）。
    """
    if rel.name not in ("integration.yml", "platforms.yml", "hosts.yml"):
        return []
    lines = text.splitlines()
    need = [
        ("paths-ignore", "paths-ignore"),
        ("rock3-docs/**", "rock3-docs/**"),
        ('"rock3-docs"', '"rock3-docs"（子模块 gitlink：文档改动在伞仓只表现为这一行）'),
        ("**.md", "**.md"),
    ]
    bad = []
    for trig in ("push", "pull_request"):
        idx = next((i for i, l in enumerate(lines) if l.rstrip() == f"  {trig}:"), None)
        if idx is None:
            bad.append(f"{rel} 缺 {trig} 触发")
            continue
        block = trigger_block(lines, idx)
        missing = [label for needle, label in need if not live_needle(block, needle)]
        if missing:
            bad.append(f"{rel} {trig} 触发缺 {', '.join(missing)}（纯文档应跳过）")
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
