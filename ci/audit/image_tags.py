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


def _token(pkg, timeout=15):
    """匿名 pull token：只读公开面，不引 secret。"""
    url = f"https://ghcr.io/token?scope=repository:rockrobot3/{pkg}:pull&service=ghcr.io"
    return json.load(urllib.request.urlopen(url, timeout=timeout))["token"]


def tags_of(pkg, timeout=15):
    """匿名 token + tags/list：只读公开面，不引 secret。"""
    req = urllib.request.Request(
        f"https://ghcr.io/v2/rockrobot3/{pkg}/tags/list?n=200",
        headers={"Authorization": f"Bearer {_token(pkg, timeout)}"},
    )
    return set(json.load(urllib.request.urlopen(req, timeout=timeout)).get("tags") or [])


def index_archs(pkg, tag, timeout=15):
    """tag 指向的多架构索引里含哪些 linux 架构（批1156）。

    tag 在 ≠ 制品齐套：把单架构镜像重打成 `vX.Y.Z`，tag 面照样"在位"。索引面才是
    "这一版真能跑三种板子"的证据。attestation 条目的 platform 是 `unknown/unknown`
    （构建证明，不是可运行镜像），按 os==linux 过滤掉，不参与架构集合。
    """
    req = urllib.request.Request(
        f"https://ghcr.io/v2/rockrobot3/{pkg}/manifests/{tag}",
        headers={
            "Authorization": f"Bearer {_token(pkg, timeout)}",
            "Accept": "application/vnd.oci.image.index.v1+json,"
            "application/vnd.docker.distribution.manifest.list.v2+json",
        },
    )
    body = json.load(urllib.request.urlopen(req, timeout=timeout))
    plats = [(m.get("platform") or {}) for m in body.get("manifests") or []]
    return {p.get("architecture") for p in plats if p.get("os") == "linux"}


#: 产物清单（策略面）：显示名 → (包名候选, tag 模板候选, 该产物的架构 tag 面)。
#: 主镜像随仓改名有新旧两包（批1071）。**tag 候选**不只是兼容：同一产物在不同
#: 发布腿里出现过两种命名——`rockrobot3-ota` 的历史 tag 是 `0.0.8`（当时的推送点
#: 无 v 前缀），现行 `buildroot.yml` 推 `v${VER}`；只认一种会在另一侧误报缺失
#: （批1128：巡检口径必须与**发布端现状**和**已发历史**同时成立）。
TARGETS = (
    ("主镜像", ("rock3", "rockrobot3"), ("v{ver}",), ("amd64", "arm64", "riscv64")),
    ("firmware", ("rockrobot3-firmware",), ("v{ver}",), ()),
    ("ota", ("rockrobot3-ota",), ("{ver}", "v{ver}"), ()),
    # buildroot（批1161）：RK3566 完整镜像（4.3GB，四层）由 buildroot.yml 的 release
    # 腿以 oras 推 ghcr，首发 0.0.8 同样是裸版本号命名。此前只有周程匿名回读看它，
    # 每拍巡检看不见——tag 被误删要等一周。distro 暂不纳入：v0.0.8 时该包尚未入
    # 发布面，纳入即在本版期常显"缺"（误读为丢件），待其首次随 `v*` 发布后再加。
    ("buildroot", ("rockrobot3-buildroot",), ("{ver}", "v{ver}"), ()),
)

#: 滚动通道（批1155）：`publish` 在 main 每拍推 `edge`（含三架构 tag），它是"当前主干
#: 是否可发布"的唯一连续证据；版本化 tag 只在打标签那天才更新。发布腿静默停推时，
#: 版本面（`TARGETS`）仍全在位——两个通道分开核，缺一个都不会被另一个掩盖。
#: firmware/ota 没有 edge 通道（它们只在 tag 上发布），因此不纳入。
CHANNEL = (("rock3", "rockrobot3"), ("edge",), ("amd64", "arm64", "riscv64"))


def _one(tags, pkgs, archs, fetch, idx=None):
    """单个产物：候选包 × 候选 tag，找"tag、架构 tag、索引架构"三者全在的那一组。"""
    want = {t: [t] + [f"{t}-{a}" for a in archs] for t in tags}
    miss = []
    for pkg in pkgs:
        try:
            got = fetch(pkg)
        except Exception as exc:  # 网络/限流/权限：外部事实，按未定
            return "未定", f"{pkg}: {exc}"
        for tag, need in want.items():
            if [w for w in need if w not in got]:
                continue
            if archs and idx is not None:
                try:
                    have = idx(pkg, tag)
                except Exception as exc:
                    return "未定", f"{pkg}:{tag} 索引回读失败（{exc}）"
                lack = sorted(set(archs) - have)
                if lack:
                    miss.append(f"{pkg}:{tag} 索引缺 {','.join(lack)}")
                    continue
            return "在位", f"{pkg}:{tag}"
        miss.append(f"{pkg} 缺 {','.join(sorted({w for need in want.values() for w in need}))}")
    return "缺失", "；".join(miss)


def check(ver, fetch=tags_of, targets=TARGETS, index=index_archs):
    """→ (状态, 明细)。三态取最坏：任一未定即未定；有缺失即缺失（明细含在位项）。"""
    state, parts = "在位", []
    for name, pkgs, tpls, archs in targets:
        st, detail = _one([t.format(ver=ver) for t in tpls], pkgs, archs, fetch, index)
        if st == "未定":
            return "未定", f"{name}: {detail}"
        state = "缺失" if st == "缺失" else state
        parts.append(f"{name}：{'在位' if st == '在位' else '缺'}（{detail}）")
    return state, "；".join(parts)


def check_edge(fetch=tags_of, index=index_archs):
    """滚动通道 edge：→ (状态, 明细)。与版本面同口径（tag + 三架构 tag + 索引架构）。"""
    return _one(["edge"], CHANNEL[0], CHANNEL[2], fetch, index)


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
        "rockrobot3-buildroot": {"1.0.0"},
    }

    def fake(tags):
        return lambda pkg: set(tags.get(pkg, set()))

    def bad(_pkg):
        raise OSError("网络不可达")

    # 索引面（批1156）：三架构齐的假索引；缺 arm64 的假索引；取数即失败的假索引。
    def idx_ok(_pkg, _tag):
        return {"amd64", "arm64", "riscv64"}

    def idx_lack(_pkg, _tag):
        return {"amd64", "arm64"}

    def idx_bad(_pkg, _tag):
        raise OSError("manifest 不可读")

    case("四产物齐判在位", check("1.0.0", fake(full), index=idx_ok)[0] == "在位")
    case(
        "主镜像缺一架构判缺失",
        check("1.0.0", fake({**full, "rock3": full["rock3"] - {"v1.0.0-riscv64"}}),
              index=idx_ok)[0] == "缺失",
    )
    case(
        "旧包兜底（新包只有 edge）",
        "主镜像：在位（rockrobot3:"
        in check("1.0.0", fake({**full, "rock3": {"edge"}, "rockrobot3": full["rock3"]}),
                 index=idx_ok)[1],
    )
    case(
        "tag 候选第二项命中（ota 的 v 前缀命名）",
        "ota：在位" in check("1.0.0", fake({**full, "rockrobot3-ota": {"v1.0.0"}}),
                            index=idx_ok)[1],
    )
    case(
        "firmware 缺判缺失",
        check("1.0.0", fake({**full, "rockrobot3-firmware": set()}), index=idx_ok)[0]
        == "缺失",
    )
    # buildroot（批1161）：前两例钉"裸版本号（历史命名）"与"未来 v 前缀"两侧都放行，
    # 第三例钉缺件——它此前只由周程匿名回读看，每拍巡检失明。
    case(
        "buildroot 裸版本号命中",
        "buildroot：在位（rockrobot3-buildroot:1.0.0）"
        in check("1.0.0", fake(full), index=idx_ok)[1],
    )
    case(
        "buildroot v 前缀命中",
        "buildroot：在位"
        in check("1.0.0", fake({**full, "rockrobot3-buildroot": {"v1.0.0"}}),
                 index=idx_ok)[1],
    )
    case(
        "buildroot 缺判缺失",
        check("1.0.0", fake({**full, "rockrobot3-buildroot": set()}), index=idx_ok)[0]
        == "缺失",
    )
    case("取数失败判未定", check("1.0.0", bad, index=idx_ok)[0] == "未定")
    # 索引面三例（批1156）：tag 与架构 tag 都在，但索引里少架构 = 单架构重打，仍判缺失。
    case(
        "索引缺架构判缺失",
        check("1.0.0", fake(full), index=idx_lack)[0] == "缺失"
        and "索引缺 riscv64" in check("1.0.0", fake(full), index=idx_lack)[1],
    )
    case("索引回读失败判未定", check("1.0.0", fake(full), index=idx_bad)[0] == "未定")
    edge = {"rock3": {"edge", "edge-amd64", "edge-arm64", "edge-riscv64"}}
    case("edge 四标齐判在位", check_edge(fake(edge), index=idx_ok)[0] == "在位")
    case(
        "edge 缺一架构判缺失",
        check_edge(fake({"rock3": {"edge", "edge-amd64", "edge-arm64"}}), index=idx_ok)[0]
        == "缺失",
    )
    case(
        "edge 旧包兜底",
        "rockrobot3:edge"
        in check_edge(fake({**edge, "rock3": set(), "rockrobot3": edge["rock3"]}),
                      index=idx_ok)[1],
    )
    case("edge 索引缺架构判缺失", check_edge(fake(edge), index=idx_lack)[0] == "缺失")
    case("edge 取数失败判未定", check_edge(bad, index=idx_ok)[0] == "未定")
    return 0 if ok == 0 else 1


def main(argv):
    if "--self-test" in argv:
        return _self_test()
    if "--edge" in argv:
        state, detail = check_edge()
        print(f"{state}|{detail}")
        return 0
    args = [a for a in argv if not a.startswith("-")]
    if not args:
        print("用法: image_tags.py <vX.Y.Z> | --edge | --self-test", file=sys.stderr)
        return 2
    ver = args[0][1:] if args[0].startswith("v") else args[0]
    state, detail = check(ver)
    print(f"{state}|{detail}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
