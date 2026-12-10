#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""开放项登记 → status.md 生成段（ADR-0022 裁定 6.3 的"生成关系"落地）。

为什么需要：`openitems.toml` 是开放项的归因登记真值，`status.md` 的敞口表此前
全靠手工维护——两处各写一遍，漂移只是时间问题。本脚本把登记表渲染成一段**带
标记的**表格写进 status.md，并给出 `--check`：生成段与登记表不一致即红，人改
生成段也会红（生成面不得手改）。

边界（不做的事）：历史敞口行迁移不在本脚本职责内——ADR-0022 明写"现存敞口行
迁移不做本批（历史行不改写，新增行按本结构登记）"。生成段只承载登记表里的
条目；历史散行保持原样，两者不混装。

用法：
    openitems_render.py --write <openitems.toml> <status.md>   # 重写生成段
    openitems_render.py --check <openitems.toml> <status.md>   # 校验（不一致退 1）
    openitems_render.py --self-test                            # 夹具自检（不读仓）

退出码：0 一致/写入成功；1 不一致或结构坏（fail-closed）；2 用法错误。
"""

import argparse
import pathlib
import sys
import tomllib

BEGIN = "<!-- BEGIN openitems（本段由 ci/audit/openitems_render.py 生成，勿手改） -->"
END = "<!-- END openitems -->"
HEADER = (
    "| 条目 | 分类 | 工单号/触发条件 | 证据路径 | 状态 |\n"
    "|---|---|---|---|---|\n"
)


def cell(text):
    """表格单元：换行折成空格、竖线转义——否则一行会撑断整张表。"""
    return " ".join(str(text).split()).replace("|", "\\|")


def rows_of(doc):
    """登记表 → 行文本（按文件次序，不排序：登记次序即优先级次序）。"""
    rows = []
    for gap in doc.get("gap", []):
        rows.append(
            "| "
            + " | ".join(
                cell(gap.get(key, ""))
                for key in ("entry", "kind", "owner", "evidence", "status")
            )
            + " |"
        )
    return rows


def render(doc):
    """渲染整段（含首尾标记）。无条目时给一行明示，不放空表。"""
    rows = rows_of(doc) or ["| （登记表当前无条目） | - | - | - | - |"]
    return "\n".join([BEGIN, HEADER.rstrip("\n"), *rows, END])


def locate(text):
    """返回 (起, 止) 标记行索引；缺任一端回 None（fail-closed，由调用方点名）。"""
    lines = text.splitlines()
    try:
        return lines.index(BEGIN), lines.index(END)
    except ValueError:
        return None


def check(registry, status):
    """一致性判据：生成段必须逐字等于 render(registry)。返回问题清单。"""
    try:
        doc = tomllib.loads(registry.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return [f"{registry.name} 解析失败: {exc}"]
    text = status.read_text(encoding="utf-8")
    span = locate(text)
    if span is None:
        return [
            f"{status.name} 缺生成段标记（BEGIN/END openitems）——"
            "按 ADR-0022 6.3 的生成关系，登记表必须渲染进本文件"
        ]
    lines = text.splitlines()
    got = "\n".join(lines[span[0] : span[1] + 1])
    want = render(doc)
    if got != want:
        return [
            f"{status.name} 的 openitems 生成段与 {registry.name} 不一致"
            "（跑了 --write 吗？生成段不得手改）"
        ]
    return []


def write(registry, status):
    """重写生成段：标记缺失即报错（不猜位置、不追加到文件尾）。"""
    doc = tomllib.loads(registry.read_text(encoding="utf-8"))
    text = status.read_text(encoding="utf-8")
    span = locate(text)
    if span is None:
        print(f"{status.name} 缺生成段标记，先按 ADR-0022 6.3 放一对标记", file=sys.stderr)
        return 1
    lines = text.splitlines()
    merged = lines[: span[0]] + render(doc).splitlines() + lines[span[1] + 1 :]
    status.write_text("\n".join(merged) + "\n", encoding="utf-8")
    print(f"已重写 {status.name} 的 openitems 生成段（{len(doc.get('gap', []))} 条）")
    return 0


def self_test():
    """三例：渲染含条目、生成段漂移被抓、缺标记被抓。"""
    import tempfile

    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        base = pathlib.Path(tmp)
        reg = base / "openitems.toml"
        reg.write_text(
            'schema = 1\n[[gap]]\nentry = "示例|项"\nkind = "缺码"\n'
            'owner = "批1"\nevidence = "a.rs:1"\nstatus = "open"\n',
            encoding="utf-8",
        )
        doc = tomllib.loads(reg.read_text(encoding="utf-8"))
        got = render(doc)
        cases = [
            ("渲染含条目", "示例\\|项" in got and "| open |" in got),
            ("竖线转义", "示例|项" not in got),
        ]
        status = base / "status.md"
        status.write_text("# s\n" + got + "\n", encoding="utf-8")
        cases.append(("一致时无问题", check(reg, status) == []))
        status.write_text("# s\n" + got.replace("| open |", "| done |") + "\n", encoding="utf-8")
        cases.append(("漂移被抓", len(check(reg, status)) == 1))
        status.write_text("# s\n无标记\n", encoding="utf-8")
        cases.append(("缺标记被抓", len(check(reg, status)) == 1))
    for label, passed in cases:
        ok = ok and passed
        print(("PASS  " if passed else "FAIL  ") + f"openitems 自检：{label}")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("registry", nargs="?")
    ap.add_argument("status", nargs="?")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not (a.registry and a.status) or a.write == a.check:
        ap.error("需要 <openitems.toml> <status.md> 且 --write/--check 二选一")
    reg, status = pathlib.Path(a.registry), pathlib.Path(a.status)
    if a.write:
        return write(reg, status)
    bad = check(reg, status)
    for b in bad:
        print("FAIL  " + b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
