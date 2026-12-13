#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""⑫ sh 档判据（批973 引入，批990 自 metrics_core.py 对称归位）：sh 函数定义
解析与超长函数名落点。与 metrics_py.py 的 `.py` 档对称：同一量纲（>NAME_MAX
字节计红、同 FFI 豁免），独立基线 `sh_long_names_max`。同目录平铺 import，
不单独执行。"""

import os
import re
import sys

from metrics_core import FFI_PREFIXES, NAME_MAX, script_files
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
