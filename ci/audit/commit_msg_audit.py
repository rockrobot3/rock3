#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""⑬ 提交面卫生：提交信息与提交身份不得含本机标识。

追踪文件扫描（git grep）看不到提交对象，故本脚本补该盲区。判据：
命中集合必须与 ci/baseline/commit-msg-allow.txt 逐条相等——
新增命中即红（豁免表不许追加），表内哈希不再命中亦红（历史重写须重锚）。

扫面 = 伞仓 + 全部（含嵌套）子模块的工作树索引（批1118）：原实现只在伞仓根跑
`git log`，而结构迁移后真生产码面在 15 个叶仓里——叶仓提交信息写出本机路径
不会红，是"索引盲区"的第八处（前七处：⑨-e 批1009、⑬ 批1010、语法门 批1110、
文档门⑤ 批1111、展开截断 批1116、构建目录 批1117、未入册源码 批1118）。
未初始化/缺席的叶（CI 匿名检出略过 docs-closed）按"不存在"跳过——它没有提交面
可审，不是判据失效；任一在册仓是浅克隆则按环境错误退 2（假绿比红更坏）。

退出码：0 干净 / 1 红 / 2 环境错误 / 3 非 git 仓库（调用方按 SKIP 处理）。
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

PAT = re.compile(r"/Users/|trae_projects|C:\\Users")
LOCAL_DOM = re.compile(r"@(?:localhost|[^@\s]*\.local)$")
ALLOW_REL = "ci/baseline/commit-msg-allow.txt"
FMT = "%H%x1f%an%x1f%ae%x1f%cn%x1f%ce%x1f%B"


def _load_allow(root: Path) -> set[str]:
    path = root / ALLOW_REL
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as e:
        raise RuntimeError(f"豁免表不可读 {ALLOW_REL}：{e}") from e
    out = set()
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            out.add(line)
    return out


def _hits(records: list[str]) -> set[str]:
    hits = set()
    for rec in records:
        parts = rec.split("\x1f")
        if len(parts) < 6:
            continue
        sha = parts[0].strip()
        if not sha:
            continue
        ident = " ".join(parts[1:5])
        body = "\x1f".join(parts[5:])
        bad = bool(PAT.search(body) or PAT.search(ident))
        bad = bad or bool(LOCAL_DOM.search(parts[2])) or bool(LOCAL_DOM.search(parts[4]))
        if bad:
            hits.add(sha)
    return hits


def _judge(hits: set[str], allow: set[str]) -> int:
    new = sorted(hits - allow)
    stale = sorted(allow - hits)
    for sha in new[:5]:
        print(f"NEW   {sha[:8]}（提交信息或身份含本机标识）")
    for sha in stale[:5]:
        print(f"STALE {sha[:8]}（豁免条目已不命中，历史被重写须重锚）")
    if not new and not stale:
        print(f"提交信息与身份无本机标识（{len(hits)} 条豁免命中）")
        return 0
    return 1


def _git_log(repo: Path) -> list[str]:
    out = subprocess.run(
        ["git", "log", "-z", f"--format={FMT}"],
        cwd=repo,
        capture_output=True,
        check=False,
    )
    if out.returncode != 0:
        raise RuntimeError(f"git log 失败于 {repo}（退出码 {out.returncode}）")
    return [r for r in out.stdout.decode("utf-8", "replace").split("\x00") if r]


def _repos(root: Path) -> list[tuple[str, Path]]:
    """(相对路径, 工作树) 清单：伞仓在前，其余按 `submodule status --recursive`。

    只收实际存在的目录：未初始化的叶没有提交面，跳过不是放行。
    """
    out = subprocess.run(
        ["git", "submodule", "status", "--recursive"],
        cwd=root,
        capture_output=True,
        check=False,
    )
    if out.returncode != 0:
        raise RuntimeError(f"git submodule status 失败（退出码 {out.returncode}）")
    repos = [(".", root)]
    for line in out.stdout.decode("utf-8", "replace").splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        path = root / parts[1]
        if path.is_dir():
            repos.append((parts[1], path))
    return repos


def _is_shallow(repo: Path) -> bool:
    out = subprocess.run(
        ["git", "rev-parse", "--is-shallow-repository"],
        cwd=repo,
        capture_output=True,
        check=False,
    )
    return out.stdout.decode().strip() == "true"


def _repo_root() -> Path:
    out = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], capture_output=True, check=False
    )
    if out.returncode != 0:
        raise SystemExit(3)
    return Path(out.stdout.decode().strip())


def _self_test() -> int:
    leak = "a" * 40 + "\x1fN\x1fn@h\x1fN\x1fn@h\x1f正文提到 /Users/x/ 的路径"
    clean = "b" * 40 + "\x1fN\x1fn@h\x1fN\x1fn@h\x1f正常提交"
    local = "c" * 40 + "\x1fN\x1fn@localhost\x1fN\x1fn@localhost\x1f正常提交"
    cases = [
        (_hits([clean]), set(), 0),
        (_hits([clean, leak]), {"a" * 40}, 0),
        (_hits([clean, leak]), set(), 1),
        (_hits([clean]), {"a" * 40}, 1),
        (_hits([local]), set(), 1),
    ]
    for hits, allow, want in cases:
        got = _judge_quiet(hits, allow)
        if got != want:
            print(f"FAIL 自检：hits={hits} allow={allow} 期望 {want} 实得 {got}")
            return 1
    print("PASS 提交面审计自检五例")
    return 0


def _judge_quiet(hits: set[str], allow: set[str]) -> int:
    new = hits - allow
    stale = allow - hits
    return 1 if new or stale else 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return _self_test()
    try:
        root = _repo_root()
        repos = _repos(root)
        shallow = [rel for rel, path in repos if _is_shallow(path)]
        if shallow:
            print(
                "浅克隆无法校验提交面（须 fetch-depth: 0）："
                + "、".join(shallow[:5]),
                file=sys.stderr,
            )
            return 2
        payload = []
        for _rel, path in repos:
            payload.extend(_git_log(path))
    except SystemExit:
        raise
    except RuntimeError as e:
        print(str(e), file=sys.stderr)
        return 2
    try:
        allow = _load_allow(root)
    except RuntimeError as e:
        print(str(e), file=sys.stderr)
        return 2
    return _judge(_hits(payload), allow)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
