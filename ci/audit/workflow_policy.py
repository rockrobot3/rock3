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

import pathlib
import re
import sys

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

FILTER_KEYS = ("paths", "paths-ignore")
FILTER_FLOW = re.compile(r"^\s*(paths|paths-ignore):\s*\[(.*)\]\s*(?:#.*)?$")
FILTER_BLOCK = re.compile(r"^\s*(paths|paths-ignore):\s*$")
FILTER_ITEM = re.compile(r"^\s*-\s+(.+?)\s*$")

# 纯文档跳过面（批1102 收成策略表）：文件 → 要求跳过纯文档的触发面。
# publish 的 push 面也收进来：main 推送只发 edge，镜像内容只由代码/脚本决定，
# 纯文档重发同字节镜像没有验证价值；tag 推送不评估 paths（GitHub 语义），发版不受影响。
DOC_SKIP = {
    "integration.yml": ("push", "pull_request"),
    "platforms.yml": ("push", "pull_request"),
    "hosts.yml": ("push", "pull_request"),
    "publish.yml": ("push",),
}


def _unquote(raw):
    return raw.strip().strip("\"'")


def _flow_items(body):
    return [_unquote(x) for x in body.split(",") if x.strip()]


def filter_rows(text):
    """[(行号, 键, 模式)]——`paths:` / `paths-ignore:` 的模式（去引号）。

    两种写法都认：块列表（`key:` 换行 `- pat`）与行内流式（`key: ["a", "b"]`）。
    只认块列表曾让本判据在真仓全瞎——hosts/platforms/integration 的 paths-ignore
    都是流式（2026-12-16 失效注入实测：把 `**.md` 改成 `**.mdd` 仍全绿）。
    `tags:`/`branches:` 不在本判据面（它们不是路径）。
    """
    rows, cur = [], None
    for i, line in enumerate(text.splitlines(), 1):
        flow = FILTER_FLOW.match(line)
        if flow:
            rows.extend((i, flow.group(1), p) for p in _flow_items(flow.group(2)))
            cur = None
            continue
        block = FILTER_BLOCK.match(line)
        if block:
            cur = block.group(1)
            continue
        if cur:
            item = FILTER_ITEM.match(line)
            if item:
                rows.append((i, cur, _unquote(item.group(1))))
            elif line.strip() and not line.lstrip().startswith("#"):
                cur = None
    return rows


def glob_rx(pat):
    """git pathspec 近似：`**` 跨目录、`*` 不跨。"""
    rx = re.escape(pat).replace(r"\*\*/", "(.+/)?")
    return re.compile(rx.replace(r"\*\*", ".*").replace(r"\*", "[^/]*"))


def filter_hits(rows, files, subs, rel):
    """死滤器点名（批1099）：模式既不匹配任何追踪文件，也不等于子仓 gitlink 路径。

    为什么需要：结构迁移（拆叶仓）会静默废掉按旧路径写的滤器——`paths` 指向已
    搬走的目录、`paths-ignore` 拼错一个字母，都不会有任何门变红，只会让该跑的
    腿不跑（假绿）或让纯文档推送白跑（浪费）。gitlink 单独认：子仓在伞仓索引里
    只是一行 160000，`iter_files` 不会列出它，但 GitHub 的滤器**认它**。
    """
    out, cache = [], {}
    for line, kind, pat in rows:
        if pat in subs:
            continue
        m = cache.setdefault(pat, glob_rx(pat))
        if not any(m.fullmatch(f) for f in files):
            out.append(
                f"{rel}:{line} {kind} `{pat}` 不匹配任何追踪文件或子仓 gitlink"
                "（死滤器：迁移后失效或拼错——该跑的不跑=假绿，或纯文档白跑）"
            )
    return out


def filter_problems(root, wf_dir):
    """全 workflow 的 paths / paths-ignore 逐项活性（真仓入口）。

    非 git 根（自检夹具）没有索引可对，活性无从判——跳过而不是按空面报错：
    本判据的证据源就是"追踪文件集"，夹具里不存在这个面。真仓/流水线里 `.git`
    恒在（checkout 产物），枚举失败仍由 `iter_files` 抛出，不在此吞掉。
    """
    if not (root / ".git").exists():
        return []
    from workspace_files import iter_files

    files = iter_files(root)
    gm = root / ".gitmodules"
    subs = set()
    if gm.is_file():
        subs = {
            m.group(1).strip()
            for m in re.finditer(r"^\s*path\s*=\s*(.+)$", gm.read_text(encoding="utf-8"), re.M)
        }
    bad = []
    for p in sorted(wf_dir.glob("*.yml")):
        bad.extend(filter_hits(filter_rows(p.read_text(encoding="utf-8")), files, subs, p.name))
    return bad


def trigger_lines(text, trigger):
    """`on.<trigger>:` 块的正文行（块止于下一个缩进 <4 的键）。"""
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if re.match(rf"^  {trigger}:\s*$", line):
            start = i
            continue
        if start is None:
            continue
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and len(line) - len(line.lstrip()) < 4:
            return lines[start + 1:i]
    return lines[start + 1:] if start is not None else []


def trigger_paths(text, trigger):
    """该触发面的 `paths:` 模式集（块列表与流式两种写法都认）。"""
    block = "\n".join(trigger_lines(text, trigger))
    return [pat for _, key, pat in filter_rows(block) if key == "paths"]


def touch_exit(wf, trigger, files):
    """0 = 触达/不可判（fail-closed：宁可要一条 run）；1 = 确定不触达。

    与 `ci-status` 的 `rr3_touch_wf` 同一判据，本函数是唯一实现（批1100）：
    shell 侧曾自写第二份解析，只认 4 空格块列表——工作流改写流式后它会
    静默判"无过滤"（永远要求 run，噪音）；反过来若判据写反就是假绿。
    """
    try:
        pats = trigger_paths(pathlib.Path(wf).read_text(encoding="utf-8"), trigger)
    except OSError:
        return 0
    if not pats:
        return 0
    return 0 if any(glob_rx(p).fullmatch(f) for f in files for p in pats) else 1


def filter_cases():
    """自检（批1099）：命中文件 / 等于 gitlink / `**` 跨目录 / 零命中必红 / 流式写法。"""
    files = ["rock3-base/os/buildroot/board/a", "rock3-docs/README.md", "README.md"]
    subs = {"rock3-base", "rock3-docs"}
    ok_row = [(1, "paths", "rock3-base/os/buildroot/**"), (2, "paths-ignore", "rock3-docs")]
    miss = [(3, "paths", "rock3-bse/**")]
    flow = filter_rows('    paths-ignore: ["rock3-docs", "**.md"]\n')
    flow_dead = filter_rows('  push:\n    paths: ["rock3-bse/**"]\n')
    sample = ('on:\n  push:\n    paths: ["rock3-base/**"]\n  pull_request:\n'
              '    paths:\n      - "rock3-docs/**"\n  workflow_dispatch:\n')
    return [
        ("路径滤器活性：文件与 gitlink 均放行", not filter_hits(ok_row, files, subs, "w")),
        ("路径滤器活性：** 跨目录命中", not filter_hits([(1, "paths", "**.md")], files, subs, "w")),
        ("路径滤器活性：零命中必红",
         any("死滤器" in b for b in filter_hits(miss, files, subs, "w"))),
        ("路径滤器活性：gitlink 行算活",
         not filter_hits([(1, "paths", "rock3-base")], files, subs, "w")),
        ("路径滤器活性：流式列表也认", len(flow) == 2 and not filter_hits(flow, files, subs, "w")),
        ("路径滤器活性：流式零命中必红",
         any("死滤器" in b for b in filter_hits(flow_dead, files, subs, "w"))),
        ("路径滤器活性：触发面各取各的",
         trigger_paths(sample, "push") == ["rock3-base/**"]
         and trigger_paths(sample, "pull_request") == ["rock3-docs/**"]),
    ]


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
    """每拍腿的 push/PR 必须跳过纯文档（文档门在 gate）；覆盖面见 DOC_SKIP。

    hosts 批518 从 platforms 拆出时漏进本表（批524）：拆分只搬了 job，没搬"纯文档
    不拉起宿主腿"这条约束——删掉它的 paths-ignore 不会有任何判据报警，只会让每次
    文档提交白等一轮 macOS 执行位。

    批1097 补**子模块 gitlink 那一行**：文档自 2026-12 起住 `rock3-docs` 叶仓，
    伞仓只看得见 `rock3-docs` 这一行 gitlink——`rock3-docs/**` 匹配不到它，
    纯文档推送照样拉起 19 分钟的芯片腿（2026-12-16 实证：计划册落册头跑了五线）。

    批1102 把名单收成 `DOC_SKIP` 并纳入 publish 的 push 面（tag 面不评估 paths）。
    """
    if rel.name not in DOC_SKIP:
        return []
    lines = text.splitlines()
    need = [
        ("paths-ignore", "paths-ignore"),
        ("rock3-docs/**", "rock3-docs/**"),
        ('"rock3-docs"', '"rock3-docs"（子模块 gitlink：文档改动在伞仓只表现为这一行）'),
        ("**.md", "**.md"),
    ]
    bad = []
    for trig in DOC_SKIP[rel.name]:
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


def main(argv):
    """CLI：`--touch <workflow.yml> <trigger>`，文件列表走 stdin（触达判据单点）。"""
    if len(argv) == 3 and argv[0] == "--touch":
        files = [line.strip() for line in sys.stdin if line.strip()]
        return touch_exit(argv[1], argv[2], files)
    print(
        "用法：workflow_policy.py --touch <workflow.yml> <push|pull_request>（文件列表走 stdin）",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
