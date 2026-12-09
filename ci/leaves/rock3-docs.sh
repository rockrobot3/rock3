#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# docs 管理仓门禁（ADR-0032 P6 / ADR-0034 裁定 6）。
# 管理仓只判本域清单、叶子在位、公开面泄漏与公开叶不越界；
# 文档内部判据住各集中叶门禁 ci/leaves/docs-*.sh，泄漏规则与豁免表住闭源叶。
set -uo pipefail
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)" || {
  echo "ERROR: 无法定位 docs 管理仓根" >&2
  exit 1
}
rock3_root="${ROCK3_ROOT:-$(cd "$script_dir/../.." && pwd)}"
root="$rock3_root/$(basename "${BASH_SOURCE[0]:-$0}" .sh)"
command -v python3 >/dev/null 2>&1 || {
  echo "FAIL  管理仓门禁需要 python3" >&2
  exit 1
}

python3 - "$root" <<'PY'
import pathlib
import posixpath
import re
import subprocess
import sys
import tomllib

root = pathlib.Path(sys.argv[1])
bad = []
manifest = root / "docs.toml"
if not manifest.is_file():
    print("  docs.toml 不存在")
    sys.exit(1)
try:
    data = tomllib.loads(manifest.read_text(encoding="utf-8"))
except Exception as exc:  # noqa: BLE001
    print(f"  docs.toml 解析失败: {exc}")
    sys.exit(1)

repo = data.get("repo", {})
if repo.get("kind") != "manager":
    bad.append(f"docs.toml [repo].kind={repo.get('kind')!r} 应为 manager")
leaves = data.get("leaf") or {}
if not leaves:
    bad.append("docs.toml 无 [leaf.*] 条目")

seen_names, seen_paths = set(), set()
public_dirs = []
for key, leaf in leaves.items():
    name, url = leaf.get("name", key), leaf.get("url", "")
    rel, vis = str(leaf.get("path", "")), leaf.get("visibility", "")
    if not name or not rel or not url:
        bad.append(f"{key}: 叶子缺 name/path/url")
        continue
    if vis not in ("public", "closed"):
        bad.append(f"{name}: visibility 只能是 public|closed，实际 {vis!r}")
    if not url.startswith("git@"):
        bad.append(f"{name}: AtomGit 地址必须是 SSH，实际 {url}")
    if rel.startswith("/") or ".." in pathlib.PurePosixPath(rel).parts:
        bad.append(f"{name}: 叶子路径必须是仓内相对路径，实际 {rel!r}")
        continue
    if name in seen_names:
        bad.append(f"重复叶名 {name}")
    if rel in seen_paths:
        bad.append(f"重复叶路径 {rel}")
    seen_names.add(name)
    seen_paths.add(rel)
    leaf_dir = root / rel
    # 闭源叶缺席是环境事实（GitHub runner 无私有叶访问），不是结构错：明示跳过
    # 该叶判据；公开叶缺席仍是红。授权环境（本机/AtomGit）照常全判。缺席判据看
    # 叶内 README.md——匿名检出的 git 会留下空挂载点目录，按目录存在性判会让
    # 缺席叶在 CI 上被判"缺 README.md"（2026-12-09 CI 实测）。
    closed_absent = vis == "closed" and not (leaf_dir / "README.md").is_file()
    if closed_absent:
        print(f"SKIP  闭源叶未检出（{rel}）——本环境无私有叶访问，该叶判据跳过")
    elif not leaf_dir.is_dir():
        bad.append(f"{name}: 挂载路径不存在 {rel}")
    if not (root.parent / "ci" / "leaves" / f"{name}.sh").is_file():
        bad.append(f"{name}: 缺少集中门禁 ci/leaves/{name}.sh")
    if not closed_absent and not (leaf_dir / "README.md").is_file():
        bad.append(f"{name}: 缺少 README.md")
    if vis == "public":
        public_dirs.append(leaf_dir)

if not (root / "README.md").is_file():
    bad.append("管理仓缺少 README.md")

# 公开叶不得指向闭源叶（公开面判据住公开侧，规则原文住闭源叶）。
LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
FENCE = re.compile(r"```.*?```", re.S)
INLINE = re.compile(r"`[^`\n]*`")
# ci/ 是判据实现自身（含检测模式字面量），不参与内容面的链接/泄漏扫描。
SKIP = {".git", "target", "build", "node_modules", "__pycache__", "ci"}


def iter_files(base):
    for path in sorted(base.rglob("*")):
        if path.is_file() and not any(p in SKIP for p in path.relative_to(base).parts):
            yield path


for pub in public_dirs:
    for path in iter_files(pub):
        if path.suffix != ".md":
            continue
        rel = path.relative_to(pub).as_posix()
        clean = INLINE.sub("", FENCE.sub("", path.read_text(encoding="utf-8", errors="replace")))
        for target in LINK.findall(clean):
            if target.startswith(("http://", "https://", "mailto:", "tel:")):
                continue
            raw = target.strip("<>").split("#", 1)[0].split("?", 1)[0]
            if not raw or raw.startswith("/"):
                continue
            norm = posixpath.normpath(posixpath.join(posixpath.dirname(rel), raw))
            if norm == ".." or norm.startswith("../"):
                continue
            if "docs-closed" in raw:
                bad.append(f"{pub.name}/{rel}: 公开叶链接指向闭源叶: {target}")

# 公开面泄漏扫描：规则与豁免表均读闭源叶，公开叶只持"命中即失败"的判据。
rules_file = root / "docs-closed" / "leak-rules.toml"
allow_file = root / "docs-closed" / "leak-allow.txt"
rules, allow = [], set()
if not rules_file.is_file():
    # 无私有叶访问的环境（GitHub runner）拿不到规则源：明示跳过扫描，不判红；
    # 有闭源叶的环境照常扫（规则与豁免表是闭源叶里的真值，不在公开面复制）。
    print("SKIP  公开面泄漏扫描——闭源规则/豁免表未检出（本环境无私有叶访问）")
else:
    try:
        for item in tomllib.loads(rules_file.read_text(encoding="utf-8")).get("rule", []):
            rules.append((item["id"], re.compile(item["pattern"])))
    except Exception as exc:  # noqa: BLE001
        bad.append(f"leak-rules.toml 解析失败: {exc}")
if not allow_file.is_file():
    print("SKIP  豁免表未检出，泄漏扫描跳过（本环境无私有叶访问）")
else:
    for line in allow_file.read_text(encoding="utf-8").splitlines():
        parts = line.strip().split("\t")
        if len(parts) >= 2 and not line.startswith("#"):
            allow.add((parts[0].strip(), parts[1].strip()))

hits = []
for pub in public_dirs:
    for path in iter_files(pub):
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        rel = path.relative_to(pub).as_posix()
        for rule_id, pattern in rules:
            if (rel, rule_id) not in allow and pattern.search(text):
                hits.append(f"{pub.name}/{rel}: 命中泄漏规则 {rule_id}")
if hits:
    bad.extend(hits[:20])
elif rules:
    print(f"PASS  公开面泄漏扫描通过（{len(rules)} 条规则，豁免 {len(allow)} 条）")

if bad:
    print("\n".join(f"  {item}" for item in bad[:40]))
    sys.exit(1)
print(f"PASS  docs.toml 声明 {len(leaves)} 个叶子，路径/远端/可见性/门禁在位")

print("PASS  docs 管理仓门禁通过")
sys.exit(0)
PY
