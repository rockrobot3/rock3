# SPDX-License-Identifier: Apache-2.0
"""流水线结构审计·文档对表判据（S29-4 自 workflow_rules.py 按职责拆出）。

判据：
- 工具链复述：`ci/README.md`、`ci-workflows.md` 与蓝图关键复述里的
  `(with.)toolchain: "X"` 必须等于 `workflow_catalog.TOOLCHAIN`；
- 作业表：每个 workflow 文件在 `process/ci-workflows.md` 的作业表有且仅有一行，
  第二列逐 job 与 `jobs_of` 机械取数一致（`×N` 仅作矩阵展开说明，不参与集合比对）；
  表里不得出现已不存在的 workflow 文件。
文档缺（闭源叶未检出）时返回空：没有可核的复述不是判据失效。
"""

import re

from workflow_catalog import TOOLCHAIN
from workflow_common import jobs_of

DOC_TOOLCHAIN = re.compile(r'(?:with\.)?toolchain:\s*"([0-9][0-9.]*)"')
DOCS = (
    "ci/README.md",
    "rock3-docs/docs-closed/process/ci-workflows.md",
    "rock3-docs/docs-closed/process/dev/0.0.8/0.0.8 版本开发方案.md",
)
ROW = re.compile(r"^\|\s*`([A-Za-z0-9_.-]+\.yml)`\s*\|\s*([^|]*)\|")
SCALE = re.compile(r"\s*[×x]\s*\d+\s*$")


def _doc_jobs(cell):
    """作业表第二列 → job 名集合（`build ×2` 只取 `build`）。"""
    out = []
    for token in cell.split("/"):
        name = SCALE.sub("", token.strip()).strip()
        if name:
            out.append(name)
    return out


def doc_ver_problems(root):
    """文档里的工具链复述必须等于 TOOLCHAIN（S29-4 扩面到 ci-workflows 与蓝图）。"""
    bad = []
    for rel in DOCS:
        doc = root / rel
        if not doc.is_file():
            continue
        for i, line in enumerate(doc.read_text(encoding="utf-8").splitlines(), 1):
            m = DOC_TOOLCHAIN.search(line)
            if m and m.group(1) != TOOLCHAIN:
                bad.append(
                    f"{rel}:{i} 工具链复述 {m.group(1)} ≠ 真值 {TOOLCHAIN}"
                    "（升版须同批对表：文档写错的版本会让读者照抄后门禁判红）"
                )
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
        rows.setdefault(name, (i, m.group(2)))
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
