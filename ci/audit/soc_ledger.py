# SPDX-License-Identifier: Apache-2.0
"""芯片表 ↔ 流水线覆盖账（批1085 立账，批1086 收紧行形，批1087 收口豁免；
批1087 自 `workflow_rules.py` 按职责拆出：那边到 404 行撞 ⑯ 管理档，本片
独立成篇——"账对不对得上"与"workflow 结构合不合规"本就是两类判据）。

判据只回答一个问题：`rock3-hardware/soc/*.toml` 每张平台表，是否在
`ci/baseline/soc-coverage.txt` 里指名了**真在验它的 job**。行形唯一：
`<芯片> | jobs: <job 名>, …`，每条腿逐名在 `.github/workflows/*.yml` 的
job 集合里验在场，并校验该 job 的活行/被调脚本确实消费该芯片表或装配单
（S20：通用作业或只沾名字的误挂不能冒充覆盖）；没有"豁免"行形。
"""

import re
import tomllib

from workflow_common import jobs_of

SOC_LEDGER = "ci/baseline/soc-coverage.txt"
PROFILE_DIR = "rock3-profiles"
CHECK_SH = "ci/check.sh"
SCRIPT_RE = re.compile(r"(?:ci|rock3-[a-z-]+)/[A-Za-z0-9_./-]+\.(?:sh|py)")

# 通用面作业（批1088）：它们在流水线里真跑，但**不验具体芯片**——宿主等价面、
# 装配演练、健康面集成、跨架构对拍都属于这一类。芯片行的语义是"谁在逐芯片
# 验它"，把通用面写进来看着像有覆盖，实际把账说假了（本仓真实事故：账上曾把
# autonomy-face / sim-chain / buildroot-assembly 记到 esp32 / rk3566 名下）。
# 判据只拦这张表里的名字：语义是否切题无法机器判定，但"哪些是通用面"可以。
# 理由文字须与真实现场一致（批1158 对表：install-smoke 曾写"宿主 arm64 容器"，
# 实为 ubuntu-latest 的 x86_64 真 systemd＋dpkg 装机器）——写错的理由口径会在
# 下一次排覆盖时误导判断，与假账同害。
SOC_GENERIC = {
    "host-windows": "宿主等价面（Windows），不是芯片",
    "host-macos": "宿主等价面（macOS），不是芯片",
    "autonomy-face": "自治健康面集成（宿主 x86_64），不按芯片归属",
    "ipct003": "跨架构对拍（宿主条件 + QEMU），不按芯片归属",
    "sim-assemble": "装配演练（宿主），不验芯片",
    "sim-chain": "全链闭环演练（宿主），不验芯片",
    "buildroot-assembly": "rr3-pack 装配冒烟（宿主），不验芯片",
    "matrix": "点验矩阵出数（人工搬运），不是判据",
    "distro-smoke": "发行版冒烟（宿主容器），不按芯片归属",
    "distro-smoke-arm": "发行版冒烟（原生 arm64 宿主容器），按架构不按芯片归属",
    "install-smoke": "装机冒烟（宿主 x86_64＋真 systemd＋dpkg），不按芯片归属",
    "ota-sign": "OTA 签名冒烟（宿主编排），不按芯片归属",
    # S32 收口：通用交叉/镜像腿按架构覆盖，不读单芯片表，不得写进 K1/K3 等芯片行。
    "cross-artifacts": "跨架构构建/执行矩阵（按架构不按芯片归属）",
    "riscv-image": "RISC-V 运行镜像构建门（按架构不按芯片归属）",
}


def soc_job_blocks(root):
    """job 名 → [(workflow 文件名, 块行)]：覆盖腿按名验在场并读其步骤内容。"""
    out = {}
    for p in sorted((root / ".github" / "workflows").glob("*.yml")):
        for name, block in jobs_of(p.read_text(encoding="utf-8")):
            out.setdefault(name, []).append((p.name, block))
    return out


def soc_job_names(root):
    """全部 workflow 的 job 名集合：台账里的覆盖腿按名字在此验在场。"""
    return set(soc_job_blocks(root))


def soc_profile_paths(root):
    """chip → 引用该芯片的装配单仓内路径集合（从 rock3-profiles 索引与装配单取）。"""
    pdir = root / PROFILE_DIR
    index_file = pdir / "index.toml"
    if not index_file.is_file():
        return {}
    try:
        index = tomllib.loads(index_file.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 —— 装配单面坏了由 profiles 叶门禁点名
        return {}
    out = {}
    for row in index.get("profile", []):
        rel = row.get("file")
        if not rel:
            continue
        try:
            data = tomllib.loads((pdir / rel).read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        chip = (data.get("platform") or {}).get("chip")
        if chip:
            out.setdefault(chip, set()).add(f"{PROFILE_DIR}/{rel}")
    return out


def soc_runtime_corpus(root):
    """gate conventions 跑的 workspace 测试源码面（芯片表/装配单消费证据）。"""
    base = root / "rock3-base" / "runtime"
    if not base.is_dir():
        return ""
    return "\n".join(
        p.read_text(encoding="utf-8", errors="replace")
        for p in sorted(base.rglob("*.rs"))
        if "target" not in p.parts
    )


def soc_job_corpus(root, block, cache):
    """job 块活行 + 其调用的仓内脚本正文（ci/check.sh 另带 workspace 测试面）。"""
    text = "\n".join(line for line in block if not line.lstrip().startswith("#"))
    scripts = sorted(set(SCRIPT_RE.findall(text)))
    parts = [text]
    for rel in scripts:
        path = root / rel
        if path.is_file():
            parts.append(path.read_text(encoding="utf-8", errors="replace"))
    if CHECK_SH in scripts:
        if "runtime" not in cache:
            cache["runtime"] = soc_runtime_corpus(root)
        parts.append(cache["runtime"])
    return "\n".join(parts)


def soc_chip_evidence(chip, profiles):
    """芯片消费证据：平台表路径 + 引用该芯片的装配单路径 + 芯片名 token。"""
    tokens = [
        f"rock3-hardware/soc/{chip}.toml",
        f"hardware/soc/{chip}.toml",
        f"soc/{chip}.toml",
    ]
    for rel in profiles:
        tokens.append(rel)
        tokens.append(rel.removeprefix(f"{PROFILE_DIR}/"))
    chip_re = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(chip)}(?![A-Za-z0-9_])")
    return tokens, chip_re


def soc_spec_legs(spec):
    """从台账声明取覆盖腿名列表（非 jobs 行形返回空，由行形判据点名）。"""
    kind, _, rest = spec.partition(":")
    if kind.strip() != "jobs":
        return []
    return [s.strip() for s in rest.split(",") if s.strip()]


def soc_leg_problems(root, where, legs, chip, blocks, profiles, cache):
    """每条覆盖腿必须真读该芯片表/装配单：存在、非通用面、步骤/脚本有消费证据。"""
    tokens, chip_re = soc_chip_evidence(chip, profiles)
    bad = []
    for leg in legs:
        if leg in SOC_GENERIC or leg not in blocks:
            continue
        corpus = "\n".join(
            soc_job_corpus(root, block, cache) for _, block in blocks[leg]
        )
        if chip_re.search(corpus) or any(t in corpus for t in tokens):
            continue
        bad.append(
            f"{where} 覆盖腿 {leg} 未读取芯片表/装配单 {chip}"
            "（误挂：作业步骤不消费该芯片表，台账失真）"
        )
    return bad


def soc_spec_problems(where, spec, jobs):
    """台账一行的覆盖声明：`jobs: a, b`——每条腿逐名在真流水线 job 里验在场。

    `where` 是 `账:行号`（文案要能直接跳到出错那一行）；`jobs` 是全流水线 job 名
    集合。批1087 收口 `exempt:` 那一路：它只认"理由非空"，写了不存在的钻取也
    照过（本仓真实事故：Pi 行曾写"gate ①b 的 pi4b / pi4b-host / pi4b-solo
    drills"，`ci/` 下根本没有这三样）。批1088 再收口"通用面冒充芯片覆盖"：
    [`SOC_GENERIC`] 里的作业真跑但不验芯片，写进芯片行就是把账说假（事故：
    autonomy-face / sim-chain / buildroot-assembly 曾被记到 esp32 / rk3566 名下）。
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
    bad = [
        f"{where} 覆盖腿 {l} 在流水线里不存在（job 已删或改名，台账过期）"
        for l in legs
        if l not in jobs
    ]
    bad.extend(
        f"{where} 覆盖腿 {l} 是通用面（{SOC_GENERIC[l]}），不构成芯片覆盖"
        for l in legs
        if l in SOC_GENERIC
    )
    return bad


def soc_ledger_problems(root):
    r"""芯片表 ↔ 流水线覆盖账：每张平台表必须在账上有一行**可验的**覆盖声明。

    为什么需要："每个芯片平台的环境都要在流水线里验证"是核心工程思想，而此前
    没有任何判据：新增一张芯片表（或删掉某条腿）不会有门变红——覆盖缺口只在
    有人去数时才看得见。批1085 立账时行形是自由文本（写了什么都能过），批1086
    收紧到 `jobs:`/`exempt:` 两种，批1087 连 `exempt:` 一起收口：自由文本连
    "钻取根本不存在"都验不出，豁免必须落到"谁在验"。

    台账指向的表必须存在（过期行点名），表缺行即红；台账/芯片表目录/装配单目录
    缺失即门禁失效（fail-closed，不再静默放行夹具/半检出树）。
    """
    soc_dir = root / "rock3-hardware" / "soc"
    ledger = root / SOC_LEDGER
    if not soc_dir.is_dir():
        return ["缺 rock3-hardware/soc 目录（芯片覆盖账分母不可判：fail-closed）"]
    if not (root / PROFILE_DIR).is_dir():
        return [f"缺 {PROFILE_DIR} 目录（装配单消费证据不可判：fail-closed）"]
    chips = sorted(p.stem for p in soc_dir.glob("*.toml"))
    if not chips:
        return ["rock3-hardware/soc/ 无平台表（芯片覆盖账的分母为空，门禁失效）"]
    if not ledger.is_file():
        return [f"缺 {SOC_LEDGER}（芯片覆盖账缺失：每张平台表都要登记验它的作业）"]
    blocks = soc_job_blocks(root)
    jobs = set(blocks)
    profiles = soc_profile_paths(root)
    cache = {}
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
            continue
        bad.extend(soc_leg_problems(
            root, where, soc_spec_legs(spec), chip, blocks,
            profiles.get(chip, set()), cache))
    bad.extend(
        f"平台表 {c}.toml 未入芯片覆盖账（新芯片须同批登记验它的作业）"
        for c in chips
        if c not in seen
    )
    return bad


def main():
    import pathlib
    import sys

    if "--self-test" in sys.argv[1:]:
        from workflows_audit_selftest import self_test

        return self_test()
    root = pathlib.Path(__file__).resolve().parents[2]
    bad = soc_ledger_problems(root)
    for item in bad:
        print(item)
    if bad:
        return 1
    print("PASS  芯片表覆盖账（soc-coverage.txt）全行通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
