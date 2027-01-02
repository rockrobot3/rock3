#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""门禁自身健康门（G3）：禁静默 SKIP、管道判红可传播、步骤函数全接线。

判据：
1. `ci/steps/*.sh` 里做 `command -v python3` 探测时，必须走 `rr3_need_tool`
   （CI 缺工具即红）或自带 `RR3_CI_STRICT` / `fail-closed` 判据；裸 SKIP 回潮即红；
2. `ci/check.sh` 必须启用 `pipefail`（否则 run_audit/run_tests 的失败被 tee 吞掉）；
3. `ci/steps/*.sh` 内全部 `rr3_step_*` 函数必须在 `ci/check.sh` 有调用（接线不漏步）；
4. `run_audit`/`run_tests` 行不得用 `|| true` 吞失败（不放松口径）；
5. 自检：好例零误报 + 静默 SKIP/缺 pipefail/漏接线/吞失败四类反证必红。

用法：gate_health.py [--root .] [--self-test]
"""

import pathlib
import re
import tempfile

STEP_FN = re.compile(r"^(rr3_step_[0-9a-z]+)\(\)", re.M)
SWALLOW = re.compile(r"\brun_(?:audit|tests)\b[^\n]*\|\|\s*true\b")


def _steps(root):
    d = root / "ci" / "steps"
    return sorted(d.glob("*.sh")) if d.is_dir() else []


def _step_check(p):
    txt = p.read_text(encoding="utf-8", errors="ignore")
    errs = []
    if "command -v python3" in txt and not any(
        k in txt for k in ("rr3_need_tool", "RR3_CI_STRICT", "fail-closed")
    ):
        errs.append(f"{p.name}: python3 缺位分支未走 rr3_need_tool（CI 内禁静默 SKIP）")
    for i, line in enumerate(txt.splitlines(), 1):
        if SWALLOW.search(line):
            errs.append(f"{p.name}:{i}: run_audit/run_tests 被 || true 吞失败")
    return errs


def _check(root):
    steps = _steps(root)
    if not steps:
        return ["ci/steps/*.sh 为空（门禁步骤体缺失）"]
    chk = root / "ci" / "check.sh"
    ctxt = chk.read_text(encoding="utf-8", errors="ignore") if chk.is_file() else ""
    errs = [] if "pipefail" in ctxt else ["ci/check.sh 缺 pipefail（判红通路可被 tee 吞掉）"]
    for p in steps:
        errs += _step_check(p)
        for m in STEP_FN.finditer(p.read_text(encoding="utf-8", errors="ignore")):
            if m.group(1) not in ctxt:
                errs.append(f"{p.name}: {m.group(1)} 未在 ci/check.sh 调用（接线漏步）")
    return errs


def _fixture(d):
    (d / "ci" / "steps").mkdir(parents=True, exist_ok=True)
    (d / "ci" / "check.sh").write_text(
        "set -o pipefail\nrr3_step_1\n", encoding="utf-8"
    )
    (d / "ci" / "steps" / "1.sh").write_text(
        "rr3_step_1() {\n  command -v python3 >/dev/null 2>&1\n"
        "  rr3_need_tool python3 gate || return 0\n  run_audit x true\n}\n",
        encoding="utf-8",
    )


def _self_test():
    from gate_entry import expect_err

    cases = [
        ("step", "1.sh", "  rr3_need_tool python3 gate || return 0\n", "  printf 'SKIP python3 缺位'\n", "静默 SKIP"),
        ("check", "check.sh", "set -o pipefail\n", "set -e\n", "缺 pipefail"),
        ("step", "1.sh", "rr3_step_1() {", "rr3_step_2() {", "漏接线"),
        ("step", "1.sh", "  run_audit x true\n", "  run_audit x true || true\n", "吞失败"),
    ]
    for kind, name, old, new, label in cases:
        with tempfile.TemporaryDirectory() as td:
            d = pathlib.Path(td)
            _fixture(d)
            p = d / "ci" / ("check.sh" if kind == "check" else "steps/" + name)
            p.write_text(p.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
            if not expect_err(d, _check, "", label):
                return 1
    with tempfile.TemporaryDirectory() as td:
        d = pathlib.Path(td)
        _fixture(d)
        if _check(d):
            print(f"FAIL  self-test 好例误报: {_check(d)[:2]}")
            return 1
    print("PASS  self-test 好例零误报 + 静默 SKIP/缺 pipefail/漏接线/吞失败必红")
    return 0


if __name__ == "__main__":
    from gate_entry import plain_cli as rr3_plain_cli

    raise SystemExit(rr3_plain_cli(_check, _self_test, "PASS  gate_health: 步骤接线/pipefail/禁静默 SKIP 全过"))
