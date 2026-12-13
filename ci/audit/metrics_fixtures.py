#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""⑫ 质量度量门自检夹具（批986 自 metrics.py 按职责拆出，workflows_audit_fixtures
同款纪律）：夹具文件集与临时仓写盘，断言组装仍留在 metrics.self_test。
同目录平铺 import，不单独执行。"""

import os
import subprocess

from metrics_core import FN_LINES_MAX, FN_NEXT_MAX, FN_TIGHT_MAX, WINDOW


def _selftest_files():
    """自检夹具文件集（数据与写盘分开，单函数 <50 行）。"""
    files = {
        "rock3-base/prod.rs": (
            "fn short() { let _ = 1; }\n"
            "fn rr3_this_name_is_way_too_long_for_limit() {}\n"
            "fn long_one() {\n"
            "    let x = foo().unwrap();\n"
            "    let _ = x;\n"
            "}\n"
        ),
        "rock3-base/tests/t.rs": "fn t() { let x = foo().unwrap(); }\n",
        "rock3-base/src/tests.rs": "fn t() { let x = foo().unwrap(); }\n",
        "rock3-base/src/test_support.rs": "fn s() { let x = foo().unwrap(); }\n",
        "rock3-base/src/test_fixtures.rs": "fn f() { let x = foo().unwrap(); }\n",
        "rock3-base/src/gen.rs": "// @generated\nfn g() { let x = foo().unwrap(); }\n",
        "rock3-modules/rr3-demo/src/lib.rs": (
            "fn wait() {\n"
            "    let _ = foo().unwrap();\n"
            "    std::thread::sleep(std::time::Duration::from_millis(1500));\n"
            "}\n"
        ),
        "rock3-modules/rr3-demo/tests/t.rs": (
            "fn t() {\n"
            "    std::thread::sleep(std::time::Duration::from_millis(1500));\n"
            "}\n"
        ),
        "rock3-base/longfn.rs": (
            "fn too_long() {\n"
            + "".join(f"    let v{i} = {i};\n" for i in range(FN_LINES_MAX + 2))
            + "}\n"
        ),
        "rock3-base/midfn.rs": (
            "fn mid() {\n"
            + "".join(f"    let m{i} = {i};\n" for i in range(FN_TIGHT_MAX + 2))
            + "}\n"
        ),
        "rock3-base/targetfn.rs": (
            "fn target() {\n"
            + "".join(f"    let t{i} = {i};\n" for i in range(FN_NEXT_MAX + 2))
            + "}\n"
        ),
    }
    dup = "".join(f"const D{i}: u8 = {i};\n" for i in range(WINDOW))
    files["rock3-base/src/dup_a.rs"] = dup
    files["rock3-base/src/dup_b.rs"] = dup
    # 脚本面重复（批695）：同一段 10 行脚本也要被抓——重复率扩到 .py/.sh 后，
    # 判据面若只认 Rust，扩面就只是把分母做大而分子永远为零（假绿）。
    sh = "".join(f'printf "line-{i}\\n"\n' for i in range(WINDOW))
    files["rock3-tools/dup_a.sh"] = "#!/usr/bin/env bash\n" + sh
    files["rock3-tools/dup_b.py"] = sh
    # 注释与字面量内容不算克隆证据：两段只有注释相同的脚本必须零命中。
    note = "".join(f"# 同一段注释第 {i} 行\n" for i in range(WINDOW))
    files["rock3-tools/note_a.sh"] = note
    files["rock3-tools/note_b.py"] = note
    # 表行连续区不是克隆（批984）：每行字符串不同、引号折叠后同形，窗窗相叠成
    # 一条连续区——数据表本身就是去重终点，一个窗口都不计。
    table = "".join(f'("GET", "/p{i}", &[], ""),\n' for i in range(20))
    files["rock3-base/src/table_run.rs"] = table
    # 同文件两段相离的克隆仍是热点（批984）：间距 ≥ WINDOW 的两个组件互为
    # 归并对象，计成 (A, A) 自重复对。
    twin = "".join(f"static S{i}: u8 = {i};\n" for i in range(WINDOW))
    mid = "".join(f"const U{i}: u8 = {i};\n" for i in range(WINDOW))
    files["rock3-base/src/dup_self.rs"] = twin + mid + twin
    # Python 档 CC（批698）：1 + if + 两个布尔短路符 + for + except + 三元 = 7。
    files["rock3-tools/cc.py"] = (
        "def f(a, b):\n"
        "    if a and b or a:\n"
        "        for i in range(3):\n"
        "            pass\n"
        "    try:\n"
        "        pass\n"
        "    except ValueError:\n"
        "        pass\n"
        "    return 1 if a else 2\n"
    )
    # Python 长名（批971）：与 Rust 同值（NAME_MAX），脚本面实况清零后钉防回涨。
    files["rock3-tools/longname.py"] = (
        "def this_name_is_way_too_long_for_gate():\n"
        "    return 1\n"
    )
    # sh 长名（批973）：折注释/串后行级匹配；字符串里的 awk 伪定义必须放行。
    # sh 体量三档（批1028）：81/61/51 行三函数逐档命中——>80 计 1、>60 计 2、
    # >50 计 3；行数口径 = 头到尾原文行（真解析器边界锚 `}`）。
    files["rock3-tools/longname.sh"] = (
        "#!/usr/bin/env bash\n"
        "definitely_way_too_long_fn_name() {\n"
        "    return 1\n"
        "}\n"
        "awk 'function very_long_awk_inner_fn() { body }'\n"
        + "sh_fn_80() {\n"
        + "".join(f"    v{i}={i}\n" for i in range(79))
        + "}\n"
        + "sh_fn_60() {\n"
        + "".join(f"    w{i}={i}\n" for i in range(59))
        + "}\n"
        + "sh_fn_50() {\n"
        + "".join(f"    t{i}={i}\n" for i in range(49))
        + "}\n"
    )
    return files


def _selftest_repo(td):
    """自检夹具：把文件集写盘并纳入临时 git 索引。"""
    for rel, text in _selftest_files().items():
        path = os.path.join(td, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    subprocess.run(["git", "init", "-q"], cwd=td, check=True)
    subprocess.run(["git", "add", "-A"], cwd=td, check=True)
