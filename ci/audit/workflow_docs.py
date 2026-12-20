# SPDX-License-Identifier: Apache-2.0
"""流水线结构审计·文档对表判据（S29-4 自 workflow_rules.py 按职责拆出；S34 扩面）。

判据：
- 工具链复述：`ci/README.md`、`ci-workflows.md` 与蓝图关键复述（§0.12–§0.14）里的
  `(with.)toolchain: "X"` 必须等于 `workflow_catalog.TOOLCHAIN`；
- ESP 镜像复述：ESP 工具链上下文里的 `ubuntu-XX.XX` 必须等于 `ESP_IMAGE`；
- action 版本复述：`name@vN` 必须等于 `ACTION_TAGS`（`ACTION_MATRIX` 同键的版本标签）；
- 作业表：每个 workflow 文件在 `process/ci-workflows.md` 的作业表有且仅有一行，
  第二列逐 job 与 `jobs_of` 机械取数一致（`×N` 仅作矩阵展开说明，不参与集合比对）；
  表里不得出现已不存在的 workflow 文件。
文档缺（闭源叶未检出）时返回空：没有可核的复述不是判据失效。蓝图只核 §0.12–§0.14
关键复述段，历史留痕段（如旧版本 action 记录）不参与对表。
"""

import re

from workflow_catalog import ACTION_TAGS, ESP_IMAGE, TOOLCHAIN
from workflow_common import jobs_of

DOC_TOOLCHAIN = re.compile(r'(?:with\.)?toolchain:\s*"([0-9][0-9.]*)"')
DOC_ACTION = re.compile(
    r"(?<![\w.-])([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?)@v(\d+)"
)
DOC_ESP_CTX = re.compile(r"ESP|esp-toolchain|IDF|工具链敏感腿")
DOC_UBUNTU = re.compile(r"ubuntu-\d\d\.\d\d(?!-arm)")
DOCS = (
    ("ci/README.md", None),
    ("rock3-docs/docs-closed/process/ci-workflows.md", None),
    (
        "rock3-docs/docs-closed/process/dev/0.0.8/0.0.8 版本开发方案.md",
        ("#### 0.12 ", "### 全册目录"),
    ),
)
ROW = re.compile(r"^\|\s*`([A-Za-z0-9_.-]+\.yml)`\s*\|\s*([^|]*)\|")
SCALE = re.compile(r"\s*[×x]\s*\d+\s*$")


def _doc_lines(doc, span):
    """文档行（保留原行号）；给了 span 只取该段（锚点缺则跳过，不误伤散文）。"""
    lines = doc.read_text(encoding="utf-8").splitlines()
    if span is None:
        return list(enumerate(lines, 1))
    head, tail = span
    start = next((i for i, l in enumerate(lines) if l.startswith(head)), None)
    if start is None:
        return []
    end = next(
        (i for i in range(start + 1, len(lines)) if lines[i].startswith(tail)),
        len(lines),
    )
    return [(i + 1, lines[i]) for i in range(start, end)]


def _action_aliases():
    """`ACTION_TAGS` 的全名/短名/去 `-action` 别名 → 全名（短名歧义不覆盖）。"""
    out = {}
    for full in ACTION_TAGS:
        out[full] = full
        seg = full.rsplit("/", 1)[-1]
        out.setdefault(seg, full)
        if seg.endswith("-action"):
            out.setdefault(seg[:-7], full)
    return out


def _doc_jobs(cell):
    """作业表第二列 → job 名集合（`build ×2` 只取 `build`）。"""
    out = []
    for token in cell.split("/"):
        name = SCALE.sub("", token.strip()).strip()
        if name:
            out.append(name)
    return out


def doc_ver_problems(root):
    """文档里的工具链/ESP 镜像/action 版本复述必须等于 catalog 常量（S34 扩面）。"""
    bad = []
    aliases = _action_aliases()
    for rel, span in DOCS:
        doc = root / rel
        if not doc.is_file():
            continue
        prev = ""
        for no, line in _doc_lines(doc, span):
            for m in DOC_TOOLCHAIN.finditer(line):
                if m.group(1) != TOOLCHAIN:
                    bad.append(
                        f"{rel}:{no} 工具链复述 {m.group(1)} ≠ 真值 {TOOLCHAIN}"
                        "（升版须同批对表：文档写错的版本会让读者照抄后门禁判红）"
                    )
            esp_ctx = DOC_ESP_CTX.search(line) or (
                "esp-toolchain" in prev and "|" not in line
            )
            if esp_ctx:
                for m in DOC_UBUNTU.finditer(line):
                    if m.group(0) != ESP_IMAGE:
                        bad.append(
                            f"{rel}:{no} ESP 镜像复述 {m.group(0)} ≠ 真值 {ESP_IMAGE}"
                            "（ESP 工具链消费者须钉受支持镜像，文档不得手抄旧值）"
                        )
            for m in DOC_ACTION.finditer(line):
                full = aliases.get(m.group(1))
                if full is None:
                    continue
                want = ACTION_TAGS[full]
                if f"v{m.group(2)}" != want:
                    bad.append(
                        f"{rel}:{no} action 版本复述 {m.group(0)} ≠ 真值 {want}"
                        f"（{full}；升级走显式改 workflow_catalog.ACTION_TAGS）"
                    )
            prev = line
    return bad


def doc_table_problems(root, wf_dir):
    r"""文档作业表 ↔ workflow 文件/逐 job 双向对表（S29-4 扩到 job 名机械取数）。

    文件级：每个 `*.yml` 须在作业表里有自己一行，表里每行 `*.yml` 必须真有文件。
    job 级：该行第二列逐项（去 `×N`）必须等于 workflow 内 `jobs_of` 的 job 名集合；
    漏 job / 多 job 都点名到行号。文档缺时返回空（CI 匿名检出略过闭源叶）。
    """
    doc = root.joinpath("rock3-docs", "docs-closed", "process", "ci-workflows.md")
    if not doc.is_file():
        return []
    text = doc.read_text(encoding="utf-8")
    files = sorted(p.name for p in wf_dir.glob("*.yml"))
    bad = []
    rows = {}
    for i, line in enumerate(text.splitlines(), 1):
        m = ROW.match(line)
        if not m:
            continue
        name = m.group(1)
        if name not in files:
            bad.append(
                f"process/ci-workflows.md:{i} 行 `{name}` 在 .github/workflows/ "
                "不存在（过期行：删行或补文件，别让文档指着空气）"
            )
            continue
        if name in rows:
            bad.append(
                f"process/ci-workflows.md:{i} 行 `{name}` 重复登记"
                "（同一 workflow 只许一行：重复行会掩盖过期 job 列表）"
            )
            continue
        rows[name] = (i, m.group(2))
    for name in files:
        if name not in rows:
            bad.append(
                f"{name} 未在 process/ci-workflows.md 的作业表登记"
                "（新 workflow 须同批入册：见该文件作业表行形）"
            )
            continue
        line_no, cell = rows[name]
        actual = {job for job, _ in jobs_of((wf_dir / name).read_text(encoding="utf-8"))}
        documented = set(_doc_jobs(cell))
        for job in sorted(actual - documented):
            bad.append(
                f"process/ci-workflows.md:{line_no} `{name}` 作业表漏 job {job}"
                "（作业表须与 workflow 机械取数一致）"
            )
        for job in sorted(documented - actual):
            bad.append(
                f"process/ci-workflows.md:{line_no} `{name}` 作业表多出 job {job}"
                "（workflow 里没有这个 job：删行或补文件）"
            )
    return bad
