#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""流水线结构审计自检·策略面负例（批1143/1145/1192/1197；2026-12-27 自
`workflows_audit_bads.py` 按职责拆出：产物缺件策略/留存期、远端改写单点、
外部下载与包管理面）。同目录平铺 import，不单独执行；断言仍在 selftest。"""

import pathlib

from workflow_artifact import upload_problems
from workflow_boundary import apt_retry_problems, curl_retry_problems
from workflow_policy import policy_problems


def _policy_cases():
    """策略面派生判据：产物缺件/留存期、远端改写单点、外部下载与包管理面。"""
    rel = pathlib.Path("x.yml")
    good = (
        "jobs:\n  a:\n    steps:\n"
        "      - uses: actions/upload-artifact@v7\n"
        "        with:\n          name: art-a\n          if-no-files-found: error\n"
        "          retention-days: 7\n"
        "  b:\n    steps:\n      - uses: actions/download-artifact@v8\n"
        "        with:\n          name: art-a\n"
    )
    no_policy = good.replace("          if-no-files-found: error\n", "")
    warn = good.replace("if-no-files-found: error", "if-no-files-found: warn")
    no_ret = good.replace("          retention-days: 7\n", "")
    bad_ret = good.replace("retention-days: 7", "retention-days: 120")
    diag = (
        "jobs:\n  a:\n    steps:\n"
        "      - name: 上传构建日志（失败时）\n"
        "        if: failure()\n"
        "        uses: actions/upload-artifact@v7\n"
        "        with:\n          name: logs\n          if-no-files-found: ignore\n"
        "          retention-days: 7\n"
    )
    broken = (
        "jobs:\n  a:\n    steps:\n"
        "      - uses: actions/upload-artifact@v7\n"
        "        with:\n          name: art-a\n          if-no-files-found: error\n"
        "          retention-days: 7\n"
        "  b:\n    steps:\n      - uses: actions/download-artifact@v8\n"
        "        with:\n          name: art-b\n"
    )
    cfg = (
        "permissions:\n  contents: read\n"
        "jobs:\n  a:\n    steps:\n      - run: echo hi\n"
    )
    cfg_line = cfg.replace(
        "jobs:", 'env:\n  GIT_CONFIG_KEY_0: url.https://atomgit.com/.insteadOf\njobs:'
    )
    curl_bare = "      - run: curl -fsSL -o /tmp/x.zip https://example.invalid/x.zip\n"
    curl_ok = (
        "      - run: |\n"
        "          curl -fsSL -o /tmp/x.zip \\\n"
        "            --retry 3 --retry-delay 3 https://example.invalid/x.zip\n"
        '          echo "deadbeef  /tmp/x.zip" | sha256sum -c -\n'
    )
    apt_bare = (
        "      - run: |\n"
        "          if ! command -v qemu-aarch64-static >/dev/null 2>&1; then\n"
        "            sudo apt-get install -y -qq qemu-user-static\n"
        "          fi\n"
    )
    apt_ok = (
        "      - uses: ./.github/actions/apt-retry\n"
        "        with:\n"
        "          packages: qemu-user-static\n"
        "          title: br-qemu\n"
        "          log: br-qemu\n"
    )
    return [
        ("产物面合规零误报", not upload_problems(good, rel)),
        ("产物缺件策略缺声明被抓",
         any("未声明 if-no-files-found" in b for b in upload_problems(no_policy, rel))),
        ("产物留存期缺声明被抓",
         any("未声明 retention-days" in b for b in upload_problems(no_ret, rel))),
        ("产物留存期越界被抓",
         any("retention-days=120 非法" in b for b in upload_problems(bad_ret, rel))),
        ("产物缺件策略降到 warn 被抓",
         any("缺件策略为 warn" in b for b in upload_problems(warn, rel))),
        ("失败路径诊断上传可 ignore", not upload_problems(diag, rel)),
        ("下载产物无生产端被抓",
         any("没有生产端 upload" in b for b in upload_problems(broken, rel))),
        ("远端改写策略单点：workflow 自带即红",
         any("GIT_CONFIG_KEY 远端改写" in b
             for b in policy_problems(cfg_line, rel))),
        ("远端改写策略单点：动作内落地零误报",
         not policy_problems(cfg, rel)),
        ("外部下载面：裸 curl 必点名",
         any("curl 缺 --retry" in b for b in curl_retry_problems(curl_bare, rel))),
        ("外部下载面：--retry 在续行里零误报",
         not curl_retry_problems(curl_ok, rel)),
        ("外部下载面：合规写法不改变其它策略面判据",
         not policy_problems(cfg + "\n" + curl_ok, rel)),
        ("包管理面：裸调 apt-get 必点名",
         any("裸调 apt-get" in b for b in apt_retry_problems(apt_bare, rel))),
        ("包管理面：走 apt-retry 动作零误报",
         not apt_retry_problems(apt_ok, rel)),
    ]
