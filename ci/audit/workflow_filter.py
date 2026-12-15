# SPDX-License-Identifier: Apache-2.0
"""GitHub 流水线结构审计·过滤面判据：路径模式的解析、活性与触达，以及"谁该跳过
纯文档"的策略表。

为什么单独成篇（批1106 自 `workflow_policy.py` 按职责拆出）：那边到 405 行撞
⑯ 的 400 管理档。两类判据本就不同——`workflow_policy` 答"引用/权限/缓存参数
合不合规"（策略面），本篇答"路径模式还指不指得着东西、这条推送该不该跳过"
（过滤面机制）。拆开后两边都在管理档内，且 `ci-status` 只依赖本篇的 `--touch`
入口，不必把整份策略面拖进巡检进程。

判据：
- **活性**（批1099）：`paths`/`paths-ignore` 每一项必须命中至少一个追踪文件或
  子仓 gitlink，零命中点名"死滤器"——拆叶仓会把按旧路径写的滤器静默废掉。
- **形态**：块列表（`key:` 换行 `- pat`）与行内流式（`key: ["a", "b"]`）都认。
  只认块列表曾让本判据在真仓全瞎（2026-12-16 失效注入：`**.md`→`**.mdd` 仍全绿）。
- **触达**（批1100）：`ci-status` 的 buildroot 缺口判定按 `--touch <wf> <trigger>`
  单点问本篇，shell 侧不再自写第二份解析（那边只认 4 空格块列表）。
- **跳过面**（批1097/1102）：列进 `DOC_SKIP` 的文件必须在指定触发面跳过
  `rock3-docs/**`、裸 gitlink `"rock3-docs"` 与 `**.md`（文档门在 gate）。
- **gate 反向**（批1106）：gate.yml 一出现 `paths`/`paths-ignore` 即红——跳过面在
  别的流水线是省时，在 gate 是文档门 ⑤ 与规约门静默失守。

用法：`workflow_filter.py --touch <workflow.yml> <push|pull_request>`（文件列表走
stdin；0=触达/不可判，1=确定不触达）。
"""

import pathlib
import re
import sys

from workflow_common import live_needle, trigger_block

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
    """[(行号, 键, 模式)]——`paths:` / `paths-ignore:` 的模式（去引号）。"""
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

    gitlink 单独认：子仓在伞仓索引里只是一行 160000，`iter_files` 不会列出它，
    但 GitHub 的滤器**认它**。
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


def gate_full_problems(text, rel):
    """gate 不得路径过滤（批1106）：规约门 + 文档门 ⑤ 必须每次推送全量跑。

    跳过面在别的流水线是"省时"，在 gate 是"失守"——纯文档推送被 gate 跳过，
    文档门（非空/断链/导航/散落）就没人跑，而改一行 `paths-ignore` 不会让任何门
    变红（批1097/1099 的同族：过滤面缺判据就静默）。
    """
    if rel.name != "gate.yml":
        return []
    lines = text.splitlines()
    bad = []
    for trig in ("push", "pull_request"):
        idx = next((i for i, l in enumerate(lines) if l.rstrip() == f"  {trig}:"), None)
        if idx is None:
            continue
        block = trigger_block(lines, idx)
        for key in FILTER_KEYS:
            if live_needle(block, f"{key}:"):
                bad.append(
                    f"{rel} {trig} 触发不得设 {key}（gate 必须全量：路径过滤会让纯文档"
                    "推送跳过文档门 ⑤ 与规约门，静默失守）"
                )
    return bad


def skip_doc_problems(text, rel):
    """每拍腿的 push/PR 必须跳过纯文档（文档门在 gate）；覆盖面见 `DOC_SKIP`。

    hosts 批518 从 platforms 拆出时漏进本表（批524）：拆分只搬了 job，没搬"纯文档
    不拉起宿主腿"这条约束——删掉它的 paths-ignore 不会有任何判据报警。

    批1097 补**子模块 gitlink 那一行**：文档自 2026-12 起住 `rock3-docs` 叶仓，
    伞仓只看得见 `rock3-docs` 这一行 gitlink，纯文档推送照样拉起 19 分钟的芯片腿。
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


def self_path_problems(text, rel):
    """路径白名单触发的 workflow 必须把自己列进 `push.paths`（批1107）。

    改 workflow 定义本身不会触达它的业务路径——不列自身，改坏的判据要等下一次
    别的改动才验证；"改了定义没人跑"是本类流水线最该防的假绿（无 paths 的流水线
    每次推送都跑，不在此列）。
    """
    pats = trigger_paths(text, "push")
    if not pats:
        return []
    own = f".github/workflows/{rel.name}"
    if own in pats:
        return []
    return [
        f"{rel} push.paths 未含自身 {own}"
        "（改本文件不会触发本线：定义改坏了要等别的改动才验证）"
    ]


def filter_cases():
    """自检（批1099/1100）：活性四例 + 流式两例 + 触发面各取各的一例。"""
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


def main(argv):
    """CLI：`--touch <workflow.yml> <trigger>`，文件列表走 stdin（触达判据单点）。"""
    if len(argv) == 3 and argv[0] == "--touch":
        files = [line.strip() for line in sys.stdin if line.strip()]
        return touch_exit(argv[1], argv[2], files)
    print(
        "用法：workflow_filter.py --touch <workflow.yml> <push|pull_request>（文件列表走 stdin）",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
