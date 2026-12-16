# SPDX-License-Identifier: Apache-2.0
"""复合动作的输入/输出契约对表（批1151）：workflow 只能给动作声明过的输入，
也只能读它声明过的输出。

为什么需要：`.github/actions/*` 是机制层——缓存入口（rust-cache）、子模块远端策略
（submodules）、esp 工具链与 IDF 树、有界重试/防抖重跑（guarded-run、apt-retry）都
收在这里；但它**不在 actionlint 的扫面内**（actionlint 默认只审 workflow）。策略
收进动作之后，断链形态变成两种哑故障：
- 动作删/改输入 → workflow 里的 `with:` 成了哑参，GitHub 只打一条 warning，job 照绿；
- 动作删输出 → `steps.<id>.outputs.<key>` 恒为空，靠它分支的步骤静默走空值分支。
两者都不会让任何门变红，正是"机制单点"最怕的回退形态。

判据（文本扫描，与 workflow 侧同口径，不做 YAML 解析）：
- 动作声明面 = `action.yml` 顶层 `inputs:`/`outputs:` 下 2 空格缩进的键；
- 调用面 = workflow 里 `uses: ./.github/actions/<名>` 的步骤：`with:` 子键必须已声明，
  动作无 `inputs:` 时任何 `with:` 都是哑参；
- 读取面 = 全文 `steps.<id>.outputs.<k>`，`<id>` 绑定到本地动作时 `<k>` 必须已声明；
  `<id>` 绑到第三方 action（如 actions/cache）不在本判据范围（其声明面不在本仓）。
"""

import pathlib
import re

from workflow_common import jobs_of
from workflow_policy import _step_at, _step_parts

KEY = re.compile(r"^  ([A-Za-z0-9_-]+):\s*$")
USES = re.compile(r"^\s*-?\s*uses:\s*\./\.github/actions/([A-Za-z0-9_-]+)\s*$")
REF = re.compile(r"steps\.([A-Za-z0-9_-]+)\.outputs\.([A-Za-z0-9_-]+)")


def declared(path):
    """动作声明面：`inputs:` / `outputs:` 下的 2 空格缩进键集合。"""
    ins, outs, cur = set(), set(), None
    for line in path.read_text(encoding="utf-8").splitlines():
        if re.match(r"^inputs:\s*$", line):
            cur = ins
            continue
        if re.match(r"^outputs:\s*$", line):
            cur = outs
            continue
        if cur is None:
            continue
        m = KEY.match(line)
        if m:
            cur.add(m.group(1))
        elif line.strip() and not line.startswith("  "):
            cur = None
    return ins, outs


def _calls(block):
    """一个 job 块里的本地动作调用：[(动作名, 步骤自身键, with 子键)]。"""
    out = []
    for i, line in enumerate(block):
        m = USES.match(line)
        if not m:
            continue
        own, with_ = _step_parts(_step_at(block, i))
        out.append((m.group(1), own, with_))
    return out


def problems(text, rel, root):
    """workflow ↔ 本地复合动作的输入/输出对表（返回问题列表，空=合规）。"""
    bad = []
    ids = {}
    for job, block in jobs_of(text):
        for name, own, with_ in _calls(block):
            path = root / ".github" / "actions" / name / "action.yml"
            if not path.is_file():
                bad.append(f"{rel} job {job} 引用不存在的本地动作 ./.github/actions/{name}")
                continue
            ins, _ = declared(path)
            if own.get("id"):
                ids[own["id"]] = (name, path)
            for key in with_:
                if key not in ins:
                    bad.append(
                        f"{rel} job {job} 给 ./.github/actions/{name} 传了未声明的输入 "
                        f"{key}（哑参：GitHub 只在日志里 warning，job 照绿）"
                    )
    for sid, key in set(REF.findall(text)):
        hit = ids.get(sid)
        if not hit:
            continue
        name, path = hit
        _, outs = declared(path)
        if key not in outs:
            bad.append(
                f"{rel} steps.{sid}.outputs.{key} 不是 ./.github/actions/{name} 声明的输出"
                "（恒为空值：依赖它的分支会静默走空值）"
            )
    return bad


def _usage(wf_dir):
    """各 workflow 对本仓动作的使用面：({动作: 传过的输入}, {(动作, 读过的输出)})。

    输入/输出的死面判据共用这一份采集：两处各扫一遍必然出现"一边算到一边没算到"，
    而这类判据的错法就是**假红**——判据自己先自证。
    """
    ins, outs = {}, set()
    for wf in wf_dir.glob("*.yml"):
        text = wf.read_text(encoding="utf-8")
        ids = {}
        for _, block in jobs_of(text):
            for name, own, with_ in _calls(block):
                ins.setdefault(name, set()).update(with_)
                if own.get("id"):
                    ids[own["id"]] = name
        for sid, key in REF.findall(text):
            if sid in ids:
                outs.add((ids[sid], key))
    return ins, outs


def dead_problems(root, wf_dir):
    """声明了却没人读的输出（批1151）：本仓禁止"预留面"，死输出就是死机制。

    动作输出只服务本仓 workflow（无外部消费者），声明未被任何 workflow 读取即红——
    它和多写一条空分支等价：读者以为有人在用，改动时还会为它保留兼容。
    """
    _, used = _usage(wf_dir)
    bad = []
    for path in sorted((root / ".github" / "actions").glob("*/action.yml")):
        name = path.parent.name
        _, outs = declared(path)
        for key in sorted(outs):
            if (name, key) not in used:
                bad.append(
                    f"./.github/actions/{name} 声明输出 {key} 但没有任何 workflow 读取"
                    "（死面：要么接上消费者，要么删声明）"
                )
    return bad


def dead_inputs(root, wf_dir):
    """声明了却没人传的输入（批1152）：预留旋钮同样是死面，而且更危险。

    死输出只是没人读；死输入会让读者**以为某条路被验证过**——`extra-dirs` 就是这么
    活下来的：三拍实测零到负收益、调用点全撤，输入与两条分派却留着，于是"target
    缓存"看起来仍是可用能力。判据：声明的输入必须至少有一个调用方传它。
    """
    used, _ = _usage(wf_dir)
    bad = []
    for path in sorted((root / ".github" / "actions").glob("*/action.yml")):
        name = path.parent.name
        ins, _ = declared(path)
        for key in sorted(ins):
            if key not in used.get(name, set()):
                bad.append(
                    f"./.github/actions/{name} 声明输入 {key} 但没有任何 workflow 传它"
                    "（预留旋钮：要么接上调用点，要么删声明）"
                )
    return bad
