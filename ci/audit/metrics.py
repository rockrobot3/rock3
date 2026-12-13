#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""质量度量门 CLI（B11，规约门第 ⑫ 步）：测量核在 metrics_core.py，本文件只做入口与自检。"""

import os
import subprocess
import sys

from metrics_core import (
    FN_LINES_MAX,
    FN_NEXT_MAX,
    FN_TIGHT_MAX,
    FFI_PREFIXES,
    LONG_SLEEP_MS,
    NAME_MAX,
    WINDOW,
    dup_pairs,
    load_baseline,
    measure,
    measure_all_cc,
    measure_py,
    measure_sh_names,
    repo_root,
)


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
    files["rock3-tools/longname.sh"] = (
        "#!/usr/bin/env bash\n"
        "definitely_way_too_long_fn_name() {\n"
        "    return 1\n"
        "}\n"
        "awk 'function very_long_awk_inner_fn() { body }'\n"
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


def worst_row(rows):
    """基线内最大落点（空 = 空串）：让下一拆目标在 CI 日志里直接可见。"""
    if not rows:
        return ""
    rel, name, n = max(rows, key=lambda x: x[2])
    return f"；最大 {n} 行 {rel}:{name}"


def self_test():
    """夹具自检：生产面计数、测试面剔除、长睡扫面与重复窗口各一条判据。"""
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        _selftest_repo(td)
        (total, dup_lines, ccs, long_names, unwrap_sites, unwrap_locs, long_sleeps,
         fn_over, fn_over60, fn_over50, dup_occ) = measure(td)
        py_rows = measure_py(td)
        py_long = py_long_names(py_rows)
        sh_long = measure_sh_names(td)
        all_ccs = measure_all_cc(td)

    checks = [
        (f"生产面 unwrap=2（实得 {unwrap_sites}）", unwrap_sites == 2),
        (f"panic 落点行号可回指（实得 {len(unwrap_locs)} 处）",
         ("rock3-base/prod.rs", 4) in unwrap_locs
         and ("rock3-modules/rr3-demo/src/lib.rs", 2) in unwrap_locs),
        (f"生产长睡=1（实得 {len(long_sleeps)}）", len(long_sleeps) == 1),
        (f"超长函数名=1（实得 {len(long_names)}）", len(long_names) == 1),
        (f"生产函数>{FN_LINES_MAX} 行=1（实得 {len(fn_over)}）", len(fn_over) == 1),
        (f"生产函数>{FN_TIGHT_MAX} 行=2（实得 {len(fn_over60)}）", len(fn_over60) == 2),
        (f"生产函数>{FN_NEXT_MAX} 行=3（实得 {len(fn_over50)}）", len(fn_over50) == 3),
        (f"重复行={6 * WINDOW}（跨件两对＋同件相离一对；表行连续区不计；实得 {dup_lines}）",
         dup_lines == 6 * WINDOW),
        (f"函数数=7（实得 {len(ccs)}）", len(ccs) == 7),
        (f"Python 档取到 2 个函数（实得 {len(py_rows)}）", len(py_rows) == 2
         and py_rows[0][2] == 7),
        (f"Python 长名=1（实得 {len(py_long)}）",
         py_long == [("rock3-tools/longname.py", "this_name_is_way_too_long_for_gate")]),
        (f"sh 长名=1（awk 内嵌伪定义放行；实得 {sh_long}）",
         sh_long == [("rock3-tools/longname.sh", "definitely_way_too_long_fn_name")]),
        (f"全源面 CC 计入测试面（实得 {len(all_ccs)} > 生产 {len(ccs)}）",
         len(all_ccs) > len(ccs)),
        (f"有效行>0（实得 {total}）", total > 0),
        (f"热点对取到三对（实得 {dup_pairs(dup_occ)}）",
         {(a, b) for (a, b), _ in dup_pairs(dup_occ)}
         == {("rock3-base/src/dup_a.rs", "rock3-base/src/dup_b.rs"),
             ("rock3-tools/dup_a.sh", "rock3-tools/dup_b.py"),
             ("rock3-base/src/dup_self.rs", "rock3-base/src/dup_self.rs")}),
        ("表行连续区不入热点（形制非克隆，批984）",
         ("rock3-base/src/table_run.rs", "rock3-base/src/table_run.rs")
         not in {(a, b) for (a, b), _ in dup_pairs(dup_occ)}),
        ("热点 top=1 只回最热一对", len(dup_pairs(dup_occ, top=1)) == 1),
    ]
    for name, ok in checks:
        print(("PASS  " if ok else "FAIL  ") + "⑫ 自检：" + name)
    return 0 if all(ok for _, ok in checks) else 1


def check_dup(total, dup_lines, base):
    """重复率：窗口行占有效行的比例。"""
    pct = dup_lines / total * 100
    if pct <= base["dup_max_pct"]:
        print(f"PASS  ⑫ 重复率 {pct:.2f}% ≤ 门槛 {base['dup_max_pct']:.2f}%"
              f"（有效行 {total}，重复 {dup_lines}，W={WINDOW}）")
        return True
    print(f"FAIL  ⑫ 重复率 {pct:.2f}% > 门槛 {base['dup_max_pct']:.2f}%"
          f"（有效行 {total}，重复 {dup_lines}；先合公共件，别复制粘贴）",
          file=sys.stderr)
    return False


def check_cc(ccs, base):
    """圈复杂度：均值与单函数最大值双基线。"""
    mean = round(sum(ccs) / len(ccs), 2)
    top = max(ccs)
    if mean <= base["cc_mean_max"] + 1e-9 and top <= base["cc_max_fn"]:
        print(f"PASS  ⑫ 圈复杂度 均值 {mean} ≤ 基线 {base['cc_mean_max']:.2f}，"
              f"最大 {top} ≤ 基线 {base['cc_max_fn']}（目标均值 2.5，已达标）")
        return True
    print(f"FAIL  ⑫ 圈复杂度回归：均值 {mean}（基线 {base['cc_mean_max']:.2f}）、"
          f"最大 {top}（基线 {base['cc_max_fn']}）——拆函数或下调基线须评审",
          file=sys.stderr)
    return False


def check_py_cc(rows, base):
    """Python 档圈复杂度（批698）：独立基线，不与 Rust 的 2.5/8 合并。"""
    if not rows:
        print("FAIL  ⑫ Python 档度量面为空（.py 零函数）", file=sys.stderr)
        return False
    ccs = [cc for _, _, cc in rows]
    mean = round(sum(ccs) / len(ccs), 2)
    top = max(ccs)
    cap_m, cap_f = base["py_cc_mean_max"], base["py_cc_max_fn"]
    if mean <= cap_m + 1e-9 and top <= cap_f:
        print(f"PASS  ⑫ Python 圈复杂度 均值 {mean} ≤ 基线 {cap_m:.2f}，"
              f"最大 {top} ≤ 基线 {cap_f}（{len(rows)} 函数；独立档，不与 Rust 合并）")
        return True
    worst = sorted(rows, key=lambda r: -r[2])[:3]
    print(f"FAIL  ⑫ Python 圈复杂度回归：均值 {mean}（基线 {cap_m:.2f}）、"
          f"最大 {top}（基线 {cap_f}）；最热 {worst}", file=sys.stderr)
    return False


def py_long_names(rows):
    """Python 面超长函数名（批971）：[(文件, 名)]；与 Rust 同值同豁免。"""
    return [(rel, name) for rel, name, _ in rows
            if len(name.encode()) > NAME_MAX and not name.startswith(FFI_PREFIXES)]


def check_py_names(rows, base):
    """Python 面函数名长度档（批971）：脚本面实况清零后钉防回涨，只降不升。"""
    long_names = py_long_names(rows)
    cap = base["py_long_names_max"]
    if len(long_names) <= cap:
        print(f"PASS  ⑫ Python 超长函数名 {len(long_names)} ≤ 基线 {cap}"
              f"（>{NAME_MAX}B；sh 面同值另列一档，批973）")
        return True
    print(f"FAIL  ⑫ Python 超长函数名 {len(long_names)} > 基线 {cap}："
          f"{sorted(long_names, key=lambda x: -len(x[1].encode()))[:8]}", file=sys.stderr)
    return False


def check_sh_names(rows, base):
    """sh 面函数名长度档（批973）：把批971 的抽查面升级为执法面，只降不升。"""
    cap = base["sh_long_names_max"]
    if len(rows) <= cap:
        print(f"PASS  ⑫ sh 超长函数名 {len(rows)} ≤ 基线 {cap}"
              f"（>{NAME_MAX}B；折注释/串后行级匹配，awk 内嵌形态放行）")
        return True
    worst = sorted(rows, key=lambda x: -len(x[1].encode()))[:8]
    print(f"FAIL  ⑫ sh 超长函数名 {len(rows)} > 基线 {cap}：{worst}", file=sys.stderr)
    return False


def check_fn_tier(rows, base, key, limit, note):
    """生产函数行数档位（80/60/50 三档同形，只降不升）。"""
    cap = base[key]
    if len(rows) <= cap:
        print(f"PASS  ⑫ 生产函数 >{limit} 行 {len(rows)} ≤ 基线 {cap}（{note}）")
        return True
    top = sorted(rows, key=lambda x: -x[2])[:5]
    print(f"FAIL  ⑫ 生产函数 >{limit} 行回涨：{len(rows)} > 基线 {cap}："
          f"{top}", file=sys.stderr)
    return False


def check_unwrap(sites, locs, base):
    """生产面 panic 落点（unwrap/expect）；回涨时点名 file:line（批453）。"""
    if sites <= base["unwrap_max"]:
        print(f"PASS  ⑫ 生产面 panic 落点 {sites} ≤ 基线 {base['unwrap_max']}"
              f"（unwrap/expect；测试面已截除，只钉不回涨）")
        return True
    print(f"FAIL  ⑫ 生产面 panic 落点回涨：{sites} > 基线 {base['unwrap_max']}"
          f"——新增落点须同批给理由或改成 Result", file=sys.stderr)
    if locs:
        shown = "、".join(f"{rel}:{line}" for rel, line in locs[:8])
        print(f"      落点：{shown}{' 等' if len(locs) > 8 else ''}", file=sys.stderr)
    return False


def check_names(names, base):
    """生产函数名长度（>20B）。"""
    if len(names) <= base["long_names_max"]:
        print(f"PASS  ⑫ 超长生产函数名 {len(names)} ≤ 基线 {base['long_names_max']}"
              f"（>{NAME_MAX}B，FFI AudioQueue* 豁免；目标 0）")
        return True
    print(f"FAIL  ⑫ 超长生产函数名 {len(names)} > 基线 {base['long_names_max']}："
          f"{sorted(names)[:8]}", file=sys.stderr)
    return False


def check_sleep(sleeps, base):
    """生产长睡字面量（>=LONG_SLEEP_MS）。"""
    cap = base.get("long_sleep_max", 0)
    if len(sleeps) <= cap:
        print(f"PASS  ⑫ 生产长睡字面量 {len(sleeps)} ≤ 基线 {cap}"
              f"（≥{LONG_SLEEP_MS}ms，模块/rrd 主循环面；动态等待不在扫面）")
        return True
    print(f"FAIL  ⑫ 生产长睡字面量 {len(sleeps)} > 基线 {cap}："
          f"{sleeps[:5]}——秒级 sleep 不得进主循环，改事件等待或拆线程",
          file=sys.stderr)
    return False


def main():
    if "--self-test" in sys.argv[1:]:
        return self_test()
    root = repo_root()
    base = load_baseline(root)
    (total, dup_lines, ccs, long_names, unwrap_sites, unwrap_locs, long_sleeps,
     fn_over, fn_over60, fn_over50, dup_occ) = measure(root)
    if total == 0 or not ccs:
        print("FAIL  ⑫ 度量面为空（git ls-files 无生产 Rust 行）", file=sys.stderr)
        return 1
    py_rows = measure_py(root)
    results = [
        check_dup(total, dup_lines, base),
        check_cc(ccs, base),
        check_py_cc(py_rows, base),
        check_py_names(py_rows, base),
        check_sh_names(measure_sh_names(root), base),
        check_fn_tier(fn_over, base, "fn_over_max", FN_LINES_MAX,
                      "测试面不计；目标逐档降到 0"),
        check_fn_tier(fn_over60, base, "fn_over60_max", FN_TIGHT_MAX,
                      f"只降不升{worst_row(fn_over60)}；下一档目标逐批拆到 0"),
        check_fn_tier(fn_over50, base, "fn_over50_max", FN_NEXT_MAX,
                      f"目标档；只降不升{worst_row(fn_over50)}，"
                      f"逐批拆到 0 = <{FN_NEXT_MAX} 行"),
        check_unwrap(unwrap_sites, unwrap_locs, base),
        check_names(long_names, base),
        check_sleep(long_sleeps, base),
    ]
    # 热点读口（批862）：`--top-dup N` 只多印一段"重复在哪"，不改退出码——
    # 门禁只报总数时，每次整改都得另写临时脚本重扫一遍。
    top = _top_dup_arg(sys.argv[1:])
    if top:
        print(f"热点  重复窗口按对聚合（前 {top}，W={WINDOW}；同文件计 A ↔ A，"
              "相邻滑窗连续区＝表行不计）：")
        for (a, b), n in dup_pairs(dup_occ, top=top):
            print(f"      {n:4d} 窗口  {a} ↔ {b}")
    # 全源面对账（批873）：⑫ 门面是生产面；"CC 均值 ≤2.40"这类跨面目标若不标口径
    # 就会各算各的（生产面 2.48 vs 含测试面 2.31）——只多印一行读数，不改退出码。
    if "--cc-all" in sys.argv[1:]:
        all_ccs = measure_all_cc(root)
        mean = sum(all_ccs) / len(all_ccs) if all_ccs else 0.0
        print(
            f"对账  全源面（含测试）CC：{len(all_ccs)} 函数，均值 {mean:.3f}，"
            f"最大 {max(all_ccs) if all_ccs else 0}（只读口，不进 ⑫）"
        )
    return 0 if all(results) else 1


def _top_dup_arg(argv):
    """`--top-dup N` 解析：缺值/非数字回 0（只读口，不因用法错改门禁结论）。"""
    if "--top-dup" not in argv:
        return 0
    i = argv.index("--top-dup")
    raw = argv[i + 1] if i + 1 < len(argv) else ""
    return int(raw) if raw.isdigit() else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except OSError as e:
        # 扫面瞬时失败（批962 实证：git 并发锁致 ls-files 偶发失败，traceback
        # 形态只有堆栈没有归因）——顶层兜底打清晰红，重跑即恢复不算漂红。
        print(
            f"FAIL  ⑫ 扫面失败（并发 git 操作持锁等瞬态，重跑即恢复）: {e}",
            file=sys.stderr,
        )
        sys.exit(1)
    except Exception as e:  # noqa: BLE001 —— 瞬态自报面（批967）：两次 rc=1
        # 瞬态（复合命令偶发、隔离与 fetch 紧邻序列均不复现）疑似外部 git
        # 竞争；任何非预期异常也要全归因落地（类型 + 消息），下次发生即可
        # 定性，fail-closed 不变。
        print(
            f"FAIL  ⑫ 扫面异常 {type(e).__name__}: {e}"
            "（瞬态取证：重跑恢复则记录，连发两拍则按根因修）",
            file=sys.stderr,
        )
        sys.exit(1)
