#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""文档数字/帮助漂移门（R6-e）：机器真值对账 README/status 声明与 rr3-flash --help。

对账面：
1. rr3-flash usage 的 provision-image 目标集合 == image-manifest 非 ESP 目标集合；
2. rock3-profiles README 装配单总数/形态分布 == index.toml；
3. rock3-hardware README 机型档数 == index.toml machine 条目数；
4. rock3-tools README deploy .sh 数、探针目录 .py/探针/辅助数 == 文件系统；
5. rock3-base README crate 总数/生产件数 == layers.toml；
6. rock3-contracts README slots 数与层分布、topics 现值条数/kind/owner/retired == TOML。

用法：doc-drift.py [--root .] [--self-test]
"""

import argparse
import collections
import pathlib
import re
import sys
import tempfile
import tomllib

USAGE_SRC = "rock3-tools/cli/rr3-flash/src/main.rs"
MANIFEST = "rock3-contracts/deploy/image-manifest.toml"
PROFILES_INDEX = "rock3-profiles/index.toml"
PROFILES_README = "rock3-profiles/README.md"
HW_INDEX = "rock3-hardware/index.toml"
HW_README = "rock3-hardware/README.md"
TOOLS_README = "rock3-tools/README.md"
BASE_README = "rock3-base/README.md"
BASE_LAYERS = "rock3-base/layers.toml"
CONTRACTS_README = "rock3-contracts/README.md"
SLOTS = "rock3-contracts/capability/slots.toml"
TOPICS = "rock3-contracts/messaging/topics.toml"
AUX_PROBES = {
    "probe_common.py", "probe_tty.py", "doa_analysis.py",
    "envelope_gen.py", "doa_probe_selftest.py",
}
PROF_RE = re.compile(r"现登记 \*\*(\d+) 份\*\*装配单（reference (\d+) / product (\d+) / rig (\d+) / variant (\d+)）")
HW_RE = re.compile(r"当前共 \*\*(\d+) 份\*\*机型档")
TOOLS_RE = re.compile(r"deploy/[^\n]*\*\*(\d+) 个 \.sh\*\*")
PROBE_RE = re.compile(r"目录 (\d+) 个 `\.py` = (\d+) 探针 \+ (\d+) 辅助")
BASE_RE = re.compile(r"共 (\d+) 个 crate（(\d+) 个生产件 \+ 测试支撑")
SLOT_RE = re.compile(r"全部 (\d+) 条 `\(name, layer\)` 逐条在册、层分布 (\d+)/(\d+)/(\d+)")
TOPIC_RE = re.compile(
    r"现值为 (\d+) 条主题（event (\d+) / request (\d+) / notification (\d+) / stream (\d+)，"
    r"(\d+) owner，(\d+) 条 retired）"
)


def _toml(path):
    return tomllib.loads(path.read_text(encoding="utf-8"))


def _usage_errs(root):
    src = (root / USAGE_SRC).read_text(encoding="utf-8")
    m = re.search(r"provision-image --target <([^>]+)>", src)
    if not m:
        return ["rr3-flash usage 缺 provision-image 目标清单"]
    usage = {x.strip() for x in m.group(1).split("|") if x.strip()}
    manifest = _toml(root / MANIFEST)
    want = {t["id"] for t in manifest.get("target", []) if t.get("family") != "esp32"}
    return [] if usage == want else [f"rr3-flash usage provision 目标 {sorted(usage)} ≠ manifest {sorted(want)}"]


def _readme_match(root, rel, regex, want, tag):
    text = (root / rel).read_text(encoding="utf-8")
    m = regex.search(text)
    if not m:
        return [f"{rel}: 缺机器对账标记（{tag}）"]
    got = [int(x) for x in m.groups()]
    return [] if got == want else [f"{rel}: {tag} 文档 {got} ≠ 真值 {want}"]


def _profile_errs(root):
    rows = _toml(root / PROFILES_INDEX).get("profile", [])
    kinds = collections.Counter(r.get("kind") for r in rows)
    want = [len(rows), kinds["reference"], kinds["product"], kinds["rig"], kinds["variant"]]
    return _readme_match(root, PROFILES_README, PROF_RE, want, "装配单数/形态分布")


def _hw_errs(root):
    n = len(_toml(root / HW_INDEX).get("machine", []))
    return _readme_match(root, HW_README, HW_RE, [n], "机型档数")


def _tools_errs(root):
    errs = []
    sh_n = len(list((root / "rock3-tools/deploy").glob("*.sh")))
    errs += _readme_match(root, TOOLS_README, TOOLS_RE, [sh_n], "deploy .sh 数")
    py = list((root / "rock3-tools/probes/pi-periph-probe").glob("*.py"))
    aux = sum(1 for p in py if p.name in AUX_PROBES)
    errs += _readme_match(root, TOOLS_README, PROBE_RE, [len(py), len(py) - aux, aux], "探针 .py 数")
    return errs


def _base_errs(root):
    layers = _toml(root / BASE_LAYERS).get("layers", {})
    names = [n for grp in layers.values() for n in grp]
    kit = sum(1 for n in names if "testkit" in n)
    return _readme_match(root, BASE_README, BASE_RE, [len(names), len(names) - kit], "crate 数")


def _contract_errs(root):
    errs = []
    slots = _toml(root / SLOTS).get("slot", [])
    layers = collections.Counter(s.get("layer") for s in slots)
    want = [len(slots), layers["base"], layers["body"], layers["cognition"]]
    errs += _readme_match(root, CONTRACTS_README, SLOT_RE, want, "slots 数/层分布")
    topics = _toml(root / TOPICS).get("topic", [])
    kinds = collections.Counter(t.get("kind") for t in topics)
    owners = len({t.get("owner") for t in topics})
    retired = sum(1 for t in topics if t.get("status") == "retired")
    want_t = [
        len(topics), kinds["event"], kinds["request"], kinds["notification"],
        kinds["stream"], owners, retired,
    ]
    errs += _readme_match(root, CONTRACTS_README, TOPIC_RE, want_t, "topics 现值/分布")
    return errs


def scan_root(root):
    root = pathlib.Path(root)
    errs = []
    errs += _usage_errs(root)
    errs += _profile_errs(root)
    errs += _hw_errs(root)
    errs += _tools_errs(root)
    errs += _base_errs(root)
    errs += _contract_errs(root)
    return errs


def _fixture(base):
    files = {
        USAGE_SRC: 'fn rr3_usage(){ "provision-image --target <pi4b|host-distro>" }\n',
        MANIFEST: '[[target]]\nid="pi4b"\nfamily="block"\n[[target]]\nid="esp32-s3"\nfamily="esp32"\n[[target]]\nid="host-distro"\nfamily="host"\n',
        PROFILES_INDEX: '[[profile]]\nname="a"\nkind="product"\n[[profile]]\nname="b"\nkind="rig"\n',
        PROFILES_README: "现登记 **2 份**装配单（reference 0 / product 1 / rig 1 / variant 0）：\n",
        HW_INDEX: '[[machine]]\nname="a"\n',
        HW_README: "当前共 **1 份**机型档：\n",
        TOOLS_README: "| `deploy/` | — | 部署 **1 个 .sh** ...\n目录 2 个 `.py` = 1 探针 + 1 辅助\n",
        BASE_README: "共 2 个 crate（1 个生产件 + 测试支撑 `rrd-testkit`）\n",
        BASE_LAYERS: '[layers]\na=["x"]\nb=["rrd-testkit"]\n',
        CONTRACTS_README: "全部 2 条 `(name, layer)` 逐条在册、层分布 1/1/0。\n现值为 1 条主题（event 1 / request 0 / notification 0 / stream 0，1 owner，0 条 retired）\n",
        SLOTS: '[[slot]]\nname="a"\nlayer="base"\n[[slot]]\nname="b"\nlayer="body"\n',
        TOPICS: '[[topic]]\nname="t"\nkind="event"\nowner="x"\n',
        "rock3-tools/deploy/a.sh": "#!/usr/bin/env bash\n",
        "rock3-tools/probes/pi-periph-probe/a.py": "",
        "rock3-tools/probes/pi-periph-probe/probe_common.py": "",
    }
    for rel, text in files.items():
        p = base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")


def _bad_usage(base):
    p = base / USAGE_SRC
    p.write_text(p.read_text().replace("<pi4b|host-distro>", "<pi4b|k9>"), encoding="utf-8")


def _bad_profiles(base):
    p = base / PROFILES_README
    p.write_text(p.read_text().replace("**2 份**", "**9 份**"), encoding="utf-8")


def _bad_topics(base):
    p = base / CONTRACTS_README
    p.write_text(p.read_text().replace("现值为 1 条", "现值为 7 条"), encoding="utf-8")


def self_test():
    checks = [
        ("正例", None, 0),
        ("usage 目标漂移必红", _bad_usage, 1),
        ("README 装配单数漂移必红", _bad_profiles, 1),
        ("README topics 现值漂移必红", _bad_topics, 1),
    ]
    miss = 0
    for title, patch, expected in checks:
        with tempfile.TemporaryDirectory() as td:
            _fixture(pathlib.Path(td))
            if patch:
                patch(pathlib.Path(td))
            errs = scan_root(td)
            ok = (1 if errs else 0) == expected
            miss += 0 if ok else 1
            print(f"{'PASS' if ok else 'FAIL'}  doc-drift 自检：{title}（errs={errs[:3]}）")
    return 1 if miss else 0


def main():
    ap = argparse.ArgumentParser(description="文档数字/帮助漂移门（R6-e）")
    ap.add_argument("--root", default=".")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    if self_test():
        return 1
    errs = scan_root(pathlib.Path(args.root).resolve())
    for e in errs:
        print("FAIL  doc-drift: " + e)
    if errs:
        return 1
    print("PASS  doc-drift: usage 目标/README 数字/slots/topics 与机器真值一致")
    return 0


if __name__ == "__main__":
    sys.exit(main())
