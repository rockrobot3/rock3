# SPDX-License-Identifier: Apache-2.0
"""模块叶结构判据（ADR-0032 P5）：清单/组合件/原子件/六段入口/语法。

模块 crate 以 path 依赖 ../../rock3-base/... 跨叶引用基座，独立克隆无法离线
cargo；本判据只判本仓可判的面，跨仓判据（总线主题登记、与基座的依赖边、模块
集合钉数）留在伞仓聚合门 ci/check.sh。

各模块叶进入本文件的唯一差异是仓根（argv[1]）；模块名由目录名派生——manifest、
Cargo、composite 三处名字必须与目录同名，否则同名不同源就是假账。
"""
import pathlib
import sys
import tomllib

from leaf_parse import rr3_parse_tree, rr3_report, rr3_required

REQUIRED = ("README.md", "Cargo.toml", "module.toml", "config.toml", "composite.toml")
SEGMENTS = (
    "src/main.rs",
    "src/app/mod.rs",
    "src/domain/mod.rs",
    "src/ports/mod.rs",
    "src/adapters/mod.rs",
)


def rr3_manifest_bad(root, name):
    """module.toml：名字/必填键/语言/能力面/发布前缀（全在册才放行）。"""
    bad = []
    try:
        doc = tomllib.loads((root / "module.toml").read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return [f"module.toml 读取失败: {exc}"]
    man = doc.get("manifest", {})
    if man.get("name") != name:
        bad.append(f"module.toml manifest.name={man.get('name')!r} 与目录名 {name!r} 不符")
    for key in ("schema_version", "version", "type", "lang", "entry"):
        if man.get(key) in (None, ""):
            bad.append(f"module.toml manifest.{key} 缺失")
    if man.get("lang") not in (None, "rust"):
        bad.append(f"module.toml manifest.lang={man.get('lang')!r} 应为 rust")
    if not doc.get("provides", {}).get("capabilities", []):
        bad.append("module.toml provides.capabilities 为空（能力面打空即门禁失效）")
    for topic in doc.get("events", {}).get("publishes", []):
        if not str(topic).startswith(f"{name}/"):
            bad.append(f"module.toml publishes 主题前缀不等于 manifest.name: {topic}")
    return bad


def rr3_composite_bad(root, name):
    """composite.toml：名字/原子件非空/声明与目录两侧对账。"""
    bad = []
    try:
        doc = tomllib.loads((root / "composite.toml").read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return [f"composite.toml 读取失败: {exc}"]
    comp = doc.get("composite", {})
    if comp.get("name") != name:
        bad.append(f"composite.toml composite.name={comp.get('name')!r} 与目录名 {name!r} 不符")
    atoms = doc.get("assemble", {}).get("atoms", [])
    if not atoms:
        bad.append("composite.toml assemble.atoms 为空（组合件未装配任何原子件）")
    atoms_dir = root / "atoms"
    on_disk = {p.name for p in atoms_dir.iterdir() if p.is_dir()} if atoms_dir.is_dir() else set()
    declared = set(atoms)
    for missing in sorted(declared - on_disk):
        bad.append(f"composite.toml 声明的原子件目录不存在: atoms/{missing}")
    for orphan in sorted(on_disk - declared):
        bad.append(f"atoms/{orphan} 未在 composite.toml 声明（组合件与原子件账对不上）")
    return bad


def rr3_atoms_bad(root):
    """原子件五件套 + atom.toml 名字/槽位。"""
    atoms_dir = root / "atoms"
    if not atoms_dir.is_dir():
        return ["缺少 atoms/ 目录"]
    bad = []
    for atom in sorted(p for p in atoms_dir.iterdir() if p.is_dir()):
        for piece in ("atom.toml", "assemble.toml", "mech.rs", "private.rs", f"{atom.name}.rs"):
            if not (atom / piece).is_file():
                bad.append(f"原子件五件套缺件: atoms/{atom.name}/{piece}")
        try:
            am = tomllib.loads((atom / "atom.toml").read_text(encoding="utf-8"))
            if am.get("atom", {}).get("name") != atom.name:
                bad.append(
                    f"atoms/{atom.name}/atom.toml atom.name="
                    f"{am.get('atom', {}).get('name')!r} 与目录名不符"
                )
            if not am.get("provides", {}).get("slots"):
                bad.append(f"atoms/{atom.name}/atom.toml provides.slots 为空")
        except Exception as exc:  # noqa: BLE001
            bad.append(f"atoms/{atom.name}/atom.toml 读取失败: {exc}")
    return bad


def rr3_cargo_bad(root, name):
    """Cargo.toml：包名同名 + 独立 [workspace]（不吃基座继承）。"""
    bad = []
    try:
        cargo = tomllib.loads((root / "Cargo.toml").read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return [f"Cargo.toml 读取失败: {exc}"]
    if cargo.get("package", {}).get("name") != name:
        bad.append(f"Cargo.toml package.name={cargo.get('package', {}).get('name')!r} 与目录名不符")
    if "workspace" not in cargo:
        bad.append("Cargo.toml 缺 [workspace]（模块是独立工程，不吃 rock3-base/runtime 继承）")
    return bad


def main():
    root = pathlib.Path(sys.argv[1])
    name = root.name
    bad = rr3_parse_tree(root)
    bad += rr3_required(root, REQUIRED)
    for rel in SEGMENTS:
        if not (root / rel).is_file():
            bad.append(f"六段入口缺失: {rel}")
    bad += rr3_manifest_bad(root, name)
    bad += rr3_composite_bad(root, name)
    bad += rr3_atoms_bad(root)
    bad += rr3_cargo_bad(root, name)
    rr3_report(bad)
    print(f"PASS  {name} 模块清单/组合件/原子件/六段入口对得上，TOML/JSON 可解析")
    return 0


if __name__ == "__main__":
    sys.exit(main())
