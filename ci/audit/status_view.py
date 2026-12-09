#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""status.md 敞口表与分类视图的机读对表（批697）。

`rock3-docs/docs-closed/status.md` 的"本机无法收口的项"表是仓内唯一敞口账，表尾又有一份"收口状态
分类视图"按人工抄写列出已结项名单。这份名单漂过两次（批576、批580 的注记自己记着），
原因是它与行内散文是同一事实的两处手写。

本模块把口径改成机读：表加一列"状态"（`结项`/`敞开`），视图的已结项名单必须**等于**
状态列取 `结项` 的编号集合。判据只有两条——
  ① 每行的状态只能取两个词；
  ② 视图名单 == 状态列名单（双向差集都点名）。
不判"结项写得对不对"（那是评审的事），只判两处是否同一句话。

用法：ci_status_view.py <status.md> [--self-test]
"""

import re
import sys

STATES = ("结项", "敞开")
ROW_RE = re.compile(r"^\| (\d+) \| (.+?) \| (\S+) \|$")
# 视图段：只取"已结项/已注销"那一条列表项，到"欠硬件载体"之前。不能从视图标题
# 起算——标题与列表之间还有历次对表注记，里面点名的正是**未结**行的编号，按整段
# 取会把它们算进已结项名单（批697 首次实跑就是这么误报的）。
VIEW_HEAD = "已结项/已注销"
VIEW_TAIL = "- **欠硬件载体"


def _rows(text):
    """敞口表 → {编号: 状态}；行形不合即 None（表被改坏时宁可红，不猜）。"""
    rows = {}
    for line in text.splitlines():
        m = ROW_RE.match(line.strip())
        if not m:
            continue
        n, state = int(m.group(1)), m.group(3).strip()
        if state not in STATES:
            return None, f"第 {n} 行状态列取值 `{state}` 不在 {STATES}"
        rows[n] = state
    return rows, ""


def _view(text):
    """分类视图的已结项名单（编号集合）；段缺即 None。

    名单可能折行，但**只有"去掉编号与分隔符后什么都不剩"的行才算名单**——历次
    对表注记虽然也以 `#N` 开头，后面却跟着散文（"仍卡硬件"之类），那一行就是
    名单的终点。按整段取会把注记里点名的**未结**行算进已结项（批697 首次实跑
    即如此误报）。行文若改成"编号后面也带散文"，本函数即判名单截断——宁可红。
    """
    if VIEW_HEAD not in text or VIEW_TAIL not in text:
        return None
    seg = text.split(VIEW_HEAD, 1)[1]
    if VIEW_TAIL not in seg:
        return None
    nums = set()
    for line in seg.split("\n"):
        if not _list_only(line):
            break
        nums.update(int(x) for x in re.findall(r"`#(\d+)`", line))
    return nums


def check(text):
    """返回 (ok, 说明行)。"""
    rows, err = _rows(text)
    if rows is None:
        return False, f"敞口表形制坏：{err}"
    view = _view(text)
    if view is None:
        return False, "视图段缺位（`收口状态分类视图` / `欠硬件载体` 两个锚点）"
    closed = {n for n, s in rows.items() if s == "结项"}
    if not rows:
        return False, "敞口表打空（门禁失效，不放行）"
    if closed == view:
        return True, f"敞口表 {len(rows)} 行，结项 {len(closed)} 行，与分类视图名单一致"
    only_view = sorted(view - closed)
    only_rows = sorted(closed - view)
    bits = []
    if only_view:
        bits.append(f"视图列了但表里不是结项：{only_view}")
    if only_rows:
        bits.append(f"表里结项但视图没列：{only_rows}")
    return False, "敞口表与分类视图不一致——" + "；".join(bits)


def _list_only(line):
    """该行去掉 `#n` 与分隔符后是否为空——视图名单的唯一行形判据（注记行即终点）。"""
    rest = re.sub(r"`#\d+`", "", line)
    rest = re.sub(r"[\s*/：。]+", "", rest)
    return rest == ""


def render_view(rows, wrap=10):
    """由敞口表状态列生成"已结项/已注销"名单行（生成关系的唯一写入点）。"""
    closed = sorted(n for n, s in rows.items() if s == "结项")
    lines = []
    for i in range(0, len(closed), wrap):
        chunk = closed[i:i + wrap]
        body = "/".join(f"`#{n}`" for n in chunk)
        head = "- **已结项/已注销**：" if i == 0 else "  "
        tail = "。" if i + wrap >= len(closed) else "/"
        lines.append(head + body + tail)
    return lines


def apply_view(text):
    """把视图里的已结项名单替换为生成值（只动名单行，注记与其余视图原样）。"""
    rows, err = _rows(text)
    if rows is None:
        raise ValueError(f"敞口表形制坏：{err}")
    new = render_view(rows)
    if not new:
        raise ValueError("结项名单为空（拒绝生成空视图；结项应为评审产物）")
    lines = text.splitlines()
    start = next(
        (i for i, l in enumerate(lines) if l.startswith("- **已结项/已注销**")), None
    )
    if start is None:
        raise ValueError(f"视图段缺位（锚点 {VIEW_HEAD}）")
    end = start + 1
    while end < len(lines) and _list_only(lines[end]):
        end += 1
    lines[start:end] = new
    return "\n".join(lines) + ("\n" if text.endswith("\n") else "")


def _self_test():
    ok = 0

    def case(name, text, want):
        nonlocal ok
        got, why = check(text)
        hit = got == want
        print(("PASS  " if hit else "FAIL  ") + "status_view/" + name + ("" if hit else f"（{why}）"))
        ok += 0 if hit else 1

    body = "| # | 项 | 证据 | 状态 |\n|---|---|---|---|\n"
    body += "| 1 | a | x | 结项 |\n| 2 | b | y | 敞开 |\n"
    view_ok = (
        "## 收口状态分类视图\n\n- **已结项/已注销**：`#1`。\n\n" + VIEW_TAIL + " xx\n"
    )
    case("两处一致", body + view_ok, True)
    case("视图多列", body + view_ok.replace("`#1`", "`#1`/`#2`"), False)
    case("视图漏列", body + view_ok.replace("`#1`", "`#9`"), False)
    case("状态列越界", body.replace("敞开", "关掉") + view_ok, False)
    case("表打空", "| # | 项 | 证据 | 状态 |\n|---|---|---|---|\n" + view_ok, False)
    case("视图段缺", body, False)
    # 视图标题与列表之间的注记会点名未结行——只认"已结项/已注销"列表项（批697 实跑教训）。
    noisy = body + "## 收口状态分类视图\n\n- 对表：`#2` 仍敞开。\n\n" + view_ok
    case("注记里的未结编号不误算", noisy, True)
    # 生成关系（2026-12-10）：视图由状态列生成，可纠偏且幂等。
    def cond(name, okv):
        nonlocal ok
        print(("PASS  " if okv else "FAIL  ") + "status_view/" + name)
        ok += 0 if okv else 1

    drift = body + view_ok.replace("`#1`", "`#9`")
    fixed = apply_view(drift)
    cond("生成视图可纠偏", check(fixed)[0])
    cond("生成幂等", apply_view(fixed) == fixed)
    return 0 if ok == 0 else 1


def main():
    args = sys.argv[1:]
    if args and args[0] == "--self-test":
        return _self_test()
    if len(args) == 2 and args[0] in ("--render", "--write"):
        path = args[1]
        try:
            text = open(path, encoding="utf-8").read()
        except OSError as e:
            print(f"FAIL  ⑤-s status.md 读取失败：{e}", file=sys.stderr)
            return 2
        try:
            rows, err = _rows(text)
            if rows is None:
                raise ValueError(f"敞口表形制坏：{err}")
            rendered = render_view(rows)
            new = apply_view(text)
        except ValueError as e:
            print(f"FAIL  ⑤-s {e}", file=sys.stderr)
            return 1
        if args[0] == "--render":
            print("\n".join(rendered))
            return 0
        if new == text:
            print(f"PASS  ⑤-s 分类视图已是生成值（{len(rendered)} 行，无漂移）")
            return 0
        try:
            open(path, "w", encoding="utf-8").write(new)
        except OSError as e:
            print(f"FAIL  ⑤-s 写入失败：{e}", file=sys.stderr)
            return 1
        print(f"PASS  ⑤-s 分类视图已按敞口表重生成（{len(rendered)} 行）")
        return 0
    if len(args) != 1:
        print(
            "用法: status_view.py <status.md> | --self-test | --render <status.md> | "
            "--write <status.md>",
            file=sys.stderr,
        )
        return 2
    path = args[0]
    try:
        text = open(path, encoding="utf-8").read()
    except OSError as e:
        print(f"FAIL  ⑤-s status.md 读取失败：{e}", file=sys.stderr)
        return 2
    got, why = check(text)
    if got:
        print(f"PASS  ⑤-s 敞口表与分类视图对表：{why}")
        return 0
    print(f"FAIL  ⑤-s {why}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
