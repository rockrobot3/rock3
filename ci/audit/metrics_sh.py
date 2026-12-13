#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""⑫ sh 档判据（批973 引入，批990 自 metrics_core.py 对称归位）：sh 函数定义
解析与超长函数名落点。与 metrics_py.py 的 `.py` 档对称：同一量纲（>NAME_MAX
字节计红、同 FFI 豁免），独立基线 `sh_long_names_max`。同目录平铺 import，
不单独执行。"""

import os
import re
import sys

from metrics_core import (
    FN_LINES_MAX,
    FN_NEXT_MAX,
    FN_TIGHT_MAX,
    FFI_PREFIXES,
    NAME_MAX,
    script_files,
)
from metrics_scan import script_lines

# sh 函数定义行两种形态（批973）：`name() {` 与 bash 扩展 `function name {`。
# 折注释/字符串后行级匹配；行尾锚 `\{\s*$` 让 awk 等内嵌单行函数（`function f() { body }`）
# 自然放行——它们不是 shell 函数，且形态本身带函数体。
SH_FN_PAREN = re.compile(r"^(?:function\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*\(\s*\)\s*\{\s*$")
SH_FN_BARE = re.compile(r"^function\s+([A-Za-z_][A-Za-z0-9_]*)\s*\{\s*$")


def sh_functions(src):
    """sh 面函数定义名（批973）：script_lines 折注释/引号内容后逐行匹配。

    heredoc 不识别（script_lines 同口径）：heredoc 内的伪定义行会被计入——
    实测全仓 466 行命中三抽样零误报，当前无此形态；出现时按 FAIL 点名人工判，
    不静默放行。
    """
    names = []
    for line in script_lines(src):
        s = line.strip()
        m = SH_FN_PAREN.match(s) or SH_FN_BARE.match(s)
        if m:
            names.append(m.group(1))
    return names


def measure_sh_names(root):
    """sh 面超长函数名落点（批973）：[(相对路径, 名)]。"""
    rows = []
    for rel in script_files(root):
        if not rel.endswith(".sh"):
            continue
        try:
            src = open(os.path.join(root, rel), encoding="utf-8", errors="ignore").read()
        except OSError as e:
            print(f"FAIL  ⑫ 读取失败 {rel}: {e}", file=sys.stderr)
            sys.exit(1)
        for name in sh_functions(src):
            if len(name.encode()) > NAME_MAX and not name.startswith(FFI_PREFIXES):
                rows.append((rel, name))
    return rows


def _sh_struct_lines(src):
    """sh 体量解析的行视图（批1028）：去整行注释、折引号内容、去空白——保留
    `}` 结构行。与 script_lines 的差异：不走 significant（其纯标点行剔除是
    重复率口径，会丢函数边界）；折引号沿用同口径——字符串内的伪函数头/伪
    边界不构成证据，awk 内嵌形态同批973 放行。返回 [(原文行号, 折叠行)]——
    行号供体量计原文行（含注释与空行，与 Rust 面同量纲）。"""
    out = []
    for i, raw in enumerate(src.splitlines(), 1):
        line = re.sub(r"(^|\s)#.*$", "", raw)
        line = re.sub(r'"[^"]*"', '""', line)
        line = re.sub(r"'[^']*'", "''", line)
        line = line.strip()
        if line:
            out.append((i, line))
    return out


def sh_function_bodies(src):
    """[(名, 原文行数)]：函数头锚到行首独立 `}`（批1028 体量档真解析器）。

    行数 = 尾行号 − 头行号 + 1（原文行，头到尾含，体内注释与空行计入）——
    与 Rust 面 `body.splitlines()` 同量纲（批994 纪律：两面读数可比）。锚定
    与边界判定走折叠视图，行数走原文行号——两视图同源推进不失配。文件尾
    未闭合的函数不产出：实测全仓 473 函数零未闭合，出现即解析失配（heredoc
    伪形态同 script_lines 口径），按门禁 FAIL 点名人工判，不静默放行。
    """
    rows = []
    cur, start = None, 0
    for lineno, s in _sh_struct_lines(src):
        m = SH_FN_PAREN.match(s) or SH_FN_BARE.match(s)
        if m and cur is None:
            cur, start = m.group(1), lineno
            continue
        if cur is not None and s == "}":
            rows.append((cur, lineno - start + 1))
            cur = None
    return rows


def measure_sh_bodies(root):
    """sh 面函数体量三档落点（批1028）：(>80, >60, >50) 各 [(路径, 名, 行数)]。

    与 Rust 面 fn_over/fn_over60/fn_over50 同形同量纲，独立基线只降不升
    （批698 py 档起钉先例：先钉实测值防回涨，逐批拆到 0）。"""
    over, over60, over50 = [], [], []
    for rel in script_files(root):
        if not rel.endswith(".sh"):
            continue
        try:
            src = open(os.path.join(root, rel), encoding="utf-8", errors="ignore").read()
        except OSError as e:
            print(f"FAIL  ⑫ 读取失败 {rel}: {e}", file=sys.stderr)
            sys.exit(1)
        for name, n in sh_function_bodies(src):
            if n > FN_LINES_MAX:
                over.append((rel, name, n))
            if n > FN_TIGHT_MAX:
                over60.append((rel, name, n))
            if n > FN_NEXT_MAX:
                over50.append((rel, name, n))
    return over, over60, over50
