#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 旧烧录脚本映射门（S42-5）：映射契约/脚本在位/能力非空/legacy 标头/语法。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
MAP="$ROOT/rock3-contracts/deploy/legacy-flash-map.toml"

python3 - "$ROOT" "$MAP" <<'PY'
import pathlib, sys, tomllib
root = pathlib.Path(sys.argv[1])
mp = pathlib.Path(sys.argv[2])
doc = tomllib.loads(mp.read_text(encoding="utf-8"))
bad = []
if doc.get("schema_version") != 1:
    bad.append("schema_version != 1")
rows = doc.get("legacy", [])
if not rows:
    bad.append("legacy 映射为空")
seen = set()
for row in rows:
    name = row.get("script", "")
    if name in seen:
        bad.append(f"重复脚本: {name}")
    seen.add(name)
    for k in ("path", "replacement", "status", "capabilities"):
        if not row.get(k):
            bad.append(f"{name} 缺 {k}")
    p = root / str(row.get("path", ""))
    if not p.is_file():
        bad.append(f"{name} 脚本不存在: {p}")
        continue
    head = "\n".join(p.read_text(encoding="utf-8").splitlines()[:6])
    if "legacy-map:" not in head:
        bad.append(f"{name} 缺 legacy-map 标头")
    caps = row.get("capabilities", [])
    if not isinstance(caps, list) or not caps:
        bad.append(f"{name} capabilities 为空")
    for c in caps:
        if not c.get("name") or not c.get("maps_to") or not c.get("state"):
            bad.append(f"{name} capability 字段不全: {c}")
        if c.get("state") not in ("mapped", "adapter-pending", "wrapper-pending"):
            bad.append(f"{name} capability 状态非法: {c.get('state')}")
readme = root / "rock3-tools/deploy/README.md"
text = readme.read_text(encoding="utf-8") if readme.is_file() else ""
if "legacy-flash-map.toml" not in text:
    bad.append("deploy/README.md 未指向 legacy-flash-map.toml")
if bad:
    for b in bad:
        print(f"FAIL  {b}", file=sys.stderr)
    sys.exit(1)
print(f"PASS  旧烧录映射：{len(rows)} 脚本 / {sum(len(r.get('capabilities', [])) for r in rows)} 能力逐项有主")
PY

while IFS= read -r s; do
  bash -n "$ROOT/$s" || { echo "FAIL  语法错误: $s" >&2; exit 1; }
done < <(python3 - "$MAP" <<'PY'
import sys, tomllib
d = tomllib.loads(open(sys.argv[1], encoding="utf-8").read())
for r in d.get("legacy", []):
    print(r["path"])
PY
)
echo "PASS  旧脚本语法检查通过"
