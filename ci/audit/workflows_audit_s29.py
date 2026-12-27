# SPDX-License-Identifier: Apache-2.0
"""S29 负例与契约自检族：删 job / 改 job 名 / 换 echo / 浮动 tag / 缺超时 /
死滤器六类可复现为红，并覆盖最小契约、触发面矩阵与文档对表（S29-2..S29-5）。

与 `workflows_audit_bads.py` 同型：只造最小文本夹具并直接调用规则核，
坏例点名到 job/步骤/路径，修好后零误报。
"""

import pathlib
import tempfile

from workflow_docs import doc_table_problems, doc_ver_problems
from workflow_filter import filter_hits, filter_rows, matrix_problems
from workflow_policy import trigger_problems
from workflow_rules import workflow_problems

SHA = "3d3c42e5aac5ba805825da76410c181273ba90b1"
BASE = (
    "name: cache-prune\n"
    "on:\n"
    "  workflow_dispatch:\n"
    "  schedule:\n"
    '    - cron: "30 17 * * *"\n'
    "  push:\n"
    "    branches: [main]\n"
    "    paths:\n"
    '      - ".github/workflows/cache-prune.yml"\n'
    '      - "ci/baseline/cache-prune.txt"\n'
    '      - "ci/audit/cache_prune.py"\n'
    "permissions:\n"
    "  contents: read\n"
    "concurrency:\n"
    "  group: cache-prune-${{ github.ref }}\n"
    "  cancel-in-progress: false\n"
    "jobs:\n"
    "  prune:\n"
    "    runs-on: ubuntu-latest\n"
    "    timeout-minutes: 10\n"
    "    steps:\n"
    f"      - uses: actions/checkout@{SHA}\n"
    "        with:\n"
    "          persist-credentials: false\n"
    "      - name: 按无生产者键清单出清缓存\n"
    "        run: python3 ci/audit/cache_prune.py --repo x --list ci/baseline/cache-prune.txt\n"
)


def _problems(text, name, root):
    """把文本落成临时 workflow 并跑结构审计（仅该文件面）。"""
    wf = root / ".github" / "workflows"
    wf.mkdir(parents=True, exist_ok=True)
    path = wf / name
    path.write_text(text, encoding="utf-8")
    return workflow_problems(path, root)


def _s29_cases():
    """六类负例 + 最小契约/触发面/文档对表（S29-2..S29-5）。"""
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        cases = _six_cases(root)
        cases += _contract_cases(root)
        cases += _trigger_cases(root)
        cases += _doc_cases(root)
    return cases


def _six_cases(root):
    """六类必红负例（S29-5）：每类必须点名到 job/步骤/路径。"""
    del_job = BASE.split("jobs:\n")[0] + "jobs:\n"
    renamed = BASE.replace("  prune:\n", "  pruner:\n")
    echo_step = BASE.replace(
        "run: python3 ci/audit/cache_prune.py --repo x --list ci/baseline/cache-prune.txt",
        "run: echo no-op",
    )
    float_tag = BASE.replace(SHA, "v7")
    no_timeout = BASE.replace("    timeout-minutes: 10\n", "")
    dead_path = BASE.replace("ci/audit/cache_prune.py", "ci/audit/ghost_prune.py")
    files = [
        ".github/workflows/cache-prune.yml",
        "ci/baseline/cache-prune.txt",
        "ci/audit/cache_prune.py",
    ]
    dead = filter_hits(
        filter_rows(dead_path), files, set(), "cache-prune.yml"
    )
    return [
        ("S29 负例：删 job 必红并点名",
         any("缺 job prune" in b for b in _problems(del_job, "cache-prune.yml", root))),
        ("S29 负例：改 job 名必红并点名",
         any("缺 job prune" in b for b in _problems(renamed, "cache-prune.yml", root))),
        ("S29 负例：步骤换 echo 必红并点名",
         any("job prune 缺判据入口 ci/audit/cache_prune.py" in b
             for b in _problems(echo_step, "cache-prune.yml", root))),
        ("S29 负例：加浮动 tag 必红",
         any("未固定完整 SHA" in b
             for b in _problems(float_tag, "cache-prune.yml", root))),
        ("S29 负例：删 timeout-minutes 必红并点名",
         any("job prune 缺 timeout-minutes" in b
             for b in _problems(no_timeout, "cache-prune.yml", root))),
        ("S29 负例：死路径滤器必红并点名",
         any("死滤器" in b and "ci/audit/ghost_prune.py" in b for b in dead)),
        ("S29 好例：cache-prune 最小契约零误报",
         not _problems(BASE, "cache-prune.yml", root)),
    ]


def _contract_cases(root):
    """最小契约（S29-2）：顶层权限不放大 / concurrency 带 group / 缓存单入口。"""
    top_write = BASE.replace(
        "permissions:\n  contents: read\n",
        "permissions:\n  contents: read\n  packages: write\n",
    )
    no_group = BASE.replace(
        "concurrency:\n  group: cache-prune-${{ github.ref }}\n",
        "concurrency:\n",
    )
    cache_bad = BASE.replace(
        "      - name: 按无生产者键清单出清缓存\n",
        f"      - uses: Swatinem/rust-cache@{SHA}\n"
        "        with:\n          workspaces: rock3-base/runtime\n"
        "      - name: 按无生产者键清单出清缓存\n",
    )
    return [
        ("S29 契约：顶层 permissions 写权限必红",
         any("顶层 permissions 不得声明写权限" in b
             for b in _problems(top_write, "cache-prune.yml", root))),
        ("S29 契约：顶层 concurrency 缺 group 必红",
         any("concurrency 缺 group" in b
             for b in _problems(no_group, "cache-prune.yml", root))),
        ("S29 契约：缓存入口绕过 rust-cache 必红",
         any("唯一入口" in b
             for b in _problems(cache_bad, "cache-prune.yml", root))),
    ]


def _trigger_cases(root):
    """触发面矩阵（S29-3）：publish main / 窄路径 / buildroot scope 准入。"""
    pub = pathlib.Path("publish.yml")
    pub_ok = 'on:\n  push:\n    tags: ["v*"]\n    branches: [main]\n'
    pub_bad = pub_ok.replace("    branches: [main]\n", "")
    narrow_bad = "on:\n  push:\n    branches: [main]\n"
    broad = 'on:\n  push:\n    paths: ["**"]\n'
    br_bad = (
        "on:\n  push:\n    branches: [main]\n    tags: [\"v*\"]\n"
        "    paths:\n      - \".github/workflows/buildroot.yml\"\n"
        "jobs:\n  scope:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "  image:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
        "    needs: [dtb-backport]\n"
    )
    br_errs = matrix_problems(br_bad, pathlib.Path("buildroot.yml"))
    return [
        ("S29 触发面：publish 缺 main 分支必红",
         any("缺 branches: main" in b for b in trigger_problems(pub_bad, pub))),
        ("S29 触发面：publish tag+main 零误报",
         not trigger_problems(pub_ok, pub)),
        ("S29 触发面：窄路径面缺 paths 必红",
         any("缺 paths" in b for b in matrix_problems(
             narrow_bad, pathlib.Path("audit.yml")))),
        ("S29 触发面：窄路径面通配必红",
         any("过宽" in b for b in matrix_problems(
             broad, pathlib.Path("coverage.yml")))),
        ("S29 触发面：buildroot image 缺 scope 准入必红",
         any("needs: scope" in b for b in br_errs)
         and any("needs.scope.outputs.image" in b for b in br_errs)
         and any("[buildroot-full]" in b for b in br_errs)),
    ]


def _doc_cases(root):
    """文档对表（S29-4）：ci-workflows 工具链复述与作业表逐 job 一致。"""
    sub = root / "doccase"
    wf = sub / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "cache-prune.yml").write_text(
        "name: x\non:\n  workflow_dispatch:\njobs:\n  prune:\n"
        "    runs-on: ubuntu-latest\n",
        encoding="utf-8",
    )
    doc_dir = sub / "rock3-docs" / "docs-closed" / "process"
    doc_dir.mkdir(parents=True)
    md = doc_dir / "ci-workflows.md"
    md.write_text("| `cache-prune.yml` | pruner | x |\n", encoding="utf-8")
    bad_jobs = doc_table_problems(sub, wf)
    md.write_text("| `cache-prune.yml` | prune | x |\n", encoding="utf-8")
    ok_jobs = doc_table_problems(sub, wf)
    (sub / "ci").mkdir(parents=True)
    (sub / "ci" / "README.md").write_text(
        '必须 `with.toolchain: "1.100.1"`\n', encoding="utf-8"
    )
    md.write_text('钉版 `toolchain: "9.9.9"`\n', encoding="utf-8")
    drift = doc_ver_problems(sub)
    return [
        ("S29 文档：作业表漏/多 job 必红",
         any("漏 job prune" in b for b in bad_jobs)
         and any("多出 job pruner" in b for b in bad_jobs)),
        ("S29 文档：作业表逐 job 对齐零误报", not ok_jobs),
        ("S29 文档：ci-workflows 工具链漂移必红",
         any("ci-workflows.md:1 工具链复述 9.9.9" in b for b in drift)),
    ]


def _scope_src_cases():
    """镜像面被 source 的兄弟判据册：改了不触发 buildroot 必红（S49-393）。"""
    import image_scope

    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        wf = root / ".github" / "workflows"
        wf.mkdir(parents=True)
        plat = root / "ci" / "platform"
        plat.mkdir(parents=True)
        src = '. "$(dirname "$0")/buildroot-image-check-init.sh"\n'
        (plat / "buildroot-image-check.sh").write_text(src, encoding="utf-8")
        (plat / "buildroot-image-check-init.sh").write_text(": \n", encoding="utf-8")
        base = (
            "name: br\non:\n  push:\n    paths:\n"
            '      - ".github/workflows/buildroot.yml"\n'
            '      - "ci/platform/buildroot-image-check.sh"\n'
        )
        scope = (
            "rr3_scope_hit() {\n  printf '%s\\n' \"$1\" | grep -qE "
            "'^(ci/platform/buildroot-image-check\\.sh$|"
            "\\.github/workflows/buildroot\\.yml$)'\n}\n"
        )
        (plat / "buildroot-scope.sh").write_text(scope, encoding="utf-8")
        body = (
            base + "jobs:\n  image:\n    steps:\n      - run: |\n"
            "          bash ci/platform/buildroot-image-check.sh\n"
            "          bash ci/platform/buildroot-scope.sh\n"
            "          bash ci/lib/log-digest.sh\n"
            "          bash ci/lib/release-verify.sh\n"
        )
        (wf / "buildroot.yml").write_text(body, encoding="utf-8")
        miss = image_scope.problems(root)
        add = '      - "ci/platform/buildroot-image-check-init.sh"\n'
        scope2 = scope.replace(
            "ci/platform/buildroot-image-check\\.sh$",
            "ci/platform/buildroot-image-check\\.sh$|"
            "ci/platform/buildroot-image-check-init\\.sh$",
        )
        (wf / "buildroot.yml").write_text(body.replace(base, base + add), encoding="utf-8")
        (plat / "buildroot-scope.sh").write_text(scope2, encoding="utf-8")
        ok = image_scope.problems(root)
    return [
        ("S49 镜像面 source 兄弟判据册缺 paths 必红",
         any("buildroot-image-check-init.sh" in b for b in miss)),
        ("S49 镜像面 source 兄弟判据册入册零误报", not ok),
    ]
