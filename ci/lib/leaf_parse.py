# SPDX-License-Identifier: Apache-2.0
"""叶子仓门禁公共解析面：TOML/JSON 可解析 + 必需件在位。

各叶的仓专有判据留在自己的判据文件里；本文件只收"每片叶子都要判"的两件事，
避免十一份骨架各抄一遍解析循环（批851 重复热点整改）。
"""
import json
import tomllib

SKIP_PARTS = {"target", "build", "__pycache__", "node_modules"}


def rr3_parse_tree(root):
    """全树 TOML/JSON 可解析；返回坏件清单（`相对路径: 错因`）。"""
    bad = []
    for path in sorted(root.rglob("*.toml")):
        if SKIP_PARTS & set(path.relative_to(root).parts):
            continue
        try:
            tomllib.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001 —— 门禁要指出任意解析错误
            bad.append(f"{path.relative_to(root)}: {exc}")
    for path in sorted(root.rglob("*.json")):
        if SKIP_PARTS & set(path.relative_to(root).parts):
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


def rr3_index_rows(
    root,
    index,
    table,
    required,
    kinds,
    modes,
    file_label,
    dup_label="条目",
):
    """索引名册五查（数据叶共用）：条目非空 / 逐行必需字段齐 / 名字不重复 /
    kind·mode 在词表内 / file 在仓内存在。返回 `(坏项清单, 名字集合)`。

    单点理由（批865）：rock3-hardware 与 rock3-profiles 两片结构叶的这段循环逐字
    相同（hardware 的六域外键是仓专有，留在自己门禁里）。`table` 是 TOML 表名
    （machine / profile），`file_label`/`dup_label` 是运维能读懂的字段语义名
    （事实表/组装单、机/装配单）——判据同源，措辞按叶给。
    """
    rows = index.get(table, [])
    bad = []
    if not rows:
        bad.append(f"index.toml 无 [[{table}]] 条目（名册打空即门禁失效）")
    seen = set()
    for row in rows:
        name = row.get("name")
        for key in required:
            if not row.get(key):
                bad.append(f"index.toml 条目缺 {key}: {row}")
        if name in seen:
            bad.append(f"index.toml 重复{dup_label}名: {name}")
        seen.add(name)
        if row.get("kind") and row["kind"] not in kinds:
            bad.append(f"{name}: kind={row['kind']!r} 不在 {sorted(kinds)}")
        if row.get("mode") and row["mode"] not in modes:
            bad.append(f"{name}: mode={row['mode']!r} 不在 {sorted(modes)}")
        if row.get("file") and not (root / row["file"]).is_file():
            bad.append(f"{name}: {file_label} {row['file']} 不存在")
    return bad, seen
