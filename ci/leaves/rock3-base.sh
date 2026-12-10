#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# rock3-base 叶子仓独立门禁（ADR-0032 P4）。
# 只判本仓可独立判定的面：TOML/JSON 可解析、必需件在位、分层名册与目录对得上、
# 追踪面无本机绝对路径、本仓两个 Rust 工程可编译。
# 跨仓判据（契约消费者、文档链接、模块依赖）留在伞仓聚合门。
# 公共骨架见 ci/lib/leaf_common.sh；解析面见 ci/lib/leaf_parse.py。
set -uo pipefail
. "$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/../lib" && pwd)/leaf_common.sh"
rr3_leaf_init rock3-base rock3-base
rr3_leaf_need_py rock3-base

if PYTHONPATH="$RR3_LEAF_LIB_DIR" python3 - "$root" <<'PY'
import pathlib
import sys
import tomllib

from leaf_parse import rr3_parse_tree, rr3_report, rr3_required

root = pathlib.Path(sys.argv[1])
bad = rr3_parse_tree(root)
bad += rr3_required(root, (
    "README.md",
    "layers.toml",
    "runtime/Cargo.toml",
    "runtime/Cargo.lock",
    "ota/rr3-ota-ctl/Cargo.toml",
))

# 分层名册 → 目录：runtime/<层>/<crate>/Cargo.toml 必须存在，否则名册与实物脱节。
try:
    layers = tomllib.loads((root / "layers.toml").read_text(encoding="utf-8")).get("layers", {})
    if not layers:
        bad.append("layers.toml 无 [layers] 段")
    for layer, crates in layers.items():
        for crate in crates:
            if not (root / "runtime" / layer / crate / "Cargo.toml").is_file():
                bad.append(f"layers.toml 列了 {layer}/{crate}，但 runtime/{layer}/{crate}/Cargo.toml 不存在")
except Exception as exc:  # noqa: BLE001 —— 缺件已在上面点名
    bad.append(f"layers.toml 读取失败: {exc}")

rr3_report(bad)
print("PASS  rock3-base 仓 TOML/JSON 可解析，必需件在位，分层名册与目录一致")
PY
then
  :
else
  echo "FAIL  rock3-base 仓结构与语法"
  fail=1
fi

if rr3_leaf_git_ok rock3-base; then
  rr3_leaf_abs rock3-base
  rr3_leaf_hygiene rock3-base shell
fi

rr3_leaf_cargo rock3-base runtime ws
rr3_leaf_cargo rock3-base ota/rr3-ota-ctl
rr3_leaf_done rock3-base
