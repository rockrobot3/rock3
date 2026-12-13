#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""质量度量门 CLI（B11，规约门第 ⑫ 步）：测量核在 metrics_core.py，自检夹具在
metrics_fixtures.py（批986 拆出），本文件只做入口与自检。"""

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
    repo_root,
)
from metrics_sh import measure_sh_bodies, measure_sh_names
from metrics_fixtures import _selftest_repo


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
        sh_over, sh_over60, sh_over50 = measure_sh_bodies(td)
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
        (f"sh 体量三档落点 1/2/3（81/61/51 行三函数；实得 "
         f"{len(sh_over)}/{len(sh_over60)}/{len(sh_over50)}）",
         len(sh_over) == 1
         and sh_over[0][1] == "sh_fn_80"
         and sh_over[0][2] == FN_LINES_MAX + 1
         and len(sh_over60) == 2
         and len(sh_over50) == 3),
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
    """重复率：窗口行占有效行的比例；绝对行数另钉棘轮（批988，只降不升）。

    比例门防分母稀释（仓库变大时同量重复被摊薄），行数棘轮钉绝对量——
    批984 去伪后本数只含可去重重复，新克隆必须被看见。"""
    pct = dup_lines / total * 100
    lines_max = base["dup_lines_max"]
    if pct <= base["dup_max_pct"] and dup_lines <= lines_max:
        print(f"PASS  ⑫ 重复率 {pct:.2f}% ≤ 门槛 {base['dup_max_pct']:.2f}%"
              f"（有效行 {total}，重复 {dup_lines} ≤ 棘轮 {lines_max}，W={WINDOW}）")
        return True
    if dup_lines > lines_max:
        print(f"FAIL  ⑫ 重复行 {dup_lines} > 棘轮 {lines_max}（有效行 {total}，"
              f"比例 {pct:.2f}%；去伪后此数只含可去重重复——合公共件或评审上调）",
              file=sys.stderr)
        return False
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
    sh_over, sh_over60, sh_over50 = measure_sh_bodies(root)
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
        check_fn_tier(sh_over, base, "sh_fn_over_max", FN_LINES_MAX,
                      "sh 面真解析器接入（批1028）；原文行同量纲，只降不升"),
        check_fn_tier(sh_over60, base, "sh_fn_over60_max", FN_TIGHT_MAX,
                      f"sh 面；只降不升{worst_row(sh_over60)}"),
        check_fn_tier(sh_over50, base, "sh_fn_over50_max", FN_NEXT_MAX,
                      f"sh 面；目标档{worst_row(sh_over50)}，逐批拆到 0"),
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
