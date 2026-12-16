#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""版本化正式镜像的 ghcr 在位回读（批1126）：`ci-status` 的 `IMAGE` 行取数件。

为什么单独一件：正式制品托管 ghcr 此前只有"发布时验一次"（`release-verify`），
发布之后 tag 是否还在、是否被误删，巡检看不见——2026-12-16 本机回读时还先误判
了一次"v0.0.8 主镜像缺失"。原因是**仓改名后 ghcr 包不随仓迁移**（批1071）：
v0.0.8 及更早制品住旧包 `rockrobot3`，新制品落 `rock3`，只查新包必然误判。
故本件把"包名候选"作为策略输入、把"该 tag 与三架构 tag 是否齐"作为判据。

输出（单行，`|` 分隔，便于 bash 渲染）：
  在位|<包名>                          该包 tag 与 <tag>-amd64/arm64/riscv64 全在
  缺失|<包名>: 缺 <tag,...>；...        所有候选包都不完整（逐包列缺项）
  未定|<原因>                          取数失败（网络/限流/权限）——不是缺件

退出码：0 = 已给出结论（含"缺失"）；2 = 参数错误（调用方按未定处理）。
`--self-test` 用注入的假取数钉住三分支，不联网。
"""

import json
import sys
import urllib.request

PKGS = ("rock3", "rockrobot3")
ARCHES = ("amd64", "arm64", "riscv64")


def tags_of(pkg, timeout=15):
    """匿名 token + tags/list：只读公开面，不引 secret。"""
    tok_url = f"https://ghcr.io/token?scope=repository:rockrobot3/{pkg}:pull&service=ghcr.io"
    token = json.load(urllib.request.urlopen(tok_url, timeout=timeout))["token"]
    req = urllib.request.Request(
        f"https://ghcr.io/v2/rockrobot3/{pkg}/tags/list?n=200",
        headers={"Authorization": f"Bearer {token}"},
    )
    return set(json.load(urllib.request.urlopen(req, timeout=timeout)).get("tags") or [])


def check(tag, pkgs=PKGS, fetch=tags_of):
    """→ (状态, 明细)。命中第一个完整包即"在位"；全部失败即"未定"。"""
    want = [tag] + [f"{tag}-{a}" for a in ARCHES]
    missing = []
    for pkg in pkgs:
        try:
            got = fetch(pkg)
        except Exception as exc:  # 网络/限流/权限：外部事实，按未定
            return "未定", f"{pkg}: {exc}"
        miss = [w for w in want if w not in got]
        if not miss:
            return "在位", pkg
        missing.append(f"{pkg}: 缺 {','.join(miss)}")
    return "缺失", "；".join(missing)


def _self_test():
    ok = 0

    def case(name, cond):
        nonlocal ok
        print(("PASS  " if cond else "FAIL  ") + "image_tags/" + name)
        ok += 0 if cond else 1

    full = {"v1.0.0", "v1.0.0-amd64", "v1.0.0-arm64", "v1.0.0-riscv64"}
    case("三架构齐判在位", check("v1.0.0", ("a",), lambda p: full) == ("在位", "a"))
    case(
        "缺一架构判缺失",
        check("v1.0.0", ("a",), lambda p: full - {"v1.0.0-riscv64"})[0] == "缺失",
    )
    case(
        "旧包兜底（新包只有 edge）",
        check("v1.0.0", ("new", "old"), lambda p: full if p == "old" else {"edge"})[1]
        == "old",
    )

    def boom(_p):
        raise OSError("网络不可达")

    case("取数失败判未定", check("v1.0.0", ("a",), boom)[0] == "未定")
    return 0 if ok == 0 else 1


def main(argv):
    if "--self-test" in argv:
        return _self_test()
    tags = [a for a in argv if a.startswith("v")]
    if not tags:
        print("用法: image_tags.py <vX.Y.Z> | --self-test", file=sys.stderr)
        return 2
    state, detail = check(tags[0])
    print(f"{state}|{detail}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
