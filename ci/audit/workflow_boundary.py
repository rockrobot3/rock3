# SPDX-License-Identifier: Apache-2.0
"""GitHub 流水线结构审计·边界面判据（S24）：越权 / 注入 / 取消 / 下载校验 /
外部面重试。

从 workflow_policy.py 按职责拆出（那边 394 行，贴 400 管理档；与批1106 拆
workflow_filter、批1146 拆 workflow_cover 同一纪律）：策略面的引用/权限/缓存
参数留原文件，越权触发、shell 注入、tag 并发取消、下载 sha256 校验与
curl/apt 外部面重试收在本篇。判据同为文本扫描，与 workflow 独占维护口径一致。
"""

import re

from workflow_catalog import FAIL_OPEN_CACHE, WRITE_JOBS
from workflow_common import has_key, jobs_of, step_block, top_block, trigger_block

# 外部下载面（批1192）：`curl` 作为命令词出现（排除 `curl` 前缀的其它标识符）。
CURL_CALL = re.compile(r"(?<![\w/.-])curl(?:\s|$)")
# 包管理面（批1197）：workflow 里裸调 `apt-get update/install`（机制应走 apt-retry 动作）。
APT_CALL = re.compile(r"(?<![\w/.-])apt-get\s+(?:update|install)(?![\w-])")
RUN_KEY = re.compile(r"^(\s*)(?:-\s+)?run:\s*(.*)$")
DL_CALL = re.compile(r"(?<![\w/.-])(curl|wget)(?:\s|$)")
CURL_OUT = re.compile(r"(?:^|\s)(?:-o|--output|-O|--remote-name)(?:\s|$)")
SHA_CHECK = re.compile(r"sha256sum\s+(?:-c|--check)(?:\s|$)")
INPUT_EXPR = re.compile(r"\$\{\{\s*(?:github\.event\.)?inputs\.[A-Za-z0-9_-]+")
SECRET_EXPR = re.compile(r"\$\{\{\s*secrets\.[A-Za-z0-9_]+")
CONTINUE = re.compile(r"^\s*continue-on-error:\s*(?!false\b)(.*)$", re.M | re.I)
PR_TARGET = re.compile(r"^\s*pull_request_target\s*:", re.M)
PR_TRIGGER = re.compile(r"^  pull_request:\s*$", re.M)
GATE_HINT = re.compile(r"(?:github\.event_name|refs/tags|github\.ref_type)")


def _logical_lines(text):
    """续行拼接：产出 `(起始行号, 拼接后的逻辑行)`。

    为什么需要：`curl` 的参数常跨行（`\\` 续行），按物理行判会把写在下一行的
    `--retry` 看漏——判据于是对"合规写法"误报、对"裸 curl 单行"才命中，执法面歪掉。
    """
    buf, start = [], None
    for i, line in enumerate(text.splitlines(), 1):
        if start is None:
            start = i
        buf.append(line)
        if line.rstrip().endswith("\\"):
            continue
        yield start, " ".join(x.rstrip().rstrip("\\").strip() for x in buf)
        buf, start = [], None
    if buf:
        yield start, " ".join(buf)


def _run_blocks(text):
    """所有 `run:` 步骤块：产出 (起始行号, 块内文本行)。"""
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        m = RUN_KEY.match(lines[i])
        if not m:
            i += 1
            continue
        key_indent = lines[i].index("run:")
        out = [lines[i][m.start(2):]]
        j = i + 1
        while j < len(lines):
            line = lines[j]
            if line.strip() and len(line) - len(line.lstrip()) <= key_indent:
                break
            out.append(line)
            j += 1
        yield i + 1, out
        i = j


def _is_download(line):
    """逻辑行是否是落盘下载（curl 带输出参数 / wget 非 stdout 形态）。"""
    m = DL_CALL.search(line)
    if not m:
        return False
    if m.group(1) == "curl":
        return bool(CURL_OUT.search(line))
    return not re.search(r"-O\s*-|--output-document=-", line)


def curl_retry_problems(text, rel):
    """外部下载面必须自带有界重试（批1192）。

    workflow 里每一次 `curl` 都是一条外部面：缺 `--retry` 时一次 CDN 抖动就把整条腿
    判死（`98b1bd16` 的 actionlint 下载即此形态——代码无过、整条 gate 记红）。仓内现有
    六处 curl 全部带重试；本判据把"必须带"钉住，防新加的下载步退化成一次失败即死。
    """
    bad = []
    for lineno, logical in _logical_lines(text):
        if not CURL_CALL.search(logical) or "--retry" in logical:
            continue
        bad.append(
            f"{rel}:{lineno} curl 缺 --retry（外部面一次失败即判死："
            "补 `--retry 3 --retry-delay 3`，必要时加 `--retry-all-errors`）"
        )
    return bad


def apt_retry_problems(text, rel):
    """包管理面必须走仓内 apt-retry 动作（批1197）。

    workflow 里裸调 `apt-get update/install` 是**第二次**无重试外部面：镜像抖动一次
    就把整条腿判死，失败行还只是裸 shell 报错（无 `::error`、无归因）。机制单点在
    `./.github/actions/apt-retry`（3 次有界重试 + 索引自愈 + 末轮归因注解），调用方
    只给包名/标题/日志名。仓内现有七处调用全部走动作；本判据把"不得裸调"钉住，
    防新步骤（或从别处抄来的写法）退化成一次失败即死。
    """
    bad = []
    for lineno, logical in _logical_lines(text):
        # 注释行不是执行面（批1197 首跑自证：改点的说明文字本身提到 `apt-get install`，
        # 判据把"解释为什么禁"当成"又犯一次"）。workflow 的注释是给人读的归因面，
        # 判据只认能真跑的行。
        if logical.lstrip().startswith("#"):
            continue
        if not APT_CALL.search(logical):
            continue
        bad.append(
            f"{rel}:{lineno} 裸调 apt-get（外部面一次失败即判死且失败行无归因）："
            "改用 `- uses: ./.github/actions/apt-retry`（packages/title/log 三参）"
        )
    return bad


def download_problems(text, rel):
    """外部下载必须校验 sha256（S24-3）：无校验即 fail-closed。

    只认落盘下载（curl `-o/-O`、wget 默认写文件）；同一 run 块内必须出现
    `sha256sum -c/--check`。下载后不验哈希时，CDN/发行页被替换或半包都会
    静默进入构建与发布面。
    """
    bad = []
    for lineno, block in _run_blocks(text):
        body = "\n".join(block)
        if SHA_CHECK.search(body):
            continue
        for off, logical in _logical_lines(body):
            if logical.lstrip().startswith("#") or not _is_download(logical):
                continue
            bad.append(
                f"{rel}:{lineno + off - 1} 下载未校验 sha256（fail-closed："
                "下载后须 `sha256sum -c` 钉死期望哈希）"
            )
            break
    return bad


def injection_problems(text, rel):
    """run 步不得直接插值 inputs.*（S24-4）：shell 注入面。

    用户可控的 `inputs.*` 直接进 shell（即便带引号，`$(...)`/反引号仍会展开）
    即命令注入。必须经 `env:` 传递到环境变量，并在使用前校验形状。
    """
    bad = []
    for lineno, block in _run_blocks(text):
        for off, line in enumerate(block):
            if INPUT_EXPR.search(line):
                bad.append(
                    f"{rel}:{lineno + off} run 步直接插值 inputs.*（shell 注入面）："
                    "改经 env 传递并校验合法形状"
                )
            if SECRET_EXPR.search(line):
                bad.append(
                    f"{rel}:{lineno + off} run 步直接插值 secrets.*（凭据暴露面）："
                    "改经 env 传递，密钥只在必要 job 注入"
                )
    return bad


def _job_write_scopes(block):
    """job 块里的写权限 scope（job 级 permissions 子块）。"""
    scopes, in_perm, ind = [], False, 0
    for line in block:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        cur = len(line) - len(line.lstrip())
        if re.match(r"^\s{4}permissions:\s*$", line):
            in_perm, ind = True, cur
            continue
        if re.match(r"^\s{4}permissions:\s*write-all\s*$", line):
            scopes.append("write-all")
            continue
        if not in_perm:
            continue
        if cur <= ind:
            in_perm = False
            continue
        m = re.match(r"^\s*([A-Za-z0-9_-]+):\s*(\S+)\s*$", line)
        if m and m.group(2).strip("\"'") == "write":
            scopes.append(m.group(1))
    return scopes


def _job_if(block):
    """job 级 if 表达式（单行或折叠块）。"""
    for idx, line in enumerate(block):
        if line.lstrip().startswith("#"):
            continue
        m = re.match(r"^\s{4}if:\s*(.*)$", line)
        if not m:
            continue
        val = m.group(1).strip()
        if val not in (">-", ">", "|-", "|"):
            return val
        out = []
        for nxt in block[idx + 1:]:
            if nxt.strip() and len(nxt) - len(nxt.lstrip()) <= 4:
                break
            out.append(nxt.strip())
        return " ".join(out)
    return ""


def privilege_problems(text, rel):
    """越权面（S24-1）：禁 pull_request_target；PR 触发面写权限 job 必须有门。"""
    bad = []
    for i, line in enumerate(text.splitlines(), 1):
        if not line.lstrip().startswith("#") and PR_TARGET.match(line):
            bad.append(f"{rel}:{i} 使用 pull_request_target（不可信上下文带密钥，越权面）")
    pr = bool(PR_TRIGGER.search(text))
    for job, block in jobs_of(text):
        scopes = _job_write_scopes(block)
        if not scopes:
            continue
        if "write-all" in scopes:
            bad.append(f"{rel} job {job} permissions: write-all（越权面）")
        elif pr and not GATE_HINT.search(_job_if(block)):
            bad.append(
                f"{rel} job {job} 在 PR 触发面带写权限 {','.join(scopes)} 且无门"
                "（越权面：写权限 job 须用 if 门限到可信事件/ref）"
            )
    return bad


def _push_has_tags(text):
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.rstrip() != "  push:":
            continue
        for b in trigger_block(lines, i):
            if re.match(r"^\s+tags:\s*\S", b) and not b.lstrip().startswith("#"):
                return True
    return False


def concurrency_problems(text, rel):
    """tag 构建不得 cancel-in-progress（S24-4）：发布件不可被后到推送取消。"""
    if not _push_has_tags(text):
        return []
    block = "\n".join(top_block(text.splitlines(), "concurrency"))
    m = re.search(r"^\s*cancel-in-progress:\s*(.+?)\s*$", block, re.M)
    if not m:
        return [f"{rel} 有 tag 触发但 concurrency 缺 cancel-in-progress（tag 构建可被取消）"]
    val = m.group(1).strip()
    if val == "false":
        return []
    if ("refs/tags" in val or "ref_type" in val) and ("!" in val or "!=" in val):
        return []
    return [
        f"{rel} tag 触发构建 cancel-in-progress={val}"
        "（tag 构建不得被取消：改 false 或按 ref 条件化）"
    ]


def pr_trigger_problems(text, rel):
    """覆盖率/审计必须在 PR 运行（S24-5）：缺 pull_request 触发即点名。"""
    if rel.name not in ("coverage.yml", "audit.yml"):
        return []
    if re.search(r"^  pull_request:\s*$", text, re.M):
        return []
    return [f"{rel} 缺 pull_request 触发（覆盖率/审计须在 PR 运行）"]


def write_perm_problems(text, rel):
    """job 级写权限最小授权（S30-2）：必须登记在 WRITE_JOBS 且带理由。"""
    bad = []
    for job, block in jobs_of(text):
        allowed = WRITE_JOBS.get((rel.name, job), {})
        for scope in _job_write_scopes(block):
            if allowed.get(scope, "").strip():
                continue
            bad.append(
                f"{rel} job {job} 写权限 {scope} 未登记或理由留白"
                "（写权限只许必要 job 按需声明，并在 workflow_catalog.WRITE_JOBS 写清理由）"
            )
    return bad


def _uses_step(block, i):
    """定位第 i 行 `uses:` 所属步骤块（`- name:` 在上的步骤也须收全）。"""
    if block[i].lstrip().startswith("- "):
        return step_block(block, i)
    ind = len(block[i]) - len(block[i].lstrip())
    j = i
    while j > 0:
        prev = block[j - 1]
        pind = len(prev) - len(prev.lstrip())
        if prev.lstrip().startswith("- ") and pind < ind:
            return step_block(block, j - 1)
        j -= 1
    return step_block(block, i)


def login_registry_bads(text, rel):
    """镜像仓库面只许 ghcr.io（S49-245/248）：docker/login-action 缺 registry 时
    缺省落 docker.io；任何 live `registry:` 声明指向他库亦红——正式制品统一
    托管 ghcr.io，缺写或他库一律判红。"""
    bad = []
    for job, block in jobs_of(text):
        for i, line in enumerate(block):
            if not re.match(r"^\s*(?:-\s+)?uses:\s*docker/login-action@", line):
                continue
            sb = _uses_step(block, i)
            if not has_key(sb, "registry", "ghcr.io"):
                bad.append(
                    f"{rel} job {job} docker/login-action 未显式钉 registry: ghcr.io"
                    "（缺省落 docker.io；正式制品统一托管 ghcr.io）"
                )
    for i, line in enumerate(text.splitlines(), 1):
        m = re.match(r"^\s*registry:\s*(\S+)\s*$", line)
        if not m or line.lstrip().startswith("#"):
            continue
        if m.group(1).strip('"').strip("'") != "ghcr.io":
            bad.append(
                f"{rel}:{i} registry 只许 ghcr.io（正式制品统一托管 ghcr.io），"
                f"收到 {m.group(1)}"
            )
    return bad


def mask_problems(text, rel):
    """失败显形（S30-4）：continue-on-error 非 false 即红，唯一例外是登记缓存步。"""
    name = str(rel).replace("\\", "/")
    allowed = FAIL_OPEN_CACHE.get(name)
    lines = [""] + text.splitlines()
    bad = []
    for m in CONTINUE.finditer(text):
        no = text.count("\n", 0, m.start()) + 1
        if allowed and "uses: actions/cache" in lines[no - 1]:
            continue
        bad.append(
            f"{rel}:{no} continue-on-error 掩盖失败（{m.group(1).strip() or '空值'}）"
            "——红必须显形；fail-open 缓存步须登记 FAIL_OPEN_CACHE"
        )
    return bad


def checkout_cred_bads(text, rel):
    """checkout 凭据不落盘（S49-232）：actions/checkout 缺省把 GITHUB_TOKEN 写进
    `.git/config`，后续构建脚本/第三方步骤可读（写权限 job 尤甚）。全部 checkout
    步必须显式 `persist-credentials: false`（本仓无 git push/私有远端需求）。"""
    bad = []
    for job, block in jobs_of(text):
        for i, line in enumerate(block):
            if not re.match(r"^\s*(?:-\s+)?uses:\s*actions/checkout@", line):
                continue
            sb = step_block(block, i)
            if not has_key(sb, "persist-credentials", "false"):
                bad.append(
                    f"{rel} job {job} checkout 未设 persist-credentials: false"
                    "（token 落 .git/config，构建脚本可读）"
                )
    return bad
