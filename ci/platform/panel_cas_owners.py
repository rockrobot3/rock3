# SPDX-License-Identifier: Apache-2.0
"""面板清单 cas=required 声明 ↔ owner 实现一致性校验（N-22）。

每条必填 CAS 写口须在 owner 源码落位机读冲突/期望旧值判据，防目录声明与
执行器实现脱节。
"""

# 条目 id → (owner 源文件相对路径, 必须出现的机读判据标记)
CAS_OWNERS = {
    "host.act.relay": ("rock3-modules/rr3-act/src/rpc.rs", "cas_conflict"),
    "host.mod.key_set": (
        "rock3-modules/rr3-interact/src/adapters/panel/secrets.rs",
        "rr3_secrets_cas",
    ),
    "host.mod.brain_ops_set": (
        "rock3-modules/rr3-brain/src/rpc/ops.rs",
        "cas_conflict",
    ),
    "host.mod.brain_model_set": (
        "rock3-modules/rr3-brain/src/rpc/model.rs",
        "expected_active",
    ),
    "host.cfg.domain": (
        "rock3-base/runtime/services/rrd/src/domain_write/params.rs",
        "expected",
    ),
    "host.act.volume": (
        "rock3-modules/rr3-interact/src/adapters/panel/exec/volume.rs",
        "cas_conflict",
    ),
}


def cas_owner_errors(entries, root):
    errs = []
    required = {e["id"] for e in entries if e.get("cas") == "required"}
    for eid in sorted(required - CAS_OWNERS.keys()):
        errs.append(f"cas=required 条目 {eid} 无 owner CAS 声明")
    for eid, (rel, marker) in CAS_OWNERS.items():
        if eid not in required:
            continue
        path = root / rel
        if not path.is_file():
            errs.append(f"cas=required 条目 {eid} 的 owner 源文件缺失: {rel}")
        elif marker not in path.read_text(encoding="utf-8"):
            errs.append(f"cas=required 条目 {eid} 的 owner 实现缺 {marker}: {rel}")
    return errs
