#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# rock3-contracts 叶子仓独立门禁（ADR-0032 P2）。
# 只判本仓可判的面：TOML/JSON 可解析、必需件在位、VERSION 与 compat 对账、
# 追踪面无本机绝对路径。跨仓判据（契约与消费者）留在消费方门禁与伞仓聚合步。
# 公共骨架见 ci/lib/leaf_common.sh；解析面见 ci/lib/leaf_parse.py。
set -uo pipefail
. "$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/../lib" && pwd)/leaf_common.sh"
rr3_leaf_init rock3-contracts rock3-contracts
rr3_leaf_need_py rock3-contracts

if PYTHONPATH="$RR3_LEAF_LIB_DIR" python3 - "$root" <<'PY'
import pathlib
import sys
import tomllib

from leaf_parse import rr3_parse_tree, rr3_report, rr3_required

root = pathlib.Path(sys.argv[1])
bad = rr3_parse_tree(root)
bad += rr3_required(root, (
    "README.md",
    "VERSION",
    "compat.toml",
    "capability/devices.toml",
    "capability/roles.toml",
    "capability/slots.toml",
    "capability/face-expressions.toml",
    "capability/panel-coverage.toml",
    "capability/panel-catalog.toml",
    "capability/chain-contract.toml",
    "deploy/image-manifest.toml",
    "deploy/legacy-flash-map.toml",
    "messaging/topics.toml",
    "wire/envelope.schema.json",
    "wire/dialog-turn-record.schema.json",
    "wire/dialog-turn-event.schema.json",
    "wire/golden/event-header-128.hex",
    "wire/golden/dialog-turn/normal.json",
    "wire/golden/dialog-turn/failure.json",
    "wire/golden/dialog-turn/cancel.json",
    "wire/golden/dialog-turn/timeout.json",
    "wire/golden/dialog-turn/retry.json",
    "wire/golden/dialog-turn/quota.json",
    "platform/README.md",
    "compat/README.md",
))

# VERSION 与 compat.toml 的 version 必须逐字一致（一份版本两个入口会漂）。
try:
    compat = tomllib.loads((root / "compat.toml").read_text(encoding="utf-8"))
    version = (root / "VERSION").read_text(encoding="utf-8").strip()
    if compat.get("version") != version:
        bad.append(f"compat.toml version={compat.get('version')!r} 与 VERSION={version!r} 不一致")
    if compat.get("wire") not in compat.get("readable_wire", []):
        bad.append("compat.toml 的 wire 必须在 readable_wire 窗口内")
except Exception as exc:  # noqa: BLE001 —— 缺件已在上面点名
    bad.append(f"compat.toml/VERSION 对账失败: {exc}")
rr3_report(bad)
print("PASS  rock3-contracts 仓 TOML/JSON 可解析，必需件在位")
PY
then
  :
else
  echo "FAIL  rock3-contracts 仓结构与语法"
  fail=1
fi

if rr3_leaf_git_ok rock3-contracts; then
  rr3_leaf_abs rock3-contracts
fi
rr3_leaf_done rock3-contracts
