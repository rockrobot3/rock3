# SPDX-License-Identifier: Apache-2.0
"""S32 五族标准环境腿负例自检：删腿 / 改 triple / 换步骤三类必红，
并核 K3/树莓派通用架构腿不得冒充芯片覆盖（soc_ledger 规则）。"""

import pathlib
import tempfile

from soc_ledger import soc_ledger_problems
from workflow_catalog import CHIP_MATRIX, JOB_STEPS
from workflow_rules import chip_problems

REL = pathlib.Path("platforms.yml")


def _matrix_text(skip=()):
    """按 CHIP_MATRIX/JOB_STEPS 造最小矩阵文本；skip 用于删腿负例。"""
    out = ["jobs:\n"]
    for job, needles in CHIP_MATRIX.items():
        if job in skip:
            continue
        toks = list(dict.fromkeys(needles + JOB_STEPS.get(job, [])))
        out.append(
            f"  {job}:\n    runs-on: ubuntu-latest\n"
            "    timeout-minutes: 5\n    steps:\n"
        )
        out.extend(f"      - run: echo {tok}\n" for tok in toks)
    return "".join(out)


def _soc_leg_cases():
    """通用 riscv64/aarch64 腿写进芯片行必红；专属消费腿真读表/档零误报。"""
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        wf = root / ".github" / "workflows"
        wf.mkdir(parents=True)
        soc = root / "rock3-hardware" / "soc"
        soc.mkdir(parents=True)
        (soc / "spacemit-k3.toml").write_text('platform = "spacemit-k3"\n', encoding="utf-8")
        (soc / "raspberry-pi-4.toml").write_text('platform = "raspberry-pi-4"\n', encoding="utf-8")
        (root / "rock3-profiles").mkdir(parents=True)
        base = root / "ci" / "baseline"
        base.mkdir(parents=True)
        led = base / "soc-coverage.txt"
        generic = (
            "jobs:\n"
            "  cross-artifacts:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
            "    steps:\n      - run: echo riscv64gc-unknown-linux-gnu\n"
            "  distro-smoke-arm:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
            "    steps:\n      - run: echo distro-smoke-run.sh\n"
        )
        (wf / "platforms.yml").write_text(generic, encoding="utf-8")
        led.write_text(
            "spacemit-k3 | jobs: cross-artifacts\n"
            "raspberry-pi-4 | jobs: distro-smoke-arm\n",
            encoding="utf-8",
        )
        reject = soc_ledger_problems(root)
        dedicated = (
            "jobs:\n"
            "  k3-profile:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
            "    steps:\n      - run: cat rock3-hardware/soc/spacemit-k3.toml\n"
            "  pi64-arm:\n    runs-on: ubuntu-24.04-arm\n    timeout-minutes: 5\n"
            "    steps:\n      - run: cat rock3-hardware/soc/raspberry-pi-4.toml\n"
        )
        (wf / "platforms.yml").write_text(dedicated, encoding="utf-8")
        led.write_text(
            "spacemit-k3 | jobs: k3-profile\n"
            "raspberry-pi-4 | jobs: pi64-arm\n",
            encoding="utf-8",
        )
        accept = soc_ledger_problems(root)
    return [
        ("S32 芯片账：通用 riscv64 腿冒充 K3 被拒",
         any("覆盖腿 cross-artifacts 是通用面" in b for b in reject)),
        ("S32 芯片账：通用 arm64 腿冒充树莓派被拒",
         any("覆盖腿 distro-smoke-arm 是通用面" in b for b in reject)),
        ("S32 芯片账：K3/树莓派专属消费腿零误报", not accept),
    ]


def _s32_cases():
    """S32 三类负例 + 专属腿正例（删腿/改 triple/换步骤）。"""
    base = _matrix_text()
    good = chip_problems(base, REL)
    no_k3 = chip_problems(_matrix_text(skip=("k3-profile",)), REL)
    no_pi = chip_problems(_matrix_text(skip=("pi64-arm",)), REL)
    triple = chip_problems(
        base.replace("aarch64-unknown-linux-gnu", "aarch64-unknown-linux-musl"), REL
    )
    rv_triple = chip_problems(
        base.replace("riscv64gc-unknown-linux-gnu", "riscv64-unknown-linux-gnu"), REL
    )
    swap = chip_problems(base.replace("echo soc-profile-check.sh", "echo no-op"), REL)
    pi_step = chip_problems(base.replace("echo install-smoke.sh", "echo no-op"), REL)
    cases = [
        ("S32 正例：矩阵腿齐备零误报", not good),
        ("S32 删腿：删 k3-profile 必红并点名",
         any("缺 job k3-profile" in b for b in no_k3)),
        ("S32 删腿：删 pi64-arm 必红并点名",
         any("缺 job pi64-arm" in b for b in no_pi)),
        ("S32 改 triple：树莓派 arm64 gnu triple 漂移必红",
         any("缺 aarch64-unknown-linux-gnu" in b for b in triple)),
        ("S32 改 triple：RISC-V gnu triple 漂移必红",
         any("缺 riscv64gc-unknown-linux-gnu" in b for b in rv_triple)),
        ("S32 换步骤：K3 消费步被换必红",
         any("缺验证步骤 soc-profile-check.sh" in b for b in swap)),
        ("S32 换步骤：Pi 装机步被换必红",
         any("缺验证步骤 install-smoke.sh" in b for b in pi_step)),
    ]
    return cases + _soc_leg_cases()
