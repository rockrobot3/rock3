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
    "deploy/ota-targets.toml",
    "deploy/sources.toml",
    "deploy/deploy-chain.toml",
    "messaging/topics.toml",
    "panel/protocol.schema.json",
    "panel/capability.schema.json",
    "panel/examples/protocol-succeeded-valid.json",
    "panel/examples/protocol-reconnect-valid.json",
    "panel/examples/protocol-failed-valid.json",
    "panel/examples/capability-valid.json",
    "terminal/protocol.schema.json",
    "terminal/examples/terminal-request-turn-text-valid.json",
    "terminal/examples/terminal-response-error-valid.json",
    "terminal/examples/terminal-event-status-valid.json",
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

try:
    import re
    ota = tomllib.loads((root / "deploy/ota-targets.toml").read_text(encoding="utf-8"))
    if ota.get("schema_version") != 1 or ota.get("schema") != "ota-targets":
        bad.append("ota-targets.toml schema_version/schema 不符")
    rows = ota.get("target") or []
    tok = re.compile(r"[a-z0-9][a-z0-9._-]{0,31}")
    ids, pairs = [], set()
    for row in rows:
        for key in ("id", "platform", "board", "machine"):
            if not isinstance(row.get(key), str) or not tok.fullmatch(row[key]):
                bad.append(f"ota-targets.toml {key} 非法: {row.get(key)!r}")
        if not isinstance(row.get("asset_supported"), bool):
            bad.append(f"ota-targets.toml asset_supported 必须 bool: {row.get('id')!r}")
        ids.append(row.get("id"))
        pairs.add((row.get("platform"), row.get("board")))
    if len(ids) != len(set(ids)) or len(pairs) != len(rows):
        bad.append("ota-targets.toml target id 或 platform/board 重复")
    manifest = tomllib.loads((root / "deploy/image-manifest.toml").read_text(encoding="utf-8"))
    mids = {t.get("id") for t in manifest.get("target", [])}
    if set(ids) != mids:
        bad.append(f"ota-targets.toml 与 image-manifest 目标集不一致: {sorted(set(ids) ^ mids)}")
    hw = root.parent / "rock3-hardware" / "machines"
    if hw.is_dir():
        for machine in {r.get("machine") for r in rows}:
            if not (hw / f"{machine}.toml").is_file():
                bad.append(f"ota-targets.toml machine 档案缺失: {machine}")
except Exception as exc:  # noqa: BLE001 —— 缺件/语法已在上面点名
    bad.append(f"ota-targets.toml 校验失败: {exc}")

try:
    src = tomllib.loads((root / "deploy/sources.toml").read_text(encoding="utf-8"))
    if src.get("schema_version") != 1 or src.get("schema") != "sources":
        bad.append("sources.toml schema_version/schema 不符")
    kinds = src.get("kinds") or []
    if not isinstance(kinds, list) or sorted(kinds) != ["github_pages", "release", "server"]:
        bad.append(f"sources.toml kinds 须为封闭三值: {kinds!r}")
    srv = src.get("server") or {}
    if (srv.get("status") != "reserved" or srv.get("proxy_redirect") != "off"
            or not isinstance(srv.get("domain"), str) or not srv.get("domain")
            or not str(srv.get("base_path", "")).startswith("/")
            or not str(srv.get("base_path", "")).endswith("/")
            or not srv.get("tls") or not srv.get("alerts")):
        bad.append("sources.toml [server] 预埋面不完整（domain/base_path/status=reserved/"
                   "proxy_redirect=off/tls/alerts）")
    rows = src.get("source") or []
    ids, usable_kinds = set(), set()
    for row in rows:
        rid, kind = row.get("id"), row.get("kind")
        host, base = row.get("host"), str(row.get("base_url", ""))
        if not isinstance(rid, str) or not tok.fullmatch(rid) or rid in ids:
            bad.append(f"sources.toml source id 非法或重复: {rid!r}")
        ids.add(rid)
        if kind not in ("github_pages", "release", "server"):
            bad.append(f"sources.toml source {rid!r} kind 非法: {kind!r}")
        if not isinstance(host, str) or not host or not base.startswith(f"https://{host}/"):
            bad.append(f"sources.toml source {rid!r} host/base_url 不匹配")
        ch = row.get("channels") or []
        if not isinstance(ch, list) or not ch or any(c not in ("stable", "edge") for c in ch):
            bad.append(f"sources.toml source {rid!r} channels 非法: {ch!r}")
        if kind == "server":
            if row.get("status") != "reserved" or host != srv.get("domain") or \
                    not base.startswith(f"https://{srv.get('domain')}{srv.get('base_path', '')}"):
                bad.append(f"sources.toml source {rid!r} server 须 reserved 且对齐 [server] 占位")
        elif row.get("status") != "declared":
            bad.append(f"sources.toml source {rid!r} status 须 declared")
        else:
            usable_kinds.add(kind)
    if not {"github_pages", "release"} <= usable_kinds:
        bad.append(f"sources.toml 可用源缺 github_pages/release 任一面: {sorted(usable_kinds)}")
except Exception as exc:  # noqa: BLE001 —— 缺件/语法已在上面点名
    bad.append(f"sources.toml 校验失败: {exc}")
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
