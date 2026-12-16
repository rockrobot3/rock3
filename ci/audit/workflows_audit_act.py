#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""复合动作与步骤契约的断言族（批1153 自 `workflows_audit_cases.py` 按职责拆出）。

拆出理由与批1147 同型：用例族文件到 402 行越过 ⑯ 的 400 管理档。本件只放"机制层
契约"的用例——动作输入/输出的死面（`action_io`）与空壳 step id
（`workflow_policy.dead_id_problems`），夹具自带，不读仓。

条数以 `workflows_audit.py --self-test` 的输出为准（不在此处维护数字）。
"""

import pathlib

import action_io
from workflow_policy import dead_id_problems


def _action_cases():
    """复合动作契约（批1151/1152）：哑参、读未声明输出、死输出、死输入四向点名。

    机制层收在 `.github/actions/*` 之后，断链不再表现为"流水线文本里少了命令"，而是
    "参数没人接、输出恒为空"——两者都不会让 job 变红，只能靠对表抓。
    """
    import tempfile

    act = (
        "name: demo\ninputs:\n  a:\n    description: x\n  b:\n    default: ''\n"
        "outputs:\n  o:\n    description: y\nruns:\n  using: composite\n"
    )
    good = (
        "jobs:\n  j:\n    steps:\n"
        "      - uses: ./.github/actions/demo\n        id: d\n"
        "        with:\n          a: 1\n"
        "      - run: echo ${{ steps.d.outputs.o }}\n"
    )
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        d = root / ".github" / "actions" / "demo"
        d.mkdir(parents=True)
        (d / "action.yml").write_text(act, encoding="utf-8")
        wf = root / ".github" / "workflows"
        wf.mkdir(parents=True)
        rel = pathlib.Path("x.yml")
        dead = good.replace("      - run: echo ${{ steps.d.outputs.o }}\n", "")
        (wf / "x.yml").write_text(dead, encoding="utf-8")
        dead_bad = action_io.dead_problems(root, wf)
        (wf / "x.yml").write_text(good, encoding="utf-8")
        dead_ok = action_io.dead_problems(root, wf)
        return [
            ("动作契约定表零误报", not action_io.problems(good, rel, root)),
            ("哑参（未声明输入）被抓",
             any("未声明的输入 c" in b
                 for b in action_io.problems(good.replace("          a: 1",
                                                          "          a: 1\n          c: 2"),
                                             rel, root))),
            ("读未声明输出被抓",
             any("声明的输出" in b
                 for b in action_io.problems(good.replace("outputs.o", "outputs.zzz"),
                                             rel, root))),
            ("死输出被抓", any("没有任何 workflow 读取" in b for b in dead_bad)),
            ("有消费者的输出零误报", not dead_ok),
            ("死输入（预留旋钮）被抓",
             any("预留旋钮" in b for b in action_io.dead_inputs(
                 _write_knob(root, act), wf))),
        ]


def _write_knob(root, act):
    """给夹具动作补一个没人传的输入（死输入判据的注入点），返回同一 root。"""
    (root / ".github" / "actions" / "demo" / "action.yml").write_text(
        act.replace("  b:\n    default: ''\n",
                    "  b:\n    default: ''\n  knob:\n    description: x\n"),
        encoding="utf-8",
    )
    return root


def _id_cases():
    """空壳 step id（批1153）：`id:` 只承载"下游要读我"的承诺，没人引用即死面。"""
    rel = pathlib.Path("x.yml")
    ok = (
        "jobs:\n  j:\n    steps:\n      - run: echo hi\n        id: s\n"
        "      - run: echo ${{ steps.s.outcome }}\n"
    )
    dead = "jobs:\n  j:\n    steps:\n      - run: echo hi\n        id: ghost\n"
    return [
        ("step id 有引用零误报", not dead_id_problems(ok, rel)),
        ("空壳 step id 被抓", any("空壳 id" in b for b in dead_id_problems(dead, rel))),
    ]
