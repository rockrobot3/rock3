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


def tags_of(pkg, timeout=15):
    """匿名 token + tags/list：只读公开面，不引 secret。"""
    tok_url = f"https://ghcr.io/token?scope=repository:rockrobot3/{pkg}:pull&service=ghcr.io"
    token = json.load(urllib.request.urlopen(tok_url, timeout=timeout))["token"]
    req = urllib.request.Request(
        f"https://ghcr.io/v2/rockrobot3/{pkg}/tags/list?n=200",
        headers={"Authorization": f"Bearer {token}"},
    )
    return set(json.load(urllib.request.urlopen(req, timeout=timeout)).get("tags") or [])


#: 产物清单（策略面）：显示名 → (包名候选, tag 模板, 该产物的架构 tag 面)。
#: 主镜像随仓改名有新旧两包（批1071）；firmware 与 ota 是独立包，tag 前缀不同
#: （firmware 带 v、ota 不带）——那是各自发布腿的既有命名，不在本件纠正。
TARGETS = (
    ("主镜像", ("rock3", "rockrobot3"), "v{ver}", ("amd64", "arm64", "riscv64")),
    ("firmware", ("rockrobot3-firmware",), "v{ver}", ()),
    ("ota", ("rockrobot3-ota",), "{ver}", ()),
)


def _one(tag, pkgs, archs, fetch):
    """单个产物：候选包按序找"tag 与架构 tag 全在"的那个。"""
    want = [tag] + [f"{tag}-{a}" for a in archs]
    miss = []
    for pkg in pkgs:
        try:
            got = fetch(pkg)
        except Exception as exc:  # 网络/限流/权限：外部事实，按未定
            return "未定", f"{pkg}: {exc}"
        left = [w for w in want if w not in got]
        if not left:
            return "在位", pkg
        miss.append(f"{pkg} 缺 {','.join(left)}")
    return "缺失", "；".join(miss)


def check(ver, fetch=tags_of, targets=TARGETS):
    """→ (状态, 明细)。三态取最坏：任一未定即未定；有缺失即缺失（明细含在位项）。"""
    state, parts = "在位", []
    for name, pkgs, tpl, archs in targets:
        st, detail = _one(tpl.format(ver=ver), pkgs, archs, fetch)
        if st == "未定":
            return "未定", f"{name}: {detail}"
        state = "缺失" if st == "缺失" else state
        parts.append(f"{name}：{'在位' if st == '在位' else '缺'}（{detail}）")
    return state, "；".join(parts)


def _self_test():
    ok = 0

    def case(name, cond):
        nonlocal ok
        print(("PASS  " if cond else "FAIL  ") + "image_tags/" + name)
        ok += 0 if cond else 1

    full = {
        "rock3": {"v1.0.0", "v1.0.0-amd64", "v1.0.0-arm64", "v1.0.0-riscv64"},
        "rockrobot3-firmware": {"v1.0.0"},
        "rockrobot3-ota": {"1.0.0"},
    }

    def fake(tags):
        return lambda pkg: set(tags.get(pkg, set()))

    def bad(_pkg):
        raise OSError("网络不可达")

    case("三产物齐判在位", check("1.0.0", fake(full))[0] == "在位")
    case(
        "主镜像缺一架构判缺失",
        check("1.0.0", fake({**full, "rock3": full["rock3"] - {"v1.0.0-riscv64"}}))[0]
        == "缺失",
    )
    case(
        "旧包兜底（新包只有 edge）",
        "主镜像：在位（rockrobot3）"
        in check("1.0.0", fake({**full, "rock3": {"edge"}, "rockrobot3": full["rock3"]}))[1],
    )
    case(
        "firmware 缺判缺失",
        check("1.0.0", fake({**full, "rockrobot3-firmware": set()}))[0] == "缺失",
    )
    case("取数失败判未定", check("1.0.0", bad)[0] == "未定")
    return 0 if ok == 0 else 1


def main(argv):
    if "--self-test" in argv:
        return _self_test()
    args = [a for a in argv if not a.startswith("-")]
    if not args:
        print("用法: image_tags.py <vX.Y.Z> | --self-test", file=sys.stderr)
        return 2
    ver = args[0][1:] if args[0].startswith("v") else args[0]
    state, detail = check(ver)
    print(f"{state}|{detail}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
