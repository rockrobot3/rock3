#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""流水线结构审计·产物面判据：缺件策略 / 留存期 / 下载生产端对表。

每条 `actions/upload-artifact` 步必须显式 `if-no-files-found`（常态 error，仅
`if: failure()` 诊断上传可 ignore）与 `retention-days`（1–90 整数天，防 action
缺省 90 天导致短期构建产物长期占存储）；`actions/download-artifact` 点名的产物
必须在同一文件有生产端 upload（改名一侧即静默断链）。
"""
import re

from workflow_common import jobs_of
from workflow_policy import _step_at, _step_parts

USES_ANY = re.compile(r"^\s*(?:-\s+)?uses:\s*(\S+)")
UPLOAD = "actions/upload-artifact"
DLOAD = "actions/download-artifact"


def _retention_bad(rel, job, art, with_):
    raw = with_.get("retention-days")
    if raw is None:
        return [
            f"{rel} job {job} 产物 {art} 未声明 retention-days"
            "（action 缺省 90 天：短期构建产物长期占存储）"
        ]
    if not raw.isdigit() or not 1 <= int(raw) <= 90:
        return [
            f"{rel} job {job} 产物 {art} retention-days={raw} 非法（须 1–90 整数天）"
        ]
    return []


def _upload_bad(rel, job, own, with_):
    """单条 upload 步判定（空列表=合规）：缺件策略 error 唯一常态、留存期显式 1–90 天。"""
    art = with_.get("name") or "?"
    bad = _retention_bad(rel, job, art, with_)
    policy = with_.get("if-no-files-found")
    if policy == "error":
        return bad
    if policy is None:
        bad.append(
            f"{rel} job {job} 产物 {art} 未声明 if-no-files-found"
            "（action 缺省 warn：没产出也绿，发布件静默消失）"
        )
        return bad
    if policy == "ignore" and "failure()" in own.get("if", ""):
        return bad
    bad.append(
        f"{rel} job {job} 产物 {art} 缺件策略为 {policy}"
        "（产物面须 error；只有 if: failure() 的诊断上传可 ignore）"
    )
    return bad


def _dload_bad(rel, ups, downs):
    """消费端对生产端：download 点名的产物必须有同文件 upload（改名一侧即断链）。"""
    return [
        f"{rel} job {job} 下载产物 {art} 在本文件没有生产端 upload"
        "（改名一侧即静默断链）"
        for job, art in downs
        if art and art not in ups
    ]


def upload_problems(text, rel):
    """产物面缺件策略与留存期（批1143；2026-12-27 增留存期）：每条 upload 必须显式表态，
    缺件默认必须是 error，且必须显式 `retention-days`（1–90 整数，防默认 90 天静默膨胀）。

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
