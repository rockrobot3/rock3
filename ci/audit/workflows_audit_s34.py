# SPDX-License-Identifier: Apache-2.0
"""S34 文档复述对表自检：工具链 / ESP 镜像 / action 版本漂移必红，历史段不误伤。"""

import pathlib
import tempfile

from workflow_catalog import ACTION_TAGS, ESP_IMAGE, TOOLCHAIN
from workflow_docs import doc_ver_problems

BP_REL = "rock3-docs/docs-closed/process/dev/0.0.8/0.0.8 版本开发方案.md"
CW_REL = "rock3-docs/docs-closed/process/ci-workflows.md"


def _write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _s34_cases():
    """S34 扩面四例正反：工具链 / ESP 镜像 / action 版本 / 蓝图历史段。"""
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        cache_tag = ACTION_TAGS["actions/cache"]
        cases = []
        readme = _write(root, "ci/README.md", "第三方 `actions/cache@v4` 等\n")
        cases.append(
            ("S34 文档：action 版本复述漂移必红",
             any("action 版本复述 actions/cache@v4" in b
                 for b in doc_ver_problems(root)))
        )
        readme.write_text(f"第三方 `actions/cache@{cache_tag}` 等\n", encoding="utf-8")
        cases.append(("S34 文档：action 版本复述对齐零误报", not doc_ver_problems(root)))
        readme.unlink()
        cw = _write(root, CW_REL, "ESP 工具链消费者 runs-on: `ubuntu-22.04`\n")
        cases.append(
            ("S34 文档：ESP 镜像复述漂移必红",
             any("ESP 镜像复述 ubuntu-22.04" in b for b in doc_ver_problems(root)))
        )
        cw.write_text(f"ESP 工具链消费者 runs-on: `{ESP_IMAGE}`\n", encoding="utf-8")
        cases.append(("S34 文档：ESP 镜像复述对齐零误报", not doc_ver_problems(root)))
        cw.unlink()
        hist = f"历史 `actions/cache@v4`\n\n#### 0.12 CI 治理\n"
        ok_bp = (
            hist + f'钉版 `toolchain: "{TOOLCHAIN}"`、`ESP_IMAGE={ESP_IMAGE}`\n'
            "#### 0.13 芯片矩阵\n\n### 全册目录\n"
        )
        bp = _write(root, BP_REL, ok_bp)
        cases.append(("S34 文档：蓝图历史段旧版本不误报", not doc_ver_problems(root)))
        bp.write_text(ok_bp.replace(TOOLCHAIN, "9.9.9"), encoding="utf-8")
        cases.append(
            ("S34 文档：蓝图 §0.12 工具链漂移必红",
             any("工具链复述 9.9.9" in b for b in doc_ver_problems(root)))
        )
        bp.write_text(ok_bp.replace(f"ESP_IMAGE={ESP_IMAGE}", "ESP_IMAGE=ubuntu-22.04"),
                      encoding="utf-8")
        cases.append(
            ("S34 文档：蓝图 §0.12 ESP 镜像漂移必红",
             any("ESP 镜像复述 ubuntu-22.04" in b for b in doc_ver_problems(root)))
        )
        bp.unlink()
    return cases
