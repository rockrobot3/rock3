#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 契约仓独立门禁（ADR-0032 P2）。
# 只判本仓可判的面：TOML/JSON 可解析、必需件在位、追踪面无本机绝对路径。
# 跨仓判据（契约与消费者）留在消费方的门禁与伞仓聚合步。
set -uo pipefail
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)" || {
  echo "ERROR: 无法定位契约仓根" >&2
  exit 1
}
rock3_root="${ROCK3_ROOT:-$(cd "$script_dir/../.." && pwd)}"
root="$rock3_root/$(basename "${BASH_SOURCE[0]:-$0}" .sh)"
fail=0

if ! command -v python3 >/dev/null 2>&1; then
  echo "FAIL  契约仓门禁需要 python3（tomllib 3.11+）" >&2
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
    except Exception as exc:  # noqa: BLE001 —— 门禁要指出任意解析错误
        bad.append(f"{path.relative_to(root)}: {exc}")
for path in sorted(root.rglob("*.json")):
    try:
        json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        bad.append(f"{path.relative_to(root)}: {exc}")
required = (
    "README.md",
    "VERSION",
    "compat.toml",
    "capability/devices.toml",
    "capability/roles.toml",
    "capability/slots.toml",
    "capability/face-expressions.toml",
    "messaging/topics.toml",
    "wire/envelope.schema.json",
    "wire/golden/event-header-128.hex",
    "platform/README.md",
    "compat/README.md",
)
for rel in required:
    path = root / rel
    if not path.is_file() or path.stat().st_size == 0:
        bad.append(f"缺少或为空: {rel}")

# VERSION 与 compat.toml 的 version 必须逐字一致（一份版本两个入口会漂）
try:
    compat = tomllib.loads((root / "compat.toml").read_text(encoding="utf-8"))
    version = (root / "VERSION").read_text(encoding="utf-8").strip()
    if compat.get("version") != version:
        bad.append(
            f"compat.toml version={compat.get('version')!r} 与 VERSION={version!r} 不一致"
        )
    if compat.get("wire") not in compat.get("readable_wire", []):
        bad.append("compat.toml 的 wire 必须在 readable_wire 窗口内")
except Exception as exc:  # noqa: BLE001 —— 缺件已在上面点名
    bad.append(f"compat.toml/VERSION 对账失败: {exc}")
if bad:
    print("\n".join(f"  {item}" for item in bad))
    sys.exit(1)
print("PASS  契约仓 TOML/JSON 可解析，必需件在位")
PY
then
  :
else
  echo "FAIL  契约仓结构与语法"
  fail=1
fi

if git -C "$root" grep -IE -n -e '/Users/[A-Za-z0-9._-]+/' -e 'C:\\Users\\' -- . >/dev/null 2>&1; then
  echo "FAIL  契约仓追踪面含本机绝对路径"
  fail=1
else
  echo "PASS  契约仓追踪面无本机绝对路径"
fi

if [ "$fail" -eq 0 ]; then
  echo "PASS  契约仓独立门禁通过"
else
  echo "FAIL  契约仓独立门禁存在失败项" >&2
fi
exit "$fail"
