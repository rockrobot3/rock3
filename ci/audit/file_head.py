#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""文件头规范门（批1090，check.sh ⑨-ad）：每个源文件都要有 SPDX 与用途说明。

判据（Linux 社区规范的最小可执行面）：`.rs` / `.py` / `.sh` 的
- 头部 5 行内须有 `SPDX-License-Identifier`（许可证标识，机器可读）；
- 头部 12 行内须有一行**用途说明**（`//` `#` `//!` 注释或 Python 模块文档串）。

SPDX 行与 shebang 不算用途说明：`#!/usr/bin/env python3` 只说明怎么跑，不说明
这文件干什么；而"为什么存在、边界在哪"正是社区规范里文件头要回答的东西。

为什么需要：这条规范此前只是人工约定——全仓实测 1019 个源文件都有 SPDX、只有
一个文件缺用途说明（`rr-ota/src/sign/tests.rs`），但**没有任何门**：新文件漏头
不会被任何一步抓住。本批补上那一个头，并立门防回潮。

用法：file_head.py [--self-test]
"""

import sys
from pathlib import Path

from workspace_files import iter_files

SPDX_LINES = 5
HEAD_LINES = 12
SPECS = ("*.rs", "*.py", "*.sh")


def head_problems(text):
    """文件头两判：SPDX 在场、用途说明在场（逐条原因，供点名）。"""
    lines = text.splitlines()[:HEAD_LINES]
    out = []
    if not any("SPDX-License-Identifier" in l for l in lines[:SPDX_LINES]):
        out.append(f"头部 {SPDX_LINES} 行内缺 SPDX-License-Identifier")
    purpose = any(
        l.lstrip().startswith(("//", "#", '"""'))
        and "SPDX-License-Identifier" not in l
        and not l.lstrip().startswith("#!")
        for l in lines
    )
    if not purpose:
        out.append(f"头部 {HEAD_LINES} 行内缺用途说明（// | # | //! | 模块文档串）")
    return out


def scan_root(root):
    """返回 (源文件份数, [(相对路径, 原因)])。"""
    files = iter_files(root, SPECS)
    hits = []
    for rel in files:
        try:
            text = (Path(root) / rel).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        hits.extend((rel, why) for why in head_problems(text))
    return len(files), hits


def self_test():
    """七例：规范头放行 / 缺 SPDX / 缺用途 / py 文档串 / 仅 shebang / sh 两例。"""
    cases = [
        ("规范头放行", "// SPDX-License-Identifier: Apache-2.0\n//! 用途\n", 0),
        ("缺 SPDX 必红", "//! 用途\n", 1),
        ("缺用途说明必红", "// SPDX-License-Identifier: Apache-2.0\nfn f() {}\n", 1),
        (
            "py 模块文档串放行",
            '#!/usr/bin/env python3\n# SPDX-License-Identifier: Apache-2.0\n"""用途"""\n',
            0,
        ),
        (
            "仅 shebang 不算用途",
            "#!/usr/bin/env python3\n# SPDX-License-Identifier: Apache-2.0\nx = 1\n",
            1,
        ),
        (
            "sh 规范头放行",
            "#!/usr/bin/env bash\n# SPDX-License-Identifier: Apache-2.0\n# 用途\n",
            0,
        ),
        (
            "sh 仅 SPDX 必红",
            "#!/usr/bin/env bash\n# SPDX-License-Identifier: Apache-2.0\necho hi\n",
            1,
        ),
    ]
    from gate_entry import run_scan_cases

    return run_scan_cases(head_problems, cases, "⑨-ad")


def main():
    from gate_entry import audit_cli

    return audit_cli(
        scan_root,
        self_test,
        "FAIL  ⑨-ad 扫面打空（未枚举到任何 .rs/.py/.sh，门禁失效）",
        lambda h: f"FAIL  ⑨-ad 文件头 {h[0]}（{h[1]}）",
        lambda n: f"PASS  ⑨-ad 文件头规范 0（{n} 个源文件：SPDX 标识 + 用途说明俱全）",
    )


if __name__ == "__main__":
    sys.exit(main())
