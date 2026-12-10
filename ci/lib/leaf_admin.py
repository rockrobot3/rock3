# SPDX-License-Identifier: Apache-2.0
"""管理仓叶名册判据（modules / docs 两片共用，批855 自两份叶门禁抽出）。

两片管理仓的清单形状同源（ADR-0032 裁定 6 / ADR-0034 裁定 6）：`[repo].kind = "manager"`
+ `[leaf.<key>]` 逐叶登记 name/path/url，挂载点与集中门禁脚本必须在位。本文件只收
"两片逐字相同"的四查；可见性、闭源缺席、公开面链接与泄漏扫描是 docs 专有判据，
留在它自己的门禁里——共用的是判据文字，不是编排顺序。
"""

import pathlib
import tomllib


def rr3_manifest(root, name):
    """读 `<name>.toml`；缺件/解析失败直接以退出码 1 结束（结构错无继续判的必要）。"""
    path = root / name
    if not path.is_file():
        print(f"  {name} 不存在")
        raise SystemExit(1)
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        print(f"  {name} 解析失败: {exc}")
        raise SystemExit(1)


def rr3_repo_bad(data, name):
    """`[repo].kind` 必须是 manager（管理仓不是叶子，混装即判据错位）。"""
    repo = data.get("repo", {})
    if repo.get("kind") != "manager":
        return [f"{name} [repo].kind={repo.get('kind')!r} 应为 manager"]
    return []


def rr3_row_bad(key, leaf, seen_names, seen_paths):
    """单叶四查：字段齐、SSH 远端、仓内相对路径、叶名/路径不重复。

    返回 `(坏项, name, rel, ok)`；`ok=False` 表示缺字段或路径非法——调用方跳过
    后续挂载面判据（否则会拿一个不存在的路径再报一条派生错）。
    """
    name = leaf.get("name", key)
    url = leaf.get("url", "")
    rel = str(leaf.get("path", ""))
    if not name or not rel or not url:
        return [f"{key}: 叶子缺 name/path/url"], name, rel, False
    bad = []
    if not url.startswith("git@"):
        bad.append(f"{name}: AtomGit 地址必须是 SSH，实际 {url}")
    if rel.startswith("/") or ".." in pathlib.PurePosixPath(rel).parts:
        bad.append(f"{name}: 叶子路径必须是仓内相对路径，实际 {rel!r}")
        return bad, name, rel, False
    if name in seen_names:
        bad.append(f"重复叶名 {name}")
    if rel in seen_paths:
        bad.append(f"重复叶路径 {rel}")
    seen_names.add(name)
    seen_paths.add(rel)
    return bad, name, rel, True


def rr3_gate_bad(root, name):
    """集中门禁脚本必须在伞仓 ci/leaves/<name>.sh（管理仓不复制内部判据）。"""
    if not (root.parent / "ci" / "leaves" / f"{name}.sh").is_file():
        return [f"{name}: 缺少集中门禁 ci/leaves/{name}.sh"]
    return []
