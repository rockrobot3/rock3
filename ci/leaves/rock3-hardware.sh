#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# hardware 叶子仓独立门禁（ADR-0032 P4）。
# hardware 是纯数据叶：判据只到"TOML/JSON 可解析、索引与事实表对得上、
# 追踪面无本机绝对路径"。跨仓判据（装配单/模块消费硬件事实）留在伞仓聚合门。
set -uo pipefail
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)" || {
  echo "ERROR: 无法定位 hardware 仓根" >&2
  exit 1
}
rock3_root="${ROCK3_ROOT:-$(cd "$script_dir/../.." && pwd)}"
root="$rock3_root/$(basename "${BASH_SOURCE[0]:-$0}" .sh)"
fail=0

if ! command -v python3 >/dev/null 2>&1; then
  echo "FAIL  hardware 叶门禁需要 python3（tomllib 3.11+）" >&2
  exit 1
fi

if python3 - "$root" <<'PY'
import json
import pathlib
import sys
import tomllib

root = pathlib.Path(sys.argv[1])
bad = []
for path in sorted(root.rglob("*.toml")):
    try:
        tomllib.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        bad.append(f"{path.relative_to(root)}: {exc}")
for path in sorted(root.rglob("*.json")):
    try:
        json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        bad.append(f"{path.relative_to(root)}: {exc}")

for rel in ("README.md", "index.toml", "machines/default.toml"):
    path = root / rel
    if not path.is_file() or path.stat().st_size == 0:
        bad.append(f"缺少或为空: {rel}")

KINDS = {"reference", "product", "rig", "devkit"}
MODES = {"host", "rtos", "bare"}
DOMAINS = {
    "soc": "soc",
    "board": "boards",
    "component": "components",
    "interconnect": "interconnects",
    "harness": "harnesses",
}
try:
    index = tomllib.loads((root / "index.toml").read_text(encoding="utf-8"))
    rows = index.get("machine", [])
    if not rows:
        bad.append("index.toml 无 [[machine]] 条目（名册打空即门禁失效）")
    seen = set()
    for row in rows:
        name = row.get("name")
        for key in ("name", "kind", "mode", "file"):
            if not row.get(key):
                bad.append(f"index.toml 条目缺 {key}: {row}")
        if name in seen:
            bad.append(f"index.toml 重复机名: {name}")
        seen.add(name)
        if row.get("kind") and row["kind"] not in KINDS:
            bad.append(f"{name}: kind={row['kind']!r} 不在 {sorted(KINDS)}")
        if row.get("mode") and row["mode"] not in MODES:
            bad.append(f"{name}: mode={row['mode']!r} 不在 {sorted(MODES)}")
        if row.get("file") and not (root / row["file"]).is_file():
            bad.append(f"{name}: 事实表 {row['file']} 不存在")

    domain_names = {}
    for key, subdir in DOMAINS.items():
        items = index.get(key, [])
        if not items:
            bad.append(f"index.toml 无 [[{key}]] 条目（六域须全量登记）")
        names = set()
        for row in items:
            name = row.get("name")
            for field in ("name", "file"):
                if not row.get(field):
                    bad.append(f"index.toml [[{key}]] 条目缺 {field}: {row}")
            if name in names:
                bad.append(f"index.toml [[{key}]] 重复名: {name}")
            names.add(name)
            if row.get("file"):
                if not row["file"].startswith(subdir + "/"):
                    bad.append(f"{key}/{name}: file={row['file']} 不在 {subdir}/")
                elif not (root / row["file"]).is_file():
                    bad.append(f"{key}/{name}: 事实表 {row['file']} 不存在")
        domain_names[key] = names

    socs = domain_names.get("soc", set())
    boards = domain_names.get("board", set())
    machines = seen
    harnesses = domain_names.get("harness", set())
    for row in index.get("board", []):
        if row.get("soc") and row["soc"] not in socs:
            bad.append(f"board/{row.get('name')}: soc={row['soc']!r} 未在 [[soc]] 登记")
    for row in index.get("component", []):
        if row.get("board") and row["board"] not in boards:
            bad.append(f"component/{row.get('name')}: board={row['board']!r} 未在 [[board]] 登记")
    for row in index.get("harness", []):
        if row.get("machine") and row["machine"] not in machines:
            bad.append(f"harness/{row.get('name')}: machine={row['machine']!r} 未在 [[machine]] 登记")
    for row in rows:
        if row.get("board") and row["board"] not in boards:
            bad.append(f"machine/{row.get('name')}: board={row['board']!r} 未在 [[board]] 登记")
        if row.get("harness") and row["harness"] not in harnesses:
            bad.append(f"machine/{row.get('name')}: harness={row['harness']!r} 未在 [[harness]] 登记")
except Exception as exc:  # noqa: BLE001
    bad.append(f"index.toml 读取失败: {exc}")

if bad:
    print("\n".join(f"  {item}" for item in bad))
    sys.exit(1)
print("PASS  hardware 仓六域名册与事实表对得上")
PY
then
  :
else
  echo "FAIL  hardware 仓结构与语法"
  fail=1
fi

if git -C "$root" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  if git -C "$root" grep -IE -n -e '/Users/[A-Za-z0-9._-]+/' -e 'C:\\Users\\' -- . >/dev/null 2>&1; then
    echo "FAIL  hardware 仓追踪面含本机绝对路径"
    fail=1
  else
    echo "PASS  hardware 仓追踪面无本机绝对路径"
  fi

  # 仓面卫生：拆叶后伞仓 ⑬ 只看得见伞仓自己的索引，这三条由本仓自审。
  hy_bad=0
  hy_out="$(git -C "$root" ls-files | grep -E '(^|/)(target|build|node_modules)/' | head -5)"
  if [ -n "$hy_out" ]; then
    echo "FAIL  hardware 仓追踪面含构建目录（target/build/node_modules）:"
    printf '%s\n' "$hy_out"
    hy_bad=1
  fi
  hy_out="$(git -C "$root" status --porcelain --untracked-files=normal -- '*.rs' '*.toml' '*.py' '*.html' '*.sh' | grep '^??' | head -5)"
  if [ -n "$hy_out" ]; then
    echo "FAIL  hardware 仓源码未入册（度量/构建会漏）:"
    printf '%s\n' "$hy_out"
    hy_bad=1
  fi
  hy_out="$(git -C "$root" -c core.quotepath=false ls-files '*.sh' | while IFS= read -r f; do
    LC_ALL=C awk -v F="$f" '
      { line=$0; sub(/^[ \t]+/,"",line); if (line ~ /^#/) next }
      match($0, /\$[A-Za-z_][A-Za-z0-9_]*/) {
        nxt = substr($0, RSTART+RLENGTH, 1);
        if (nxt != "" && nxt !~ /^[ -~]$/) print F ": " $0;
      }' "$root/$f" 2>/dev/null
  done | head -5)"
  if [ -n "$hy_out" ]; then
    echo "FAIL  hardware 仓 shell 变量展开后紧跟非 ASCII（bash 3.2 下 unbound，须写 \${name}）:"
    printf '%s\n' "$hy_out"
    hy_bad=1
  fi
  if [ "$hy_bad" -eq 0 ]; then
    echo "PASS  hardware 仓面卫生（无构建目录/无未入册源码/无展开截断）"
  else
    fail=1
  fi
else
  echo "FAIL  hardware 仓不在 git 工作树内（门禁拒绝在无法核对的面放行）"
  fail=1
fi

if [ "$fail" -eq 0 ]; then
  echo "PASS  hardware 叶子仓独立门禁通过"
else
  echo "FAIL  hardware 叶子仓独立门禁存在失败项" >&2
fi
exit "$fail"
