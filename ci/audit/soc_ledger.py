# SPDX-License-Identifier: Apache-2.0
"""芯片表 ↔ 流水线覆盖账（批1085 立账，批1086 收紧行形，批1087 收口豁免；
批1087 自 `workflow_rules.py` 按职责拆出：那边到 404 行撞 ⑯ 管理档，本片
独立成篇——"账对不对得上"与"workflow 结构合不合规"本就是两类判据）。

判据只回答一个问题：`rock3-hardware/soc/*.toml` 每张平台表，是否在
`ci/baseline/soc-coverage.txt` 里指名了**真在验它的 job**。行形唯一：
`<芯片> | jobs: <job 名>, …`，每条腿逐名在 `.github/workflows/*.yml` 的
job 集合里验在场；没有"豁免"行形（自由文本连钻取不存在都验不出）。
"""

from workflow_common import jobs_of

SOC_LEDGER = "ci/baseline/soc-coverage.txt"


def soc_job_names(root):
    """全部 workflow 的 job 名集合：台账里的覆盖腿按名字在此验在场。"""
    names = set()
    for p in sorted((root / ".github" / "workflows").glob("*.yml")):
        names.update(n for n, _ in jobs_of(p.read_text(encoding="utf-8")))
    return names


def soc_spec_problems(where, spec, jobs):
    """台账一行的覆盖声明：`jobs: a, b`——每条腿逐名在真流水线 job 里验在场。

    `where` 是 `账:行号`（文案要能直接跳到出错那一行）；`jobs` 是全流水线 job 名
    集合。批1087 收口 `exempt:` 那一路：它只认"理由非空"，写了不存在的钻取也
    照过（本仓真实事故：Pi 行曾写"gate ①b 的 pi4b / pi4b-host / pi4b-solo
    drills"，`ci/` 下根本没有这三样）。豁免只能是"指名谁真的在验"——例如 Pi
    表由 gate 的 `conventions` 作业经 rrd 装载期用例（真仓平台册）验。
    """
    kind, _, rest = spec.partition(":")
    kind, rest = kind.strip(), rest.strip()
    if kind != "jobs":
        return [
            f"{where} 行形须 `<芯片> | jobs: <job 名>, …`"
            "（豁免不写自由文本，须指名真在验的作业）"
        ]
    legs = [s.strip() for s in rest.split(",") if s.strip()]
    if not legs:
        return [f"{where} `jobs:` 后须至少列一条覆盖腿"]
    return [
        f"{where} 覆盖腿 {l} 在流水线里不存在（job 已删或改名，台账过期）"
        for l in legs
        if l not in jobs
    ]


def soc_ledger_problems(root):
    r"""芯片表 ↔ 流水线覆盖账：每张平台表必须在账上有一行**可验的**覆盖声明。

    为什么需要："每个芯片平台的环境都要在流水线里验证"是核心工程思想，而此前
    没有任何判据：新增一张芯片表（或删掉某条腿）不会有门变红——覆盖缺口只在
    有人去数时才看得见。批1085 立账时行形是自由文本（写了什么都能过），批1086
    收紧到 `jobs:`/`exempt:` 两种，批1087 连 `exempt:` 一起收口：自由文本连
    "钻取根本不存在"都验不出，豁免必须落到"谁在验"。

    台账指向的表必须存在（过期行点名），表缺行即红；台账缺失即门禁失效
    （fail-closed）。
    """
    soc_dir = root / "rock3-hardware" / "soc"
    ledger = root / SOC_LEDGER
    if not soc_dir.is_dir():
        return []  # 夹具/叶仓没有芯片表：对表只在伞仓执行（CLI 打 SKIP 明说）
    chips = sorted(p.stem for p in soc_dir.glob("*.toml"))
    if not chips:
        return ["rock3-hardware/soc/ 无平台表（芯片覆盖账的分母为空，门禁失效）"]
    if not ledger.is_file():
        return [f"缺 {SOC_LEDGER}（芯片覆盖账缺失：每张平台表都要登记验它的作业）"]
    jobs = soc_job_names(root)
    bad, seen = [], set()
    for i, line in enumerate(ledger.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        chip, _, spec = line.partition("|")
        chip, spec = chip.strip(), spec.strip()
        where = f"{SOC_LEDGER}:{i}"
        if not chip or not spec:
            bad.append(f"{where} 行形须 `<芯片> | jobs: <job 名>, …`")
            continue
        seen.add(chip)
        bad.extend(soc_spec_problems(where, spec, jobs))
        if chip not in chips:
            bad.append(f"{where} 指向不存在的平台表 {chip}.toml（过期行）")
    bad.extend(
        f"平台表 {c}.toml 未入芯片覆盖账（新芯片须同批登记验它的作业）"
        for c in chips
        if c not in seen
    )
    return bad
