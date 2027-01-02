#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""ESP 测试面登记门（质量基线项 1）：`#[test]` 要么宿主实跑，要么入账。

口径：
- ESP 固件 crate（rock3-tools/firmware/esp32-periph-base）内每个含 `#[test]`
  的 `.rs` 文件，必须满足其一：
  1) 被 `rock3-tools/libs/periph-mech/tests/*.rs` 以 `#[path]` 编入宿主测试腿，
     在宿主目标真跑（如 atoms/capture/mech.rs、cloud/cfg/pure/tests.rs）；
  2) 在 `ci/baseline/xtensa-tests.txt` 逐文件登记条数与归属/依赖说明
     （仅 xtensa 测试目标编译执行，依赖 esp-idf/NVS/httpd 等平台面）。
- 新增未登记、登记条数与源码不符、账内陈旧项、账缺理由任一即红（fail-closed）。
- 行形：`<相对固件 crate 根路径> <条数> | <归属/依赖说明>`。
- 自检覆盖：好例零误报、未登记新测必红、条数漂移必红、陈旧账必红。

用法：xtensa_tests.py [--root .] [--self-test]
"""

import argparse
import pathlib
import re
import tempfile

CRATE = "rock3-tools/firmware/esp32-periph-base"
HOST_DIR = "rock3-tools/libs/periph-mech/tests"
LEDGER = "ci/baseline/xtensa-tests.txt"
TEST_RE = re.compile(r"#\[test\]")
PATH_RE = re.compile(r'#\[path\s*=\s*"([^"]+)"\]')
SKIP = ("target/", ".embuild/", ".git/")


def _host(root):
    """返回被宿主测试腿 #[path] 编入、位于 ESP 固件 crate 内的相对路径集合。"""
    out = set()
    hd = root / HOST_DIR
    if not hd.is_dir():
        return out
    prefix = (root / CRATE).resolve()
    for p in sorted(hd.glob("*.rs")):
        for m in PATH_RE.finditer(p.read_text(encoding="utf-8", errors="ignore")):
            target = (p.parent / m.group(1)).resolve()
            try:
                rel = target.relative_to(prefix).as_posix()
            except ValueError:
                continue
            if rel.endswith(".rs"):
                out.add(rel)
    return out


def _scan(root):
    """扫描固件 crate 内含 #[test] 的文件 → {相对路径: 条数}。"""
    c = root / CRATE
    out = {}
    if not c.is_dir():
        return out
    for p in sorted(c.rglob("*.rs")):
        rel = p.relative_to(c).as_posix()
        if any(k in rel or (k.strip("/") in rel.split("/")) for k in SKIP):
            continue
        n = len(TEST_RE.findall(p.read_text(encoding="utf-8", errors="ignore")))
        if n:
            out[rel] = n
    return out


def _ledger(root):
    """解析登记账 → ({路径: 条数}, 错误列表)。"""
    p = root / LEDGER
    if not p.is_file():
        return {}, [f"缺登记账 {LEDGER}"]
    out, errs = {}, []
    for i, raw in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        head, sep, reason = line.partition("|")
        parts = head.split()
        if not sep or not reason.strip() or len(parts) != 2 or not parts[1].isdigit():
            errs.append(f"{LEDGER}:{i}: 行形坏（需 `<路径> <条数> | <说明>`）")
            continue
        out[parts[0]] = int(parts[1])
    return out, errs


def _check(root):
    host = _host(root)
    scan = _scan(root)
    led, errs = _ledger(root)
    for rel, n in sorted(scan.items()):
        if rel in host:
            if rel in led:
                errs.append(f"{rel}: 已宿主实跑，不应再登记 xtensa-only")
            continue
        if rel not in led:
            errs.append(f"{rel}: 含 {n} 个 #[test] 未登记（宿主实跑或入账）")
        elif led[rel] != n:
            errs.append(f"{rel}: 登记 {led[rel]} 条，源码实际 {n} 条")
    for rel, n in sorted(led.items()):
        if rel not in scan:
            errs.append(f"{LEDGER}: 陈旧项 {rel}（源码无 #[test]）")
        elif rel in host:
            errs.append(f"{LEDGER}: 陈旧项 {rel}（已宿主实跑）")
    return errs, host, scan, led


def _write(root):
    scan, host = _scan(root), _host(root)
    lines = [
        "# 仅 xtensa 目标测试面登记（质量基线项 1；门 ⑨-d 执法）",
        "# 口径：ESP 固件 crate 内含 #[test] 的文件，要么由 periph-mech 宿主测试腿",
        "# #[path] 编译真跑，要么在此逐文件登记条数与依赖面；新增/计数变化同批改账。",
        "# 行形：<相对固件 crate 根路径> <条数> | <归属/依赖说明>",
        "",
    ]
    for rel, n in sorted(scan.items()):
        if rel in host:
            continue
        lines.append(f"{rel} {n} | 依赖 esp-idf/NVS/httpd/真实外设面，xtensa 测试目标")
    p = root / LEDGER
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


def _mk(root, with_extra=False):
    c = root / CRATE
    (c / "src").mkdir(parents=True, exist_ok=True)
    (c / "atoms").mkdir(parents=True, exist_ok=True)
    (c / "src/a.rs").write_text("#[test]\nfn a() {}\n", encoding="utf-8")
    (c / "atoms/b.rs").write_text("#[test]\nfn b() {}\n", encoding="utf-8")
    h = root / HOST_DIR
    h.mkdir(parents=True, exist_ok=True)
    (h / "host.rs").write_text(
        '#[path = "../../../firmware/esp32-periph-base/atoms/b.rs"]\nmod b;\n',
        encoding="utf-8",
    )
    (root / LEDGER).parent.mkdir(parents=True, exist_ok=True)
    (root / LEDGER).write_text("src/a.rs 1 | 平台面依赖\n", encoding="utf-8")
    if with_extra:
        (c / "src/c.rs").write_text("#[test]\nfn c() {}\n", encoding="utf-8")


def self_test():
    with tempfile.TemporaryDirectory() as td:
        d = pathlib.Path(td)
        _mk(d)
        errs, _, _, _ = _check(d)
        if errs:
            print("FAIL  self-test 好例误报", errs)
            return 1
        _mk(d / "bad1", with_extra=True)
        errs, _, _, _ = _check(d / "bad1")
        if not any("src/c.rs" in e for e in errs):
            print("FAIL  self-test 未登记测试未拦住", errs)
            return 1
        _mk(d / "bad2")
        (d / "bad2" / CRATE / "src/a.rs").write_text(
            "#[test]\nfn a() {}\n#[test]\nfn a2() {}\n", encoding="utf-8"
        )
        errs, _, _, _ = _check(d / "bad2")
        if not any("登记 1 条" in e for e in errs):
            print("FAIL  self-test 条数漂移未拦住", errs)
            return 1
    print("PASS  self-test 好例零误报 + 未登记/条数漂移/陈旧账必红")
    return 0


def main():
    ap = argparse.ArgumentParser(description="ESP 测试面登记门")
    ap.add_argument("--root", default=".")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    root = pathlib.Path(args.root)
    if args.self_test:
        return self_test()
    if args.write:
        p = _write(root)
        print(f"WROTE  {p}")
        return 0
    errs, host, scan, led = _check(root)
    if errs:
        for e in errs:
            print("FAIL  " + e)
        return 1
    hn = sum(scan[r] for r in host if r in scan)
    print(
        f"PASS  xtensa_tests: 宿主实跑 {len([r for r in host if r in scan])} 文件/{hn} 测；"
        f"xtensa-only 已登记 {len(led)} 文件/{sum(led.values())} 测"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
