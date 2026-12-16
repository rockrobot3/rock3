# SPDX-License-Identifier: Apache-2.0
"""流水线结构审计·自检面反向对表（批1146 自 `workflow_policy.py` 按职责拆出）：
`ci/audit/*.py` 里真实现了 `--self-test` 的件，必须被 CI/门禁按名跑，或入豁免表
写清"谁在替它跑"——判据的判定环自己坏了，CI 侧不会有任何回执。

拆出理由与 `workflow_filter.py`（批1106）同型：`workflow_policy.py` 到 396 行，
离 ⑯ 的 400 管理档只剩 4 行，任何一条新策略都会把拆分变成紧急事项。本件只回答
"自检面有没有被执法"，与引用/权限/缓存/产物策略无关。

入口：`workflows_audit.py`（`audit()` 内调用 `cert_cover_problems`）。
"""

import ast
import pathlib
import re

SELF_FLAG = "--self-test"
SELF_FILE = re.compile(r"[\w./-]+\.(?:py|sh)")
COVER_REL = "ci/baseline/selftest-cover.txt"


def _selftest_files(root):
    """`ci/audit/*.py` 里**真的实现了** `--self-test` 入口的判据件。

    用 AST 认常量（`"--self-test" in argv` 之类），不按纯文本扫：首版按文本扫，
    把只在说明/注释里提到开关的模块（`workflow_rules` 等）和"调用别人自检"的入口
    （`check.sh`/`steps/*.sh`）全判成"有自检"，一次出 17 条假阳性——判据先自证
    又一次。`.sh` 面不纳入：shell 的开关判定形态太杂（`case`/`[ ]`/`$1` 三种），
    文本判会持续误报；sh 判据件的可达性已由 `wiring_audit` 与 `GATE_STEPS` 正向
    覆盖（批1136 如实记范围）。
    """
    out = set()
    # 本文件持有 `SELF_FLAG` 常量本身（AST 会把它当"实现了入口"），排除自身。
    me = pathlib.Path(__file__).resolve()
    for p in (root / "ci" / "audit").glob("*.py"):
        if p.resolve() == me:
            continue
        try:
            tree = ast.parse(p.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        if any(
            isinstance(n, ast.Constant) and n.value == SELF_FLAG for n in ast.walk(tree)
        ):
            out.add(p.relative_to(root).as_posix())
    return out


def _named_runs(root, wf_dir):
    """CI/门禁里**按名**跑自检的件名集合（同行须同时出现自检开关与文件名）。"""
    files = list(wf_dir.glob("*.yml")) + [root / "ci" / "check.sh"]
    files += list((root / "ci" / "steps").glob("*.sh"))
    names = set()
    for f in files:
        if not f.is_file():
            continue
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            if SELF_FLAG in line:
                names.update(m.rsplit("/", 1)[-1] for m in SELF_FILE.findall(line))
    return names


def _load_cover(path):
    """豁免表 → {路径: 理由}；文件缺失返回空（CI 匿名检出仍有本表）。"""
    if not path.is_file():
        return {}
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        key, _, why = line.partition("|")
        out[key.strip()] = why.strip()
    return out


def cert_cover_problems(root, wf_dir):
    """自检面反向对表（批1136）：带 `--self-test` 的件必须被 CI/门禁按名跑，或入豁免表。

    `gate_problems` 只做正向（scripts 里出现的自检步必须入册），没人回答"入册之外
    还有哪些件有自检却从没在 CI 跑"。2026-12-16 实测一次抓到 5 件（全部只在本地
    跑过）——判据的判定环自己坏了，CI 侧毫无回执。本函数补这一半：
    表格外漏跑件即红；表内条目若已能按名跑（过期）亦红；理由留白同样红。
    """
    named = _named_runs(root, wf_dir)
    allow = _load_cover(root / COVER_REL)
    bad = []
    for rel in sorted(_selftest_files(root)):
        if rel.rsplit("/", 1)[-1] in named:
            if rel in allow:
                bad.append(f"{COVER_REL} 豁免过期：{rel} 已按名在 CI/门禁跑（删行）")
            continue
        if rel not in allow:
            bad.append(
                f"{rel} 带 {SELF_FLAG} 却不在 CI/门禁按名跑"
                f"（补 gate 自检步，或入 {COVER_REL} 写清谁在替它跑）"
            )
        elif not allow[rel]:
            bad.append(f"{COVER_REL} 豁免理由为空：{rel}")
    return bad
