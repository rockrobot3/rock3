#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""FFI/unsafe 允许面白名单门（D3）：把 unsafe 安全边界收口到文件级白名单。

判据：
- 扫面口径复用 unsafe_ledger（生产面 Rust，跳过 tests/target/.embuild 等）；
- 机制核面（mechanisms/kernel/atoms）出现任何 unsafe 即红（恒 0）；
- 台账 `ci/baseline/ffi-boundary.txt` 逐文件登记 `<文件> | <归属说明>`：
  源码有但未登记（新允许面）、台账陈旧（源码已无）、说明空、缺台账均红；
- 自检：好例零误报 + 未登记/陈旧/机制核/缺说明/缺台账五类反证必红。

用法：ffi_boundary.py [--root .] [--self-test]
"""

import pathlib
import tempfile

from unsafe_ledger import _is_mech, scan_prod_files

LEDGER = "ci/baseline/ffi-boundary.txt"


def _scan(root):
    got, mech = {}, []
    for rel, n in scan_prod_files(root).items():
        if _is_mech(rel):
            mech.append(f"{rel}: {n} 处 unsafe（机制核必须 0）")
        else:
            got[rel] = n
    return got, mech


def _ledger(root):
    from gate_entry import pipe_rows

    rows, errs = pipe_rows(root, LEDGER)
    out = {}
    for i, rel, why, sep in rows:
        if not sep or not rel.endswith(".rs") or not why:
            errs.append(f"{LEDGER}:{i}: 行形坏（需 `<文件.rs> | <归属说明>`）")
            continue
        out[rel] = why
    return out, errs


def _cmp(got, led):
    msgs = []
    for rel in sorted(set(got) | set(led)):
        if rel in got and rel not in led:
            msgs.append(f"未登记 unsafe 允许面 {rel}（{got[rel]} 处）——收口边界或同批改账")
        elif rel not in got and rel in led:
            msgs.append(f"台账陈旧 {rel}：源码已无 unsafe（同批删账）")
    return msgs


def _check(root):
    got, mech = _scan(root)
    led, errs = _ledger(root)
    return errs + mech + _cmp(got, led)


def _fixture(d):
    p = d / "rock3-base/prod.rs"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("fn f() { unsafe { } }\n", encoding="utf-8")
    led = d / LEDGER
    led.parent.mkdir(parents=True, exist_ok=True)
    led.write_text("rock3-base/prod.rs | 平台 FFI 边界\n", encoding="utf-8")


def _self_test():
    with tempfile.TemporaryDirectory() as td:
        d = pathlib.Path(td)
        _fixture(d)
        if _check(d):
            print(f"FAIL  self-test 好例误报: {_check(d)[:2]}")
            return 1
        from gate_entry import expect_err

        extra = d / "rock3-base/extra.rs"
        extra.write_text("fn g() { unsafe { } }\n", encoding="utf-8")
        if not expect_err(d, _check, "未登记", "未登记允许面"):
            return 1
        extra.unlink()
        (d / "rock3-base/prod.rs").write_text("fn f() {}\n", encoding="utf-8")
        if not expect_err(d, _check, "陈旧", "陈旧账"):
            return 1
        _fixture(d)
        mech = d / "rock3-base/runtime/kernel/x.rs"
        mech.parent.mkdir(parents=True, exist_ok=True)
        mech.write_text("fn m() { unsafe { } }\n", encoding="utf-8")
        if not expect_err(d, _check, "机制核", "机制核 unsafe"):
            return 1
        mech.unlink()
        (d / LEDGER).write_text("rock3-base/prod.rs |\n", encoding="utf-8")
        if not expect_err(d, _check, "行形坏", "缺说明"):
            return 1
        (d / LEDGER).unlink()
        if not expect_err(d, _check, "缺台账", "缺台账"):
            return 1
    print("PASS  self-test 好例零误报 + 未登记/陈旧/机制核/缺说明/缺台账必红")
    return 0


if __name__ == "__main__":
    from gate_entry import plain_cli as rr3_cli

    raise SystemExit(
        rr3_cli(
            _check,
            _self_test,
            "PASS  ffi_boundary: unsafe 允许面白名单逐件在册，机制核恒 0",
        )
    )
