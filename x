#!/usr/bin/env python3
"""rock3 伞仓同步入口（ADR-0032）。

子命令：
  list             列出清单中的仓（含管理仓展开的叶子）
  status           对比清单、锁与工作树 HEAD
  sync             按 rock3.lock 检出各仓
  verify           清单自检（路径唯一、依赖闭包、AtomGit SSH-only、管理仓清单）
  pin <repo> <rev> 更新一个仓的锁 revision
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    sys.exit("ERROR: 需要 Python 3.11+（tomllib）")

ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / "rock3.toml"
LOCK = ROOT / "rock3.lock"
SAFE = re.compile(r"^[A-Za-z0-9._/-]+$")

USAGE = """用法: ./x <command>
  list             列出仓
  status           清单 / 锁 / HEAD 对表
  sync             按锁检出
  verify           清单自检
  pin <repo> <rev> 更新锁"""


def load(path: Path) -> dict:
    if not path.is_file():
        sys.exit(f"ERROR: 缺少 {path.name}")
    with path.open("rb") as fh:
        return tomllib.load(fh)


def repos() -> list[dict]:
    return load(MANIFEST).get("repo", [])


def manager_leaves(r: dict) -> list[dict]:
    """管理仓清单展开为叶子仓条目；清单缺位时返回空（由 verify 报错）。"""
    if r.get("kind") != "manager" or not r.get("manifest"):
        return []
    path = ROOT / r["path"] / r["manifest"]
    if not path.is_file():
        return []
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    base = r["path"].rstrip("/")
    leaves = []
    for key, leaf in (data.get("leaf") or {}).items():
        rel = str(leaf.get("path", "")).strip("/")
        leaves.append(
            {
                "name": leaf.get("name", key),
                "kind": "leaf",
                "path": f"{base}/{rel}" if rel else base,
                "url": leaf.get("url", ""),
                "depends": list(leaf.get("depends", [])),
                "parent": r["name"],
            }
        )
    return leaves


def all_repos() -> list[dict]:
    out: list[dict] = []
    for r in repos():
        out.append(r)
        out.extend(manager_leaves(r))
    return out


def pins() -> dict[str, str]:
    return {p["name"]: p.get("rev", "") for p in load(LOCK).get("pin", [])}


def git(path: Path, *args: str) -> str:
    out = subprocess.run(
        ["git", "-C", str(path), *args], capture_output=True, text=True
    )
    return out.stdout.strip() if out.returncode == 0 else ""


def cmd_list() -> int:
    for r in all_repos():
        print(f"{r['name']:<16} {r['kind']:<8} {r['path']}")
    return 0


def cmd_status() -> int:
    locked = pins()
    print(f"{'repo':<16} {'kind':<8} {'path':<24} {'HEAD':<10} {'lock':<12} state")
    bad = False
    for r in all_repos():
        path = ROOT / r["path"]
        head = git(path, "rev-parse", "--short", "HEAD") if (path / ".git").exists() else "-"
        rev = locked.get(r["name"], "MISSING")
        if rev == "MISSING":
            mark = "NO-LOCK"
        elif rev == "in-tree":
            mark = "ok" if path.exists() else "MISSING"
        elif head == "-":
            mark = "MISSING"
        elif rev.startswith(head):
            mark = "ok"
        else:
            mark = "DRIFT"
        if mark != "ok":
            bad = True
        print(f"{r['name']:<16} {r['kind']:<8} {r['path']:<24} {head:<10} {rev:<12} {mark}")
    return 1 if bad else 0


def _sync_one(r: dict, locked: dict[str, str]) -> int:
    name, path, url = r["name"], ROOT / r["path"], r["url"]
    rev = locked.get(name)
    if rev is None:
        print(f"FAIL {name}: 锁中无条目")
        return 1
    if rev == "in-tree":
        print(f"SKIP {name}: in-tree（尚未拆出）")
        return 0
    if not SAFE.match(rev):
        print(f"FAIL {name}: 非法 revision {rev}")
        return 1
    if (path / ".git").exists():
        subprocess.run(
            ["git", "-C", str(path), "fetch", "--all", "--prune"], check=False
        )
    elif path.exists() and any(path.iterdir()):
        print(f"FAIL {name}: {r['path']} 已存在且非空，但不是 git 仓")
        return 1
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        if subprocess.run(["git", "clone", "--no-checkout", url, str(path)]).returncode:
            print(f"FAIL {name}: clone 失败")
            return 1
    if subprocess.run(
        ["git", "-C", str(path), "checkout", "--detach", rev]
    ).returncode:
        print(f"FAIL {name}: 检出 {rev} 失败")
        return 1
    print(f"OK   {name} @ {rev}")
    return 0


def cmd_sync() -> int:
    locked = pins()
    rc = 0
    top = repos()
    for r in top:
        rc |= _sync_one(r, locked)
    # 管理仓清单只在管理仓检出后才存在：顶层跑完再展开叶子，否则全新
    # clone 的第一次 sync 会漏掉所有嵌套叶子（modules/rr3-*、docs/docs-*）。
    for r in top:
        for leaf in manager_leaves(r):
            rc |= _sync_one(leaf, locked)
    return rc


def _check_leaf(manager: dict, key: str, leaf: dict, errs: list[str]) -> None:
    name = leaf.get("name", key)
    for field in ("name", "path", "url"):
        if not leaf.get(field):
            errs.append(f"{manager['name']}/{key}: 叶子缺 {field}")
    url = leaf.get("url", "")
    if url and not url.startswith("git@"):
        errs.append(f"{name}: AtomGit 地址必须是 SSH（git@…），实际 {url}")
    rel = str(leaf.get("path", ""))
    if rel.startswith("/") or ".." in Path(rel).parts:
        errs.append(f"{name}: 叶子路径必须是管理仓内的相对路径，实际 {rel!r}")


def cmd_verify() -> int:
    rs = repos()
    errs: list[str] = []
    all_rs: list[dict] = []
    for r in rs:
        for key in ("name", "path", "kind", "url"):
            if not r.get(key):
                errs.append(f"{r.get('name', '?')}: 缺少 {key}")
        if r.get("kind") not in ("leaf", "manager"):
            errs.append(f"{r.get('name', '?')}: kind 只能是 leaf|manager")
        if r.get("kind") == "manager" and not r.get("manifest"):
            errs.append(f"{r.get('name', '?')}: manager 缺少 manifest")
        all_rs.append(r)
        if r.get("kind") == "manager" and r.get("manifest"):
            path = ROOT / r["path"] / r["manifest"]
            if not path.is_file():
                errs.append(f"{r['name']}: 管理仓清单不存在 {r['path']}/{r['manifest']}")
                continue
            try:
                data = tomllib.loads(path.read_text(encoding="utf-8"))
            except Exception as exc:  # noqa: BLE001
                errs.append(f"{r['name']}: 管理仓清单解析失败 {exc}")
                continue
            declared = data.get("leaf") or {}
            if not declared:
                errs.append(f"{r['name']}: 管理仓清单无 [leaf.*] 条目")
            for key, leaf in declared.items():
                _check_leaf(r, key, leaf, errs)
                rel = str(leaf.get("path", "")).strip("/")
                all_rs.append(
                    {
                        "name": leaf.get("name", key),
                        "path": f"{r['path'].rstrip('/')}/{rel}" if rel else r["path"],
                    }
                )

    names: set[str] = set()
    paths: set[str] = set()
    for r in all_rs:
        name = r.get("name", "?")
        if name in names:
            errs.append(f"重复仓名 {name}")
        if r.get("path") in paths:
            errs.append(f"重复挂载路径 {r.get('path')}")
        names.add(name)
        paths.add(r.get("path", ""))
        url = r.get("url", "")
        if url and not url.startswith("git@"):
            errs.append(f"{name}: AtomGit 地址必须是 SSH（git@…），实际 {url}")

    graph = {r["name"]: r.get("depends", []) for r in all_rs}
    for name, deps in graph.items():
        for dep in deps:
            if dep not in graph:
                errs.append(f"{name}: 依赖未在册 {dep}")

    state: dict[str, int] = {}

    def visit(node: str, stack: list[str]) -> None:
        if state.get(node) == 1:
            errs.append("依赖成环：" + " → ".join(stack + [node]))
            return
        if state.get(node) == 2:
            return
        state[node] = 1
        for dep in graph.get(node, []):
            visit(dep, stack + [node])
        state[node] = 2

    for name in graph:
        visit(name, [])

    if errs:
        for err in errs:
            print(f"FAIL {err}")
        return 1
    print(f"PASS: {len(all_rs)} 个仓（含管理仓叶子），路径唯一，依赖闭包成立，AtomGit 地址均为 SSH")
    return 0


def cmd_pin(argv: list[str]) -> int:
    if len(argv) != 2:
        print(USAGE)
        return 2
    name, rev = argv
    if name not in {r["name"] for r in all_repos()}:
        sys.exit(f"ERROR: 未在册仓 {name}")
    if not SAFE.match(rev):
        sys.exit(f"ERROR: 非法 revision {rev}")
    entries = load(LOCK).get("pin", [])
    for entry in entries:
        if entry.get("name") == name:
            entry["rev"] = rev
            break
    else:
        entries.append({"name": name, "rev": rev})
    lines = [
        "# 由 ./x pin 维护；勿手改。",
        '# rev = "in-tree" 表示该仓尚未拆出，仍随伞仓提交。',
        "schema = 1",
        "",
    ]
    for entry in entries:
        lines += ["[[pin]]", f'name = "{entry["name"]}"', f'rev = "{entry["rev"]}"', ""]
    LOCK.write_text("\n".join(lines), encoding="utf-8")
    print(f"OK   {name} -> {rev}")
    return 0


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help", "help"):
        print(USAGE)
        return 0 if len(sys.argv) >= 2 else 2
    cmd, rest = sys.argv[1], sys.argv[2:]
    table = {
        "list": cmd_list,
        "status": cmd_status,
        "sync": cmd_sync,
        "verify": cmd_verify,
    }
    if cmd == "pin":
        return cmd_pin(rest)
    if cmd not in table:
        print(USAGE)
        return 2
    return table[cmd]()


if __name__ == "__main__":
    sys.exit(main())
