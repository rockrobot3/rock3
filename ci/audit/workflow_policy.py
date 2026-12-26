# SPDX-License-Identifier: Apache-2.0
"""GitHub 流水线结构审计·策略面判据：触发范围 / action 版本矩阵 / job 超时与
缓存参数 / ESP 镜像钉版 / 权限与失败显形。

判据（文本扫描，不做 YAML 解析——workflow 由本仓独占维护，形状稳定）：
- `uses:` 的第三方 action 必须固定完整 40 位 commit SHA 并落在 ACTION_MATRIX
  登记表上——版本升级走显式提交改本表，与 rust-toolchain 钉版同一纪律；浮动
  tag/分支一律判红；本地 action（`./`）不查。
- push 触发必须收窄到 branches/tags（全分支推送白烧 CI）；publish 必须吃 tag。
- 触发面的路径过滤（`paths`/`paths-ignore` 的解析、活性、跳过面、gate 反向）
  住 `workflow_filter.py`——批1106 按职责拆出，本文件只答引用/权限/缓存参数。
- 工具链显式钉版（with.toolchain）与缓存入口：workflow 只能用复合动作
  `./.github/actions/rust-cache`（直接引用 Swatinem/rust-cache 即红），调用方必须
  给 workspaces（缺参跨清单构建冷编/扫仓库根空转），CACHE_ALL_JOBS 另须
  all-crates: "true"。参数判据随入口单点迁移（批1115）。
- ESP 工具链消费者（`uses: ./.github/actions/esp-toolchain`）必须显式钉
  `runs-on: ubuntu-24.04`：IDF v5.2.2 的 Python 依赖面固定在 ≤3.12，ubuntu-latest
  已漂到 3.14（2026-12-02 真红，先漏了 integration.matrix，靠护栏才抓到）。
- 每个 workflow 必须有顶层 `permissions:`（最小权限显式化）：含
  `contents: read`，不得 `write-all`；越权面（pull_request_target / PR 触发面
  写权限 job 无门）与注入/取消/下载校验住 `workflow_boundary.py`。
- 任何 `continue-on-error` 非 false 即红：失败必须显形，不能把红掩成绿
  （漂红巡检与门禁都靠退出码，掩码等于把治理面掏空）。
- 产物面（`upload_problems`）：每条 upload-artifact 步必须显式声明
  `if-no-files-found: error`，`ignore` 只许出现在 `if: failure()` 的诊断上传上；
  download-artifact 点名的产物必须在同一文件里有生产端 upload。

批947 从 workflow_rules.py 按职责拆出（步表对表判据与调度留原文件）；
批1146 再拆自检面（`cert_cover_problems` → `workflow_cover.py`）；
S24 拆边界面（越权/注入/取消/下载校验/外部面重试 → `workflow_boundary.py`）。
行数门（400 管理档只降不升）要求规则核保持小文件。
"""
import re
from workflow_boundary import (
    apt_retry_problems,
    checkout_cred_bads,
    concurrency_problems,
    curl_retry_problems,
    download_problems,
    injection_problems,
    login_registry_bads,
    mask_problems,
    pr_trigger_problems,
    privilege_problems,
    write_perm_problems,
)
from workflow_common import (
    has_key,
    jobs_of,
    live_needle,
    top_block,
    trigger_block,
)
from workflow_catalog import (
    ACTION_MATRIX,
    CACHE_ACTION,
    CACHE_ALL_JOBS,
    ESP_ACTION,
    ESP_IMAGE,
    TOOLCHAIN,
)

USES = re.compile(r"^\s*-?\s*uses:\s*(\S+)")
USES_ANY = re.compile(r"^\s*(?:-\s+)?uses:\s*(\S+)")
STEP_HEAD = re.compile(r"^\s*- ")
UPLOAD = "actions/upload-artifact"
DLOAD = "actions/download-artifact"
SHA = re.compile(r"^[0-9a-f]{40}$")
STEP_ID = re.compile(r"^\s+id:\s*([A-Za-z0-9_-]+)\s*$", re.M)
STEP_REF = re.compile(r"steps\.([A-Za-z0-9_-]+)\.")


def _step_at(block, i):
    """第 i 行所属步骤的完整块：回溯到 `- ` 首行再按缩进收口。

    不能直接用 `step_block(block, i)`：它按 `uses:` 行的缩进切块，而"先 `- name:`
    后 `uses:`"的写法（buildroot 的失败日志上传就是这样）落在更深一级，`with:`
    会被整段切掉——缺件策略与产物名一起读成空。
    """
    j = i
    while j >= 0 and not STEP_HEAD.match(block[j]):
        j -= 1
    if j < 0:
        return block[i:]
    ind = len(block[j]) - len(block[j].lstrip())
    out = [block[j]]
    for line in block[j + 1 :]:
        if line.strip() and len(line) - len(line.lstrip()) <= ind:
            break
        out.append(line)
    return out


def _step_parts(sb):
    """步骤块切两层：步骤自身键（`if:`）与 `with:` 子键（产物名 / 缺件策略）。

    两层必须分开取：`- name: 上传镜像与摘要` 与 `with.name: rock3-zero3-image`
    都是 `name:`，按首命中会把步骤描述当产物名（批1143 首版即如此）。
    """
    with_ind, own, with_ = None, {}, {}
    for line in sb:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        cur = len(line) - len(line.lstrip())
        m = re.match(r"^\s+([A-Za-z0-9_-]+):\s*(.*?)\s*$", line)
        if not m:
            continue
        key, val = m.group(1), m.group(2).strip().strip('"').strip("'")
        if key == "with":
            with_ind = cur
        elif with_ind is not None and cur > with_ind:
            with_.setdefault(key, val)
        elif key not in own:
            own[key] = val
    return own, with_


def _upload_bad(rel, job, own, with_):
    """单条 upload 步的缺件策略判定（空列表=合规）：error 唯一常态，诊断上传可 ignore。"""
    art = with_.get("name") or "?"
    policy = with_.get("if-no-files-found")
    if policy == "error":
        return []
    if policy is None:
        return [
            f"{rel} job {job} 产物 {art} 未声明 if-no-files-found"
            "（action 缺省 warn：没产出也绿，发布件静默消失）"
        ]
    if policy == "ignore" and "failure()" in own.get("if", ""):
        return []
    return [
        f"{rel} job {job} 产物 {art} 缺件策略为 {policy}"
        "（产物面须 error；只有 if: failure() 的诊断上传可 ignore）"
    ]


def _dload_bad(rel, ups, downs):
    """消费端对生产端：download 点名的产物必须有同文件 upload（改名一侧即断链）。"""
    return [
        f"{rel} job {job} 下载产物 {art} 在本文件没有生产端 upload"
        "（改名一侧即静默断链）"
        for job, art in downs
        if art and art not in ups
    ]


def upload_problems(text, rel):
    """产物面缺件策略（批1143）：每条 upload 必须显式表态，且默认必须是 error。

    此前这条面靠**逐名入锚**（批1139 esp32 六条、批1142 覆盖率两条）——锚只护
    已登记的名字，新加的腿照抄 `- uses: actions/upload-artifact` 而不写缺件策略时
    action 缺省 `warn`：构建没产出文件、job 照绿、发布件静默消失。这里改成从文本
    派生（不登记名单）：出现 upload 步就必须有 `if-no-files-found:`，值为 error；
    `ignore` 只留给失败路径的诊断上传（`if: failure()`——那里没有产物是正常语义，
    强制 error 会让"构建失败了但日志也没留下"多报一次假红）。
    另接消费端：download 点名的产物须在同一文件里有生产端 upload，改名一侧不再
    静默断链（buildroot 的 `rock3-zero3-image` 是当前唯一跨 job 产物契约）。
    """
    ups, downs, bad = set(), [], []
    for job, block in jobs_of(text):
        for i, line in enumerate(block):
            m = USES_ANY.match(line)
            if not m:
                continue
            ref = m.group(1).split("@", 1)[0]
            if ref not in (UPLOAD, DLOAD):
                continue
            own, with_ = _step_parts(_step_at(block, i))
            art = with_.get("name")
            if ref == DLOAD:
                downs.append((job, art))
                continue
            if art:
                ups.add(art)
            bad.extend(_upload_bad(rel, job, own, with_))
    return bad + _dload_bad(rel, ups, downs)


def step_problems(rel, jobs):
    """工具链钉版与缓存入口：缺参即红（新结构政策）。

    缓存面（批1115）：唯一入口是复合动作 CACHE_ACTION，workflow 直接引用
    `Swatinem/rust-cache` 即红——每个调用方各抄一份参数时，漏一个（如 target
    落点 extra-dirs）就静默空转，且新加的腿不会有人提醒（批1114 实证 12 处全漏）。
    参数判据随迁移改到动作输入（`workspaces` / `all-crates`），与旧面同口径。
    """
    bad = []
    for name, block in jobs:
        for i, line in enumerate(block):
            m = USES_ANY.match(line)
            if not m:
                continue
            ref = m.group(1)
            sb = _step_at(block, i)
            if ref.startswith("dtolnay/rust-toolchain") and not has_key(
                sb, "toolchain", TOOLCHAIN
            ):
                bad.append(f"{rel} job {name} 工具链未显式钉 {TOOLCHAIN}（with.toolchain 缺失或漂移）")
            if "rust-cache" in ref and ref != CACHE_ACTION:
                bad.append(
                    f"{rel} job {name} 直接引用 {ref}（唯一入口是 {CACHE_ACTION}："
                    "机制单点，漏参数不会有门变红）"
                )
            if ref != CACHE_ACTION:
                continue
            if not has_key(sb, "workspaces"):
                bad.append(f"{rel} job {name} rust-cache 缺 workspaces（扫仓库根=空转）")
            if name in CACHE_ALL_JOBS and not has_key(sb, "all-crates", "true"):
                bad.append(f"{rel} job {name} 跨清单构建缺 all-crates: \"true\"")
    return bad


def esp_image_problems(text, rel):
    """ESP 工具链消费者必须钉受支持镜像（批574）。

    只认活行（注释掉的 `uses` 不算消费）；缺 runs-on 或值不是 ESP_IMAGE 都红
    （fail-closed）：`${{ matrix.os }}` 之类间接写法无法在文本扫描里证明落在受
    支持镜像，按漂移处理。
    """
    bad = []
    for name, block in jobs_of(text):
        if not live_needle(block, ESP_ACTION):
            continue
        runs = [l for l in block
                if re.match(r"^\s{4}runs-on:", l) and not l.lstrip().startswith("#")]
        if not runs:
            bad.append(f"{rel} job {name} 用 esp-toolchain 但缺 runs-on（镜像不可判）")
            continue
        value = runs[0].split(":", 1)[1].strip().strip('"').strip("'")
        if value != ESP_IMAGE:
            bad.append(
                f"{rel} job {name} 用 esp-toolchain 但 runs-on: {value}"
                f"（须钉 {ESP_IMAGE}；ubuntu-latest 已漂到 Python 3.14，"
                "IDF v5.2.2 构建会红在 esp-idf-sys）"
            )
    return bad


def matrix_sha_problems(matrix=None):
    """ACTION_MATRIX 自身完整性（S30-1）：允许值必须是 40 位小写 SHA。"""
    table = ACTION_MATRIX if matrix is None else matrix
    bad = []
    for name, shas in sorted(table.items()):
        bad.extend(
            f"ACTION_MATRIX {name} 允许值 {sha} 不是 40 位小写 SHA（禁止浮动 tag/分支）"
            for sha in sorted(shas)
            if not SHA.match(sha)
        )
    return bad


def uses_problems(text, where):
    """逐行核对 action 引用（本地 action 跳过）。"""
    bad = []
    for i, line in enumerate(text.splitlines(), 1):
        m = USES.match(line)
        if not m or m.group(1).startswith(("./", "docker://")):
            continue
        ref = m.group(1)
        if "@" not in ref:
            bad.append(f"{where}:{i} action 未钉版本: {ref}")
            continue
        name, ver = ref.rsplit("@", 1)
        if not SHA.match(ver):
            bad.append(
                f"{where}:{i} action 未固定完整 SHA（浮动 tag/分支）: {ref}"
                "（须 40 位 commit SHA 并注释原版本标签）"
            )
            continue
        allowed = ACTION_MATRIX.get(name)
        if allowed is None:
            bad.append(f"{where}:{i} action 未在矩阵登记: {ref}")
        elif ver not in allowed:
            bad.append(f"{where}:{i} action 版本漂移: {ref}（允许 {'/'.join(sorted(allowed))}）")
    return bad


def trigger_problems(text, rel):
    """触发面：必须有 on:；push 必须收窄到 branches/tags；publish 必须吃 tag。"""
    bad = []
    if not re.search(r"^on:\s*$", text, re.M):
        bad.append(f"{rel} 缺顶层 on: 触发面")
        return bad
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.rstrip() != "  push:":
            continue
        block = trigger_block(lines, i)
        if not any(re.match(r"^\s+(branches|tags):", b) for b in block):
            bad.append(f"{rel} push 触发缺 branches/tags 范围（全分支推送会白烧 CI）")
        if rel.name == "publish.yml":
            live = [b for b in block if not b.lstrip().startswith("#")]
            if not any(re.match(r"^\s+tags:", b) for b in live):
                bad.append(f"{rel} 发布面必须由 tag 触发（push.tags 缺失）")
            if not any(re.search(r"^\s+branches:.*\bmain\b", b) for b in live):
                bad.append(f"{rel} 发布面 push 触发缺 branches: main（main 推送发 edge）")
    return bad


def dispatch_problems(text, rel):
    """每条流水线必须可手动 dispatch（批1109）：抢修与复验的唯一人工入口。

    `ci-status` 的取消恢复面（"对下面点名的流水线手动 dispatch"）与人工补拍都依赖
    它；删掉不会有任何门变红，只会让恢复指引少一条腿——或让整条流水线只能等下一次
    触碰其路径。
    """
    block = top_block(text.splitlines(), "on")
    if not block:
        return [f"{rel} 缺顶层 on: 触发面"]
    if live_needle(block, "workflow_dispatch:"):
        return []
    return [
        f"{rel} 缺 workflow_dispatch（门禁腿必须可手动 dispatch："
        "ci-status 的取消恢复面与人工补拍都靠它）"
    ]


def dead_id_problems(text, rel):
    """声明了却没人引用的 step id（批1153）：与动作死面同族，但更容易被忽略。

    `id:` 不影响行为、只承载"下游要读我"的承诺。批1152 删掉 `rust-cache` 的
    `cache-hit` 输出后，三处 `id: cache` 当场成了空壳——读者看到 id 会以为命中值
    在被消费。空壳 id 与空壳输入/输出是同一种技术债：要么接上 `steps.<id>.…`，要么删。
    """
    ref = set(STEP_REF.findall(text))
    return [
        f"{rel} step id {sid} 没有任何 steps.{sid}.… 引用（空壳 id：删掉或接上消费者）"
        for sid in sorted(set(STEP_ID.findall(text)) - ref)
    ]


FLOW_KEY = re.compile(
    r"^\s*(?:on|permissions|push|pull_request|pull_request_target|"
    r"workflow_dispatch|workflow_call|schedule|concurrency):\s*\{"
)


def flow_problems(text, rel):
    """结构性键用 YAML 行内映射 `{…}` 时文本门禁会失明（如 `pull_request: {}`、
    `permissions: { contents: write }`、`push: { branches: [...] }`）——一律点名拒，
    要求块式写法，避免触发面/权限/越权判据被绕过。"""
    return [
        f"{rel}:{i} 结构性键使用行内映射 {{…}}（文本门禁失明，改块式写法）: {line.strip()}"
        for i, line in enumerate(text.splitlines(), 1)
        if FLOW_KEY.match(line)
    ]


def policy_problems(text, rel):
    """权限与失败显形：最小权限面 + 不得掩码失败 + 子模块检出须走重试动作。"""
    bad = []
    extra = (
        curl_retry_problems(text, rel)
        + apt_retry_problems(text, rel)
        + checkout_cred_bads(text, rel)
        + download_problems(text, rel)
        + injection_problems(text, rel)
        + privilege_problems(text, rel)
        + concurrency_problems(text, rel)
        + pr_trigger_problems(text, rel)
        + write_perm_problems(text, rel)
        + mask_problems(text, rel)
        + flow_problems(text, rel) + login_registry_bads(text, rel)
    )
    for i, line in enumerate(text.splitlines(), 1):
        if re.match(r"^\s*submodules:\s*recursive\s*$", line):
            bad.append(
                f"{rel}:{i} submodules: recursive（外部可达性无重试：一次超时整腿即死）"
                "——改用 `submodules: false` + `- uses: ./.github/actions/submodules`（批1094/1095）"
            )
        # 子模块远端改写（批1145）：策略单点在 `./.github/actions/submodules`（镜像优先 /
        # atomgit 兜底 / docs-closed 略过）——10 条流水线曾各抄一份，改一处必漏九处。
        if re.match(r"^\s+GIT_CONFIG_KEY_\d+:\s*(?:url\.|submodule\.)", line):
            bad.append(f"{rel}:{i} 不得自带 GIT_CONFIG_KEY 远端改写（策略单点在动作，批1145）")
    if not re.search(r"^permissions:\s*$", text, re.M):
        bad.append(f"{rel} 缺顶层 permissions（最小权限面必须显式）")
        return bad + extra
    joined = "\n".join(top_block(text.splitlines(), "permissions"))
    if "write-all" in joined:
        bad.append(f"{rel} permissions 不得 write-all（按需最小授权）")
    if not re.search(r"^\s+contents:\s*read\s*$", joined, re.M):
        bad.append(f"{rel} permissions 缺 contents: read（checkout 最小面）")
    rest = re.sub(r"^\s+contents:\s*read\s*$", "", joined, flags=re.M)
    leftover = [
        line.strip()
        for line in rest.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    if re.search(r"^\s+[A-Za-z0-9_-]+:\s*write\s*$", joined, re.M):
        bad.append(
            f"{rel} 顶层 permissions 不得声明写权限"
            "（最小权限：写权限下沉到必要 job，顶层只留 contents: read）"
        )
    elif leftover:
        bad.append(
            f"{rel} 顶层 permissions 只许 contents: read（多出 {', '.join(leftover)}）"
        )
    return bad + extra
