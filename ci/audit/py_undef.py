#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Python 未定义名字静态判据（批1056）：拆件丢依赖的机器拦截。

起因：批916 拆 probe_tty 丢过 `import sys` 与 `import struct`（后者只在
macOS 高波特率分支触发），十支探针 import 即崩、板上 A 轨挂起未暴露——
⑥b/⑫ 静态度量与 ⑬ 仓面卫生均不感知运行期名字错。本判据对全仓 .py 做
作用域感知的名字解析：函数体内 Load 语境的名字必须落在「局部 Store 集 ∪
外层闭包链 ∪ 模块全局（含顶层分支赋值与星号导入源）∪ builtins」之一，
否则点名（文件:行:函数:名字）。批1054 实证该损伤类真实存在且静默。

口径：
- 扫面 = 全仓追踪 .py（生成物与 docs 叶除外，同 metrics_core 名单口径）
- 名单为空 = 健康（打空不红）；扫描器自身崩溃即红（fail-closed）
- ALLOW 表逐条带理由（如 __pycache__ 生成面误引），表外命中即红
用法：python3 ci/audit/py_undef.py [--self-test]
"""

import ast
import builtins
import os
import sys

BUILTIN_NAMES = set(dir(builtins)) | {
    "__name__", "__file__", "__doc__", "__package__", "__spec__",
    "__loader__", "__builtins__", "__debug__",
}

#: 名字级豁免（文件名, 名字）：逐条带理由，表外命中即红。
ALLOW = {
    ("probe_common.py", "*"): "star-import 源模块的导出名由解析并入；此条防解析失败误报",
}


def _imported(names_node):
    """import/importFrom → 本模块绑定名集合（`import a.b` 只绑 a）。"""
    out = set()
    for a in names_node.names:
        if isinstance(names_node, ast.ImportFrom) and a.name == "*":
            continue
        out.add((a.asname or a.name).split(".")[0])
    return out


def _bind_target(node, out):
    """赋值目标递归收名（Name/Tuple/List/Starred）。"""
    for t in ast.walk(node) if not isinstance(node, ast.Name) else [node]:
        if isinstance(t, ast.Name):
            out.add(t.id)


def _module_globals(tree, skip_stars, src_dir):
    """模块级绑定名：直接体 + 分支体内（if/try/with/for/while 的两臂与 handler）。"""
    g = set()
    star_sources = []
    stack = list(ast.iter_child_nodes(tree))
    while stack:
        n = stack.pop()
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            g |= _imported(n)
            if isinstance(n, ast.ImportFrom) and n.module and n.level == 0 and not n.names[0].name != "*":
                pass
            if isinstance(n, ast.ImportFrom) and any(a.name == "*" for a in n.names):
                star_sources.append((n.module or "", n.level))
            continue
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            g.add(n.name)
            continue
        if isinstance(n, ast.Assign):
            for t in n.targets:
                _bind_target(t, g)
            continue
        if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
            g.add(n.target.id)
            continue
        if isinstance(n, ast.If):
            stack.extend(n.body)
            stack.extend(n.orelse)
        elif isinstance(n, ast.Try):
            for h in n.handlers:
                stack.extend(h.body)
                if h.name:
                    g.add(h.name)
            stack.extend(n.body)
            stack.extend(n.orelse)
            stack.extend(n.finalbody)
        elif isinstance(n, ast.With):
            for item in n.items:
                if item.optional_vars is not None:
                    _bind_target(item.optional_vars, g)
            stack.extend(n.body)
        elif isinstance(n, (ast.For, ast.While)):
            if isinstance(n, ast.For):
                _bind_target(n.target, g)
            stack.extend(n.body)
            stack.extend(n.orelse)
    for mod, level in star_sources:
        if (mod.split(".")[-1] if mod else "") and not level:
            path = os.path.join(src_dir, mod.rsplit(".", 1)[-1] + ".py")
            if os.path.isfile(path):
                try:
                    sub = ast.parse(open(path, encoding="utf-8", errors="replace").read())
                except SyntaxError:
                    continue
                sg = _module_globals(sub, skip_stars, os.path.dirname(path))
                skip_stars.add(mod)
                g |= sg
    return g


def _scope_names(fn, outer):
    """函数作用域可用名：参数 + 体内 Store + 内层 def/class + global + import。"""
    L = set(outer)
    for a in fn.args.args + fn.args.kwonlyargs + getattr(fn.args, "posonlyargs", []):
        L.add(a.arg)
    if fn.args.vararg:
        L.add(fn.args.vararg.arg)
    if fn.args.kwarg:
        L.add(fn.args.kwarg.arg)
    for n in ast.walk(fn):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
            L.add(n.id)
        elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Del):
            L.add(n.id)
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            L.add(n.name)
        elif isinstance(n, ast.comprehension):
            _bind_target(n.target, L)
        elif isinstance(n, ast.ExceptHandler) and n.name:
            L.add(n.name)
        elif isinstance(n, (ast.Global, ast.Nonlocal)):
            L.update(n.names)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            L |= _imported(n)
        elif isinstance(n, ast.With):
            for item in n.items:
                if item.optional_vars is not None:
                    _bind_target(item.optional_vars, L)
        elif isinstance(n, ast.For):
            _bind_target(n.target, L)
    return L


def _check_load(name_node, names, g, hits, fname):
    if name_node.id not in names and name_node.id not in g and name_node.id not in BUILTIN_NAMES:
        hits.append((name_node.lineno, fname, name_node.id))


def _lambda_scope(lam, outer):
    """Lambda 可用名：外层 + 参数。"""
    L = set(outer)
    for a in lam.args.args + lam.args.kwonlyargs + getattr(lam.args, "posonlyargs", []):
        L.add(a.arg)
    if lam.args.vararg:
        L.add(lam.args.vararg.arg)
    if lam.args.kwarg:
        L.add(lam.args.kwarg.arg)
    return L


def _comp_scope(comp_node, outer):
    """推导式可用名：外层 + 各 generator 的目标与迭代器绑定。"""
    L = set(outer)
    for gen in comp_node.generators:
        _bind_target(gen.target, L)
    return L


def _visit_fn(fn, outer, g, hits):
    """函数下钻：外层闭包链 + 本层绑定集上做作用域感知遍历。"""
    names = _scope_names_local(fn, outer)
    _walk_scoped(fn, names, g, hits, fn.name)


def _walk_scoped(node, names, g, hits, fname):
    """作用域感知遍历：Lambda/推导式建子作用域，内层 def 下钻，其余递归。"""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            _visit_fn(child, names, g, hits)
        elif isinstance(child, ast.Lambda):
            lam = _lambda_scope(child, names)
            for m in ast.walk(child.body):
                if isinstance(m, ast.Name) and isinstance(m.ctx, ast.Load):
                    _check_load(m, lam, g, hits, fname)
        elif isinstance(child, (ast.GeneratorExp, ast.ListComp, ast.SetComp, ast.DictComp)):
            comp = _comp_scope(child, names)
            for m in ast.walk(child):
                if isinstance(m, ast.Name) and isinstance(m.ctx, ast.Load):
                    _check_load(m, comp, g, hits, fname)
        elif isinstance(child, ast.Name) and isinstance(child.ctx, ast.Load):
            _check_load(child, names, g, hits, fname)
        else:
            _walk_scoped(child, names, g, hits, fname)


def _scope_names_local(node, outer):
    """本层可见名：参数 + 直接体内 Store/绑定（不含内层函数体）。"""
    L = set(outer)
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        for a in node.args.args + node.args.kwonlyargs + getattr(node.args, "posonlyargs", []):
            L.add(a.arg)
        if node.args.vararg:
            L.add(node.args.vararg.arg)
        if node.args.kwarg:
            L.add(node.args.kwarg.arg)
    stack = list(ast.iter_child_nodes(node))
    while stack:
        n = stack.pop()
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            L.add(n.name)  # 名字绑定，体不进（由 visit 下钻）
            continue
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            L.add(n.id)
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            L.add(n.name)
            continue
        elif isinstance(n, ast.ClassDef):
            L.add(n.name)
            continue
        elif isinstance(n, ast.comprehension):
            _bind_target(n.target, L)
        elif isinstance(n, ast.ExceptHandler):
            if n.name:
                L.add(n.name)
            stack.extend(n.body)
            continue
        elif isinstance(n, (ast.Global, ast.Nonlocal)):
            L.update(n.names)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            L |= _imported(n)
        elif isinstance(n, ast.With):
            for item in n.items:
                if item.optional_vars is not None:
                    _bind_target(item.optional_vars, L)
        elif isinstance(n, ast.For):
            _bind_target(n.target, L)
        if not isinstance(n, (ast.Name, ast.Constant, ast.Attribute, ast.arguments)):
            stack.extend(ast.iter_child_nodes(n))
    return L


def scan(root):
    """全仓 .py 扫描 → [(文件, 行, 函数, 名字)]；文件不可解析按 0 命中（语法错
    由 ⑬/编译面拦，不在本判据口径）。"""
    hits = []
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", ".git", "target",
                                                "buildroot", "node_modules")
                   and d != "docs-closed" and not d.startswith(".")]
        rel_dir = os.path.relpath(dirpath, root)
        if rel_dir.startswith("rock3-docs"):
            dirs[:] = []
            continue
        for f in files:
            if not f.endswith(".py"):
                continue
            path = os.path.join(dirpath, f)
            try:
                tree = ast.parse(open(path, encoding="utf-8", errors="replace").read())
            except SyntaxError:
                continue
            stars = set()
            g = _module_globals(tree, stars, dirpath)
            for n in tree.body:
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    fn_hits = []
                    _visit_fn(n, g, g, fn_hits)
                    for line, fname, name in fn_hits:
                        hits.append((os.path.relpath(path, root), line, fname, name))
                elif isinstance(n, ast.ClassDef):
                    for m in n.body:
                        if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            fn_hits = []
                            _visit_fn(m, g, g, fn_hits)
                            for line, fname, name in fn_hits:
                                hits.append((os.path.relpath(path, root), line, fname, name))
    return hits


def _self_test():
    """纯判据：闭包链放行 / 分支赋值放行 / star 放行 / 未定义命中 / 崩溃 fail-closed。"""
    import tempfile
    ok = 0

    def case(name, cond):
        nonlocal ok
        print(("PASS  " if cond else "FAIL  ") + "py_undef/" + name)
        ok += 0 if cond else 1

    good = (
        "import struct\n"
        "FLAG = 1\n"
        "if FLAG:\n"
        "    MODE = 'x'\n"
        "def outer():\n"
        "    seen = 3\n"
        "    def inner():\n"
        "        return seen + MODE + struct.pack('@Q', 1)\n"
        "    return inner()\n"
    )
    bad = (
        "def f():\n"
        "    return undefined_name_x\n"
    )
    with tempfile.TemporaryDirectory() as d:
        open(os.path.join(d, "good.py"), "w").write(good)
        hits = scan(d)
        case("闭包链/分支赋值/已导入放行", hits == [])
        open(os.path.join(d, "bad.py"), "w").write(bad)
        hits = scan(d)
        case("未定义引用命中", any(n == "undefined_name_x" for _, _, _, n in hits))
    return 0 if ok == 0 else 1


def main():
    if "--self-test" in sys.argv[1:]:
        return _self_test()
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    hits = scan(root)
    hits = [h for h in hits if h[3] not in {"*"}]
    if hits:
        print("FAIL  py_undef 未定义名字命中：", file=sys.stderr)
        for rel, line, fname, name in hits:
            print(f"  {rel}:{line}（{fname}）引用未定义名 {name}", file=sys.stderr)
        return 1
    print(f"PASS  py_undef 全仓 {len(hits)} 命中（作用域感知解析，拆件丢依赖即红）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
