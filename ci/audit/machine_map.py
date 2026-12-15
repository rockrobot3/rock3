#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""机型 ↔ 装配单三方对表（批1093，check.sh ⑨-ae）：每台"独立开发板"都要有装配单。

判据（"跨芯片平台快速部署"的数据面）：三面必须一一对齐——
- `rock3-hardware/index.toml` 的 `[[machine]]` 机名（板/机型事实）；
- `rock3-profiles/**/<名>.toml` 的装配单（部署时 rrd 读的那一份）；
- 装配单文件名 stem 与自身 `machine` 字段（rrd 装载按 stem 定位，二者不一致即
  装机面找不到/装错档）。

三向任一不齐即红：机器无装配单 = 这块板**装不起来**（快速部署断在数据面）；
装配单指向未登记机名 = 文档/部署面在说一台不存在的板；stem≠machine = 装配单
自己指名与文件路径打架（装载面只会读错那份）。

为什么需要：叶仓判据各自只守本仓（hardware 判 index 内部引用、profiles 判
index 与文件对上），**跨仓的这一层此前无人判**——新增机器忘了给装配单，四门
全绿而部署时才发现。真仓实测当前 10 机 ↔ 10 装配单三向一致（本门出生即绿）。

用法：machine_map.py [--self-test]
"""

import sys
import tomllib
from pathlib import Path

HW_DIR = "rock3-hardware"
HW_INDEX = (HW_DIR, "index.toml")
PROFILES = ("rock3-profiles", "*.toml")


def hw_index(root):
    """hardware/index.toml 解析结果（缺文件抛 OSError，由调用方点名）。"""
    return tomllib.loads((Path(root).joinpath(*HW_INDEX)).read_text(encoding="utf-8"))


def hw_machines(root):
    """hardware/index.toml 的机名集合。"""
    return {r.get("name") for r in hw_index(root).get("machine", []) if r.get("name")}


def index_gaps(root, doc):
    """index.toml 外键必须可解析（批1105）：芯片表文件在位、板→芯片、机型→板/接线档。

    为什么需要：`[[machine]]` 的 `board`/`harness` 与 `[[board]]` 的 `soc` 是装载面
    按外键取事实的入口——外键悬空时 rrd 读不到板/接线档，症状是"这块板起不来"而
    四门全绿。三面各自只守本仓：hardware 索引内部引用此前无人判。
    """
    socs = [r for r in doc.get("soc", []) if r.get("name")]
    names = {r["name"] for r in socs}
    boards = {r.get("name") for r in doc.get("board", [])}
    harn = {r.get("name") for r in doc.get("harness", [])}
    bad = [
        (f"芯片表 {r['name']}", f"file={r.get('file')} 不存在（索引登记了没有事实表的芯片）")
        for r in socs
        if not (Path(root) / HW_DIR / str(r.get("file"))).is_file()
    ]
    bad += [
        (f"板 {r.get('name')}", f"soc={r.get('soc')} 未在 [[soc]] 登记（这块板没有芯片事实表）")
        for r in doc.get("board", [])
        if r.get("soc") not in names
    ]
    bad += [
        (f"机型 {r.get('name')}", f"board={r.get('board')} 未在 [[board]] 登记（装配面取不到板事实）")
        for r in doc.get("machine", [])
        if r.get("board") not in boards
    ]
    bad += [
        (f"机型 {r.get('name')}", f"harness={r.get('harness')} 未在 [[harness]] 登记")
        for r in doc.get("machine", [])
        if r.get("harness") not in harn
    ]
    return bad


def profiles_of(root):
    """[(相对路径, stem, machine 字段或 None)]——装配单只认顶层 `machine` 键。"""
    base = Path(root).joinpath("rock3-profiles")
    out = []
    for p in sorted(base.rglob("*.toml")):
        if p.name == "index.toml":
            continue
        doc = tomllib.loads(p.read_text(encoding="utf-8"))
        m = doc.get("machine")
        out.append((p.relative_to(root).as_posix(), p.stem, m if isinstance(m, str) else None))
    return out


def scan_root(root):
    """返回 (装配单份数, [(相对路径或机名, 原因)])。"""
    try:
        doc = hw_index(root)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        return 0, [(str(Path(*HW_INDEX)), f"读取失败（{exc}）——本门只在伞仓有意义")]
    machines = {r.get("name") for r in doc.get("machine", []) if r.get("name")}
    profs = profiles_of(root)
    hits = index_gaps(root, doc)
    have = set()
    for rel, stem, m in profs:
        if m is None:
            hits.append((rel, "缺顶层 `machine` 键（rrd 按它选接线档与轴档）"))
            continue
        have.add(m)
        if m != stem:
            hits.append((rel, f"machine={m} 与文件名 stem={stem} 不一致（装载按 stem 定位）"))
        if m not in machines:
            hits.append((rel, f"machine={m} 未在 rock3-hardware/index.toml [[machine]] 登记"))
    hits.extend(
        (name, "机型无装配单（这块板装不起来：补 rock3-profiles/**/<名>.toml）")
        for name in sorted(machines - have)
    )
    return len(profs), hits


def _case(base, machines, profs, board_soc="s0", machine_board="b0", machine_harness="h0"):
    """夹具：芯片表 s0 + 板 b0 + 接线档 h0 + 机型条目（外键可按用例打歪）。"""
    hw = base / "rock3-hardware"
    (hw / "soc").mkdir(parents=True, exist_ok=True)
    (hw / "soc" / "s0.toml").write_text("schema = 1\n", encoding="utf-8")
    head = (
        '[[soc]]\nname = "s0"\nfile = "soc/s0.toml"\n\n'
        f'[[board]]\nname = "b0"\nsoc = "{board_soc}"\nfile = "boards/b0.toml"\n\n'
        '[[harness]]\nname = "h0"\nmachine = "x"\nfile = "harnesses/h0.toml"\n\n'
    )
    body = "".join(
        f'[[machine]]\nname = "{m}"\nkind = "reference"\nmode = "host"\n'
        f'board = "{machine_board}"\nharness = "{machine_harness}"\n'
        f'file = "machines/{m}.toml"\n\n'
        for m in machines
    )
    (hw / "index.toml").write_text(head + body, encoding="utf-8")
    for stem, machine in profs:
        d = base / "rock3-profiles" / "reference"
        d.mkdir(parents=True, exist_ok=True)
        text = f'schema_version = 5\nmachine = "{machine}"\n' if machine else "schema_version = 5\n"
        (d / f"{stem}.toml").write_text(text, encoding="utf-8")


def self_test():
    """七例：三向一致 / 机无单 / 指向未登记机 / stem 不一致 / 板↔芯片 / 机型↔板 / 机型↔接线档。"""
    import tempfile

    cases = [
        ("三向一致放行", ["a"], [("a", "a")], {}, []),
        ("机型无装配单必红", ["a", "b"], [("a", "a")], {}, ["机型无装配单"]),
        ("装配单指向未登记机必红", ["a"], [("a", "a"), ("ghost", "ghost")], {}, ["未在 rock3-hardware"]),
        ("stem 与 machine 不一致必红", ["a"], [("a", "other")], {}, ["与文件名 stem"]),
        ("板指向未登记芯片必红", ["a"], [("a", "a")], {"board_soc": "ghost"}, ["未在 [[soc]] 登记"]),
        ("机型 board 未登记必红", ["a"], [("a", "a")], {"machine_board": "ghost"}, ["未在 [[board]] 登记"]),
        ("机型 harness 未登记必红", ["a"], [("a", "a")], {"machine_harness": "ghost"}, ["未在 [[harness]] 登记"]),
    ]
    ok = True
    for name, machines, profs, kw, want in cases:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            _case(base, machines, profs, **kw)
            _, hits = scan_root(base)
            got = [w for _, why in hits for w in want if w in why]
            good = len(got) == len(want)
            ok = ok and good
            print(f"{'PASS' if good else 'FAIL'}  ⑨-ae 自检：{name}（应 {want}，实得 {hits}）")
    return 0 if ok else 1


def main():
    from gate_entry import audit_cli

    return audit_cli(
        scan_root,
        self_test,
        "FAIL  ⑨-ae 扫面打空（未读到装配单或 hardware 名册，门禁失效）",
        lambda h: f"FAIL  ⑨-ae 机型/装配单对表 {h[0]}（{h[1]}）",
        lambda n: f"PASS  ⑨-ae 机型↔装配单三方一致 + index 外键 0（{n} 份装配单，机名/stem/machine 与 板/芯片/接线档 逐一对上）",
    )


if __name__ == "__main__":
    sys.exit(main())
