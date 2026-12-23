#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""面板前端确定性构建门（S36/P-02）：`www/src/*.js` 按文件名排序确定性拼接为
`www/app.js`；`--write` 重生成，默认/`--check` 校验仓库产物与重生成逐字一致，
`--self-test` 跑正反例自检。

用法：
  python3 ci/platform/panel-frontend-build.py            # 校验
  python3 ci/platform/panel-frontend-build.py --write    # 重新生成
  python3 ci/platform/panel-frontend-build.py --self-test
退出码：0 = 一致；1 = 漂移/缺源/自检失败。
"""

import argparse
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
WWW = ROOT / "rock3-modules" / "rr3-interact" / "src" / "adapters" / "panel" / "www"
SRC_DIR = WWW / "src"
OUT = WWW / "app.js"

BANNER = (
    '"use strict";\n'
    "// SPDX-License-Identifier: Apache-2.0\n"
    "// 由 www/src/*.js 确定性拼接生成（改源后运行 ci/platform/panel-frontend-build.py --write）\n"
)


def build(src_dir):
    files = sorted(src_dir.glob("*.js"))
    if not files:
        raise SystemExit(f"::error title=panel-frontend::源目录无 .js: {src_dir}")
    parts = [p.read_text(encoding="utf-8").rstrip("\n") for p in files]
    return BANNER + "\n\n".join(parts) + "\n"


def check(src_dir, out):
    built = build(src_dir)
    try:
        actual = out.read_text(encoding="utf-8")
    except OSError as exc:
        return [f"产物不可读 {out}: {exc}"]
    if actual != built:
        return [
            "www/app.js 与 www/src/*.js 重生成不一致（改源后运行 panel-frontend-build.py --write）"
        ]
    return []


def self_test():
    with tempfile.TemporaryDirectory() as td:
        base = pathlib.Path(td)
        src = base / "src"
        src.mkdir()
        (src / "20-b.js").write_text("const b = 1;\n", encoding="utf-8")
        (src / "10-a.js").write_text("const a = 1;\n", encoding="utf-8")
        out = base / "app.js"
        out.write_text(build(src), encoding="utf-8")
        if check(src, out):
            raise SystemExit("::error title=panel-frontend::自检正例被拒")
        out.write_text(out.read_text(encoding="utf-8") + "// drift\n", encoding="utf-8")
        if not check(src, out):
            raise SystemExit("::error title=panel-frontend::自检负例未拒绝（漂移）")
        built = build(src)
        if built.index("const a") > built.index("const b"):
            raise SystemExit("::error title=panel-frontend::自检负例未拒绝（排序）")
        (src / "10-a.js").unlink()
        (src / "20-b.js").unlink()
        try:
            build(src)
        except SystemExit:
            pass
        else:
            raise SystemExit("::error title=panel-frontend::自检负例未拒绝（空源）")
    print("PASS  panel-frontend 自检（正例 + 漂移/排序/空源负例）")


def main():
    ap = argparse.ArgumentParser(description="面板前端确定性构建门")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        self_test()
        return
    if args.write:
        OUT.write_text(build(SRC_DIR), encoding="utf-8")
        print(f"WROTE {OUT.relative_to(ROOT)}")
        return
    errs = check(SRC_DIR, OUT)
    if errs:
        for e in errs:
            print(f"::error title=panel-frontend::{e}", file=sys.stderr)
        raise SystemExit(1)
    n = len(list(SRC_DIR.glob("*.js")))
    print(f"PASS  面板前端确定性构建：{n} 源文件重生成 == www/app.js")


if __name__ == "__main__":
    main()
