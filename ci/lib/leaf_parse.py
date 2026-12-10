# SPDX-License-Identifier: Apache-2.0
"""叶子仓门禁公共解析面：TOML/JSON 可解析 + 必需件在位。

各叶的仓专有判据留在自己的判据文件里；本文件只收"每片叶子都要判"的两件事，
避免十一份骨架各抄一遍解析循环（批851 重复热点整改）。
"""
import json
import pathlib
import tomllib

SKIP_PARTS = {"target", "build", "__pycache__", "node_modules"}


def rr3_parse_tree(root):
    """全树 TOML/JSON 可解析；返回坏件清单（`相对路径: 错因`）。"""
    bad = []
    for path in sorted(root.rglob("*.toml")):
        if SKIP_PARTS & set(path.parts):
            continue
        try:
            tomllib.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001 —— 门禁要指出任意解析错误
            bad.append(f"{path.relative_to(root)}: {exc}")
    for path in sorted(root.rglob("*.json")):
        if SKIP_PARTS & set(path.parts):
            continue
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            bad.append(f"{path.relative_to(root)}: {exc}")
    return bad


def rr3_required(root, rels):
    """必需件在位且非空；返回缺件清单。"""
    return [
        f"缺少或为空: {rel}"
        for rel in rels
        if not (root / rel).is_file() or (root / rel).stat().st_size == 0
    ]


def rr3_report(bad):
    """坏项逐条缩进打印并以退出码 1 收尾（空表直接返回）。"""
    if bad:
        print("\n".join(f"  {item}" for item in bad))
        raise SystemExit(1)
