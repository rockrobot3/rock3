#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 文档叶子仓独立门禁（ADR-0032 P6 / ADR-0034 裁定 6）。
# 判本仓可判的面：md 非空、front matter 在位且 visibility 与本叶一致、仓内相对链接
# 不断、公开叶不指向闭源叶、追踪面无本机绝对路径与构建产物。
# 跨叶判据（泄漏规则扫描、公开面不得读闭源）住管理仓 docs/ci/check.sh。
set -uo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." && pwd)" || {
  echo "ERROR: 无法定位文档仓根" >&2
  exit 1
}
fail=0

if ! command -v python3 >/dev/null 2>&1; then
  echo "FAIL  文档叶门禁需要 python3" >&2
  exit 1
fi

if ! python3 - "$root" <<'PY'
import json
import pathlib
import posixpath
import re
import sys
import tomllib

root = pathlib.Path(sys.argv[1])
leaf = root.name
visibility = "public" if leaf == "docs-rock" else "closed"
bad = []

LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
FENCE = re.compile(r"```.*?```", re.S)
INLINE = re.compile(r"`[^`\n]*`")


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
    if not path.is_file() or "target" in path.parts or "build" in path.parts:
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

if bad:
    print("\n".join(f"  {item}" for item in bad[:30]))
    sys.exit(1)
print(f"PASS  {leaf} 文档面（front matter/相对链接/语法）通过")
PY
then
  echo "FAIL  文档仓结构与链接"
  fail=1
fi

if git -C "$root" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  if git -C "$root" ls-files -z -- . | while IFS= read -r -d '' f; do
      [ -e "$root/$f" ] || printf '%s\n' "$f"
    done | head -5 | grep -q .; then
    echo "FAIL  文档仓索引与文件对不上（追踪了不存在的文件）"
    fail=1
  fi

  # 本机绝对路径只限公开叶；闭源叶本就不公开，且持有泄漏规则原文。
  if [ "$(basename "$root")" != "docs-rock" ]; then
    echo "PASS  闭源叶不适用本机绝对路径规则"
  else
    abs_hit=""
    while IFS= read -r f; do
      case "$f" in
        ci/*) continue ;;
        process/conventions.md|process/conventions-receipts.md) continue ;;
      esac
      if grep -IEq '/Users/[A-Za-z0-9._-]+/|C:\\Users\\|/home/spharx/' "$root/$f" 2>/dev/null; then
        abs_hit="$f"
        break
      fi
    done < <(git -C "$root" ls-files -- .)
    if [ -n "$abs_hit" ]; then
      echo "FAIL  文档仓追踪面含本机绝对路径: $abs_hit"
      fail=1
    else
      echo "PASS  文档仓追踪面无本机绝对路径"
    fi
  fi

  hy_bad=0
  hy_out="$(git -C "$root" ls-files -- . | grep -E '(^|/)(target|build|node_modules)/' | head -5)"
  if [ -n "$hy_out" ]; then
    echo "FAIL  文档仓追踪面含构建目录:"
    printf '%s\n' "$hy_out"
    hy_bad=1
  fi
  hy_out="$(git -C "$root" status --porcelain --untracked-files=all -- '*.md' '*.toml' '*.json' '*.sh' '*.py' | grep '^??' | head -5)"
  if [ -n "$hy_out" ]; then
    echo "FAIL  文档仓源码未入册:"
    printf '%s\n' "$hy_out"
    hy_bad=1
  fi
  if [ "$hy_bad" -eq 0 ]; then
    echo "PASS  文档仓面卫生（无构建目录/无未入册文档）"
  else
    fail=1
  fi
else
  echo "FAIL  文档仓不在 git 工作树内（拒绝在无法核对的面放行）"
  fail=1
fi

if [ "$fail" -eq 0 ]; then
  echo "PASS  文档叶子仓独立门禁通过"
else
  echo "FAIL  文档叶子仓独立门禁存在失败项" >&2
fi
exit "$fail"
