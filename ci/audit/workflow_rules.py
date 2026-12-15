# SPDX-License-Identifier: Apache-2.0
"""GitHub 流水线结构审计·步表对表核：五芯片覆盖 / 判据入口钉住 / 双向防漏，
以及全 workflow 的判据调度（workflow_problems）与入口（audit）。

判据（文本扫描，不做 YAML 解析——workflow 由本仓独占维护，形状稳定）：
- platforms.yml 的五芯片矩阵腿（英特尔/AMD x86_64、瑞芯微 aarch64、进迭时空
  riscv64、esp32、esp32s3）缺任一即红，腿内验证脚本缺一即红；riscv-image
  构建门（腿 + 脚本）同样钉住：覆盖缩水不能只靠评审记得。
- 判据入口按名钉住（门禁主线 / 集成腿 / 覆盖率 / buildroot 镜像面）：入口被
  换成 echo 时 job 名与超时全在、流水线照样绿——名存实亡的空转形态。
- 双向防漏（批945/947）：防删之外还要防加——活行脚本调用的 token 必须已入
  步表（GATE_STEPS / INTEGRATION_STEPS / CHIP_MATRIX+JOB_STEPS），批942 补的
  四条漏册与 matrix 腿即"加了步忘了登记，被删无人知"的实证。
- 每个 workflow 必须有顶层 `concurrency:`（同 ref 重复跑互相踩是历史事故源）；
  每个 job 必须有 `timeout-minutes:`（挂死不能烧满 6 小时默认额度）。
- publish.yml 的发布面完整性（五腿 / merge 三架构 / 固件与 distro 资产集）与
  buildroot.yml 的正式制品托管面，判据在 [`workflow_release.py`](workflow_release.py)
  ——只在 tag 暴露，独立成篇。
- 触发范围 / action 版本矩阵 / 工具链与缓存参数 / ESP 镜像钉版 / 权限与失败
  显形，判据在 [`workflow_policy.py`](workflow_policy.py)（批947 按职责拆出）。

入口：`workflows_audit.py`（CLI）与 `workflows_audit_selftest.py`（自检）。
锚定数据（action 矩阵 / 芯片矩阵 / 各 job 判据入口）住 `workflow_catalog.py`，
本文件只留判据逻辑（批582 下沉，恢复单文件行数余量）。
"""

import re

import image_scope
import windows_scope
from workflow_common import jobs_of, live_needle
from workflow_graph import graph_problems
from workflow_policy import (
    esp_image_problems,
    skip_doc_problems,
    policy_problems,
    step_problems,
    trigger_problems,
    uses_problems,
)
from workflow_release import (
    REQUIRED_JOBS,
    anon_problems,
    br_steps_problems,
    artifacts_problems,
    release_problems,
)

from workflow_catalog import (
    CHIP_MATRIX,
    COVERAGE_STEPS,
    GATE_STEPS,
    INTEGRATION_STEPS,
    JOB_STEPS,
    MAX_JOBS,
)

SELFTEST_RUN = re.compile(r"(\S+\.(?:py|sh))\s+--self-test")
BASH_RUN = re.compile(r"(?:^|\s)bash\s+(\S+\.(?:sh|py))")


def _missing(block, rel, job, needles, kind, note):
    """块内缺针点名（批752）：同一行形只写一次，kind 为空即"缺 X"。

    矩阵针与 JOB_STEPS 步骤的文案只差 kind/note 两处；各写一遍会让"补一条针"
    时要同步两处格式。
    """
    return [
        f"{rel} job {job} 缺{kind} {n}（{note}）"
        for n in needles
        if not live_needle(block, n)
    ]


def _chip_matrix(jobs, rel):
    """CHIP_MATRIX 逐腿：缺 job 红；矩阵针与 JOB_STEPS 逐条在场即过。"""
    bad = []
    for job, needles in CHIP_MATRIX.items():
        block = jobs.get(job)
        if block is None:
            bad.append(f"{rel} 缺 job {job}（五芯片验证面被删）")
            continue
        bad.extend(_missing(block, rel, job, needles, "", "五芯片覆盖不得缩水"))
        bad.extend(
            _missing(block, rel, job, JOB_STEPS.get(job, []), "验证步骤", "矩阵腿名存实亡")
        )
    return bad


def _chip_steps(jobs, rel):
    """非矩阵腿（宿主等价/自治/对拍等）的步骤逐条在场——按 JOB_STEPS 全键遍历。"""
    bad = []
    for job, needles in JOB_STEPS.items():
        block = jobs.get(job)
        if job in CHIP_MATRIX or block is None:
            continue
        bad.extend(_missing(block, rel, job, needles, "验证步骤", "判据入口被削"))
    return bad


def _unreg_platform(pairs, rel):
    """platforms 全部 job 的活行 bash 调用须入步表（批947 反向防漏）：
    加腿忘了登记即同批942 形态（被删无人知）。"""
    anchors = {
        a
        for table in (CHIP_MATRIX, JOB_STEPS)
        for toks in table.values()
        for a in toks
    }
    bad = []
    for job, block in pairs:
        bad.extend(_unreg_steps(
            block, BASH_RUN, anchors,
            f"{rel} job {job} 验证步 {{t}} 未入步表"
            "（批491 纪律：新增判据步须同批登记，否则被删无人知）",
        ))
    return bad


def chip_problems(text, rel):
    """五芯片验证面：矩阵腿缺一条即红，腿内验证步骤缺一即红。

    JOB_STEPS 的遍历面必须覆盖全部键（批493 根因）：宿主等价面/自治/对拍腿不在
    CHIP_MATRIX 里，此前只按 CHIP_MATRIX 遍历 ⇒ 给它们补的表永远不被检查。
    批947 反向防漏（platforms）：全部 job 的活行 bash 调用须入步表。hosts 不做
    反向：其 bash 调用是依赖预取管道（fetch.sh），判据是已入册的 cargo test。
    """
    if rel.name == "hosts.yml":
        # 宿主两腿已独立成册（批518）：判据入口不能因为"job 不在 platforms.yml"而失去
        # 检查（原遍历会 block is None 静默跳过——那正是"补了表却永不生效"的旧病）。
        return _entry_problems(
            text,
            rel,
            {j: JOB_STEPS[j] for j in ("host-windows", "host-macos")},
            "验证步骤",
            "宿主腿判据入口被削",
        )
    if rel.name != "platforms.yml":
        return []
    jobs = dict(jobs_of(text))
    bad = _chip_matrix(jobs, rel)
    bad.extend(_chip_steps(jobs, rel))
    return bad + _unreg_platform(jobs_of(text), rel)


def _entry_problems(text, rel, table, kind, note):
    """按 job 名钉住入口/脚本的共用判据（缺 job 由 REQUIRED_JOBS 单独点名）。"""
    jobs = dict(jobs_of(text))
    bad = []
    for job, needles in table.items():
        block = jobs.get(job)
        if block is None:
            continue
        for needle in needles:
            if not live_needle(block, needle):
                bad.append(f"{rel} job {job} 缺{kind} {needle}（{note}）")
    return bad


def _unreg_steps(block, pattern, anchors, msg_tpl):
    """活行脚本调用的 token 未入册即点名（批945 防漏面，批947 推广到平台/集成
    腿）；注释行不算调用（只认活行）。锚匹配容差：token 是锚本身或锚在 token
    上带参（如 `ipct003.sh --strict`）。"""
    toks = set()
    for line in block:
        if line.lstrip().startswith("#"):
            continue
        m = pattern.search(line)
        if m:
            toks.add(m.group(1))
    return [
        msg_tpl.format(t=t)
        for t in sorted(toks)
        if not any(t.endswith(a) or a.startswith(t) for a in anchors)
    ]


def gate_problems(text, rel):
    """门禁主线判据入口按名钉住：入口被换掉 = 整套门禁空转。

    批945 双向对表：原判据只防删（清单锚必须在 yml）；反向防漏——scripts 里
    每个 `--self-test` 步的脚本 token 必须已入 GATE_STEPS（批942 补的四条
    漏册即此形态：加了步忘了登记，被删时无人知）。actionlint 等非 self-test
    锚只受防删约束。防漏提取住 _unreg_steps（保持本函数判定密度贴线）。
    """
    if rel.name != "gate.yml":
        return []
    bad = _entry_problems(text, rel, GATE_STEPS, "判据入口", "门禁空转")
    block = dict(jobs_of(text)).get("scripts")
    if block is None:
        return bad
    return bad + _unreg_steps(
        block, SELFTEST_RUN, set(GATE_STEPS["scripts"]),
        f"{rel} job scripts 自检步 {{t}} 未入 GATE_STEPS"
        "（批491 纪律：新增判据自检须同批登记，否则被删无人知）",
    )


def coverage_problems(text, rel):
    """覆盖率观测入口按名钉住：数据静默消失比门禁变红更难发现。"""
    if rel.name != "coverage.yml":
        return []
    return _entry_problems(text, rel, COVERAGE_STEPS, "覆盖率入口", "数据静默消失")


def _unreg_integration(text, rel):
    """integration 全部 job 的活行 bash 调用须入 INTEGRATION_STEPS（批947
    反向防漏：matrix 腿的 matrix.sh 即此实证）。"""
    anchors = {a for toks in INTEGRATION_STEPS.values() for a in toks}
    bad = []
    for job, block in jobs_of(text):
        bad.extend(_unreg_steps(
            block, BASH_RUN, anchors,
            f"{rel} job {job} 验证步 {{t}} 未入 INTEGRATION_STEPS"
            "（批491 纪律：新增判据步须同批登记，否则被删无人知）",
        ))
    return bad


def integration_problems(text, rel):
    """集成腿验证脚本按名钉住（缺 job 由 REQUIRED_JOBS 点名，这里只核腿内判据）。

    批947 反向防漏见 _unreg_integration。
    """
    if rel.name != "integration.yml":
        return []
    bad = _entry_problems(text, rel, INTEGRATION_STEPS, "验证脚本", "腿名存实亡")
    return bad + _unreg_integration(text, rel)


def workflow_problems(path, root):
    text = path.read_text(encoding="utf-8")
    rel = path.relative_to(root)
    bad = uses_problems(text, str(rel))
    bad.extend(trigger_problems(text, rel))
    bad.extend(skip_doc_problems(text, rel))
    bad.extend(chip_problems(text, rel))
    bad.extend(release_problems(text, rel))
    bad.extend(artifacts_problems(text, rel))
    bad.extend(anon_problems(text, rel))
    bad.extend(integration_problems(text, rel))
    bad.extend(gate_problems(text, rel))
    bad.extend(coverage_problems(text, rel))
    if not re.search(r"^concurrency:\s*$", text, re.M):
        bad.append(f"{rel} 缺顶层 concurrency（同 ref 并发组）")
    if rel.name == "publish.yml" and not re.search(r"cancel-in-progress:\s*false", text):
        bad.append(f"{rel} 发布面必须 cancel-in-progress: false（发布不可中断）")
    jobs = jobs_of(text)
    if not jobs:
        bad.append(f"{rel} 没有可识别的 job")
    names = {n for n, _ in jobs}
    for job in REQUIRED_JOBS.get(rel.name, ()):
        if job not in names:
            bad.append(f"{rel} 缺 job {job}（覆盖契约被削，改表须同批评审）")
    if len(jobs) > MAX_JOBS:
        bad.append(f"{rel} job 定义 {len(jobs)} > 上限 {MAX_JOBS}（塞不下就拆流水线）")
    for name, block in jobs:
        if not any(re.match(r"^\s{4}timeout-minutes:", l) for l in block):
            bad.append(f"{rel} job {name} 缺 timeout-minutes")
    bad.extend(step_problems(rel, jobs))
    bad.extend(esp_image_problems(text, rel))
    bad.extend(graph_problems(rel, jobs))
    bad.extend(policy_problems(text, rel))
    if rel.name == "buildroot.yml":
        # 镜像面清单双源判等（批480）：paths 与 scope 正则手工维护，漂移会让
        # "改了镜像面却没跑镜像"静默复发——判据住 image_scope.py。
        bad.extend(image_scope.problems(root))
        # 三条 job 的判据入口按名钉住（批492）：入口换成 echo 时 job 仍绿。
        bad.extend(br_steps_problems(text, rel))
    return bad


def missing_workflows(wf_dir):
    """覆盖契约也是文件级：必列 workflow 被整文件删除不能静默（批196 补）。"""
    bad = []
    for name in REQUIRED_JOBS:
        if not (wf_dir / name).is_file():
            bad.append(f"缺 workflow {name}（覆盖契约被削，改表须同批评审）")
    return bad


def doc_table_problems(root, wf_dir):
    r"""文档作业表 ↔ workflow 文件对表（批1080）：每个 `*.yml` 须在
    `process/ci-workflows.md` 的作业表里有自己的一行。

    为什么需要：2026-12-01 批489 实证过同型缺口（`release-anon.yml` 整行缺失，
    正文却在数"七条流水线"），而结构审计只钉 `REQUIRED_JOBS` 的 job 名——
    新增一条 workflow 忘了入册，不会有任何门变红。判据只认表格行形态
    （竖线 + 反引号包住的文件名 + 竖线），正文顺带提及不算登记。
    文档缺（未检出闭源叶 `docs-closed`，CI 侧检出会略过它）时返回空：
    CLI 另打 `SKIP` 行明说，不冒充已核。
    """
    doc = root.joinpath("rock3-docs", "docs-closed", "process", "ci-workflows.md")
    if not doc.is_file():
        return []
    text = doc.read_text(encoding="utf-8")
    return [
        f"{p.name} 未在 process/ci-workflows.md 的作业表登记"
        "（新 workflow 须同批入册：见该文件作业表行形）"
        for p in sorted(wf_dir.glob("*.yml"))
        if not re.search(r"^\|\s*`" + re.escape(p.name) + r"`\s*\|", text, re.M)
    ]


SOC_LEDGER = "ci/baseline/soc-coverage.txt"


def soc_job_names(root):
    """全部 workflow 的 job 名集合：台账里的覆盖腿按名字在此验在场。"""
    names = set()
    for p in sorted((root / ".github" / "workflows").glob("*.yml")):
        names.update(n for n, _ in jobs_of(p.read_text(encoding="utf-8")))
    return names


def soc_spec_problems(where, spec, jobs):
    """台账一行的覆盖声明：`jobs: a, b` 逐腿验在场 / `exempt: 理由` 理由非空。

    `where` 是 `账:行号`（文案要能直接跳到出错那一行）；`jobs` 是全流水线 job 名
    集合。自由文本不再是合法行形——理由写什么都验不了，等于自证清白。
    """
    kind, _, rest = spec.partition(":")
    kind, rest = kind.strip(), rest.strip()
    if kind == "jobs":
        legs = [s.strip() for s in rest.split(",") if s.strip()]
        if not legs:
            return [f"{where} `jobs:` 后须至少列一条覆盖腿"]
        return [
            f"{where} 覆盖腿 {l} 在流水线里不存在（job 已删或改名，台账过期）"
            for l in legs
            if l not in jobs
        ]
    if kind == "exempt":
        if rest:
            return []
        return [f"{where} `exempt:` 须写豁免理由（豁免是账目项，不是留白）"]
    return [f"{where} 行形须 `<芯片> | jobs: a, b` 或 `<芯片> | exempt: <理由>`"]


def soc_ledger_problems(root):
    r"""芯片表 ↔ 流水线覆盖账（批1085 立账，批1086 收紧行形）：`rock3-hardware/soc/*.toml`
    每张平台表必须在 `ci/baseline/soc-coverage.txt` 有一行**可验的**覆盖声明。

    为什么需要："每个芯片平台的环境都要在流水线里验证"是核心工程思想，而此前
    没有任何判据：新增一张芯片表（或删掉某条腿）不会有门变红——覆盖缺口只在
    有人去数时才看得见。批1085 立账时行形是自由文本（写了什么都能过），
    那样的账自证清白：腿被删掉，字还在，门照绿。故行形收紧为两种——
    `jobs: <job 名列表>`（逐腿在真流水线里验在场）与 `exempt: <理由>`
    （豁免也须写明，留白不算）。台账指向的表必须存在（过期行点名），表缺
    行即红；台账缺失即门禁失效（fail-closed）。
    """
    soc_dir = root / "rock3-hardware" / "soc"
    ledger = root / SOC_LEDGER
    if not soc_dir.is_dir():
        return []  # 夹具/叶仓没有芯片表：对表只在伞仓执行（CLI 打 SKIP 明说）
    chips = sorted(p.stem for p in soc_dir.glob("*.toml"))
    if not chips:
        return ["rock3-hardware/soc/ 无平台表（芯片覆盖账的分母为空，门禁失效）"]
    if not ledger.is_file():
        return [f"缺 {SOC_LEDGER}（芯片覆盖账缺失：每张平台表都要登记覆盖腿或豁免理由）"]
    jobs = soc_job_names(root)
    bad, seen = [], set()
    for i, line in enumerate(ledger.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        chip, _, spec = line.partition("|")
        chip, spec = chip.strip(), spec.strip()
        where = f"{SOC_LEDGER}:{i}"
        if not chip or not spec:
            bad.append(f"{where} 行形须 `<芯片> | jobs: a, b` 或 `<芯片> | exempt: <理由>`")
            continue
        seen.add(chip)
        bad.extend(soc_spec_problems(where, spec, jobs))
        if chip not in chips:
            bad.append(f"{where} 指向不存在的平台表 {chip}.toml（过期行）")
    bad.extend(
        f"平台表 {c}.toml 未入芯片覆盖账（新芯片须同批登记覆盖腿或豁免理由）"
        for c in chips
        if c not in seen
    )
    return bad


def audit(root):
    bad = []
    wf_dir = root / ".github" / "workflows"
    files = sorted(wf_dir.glob("*.yml"))
    if not files:
        return ["未找到 .github/workflows/*.yml"]
    bad.extend(missing_workflows(wf_dir))
    bad.extend(doc_table_problems(root, wf_dir))
    bad.extend(soc_ledger_problems(root))
    for p in files:
        bad.extend(workflow_problems(p, root))
    # Windows 独立工程覆盖账（批738）：每个独立工程要么真编、要么带理由排除。
    bad.extend(windows_scope.problems(root))
    for p in sorted((root / ".github" / "actions").glob("*/action.yml")):
        bad.extend(uses_problems(p.read_text(encoding="utf-8"), str(p.relative_to(root))))
    return bad
