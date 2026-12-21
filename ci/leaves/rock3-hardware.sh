#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# rock3-hardware 叶子仓独立门禁（ADR-0032 P4）。
# hardware 是纯数据叶：判据只到"TOML/JSON 可解析、索引与事实表对得上、
# 追踪面无本机绝对路径"。跨仓判据（装配单/模块消费硬件事实）留在伞仓聚合门。
# 公共骨架见 ci/lib/leaf_common.sh；解析面见 ci/lib/leaf_parse.py。
set -uo pipefail
. "$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/../lib" && pwd)/leaf_common.sh"
rr3_leaf_init rock3-hardware rock3-hardware
rr3_leaf_need_py rock3-hardware

if PYTHONPATH="$RR3_LEAF_LIB_DIR" python3 - "$root" <<'PY'
import pathlib
import sys
import tomllib

from leaf_parse import rr3_index_rows, rr3_parse_tree, rr3_report, rr3_required

root = pathlib.Path(sys.argv[1])
bad = rr3_parse_tree(root)
bad += rr3_required(root, ("README.md", "index.toml", "machines/default.toml"))

KINDS = {"reference", "product", "rig", "devkit"}
MODES = {"host", "rtos", "bare"}
DOMAINS = {
    "soc": "soc",
    "board": "boards",
    "component": "components",
    "interconnect": "interconnects",
    "harness": "harnesses",
    # 第六域（S21）：此前漏在 DOMAINS 外，machines/*.toml 封闭性检查是死代码。
    "machine": "machines",
    # 行程档案（ADR-0033 裁定 4）：不是第六域之外的新事实域，随名册封闭性入册。
    "axis": "machines/axis",
}
try:
    index = tomllib.loads((root / "index.toml").read_text(encoding="utf-8"))
    rows = index.get("machine", [])
    rows_bad, seen = rr3_index_rows(
        root, index, "machine", ("name", "kind", "mode", "file"),
        KINDS, MODES, "事实表", "机")
    bad += rows_bad

    domain_names = {}
    for key, subdir in DOMAINS.items():
        items = index.get(key, [])
        if not items:
            bad.append(f"index.toml 无 [[{key}]] 条目（六域与行程档须全量登记）")
        names = set()
        for row in items:
            name = row.get("name")
            for field in ("name", "file"):
                if not row.get(field):
                    bad.append(f"index.toml [[{key}]] 条目缺 {field}: {row}")
            if name in names:
                bad.append(f"index.toml [[{key}]] 重复名: {name}")
            names.add(name)
            if row.get("file"):
                if not row["file"].startswith(subdir + "/"):
                    bad.append(f"{key}/{name}: file={row['file']} 不在 {subdir}/")
                elif not (root / row["file"]).is_file():
                    bad.append(f"{key}/{name}: 事实表 {row['file']} 不存在")
        domain_names[key] = names

    socs = domain_names.get("soc", set())
    boards = domain_names.get("board", set())
    machines = seen
    harnesses = domain_names.get("harness", set())
    for row in index.get("board", []):
        if row.get("soc") and row["soc"] not in socs:
            bad.append(f"board/{row.get('name')}: soc={row['soc']!r} 未在 [[soc]] 登记")
    for row in index.get("component", []):
        if row.get("board") and row["board"] not in boards:
            bad.append(f"component/{row.get('name')}: board={row['board']!r} 未在 [[board]] 登记")
    for row in index.get("harness", []):
        if row.get("machine") and row["machine"] not in machines:
            bad.append(f"harness/{row.get('name')}: machine={row['machine']!r} 未在 [[machine]] 登记")
    for row in rows:
        if row.get("board") and row["board"] not in boards:
            bad.append(f"machine/{row.get('name')}: board={row['board']!r} 未在 [[board]] 登记")
        if row.get("harness") and row["harness"] not in harnesses:
            bad.append(f"machine/{row.get('name')}: harness={row['harness']!r} 未在 [[harness]] 登记")
    for row in index.get("axis", []):
        if row.get("machine") and row["machine"] not in machines:
            bad.append(f"axis/{row.get('name')}: machine={row['machine']!r} 未在 [[machine]] 登记")
    for row in index.get("interconnect", []):
        if row.get("machine") and row["machine"] not in machines:
            bad.append(f"interconnect/{row.get('name')}: machine={row['machine']!r} 未在 [[machine]] 登记")
        path = row.get("file")
        if not path or not (root / path).is_file():
            continue
        try:
            data = tomllib.loads((root / path).read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            bad.append(f"interconnect/{row.get('name')}: {path} 解析失败: {exc}")
            continue
        if data.get("name") != row.get("name"):
            bad.append(f"interconnect/{row.get('name')}: 文件 name={data.get('name')!r} 与索引名不一致")
        if data.get("machine") != row.get("machine"):
            bad.append(
                f"interconnect/{row.get('name')}: 文件 machine={data.get('machine')!r} "
                f"与索引 {row.get('machine')!r} 不一致"
            )
        for end in ("a", "b"):
            if data.get(end) not in boards:
                bad.append(f"interconnect/{row.get('name')}: {end}={data.get(end)!r} 未在 [[board]] 登记")
        if not data.get("conductor"):
            bad.append(f"interconnect/{row.get('name')}: 缺 [[conductor]] 线组")

    # 部署链反向核（批1185）：上面全是"引用方指得着吗"（正向）——板引 soc、机引板、
    # 线束引机。反向那半边此前无人判：一张芯片表登记了却没有任何板用它，等于"这颗
    # 芯片的平台环境在流水线里验着，却没有一块可部署的板"；一块板登记了却没有任何
    # 机型用它，等于"板在册但装配单无从定位它"。两条都是"跨芯片平台快速部署"断在
    # 数据面的形态，且都只在真正的部署动作时才会被人发现。
    used_soc = {row.get("soc") for row in index.get("board", []) if row.get("soc")}
    for name in sorted(socs - used_soc):
        bad.append(f"soc/{name}: 无任何 [[board]] 引用（芯片表没有可部署的板）")
    used_board = {row.get("board") for row in rows if row.get("board")}
    for name in sorted(boards - used_board):
        bad.append(f"board/{name}: 无任何 [[machine]] 引用（板在册却无装配单可定位）")

    # 封闭性双向核（裁定 1"没有索引条目的文件不生效"的执法半边）：各域子目录里
    # 实际存在的 *.toml 必须全部在 index 有条目；名册指向不存在的文件由上方校验
    # 抓。machines 域 rglob 会扫到 axis 子目录，按 axis 登记集剔除后比对。
    for key, subdir in DOMAINS.items():
        registered = {row["file"] for row in index.get(key, []) if row.get("file")}
        d = root / subdir
        on_disk = {
            p.relative_to(root).as_posix()
            for p in d.rglob("*.toml")
            if p.is_file()
        } if d.is_dir() else set()
        if key == "machine":
            on_disk = {p for p in on_disk if not p.startswith("machines/axis/")}
        strays = sorted(on_disk - registered)
        if strays:
            bad.append(f"{key} 域存在未登记文件（裁定 1 封闭性）: {strays[:5]}")
except Exception as exc:  # noqa: BLE001
    bad.append(f"index.toml 读取失败: {exc}")

rr3_report(bad)
print("PASS  rock3-hardware 仓名册（六域+行程档）与事实表双向对得上")
PY
then
  :
else
  echo "FAIL  rock3-hardware 仓结构与语法"
  fail=1
fi

if rr3_leaf_git_ok rock3-hardware; then
  rr3_leaf_abs rock3-hardware
  rr3_leaf_hygiene rock3-hardware shell
fi
rr3_leaf_done rock3-hardware
