#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 闭源文档叶独立门禁（ADR-0032 P6 / ADR-0034 裁定 6）。
# 闭源内容本就不公开，所以本叶不判绝对路径，只判四件事：
#   1. 自身文档可读（非空、front matter 声明 closed、仓内链接不断）；
#   2. 泄漏规则与豁免表本身可解析——它们是管理仓扫描公开叶的真值；
#   3. 追踪面卫生。公开面泄漏判据由 docs 管理仓执行；
#   4. 开放项登记与 status.md 生成段一致（ADR-0022 6.3 生成关系，判据住
#      ci/audit/openitems_render.py：改登记表后必须重渲染，生成段不得手改）。
set -uo pipefail
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)" || {
  echo "ERROR: 无法定位闭源文档叶根" >&2
  exit 1
}
rock3_root="${ROCK3_ROOT:-$(cd "$script_dir/../.." && pwd)}"
root="$rock3_root/rock3-docs/docs-closed"
# 闭源叶在无私有访问的环境（GitHub runner 匿名检出）合法缺席：明示跳过并说明
# 原因，不把"没取到"判成"结构错"；有私有叶的本机/授权环境照常执法（同 ci/steps/5.sh
# 对 status.md 缺席的处理先例）。缺席判据看 README.md：匿名检出的 git 会留下空
# 挂载点目录，按目录存在性判会在 CI 上恒为"在位"（2026-12-09 CI 实测）。
if [ ! -f "$root/README.md" ]; then
  echo "SKIP  闭源文档叶未检出（${root}）——本环境无私有叶访问，闭源面门禁跳过（授权环境照常执法）"
  exit 0
fi
rc=0
python3 - "$root" <<'PY' || rc=1
import pathlib, re, subprocess, sys, tomllib

root = pathlib.Path(sys.argv[1]).resolve()
bad = []
link_re = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)")
fence_re = re.compile(r"```.*?```", re.S)


def front_matter(text):
    """返回 (围栏标记, 正文)；没有 front matter 时标记为 None。"""
    if text[:3] not in ("---", "+++"):
        return None, ""
    mark = text[:3]
    body = text[4:]
    end = body.find("\n" + mark + "\n")
    return mark, (body[:end] if end >= 0 else "")


for path in sorted(root.rglob("*.md")):
    rel = path.relative_to(root).as_posix()
    text = path.read_text(encoding="utf-8", errors="replace")
    if not text.strip():
        bad.append(f"{rel}: 空文档")
        continue
    mark, fm = front_matter(text)
    if mark == "---":
        for key in ("visibility", "owner", "review"):
            if not re.search(rf"^{key}\s*:", fm, re.M):
                bad.append(f"{rel}: front matter 缺 {key}")
        if not re.search(r"^visibility\s*:\s*closed\s*$", fm, re.M):
            bad.append(f"{rel}: visibility 应为 closed")
    elif mark == "+++":
        for key in ("form", "date"):
            if not re.search(rf"^{key}\s*=", fm, re.M):
                bad.append(f"{rel}: 证据 front matter 缺 {key}")
    elif path.name != "README.md":
        bad.append(f"{rel}: 缺 front matter（--- YAML 或 +++ 证据册）")
    for target in link_re.findall(fence_re.sub("", text)):
        if target.startswith(("http://", "https://", "mailto:", "tel:", "/")):
            continue
        raw = target.split("#", 1)[0].split("?", 1)[0]
        if not raw:
            continue
        dest = (path.parent / raw).resolve()
        try:
            dest.relative_to(root)
        except ValueError:
            continue  # 跨仓引用：闭源侧允许读公开叶与管理仓
        if not dest.exists():
            bad.append(f"{rel}: 相对链接断链: {target}")

# 规则与豁免表是管理仓扫描公开叶的输入，必须在本叶就保证可用。
try:
    rules = tomllib.loads((root / "leak-rules.toml").read_text(encoding="utf-8")).get("rule", [])
    if not rules:
        bad.append("leak-rules.toml 无 [[rule]] 条目")
    for item in rules:
        for key in ("id", "pattern", "reason"):
            if not item.get(key):
                bad.append(f"leak-rules.toml 规则缺 {key}")
        re.compile(item.get("pattern", "(?!)"))
except Exception as exc:  # noqa: BLE001
    bad.append(f"leak-rules.toml 不可用: {exc}")
allow_lines = (root / "leak-allow.txt").read_text(encoding="utf-8").splitlines()
for line in allow_lines:
    if line.strip() and not line.startswith("#") and len(line.split("\t")) < 3:
        bad.append(f"leak-allow.txt 格式应为 path<TAB>rule<TAB>理由: {line}")

git = lambda *a: subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True)
if git("rev-parse", "--is-inside-work-tree").returncode:
    bad.append("不在 git 工作树内（拒绝在无法核对的面放行）")
else:
    tracked = [p for p in git("ls-files", "-z", "--", ".").stdout.split("\0") if p]
    for rel in tracked:
        if not (root / rel).exists():
            bad.append(f"索引与文件对不上: {rel}")
            break
    for rel in tracked:
        if any(part in ("target", "build", "node_modules") for part in pathlib.PurePosixPath(rel).parts):
            bad.append(f"追踪面含构建目录: {rel}")
            break
    for line in git("status", "--porcelain", "--untracked-files=all", "--", "*.md", "*.toml", "*.json", "*.sh", "*.py").stdout.splitlines():
        if line.startswith("??"):
            bad.append(f"源码未入册: {line[3:]}")
            break

if bad:
    print("\n".join(f"  {item}" for item in bad[:30]))
    sys.exit(1)
print(f"PASS  {root.name} 闭源文档面（front matter/链接/规则/卫生）通过")
PY

# 生成关系（ADR-0022 6.3）：登记表 → status.md 生成段必须逐字一致。
if python3 "$rock3_root/ci/audit/openitems_render.py" --check \
    "$root/openitems.toml" "$root/status.md"; then
  echo "PASS  ${root##*/} 开放项登记与 status.md 生成段一致"
else
  echo "FAIL  ${root##*/} 开放项登记与 status.md 生成段不一致"
  rc=1
fi
exit "$rc"
