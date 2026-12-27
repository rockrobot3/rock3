#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""流水线结构审计自检入口（批553 拆分；批1147 再把断言族拆到
`workflows_audit_cases.py`）：本文件只建夹具、取审计结果、汇总打印，条数以输出为准。"""

import pathlib

import tempfile

import windows_scope
from workflow_catalog import TOOLCHAIN
from workflow_docs import doc_table_problems
from workflow_filter import filter_cases
from workflow_policy import flow_problems, step_problems
from workflow_rules import audit
from workflows_audit_act import _action_cases, _id_cases
from workflows_audit_cases import (
    _cache_cases,
    _cases,
    _esp_image_cases,
    _extra_cases,
    _live_line_cases,
    _pin_cases,
    _scope_cases,
)
from workflows_audit_bads import (
    _cert_cover_bads,
    _doc_table_bads,
    _doc_toolchain_bads,
    _soc_bads,
    _gate_cov_bads,
    _image_platform_bads,
    _tag_anon_sched_bads,
    _unreg_bads,
)
from workflows_audit_policy import _policy_cases
from workflows_audit_boundary import boundary_cases
from workflows_audit_s29 import _s29_cases, _scope_src_cases
from workflows_audit_s30 import _s30_cases
from workflows_audit_s32 import _s32_cases
from workflows_audit_s34 import _s34_cases
from workflows_audit_fixtures import (
    _write_bad,
    _write_flows,
    _write_good,
    _write_limits,
    _write_platforms,
)


def _named_step_cases():
    """`- name:` 后另起 `uses:` 的步骤写法不得逃逸工具链钉版与缓存参数判据。"""
    rel = pathlib.Path("x.yml")
    bad_block = [
        "    steps:",
        "      - name: tc",
        "        uses: dtolnay/rust-toolchain@e3de266d830a87de7ef0d2a8fd0427848d6e58f1",
        "      - name: cache",
        "        uses: ./.github/actions/rust-cache",
    ]
    bad = step_problems(rel, [("a", bad_block)])
    good_block = [
        "    steps:",
        "      - name: tc",
        "        uses: dtolnay/rust-toolchain@e3de266d830a87de7ef0d2a8fd0427848d6e58f1",
        "        with:",
        f'          toolchain: "{TOOLCHAIN}"',
        "      - name: cache",
        "        uses: ./.github/actions/rust-cache",
        "        with:",
        "          workspaces: rock3-base/runtime",
    ]
    return [
        ("命名步内 uses 逃逸工具链钉版被抓", any("工具链未显式钉" in b for b in bad)),
        ("命名步内 uses 逃逸缓存参数被抓", any("缺 workspaces" in b for b in bad)),
        ("命名步内 uses 合规零误报", not step_problems(rel, [("a", good_block)])),
    ]


def _flow_cases():
    """结构性键行内映射 `{…}` 必须点名拒（文本门禁不能失明）。"""
    rel = pathlib.Path("x.yml")
    bad = flow_problems(
        "on: { push: { branches: [main] } }\npermissions: { contents: read }\n", rel
    )
    good = flow_problems(
        "on:\n  push:\n    branches: [main]\npermissions:\n  contents: read\n", rel
    )
    return [
        ("行内映射结构性键被抓", any("行内映射" in b for b in bad)),
        ("块式写法零误报", not good),
    ]


def _doc_dup_cases():
    """文档作业表同一 workflow 重复登记必须点名（重复行会掩盖过期 job 列表）。"""
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        wf = root / ".github" / "workflows"
        wf.mkdir(parents=True)
        (wf / "gate.yml").write_text(
            "name: g\non:\n  push:\n    branches: [main]\n"
            "concurrency:\n  group: g\njobs:\n"
            "  a:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
            "    steps:\n      - run: echo hi\n",
            encoding="utf-8",
        )
        doc = root / "rock3-docs" / "docs-closed" / "process"
        doc.mkdir(parents=True)
        (doc / "ci-workflows.md").write_text(
            "| `gate.yml` | a | y |\n| `gate.yml` | ghost | y |\n", encoding="utf-8"
        )
        bad = doc_table_problems(root, wf)
    return [("文档作业表重复行被抓", any("重复登记" in b for b in bad))]


def self_test():
    """建临时夹具跑 audit 并逐条打印断言结果（条数以输出为准）。"""
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        wf = root / ".github" / "workflows"
        wf.mkdir(parents=True)
        _write_good(wf)
        _write_bad(wf)
        _write_flows(wf)
        _write_limits(wf)
        _write_platforms(wf, root)
        bad = audit(root)
        bad2, bad3, bad4, bad_anon_push = _tag_anon_sched_bads(root, wf)
        bad5, bad6, bad6b = _gate_cov_bads(root, wf)
        bad7, bad7b, bad8, bad9 = _image_platform_bads(root, wf)
        bad10, bad11 = _unreg_bads(root, wf)
        doc_miss, doc_ok = _doc_table_bads(root)
        soc_miss, soc_leg, soc_blank, soc_gen, soc_mis, soc_stale, soc_ok = _soc_bads(root)
        bads = {
            "tags": bad2,
            "anon": bad3,
            "sched": bad4,
            "anon_push": bad_anon_push,
            "doc_miss": doc_miss,
            "doc_tc": _doc_toolchain_bads(root),
            "cert": _cert_cover_bads(root),
            "soc_miss": soc_miss,
            "soc_leg": soc_leg,
            "soc_blank": soc_blank,
            "soc_gen": soc_gen,
            "soc_mis": soc_mis,
            "soc_stale": soc_stale,
            "soc_ok": soc_ok,
            "doc_ok": doc_ok,
            "gate": bad5,
            "cov": bad6,
            "unreg": bad6b,
            "image": bad7,
            "image_alias": bad7b,
            "refs": bad8,
            "plat": bad9,
            "integ_unreg": bad10,
            "plat_unreg": bad11,
        }

    cases = _cases(bad)
    cases += _extra_cases(bads)
    cases += _pin_cases()
    cases += _live_line_cases()
    cases += _esp_image_cases()
    cases += _cache_cases()
    cases += _scope_cases()
    cases += _policy_cases()
    cases += boundary_cases()
    cases += _action_cases()
    cases += _id_cases()
    cases += windows_scope.selftest_cases()
    cases += filter_cases()
    cases += _s29_cases()
    cases += _scope_src_cases()
    cases += _s30_cases()
    cases += _s32_cases()
    cases += _s34_cases()
    cases += _named_step_cases()
    cases += _flow_cases()
    cases += _doc_dup_cases()
    for name, ok in cases:
        print(("PASS  " if ok else "FAIL  ") + name)
    return 0 if all(ok for _, ok in cases) else 1
