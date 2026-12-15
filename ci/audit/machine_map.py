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

HW_INDEX = ("rock3-hardware", "index.toml")
PROFILES = ("rock3-profiles", "*.toml")


def hw_machines(root):
    """hardware/index.toml 的机名集合（缺文件抛 OSError，由调用方点名）。"""
    doc = tomllib.loads((Path(root).joinpath(*HW_INDEX)).read_text(encoding="utf-8"))
    return {r.get("name") for r in doc.get("machine", []) if r.get("name")}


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
        machines = hw_machines(root)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        return 0, [(str(Path(*HW_INDEX)), f"读取失败（{exc}）——本门只在伞仓有意义")]
    profs = profiles_of(root)
    hits = []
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


def _case(base, machines, profs):
    hw = base / "rock3-hardware"
    hw.mkdir(parents=True, exist_ok=True)
    body = "".join(f'[[machine]]\nname = "{m}"\nkind = "reference"\nmode = "host"\nfile = "machines/{m}.toml"\n\n' for m in machines)
    (hw / "index.toml").write_text(body, encoding="utf-8")
    for stem, machine in profs:
        d = base / "rock3-profiles" / "reference"
        d.mkdir(parents=True, exist_ok=True)
        text = f'schema_version = 5\nmachine = "{machine}"\n' if machine else "schema_version = 5\n"
        (d / f"{stem}.toml").write_text(text, encoding="utf-8")


def self_test():
    """四例：三向一致放行 / 机无装配单必红 / 指向未登记机必红 / stem≠machine 必红。"""
    import tempfile

    cases = [
        ("三向一致放行", ["a"], [("a", "a")], []),
        ("机型无装配单必红", ["a", "b"], [("a", "a")], ["机型无装配单"]),
        ("装配单指向未登记机必红", ["a"], [("a", "a"), ("ghost", "ghost")], ["未在 rock3-hardware"]),
        ("stem 与 machine 不一致必红", ["a"], [("a", "other")], ["与文件名 stem"]),
    ]
    ok = True
    for name, machines, profs, want in cases:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            _case(base, machines, profs)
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
        lambda n: f"PASS  ⑨-ae 机型↔装配单三方一致 0（{n} 份装配单，机名/stem/machine 逐一对上）",
    )


if __name__ == "__main__":
    sys.exit(main())
