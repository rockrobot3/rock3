#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 文档叶子仓独立门禁（ADR-0032 P6 / ADR-0034 裁定 6）。
# 判本仓可判的面：md 非空、front matter 在位且 visibility 与本叶一致、仓内相对链接
# 不断、公开叶不指向闭源叶、追踪面无本机绝对路径与构建产物。
# 跨叶判据（泄漏规则扫描、公开面不得读闭源）住管理仓 rock3-docs/ci/check.sh。
set -uo pipefail
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)" || {
  echo "ERROR: 无法定位文档仓根" >&2
  exit 1
}
rock3_root="${ROCK3_ROOT:-$(cd "$script_dir/../.." && pwd)}"
root="$rock3_root/rock3-docs/docs-rock"
command -v python3 >/dev/null 2>&1 || {
  echo "FAIL  文档叶门禁需要 python3" >&2
  exit 1
}

python3 - "$root" <<'PY'
import json
import pathlib
import posixpath
import re
import subprocess
import sys
import tomllib

root = pathlib.Path(sys.argv[1])
leaf = root.name
visibility = "public" if leaf == "docs-rock" else "closed"
bad = []
LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
FENCE = re.compile(r"```.*?```", re.S)
INLINE = re.compile(r"`[^`\n]*`")
ABS = re.compile(r"/Users/[A-Za-z0-9._-]+/|C:\\Users\\|/home/spharx/")
ABS_EXEMPT = {"process/conventions.md", "process/conventions-receipts.md"}


def strip_code(text):
    """剥掉围栏与行内代码，避免把文档里的链接负例当成真链接。"""
    return INLINE.sub("", FENCE.sub("", text))


for path in sorted(root.rglob("*.md")):
    rel = path.relative_to(root).as_posix()
    text = path.read_text(encoding="utf-8", errors="replace")
    if not text.strip():
        bad.append(f"{rel}: 空文档")
        continue
    if text.startswith("---\n"):
        parts = text.split("---\n", 2)
        fm = parts[1] if len(parts) > 2 else ""
        for key in ("visibility", "owner", "review"):
            if f"{key}:" not in fm:
                bad.append(f"{rel}: front matter 缺 {key}")
        m = re.search(r"^visibility:\s*(\S+)\s*$", fm, re.M)
        if m and m.group(1) != visibility:
            bad.append(f"{rel}: visibility={m.group(1)!r} 与本叶 {visibility!r} 不符")
    elif text.startswith("+++\n"):
        parts = text.split("+++\n", 2)
        fm = parts[1] if len(parts) > 2 else ""
        for key in ("form", "date"):
            if f"{key} =" not in fm:
                bad.append(f"{rel}: 证据 front matter 缺 {key}")
    elif path.name != "README.md":
        bad.append(f"{rel}: 缺 front matter（--- YAML 或 +++ 证据册）")

    for target in LINK.findall(strip_code(text)):
        if target.startswith(("http://", "https://", "mailto:", "tel:")):
            continue
        raw = target.strip("<>").split("#", 1)[0].split("?", 1)[0]
        if not raw or raw.startswith("/"):
            continue
        if visibility == "public" and "docs-closed" in raw:
            bad.append(f"{rel}: 公开叶链接指向闭源叶: {target}")
            continue
        norm = posixpath.normpath(posixpath.join(posixpath.dirname(rel), raw))
        if norm == ".." or norm.startswith("../"):
            continue  # 跨仓引用（基座/工具/管理仓），由挂载后的伞仓解析
        if not (root / norm).exists():
            bad.append(f"{rel}: 相对链接断链: {target}")

for path in sorted(root.rglob("*")):
    if not path.is_file() or any(p in path.parts for p in ("target", "build", "node_modules")):
        continue
    if path.suffix not in {".toml", ".json"}:
        continue
    rel = path.relative_to(root)
    try:
        if path.suffix == ".toml":
            tomllib.loads(path.read_text(encoding="utf-8"))
        else:
            json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        bad.append(f"{rel}: 解析失败 {exc}")


def git(*args):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)


if git("rev-parse", "--is-inside-work-tree").returncode != 0:
    bad.append("文档仓不在 git 工作树内（拒绝在无法核对的面放行）")
else:
    tracked = [p for p in git("ls-files", "-z", "--", ".").stdout.split("\0") if p]
    missing = [rel for rel in tracked if not (root / rel).exists()]
    if missing:
        bad.append(f"文档仓索引与文件对不上: {missing[0]}")
    build_hit = [rel for rel in tracked
                 if any(part in ("target", "build", "node_modules")
                        for part in pathlib.PurePosixPath(rel).parts)]
    if build_hit:
        bad.append(f"文档仓追踪面含构建目录: {build_hit[0]}")
    # 本机绝对路径只限公开叶；闭源叶不公开且持有泄漏规则原文。
    if visibility == "public":
        abs_hit = ""
        for rel in tracked:
            if rel.startswith("ci/") or rel in ABS_EXEMPT:
                continue
            if ABS.search((root / rel).read_text(encoding="utf-8", errors="ignore")):
                abs_hit = rel
                break
        if abs_hit:
            bad.append(f"文档仓追踪面含本机绝对路径: {abs_hit}")
        else:
            print("PASS  文档仓追踪面无本机绝对路径")
    else:
        print("PASS  闭源叶不适用本机绝对路径规则")
    dirty = git("status", "--porcelain", "--untracked-files=all", "--",
                "*.md", "*.toml", "*.json", "*.sh", "*.py").stdout
    untracked = [line[3:] for line in dirty.splitlines() if line.startswith("??")]
    if untracked:
        bad.append(f"文档仓源码未入册: {untracked[0]}")
    if not build_hit and not untracked and not missing:
        print("PASS  文档仓面卫生（无构建目录/无未入册文档）")

if bad:
    print("\n".join(f"  {item}" for item in bad[:30]))
    sys.exit(1)
print(f"PASS  {leaf} 文档面（front matter/相对链接/语法/卫生）通过")
PY
