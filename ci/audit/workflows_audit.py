#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""流水线结构审计 CLI（规则核在 workflow_rules.py，自检在 workflows_audit_selftest.py）。"""

import argparse
import pathlib
import sys

from workflow_rules import audit


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        from workflows_audit_selftest import self_test

        return self_test()
    bad = audit(pathlib.Path(a.root))
    if not pathlib.Path(a.root).joinpath(
        "rock3-docs", "docs-closed", "process", "ci-workflows.md"
    ).is_file():
        print("SKIP  文档作业表对表：rock3-docs/docs-closed 未检出（闭源叶在 CI 检出时略过）")
    if not pathlib.Path(a.root).joinpath("rock3-hardware", "soc").is_dir():
        print("SKIP  芯片覆盖账：rock3-hardware/soc 未检出（对表只在伞仓执行）")
    for b in bad:
        print("FAIL  " + b)
    if bad:
        print(f"FAIL  流水线结构缺口 {len(bad)} 处（修法见 ci/README.md）")
        return 1
    print(
        "PASS  流水线结构审计通过（并发组 / job 超时 / action 版本矩阵 / 权限与失败显形 / "
        "路径滤器活性 / 纯文档跳过面与 gate 全量 / 白名单含自身 / 手动 dispatch 可复验 / "
        "五芯片覆盖 / 发布面完整性 / 制品托管 / 入口与命令钉住 / 文档作业表对表 / "
        "芯片表覆盖账）"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
