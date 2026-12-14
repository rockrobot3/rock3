#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Python 未定义名字静态判据（批1056）：拆件丢依赖的机器拦截。

起因：批916 拆 probe_tty 丢过 `import sys` 与 `import struct`（后者只在
macOS 高波特率分支触发），十支探针 import 即崩、板上 A 轨挂起未暴露——
⑥b/⑫ 静态度量与 ⑬ 仓面卫生均不感知运行期名字错。本判据对全仓 .py 做
作用域感知的名字解析：函数体内 Load 语境的名字必须落在「局部 Store 集 ∪
外层闭包链 ∪ 模块全局（含顶层分支赋值与星号导入源）∪ builtins」之一，
否则点名（文件:行:函数:名字）。批1056 实证该损伤类真实存在（同批抓出
probe_tty 缺 struct、doa_probe 缺 parse_errors 初始化两个真阳性）。

口径：
- 扫面 = 全仓追踪 .py（docs 叶与隐藏目录除外，同 metrics_core 名单口径）
- 名单为空 = 健康（打空不红）；扫描器自身崩溃即红（fail-closed）
- 自检合成模块钉住：闭包链/分支赋值/推导式/Lambda 参数放行、未定义命中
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

#: 顶层分支体的绑定与下钻字段表：节点 → (绑定目标字段, 下钻体字段)。
#: Try 的 handler 单独处理（别名绑定 + 体下钻），不进本表。
BRANCH_BINDS = ((ast.With, ("items",)), (ast.For, ("target",)))
BRANCH_BODIES = (
    (ast.If, ("body", "orelse")),
    (ast.Try, ("body", "orelse", "finalbody")),
    (ast.With, ("body",)),
    (ast.For, ("body", "orelse")),
    (ast.While, ("body", "orelse")),
)

#: 函数体内分支体的下钻字段表（同形，不含 handler 别名——那是本层绑定）。
FN_BODY_FIELDS = (("body", "orelse"),)


def _imported(names_node):
    """import/importFrom → 本模块绑定名集合（`import a.b` 只绑 a）。"""
    return {(a.asname or a.name).split(".")[0] for a in names_node.names}


def _bind_target(node, out):
    """赋值目标递归收名（Name/Tuple/List/Starred）。"""
    for t in ([node] if isinstance(node, ast.Name) else ast.walk(node)):
        if isinstance(t, ast.Name):
            out.add(t.id)


def _bind_item_field(n, field, g):
    """字段是 With items（绑定 optional_vars）或 For target（直接绑定）。"""
    if field == "items":
        for item in n.items:
            if item.optional_vars is not None:
                _bind_target(item.optional_vars, g)
    else:
        _bind_target(getattr(n, field), g)


def _b_bind_names(n, g, stars):
    g.update(_imported(n))
    if isinstance(n, ast.ImportFrom) and any(a.name == "*" for a in n.names):
        stars.append(n.module or "")


def _b_bind_name(n, g, stars):
    g.add(n.name)


def _b_assign(n, g, stars):
    for t in n.targets:
        _bind_target(t, g)


def _b_annassign(n, g, stars):
    if isinstance(n.target, ast.Name):
        g.add(n.target.id)


def _b_branch(n, g, stars):
    """分支体语句：绑定目标（With items / For target）+ 下钻体清单。"""
    for cls, fields in BRANCH_BINDS:
        if isinstance(n, cls):
            for f in fields:
                _bind_item_field(n, f, g)
    bodies = []
    for cls, fields in BRANCH_BODIES:
        if isinstance(n, cls):
            for f in fields:
                bodies.extend(getattr(n, f))
    for h in getattr(n, "handlers", []):
        if h.name:
            g.add(h.name)
        bodies.extend(h.body)
    return bodies


#: 模块级单语句绑定分派表（批1056 ⑫ CC 降档：分支链改查表）。
MODULE_BINDERS = {
    ast.Import: _b_bind_names,
    ast.ImportFrom: _b_bind_names,
    ast.FunctionDef: _b_bind_name,
    ast.AsyncFunctionDef: _b_bind_name,
    ast.ClassDef: _b_bind_name,
    ast.Assign: _b_assign,
    ast.AnnAssign: _b_annassign,
}


def _bind_stmt(n, g, stars):
    """模块级单语句的绑定收集；返回需下钻的语句列表（空 = 已终结）。"""
    h = MODULE_BINDERS.get(type(n))
    if h:
        h(n, g, stars)
        return []
    if isinstance(n, (ast.If, ast.Try, ast.With, ast.For, ast.While)):
        return _b_branch(n, g, stars)
    return []


def _module_globals(tree, stars_done, src_dir):
    """模块级绑定名：直接体逐语句收集 + 分支体下钻 + 星号导入源并入。"""
    g = set()
    stars = []
    stack = list(tree.body)
    while stack:
        n = stack.pop()
        stack.extend(_bind_stmt(n, g, stars))
    for mod in stars:
        name = mod.rsplit(".", 1)[-1]
        path = os.path.join(src_dir, name + ".py")
        if mod in stars_done or not os.path.isfile(path):
            continue
        try:
            sub = ast.parse(open(path, encoding="utf-8", errors="replace").read())
        except SyntaxError:
            continue
        g |= _module_globals(sub, stars_done | {mod}, os.path.dirname(path))
    return g


def _s_store(n, L):
    if isinstance(n.ctx, (ast.Store, ast.Del)):
        L.add(n.id)


def _s_comp(n, L):
    _bind_target(n.target, L)
    return list(ast.iter_child_nodes(n))


def _s_except(n, L):
    if n.name:
        L.add(n.name)
    return list(n.body)


def _s_global(n, L):
    L.update(n.names)


def _s_import(n, L):
    L.update(_imported(n))


def _s_with(n, L):
    for item in n.items:
        if item.optional_vars is not None:
            _bind_target(item.optional_vars, L)
    return list(n.body)


def _s_for(n, L):
    _bind_target(n.target, L)
    return list(n.body) + list(n.orelse)


#: 函数体内绑定语句分派表：返回下钻子节点（None = 已终结）。
FN_BINDERS = {
    ast.Name: _s_store,
    ast.comprehension: _s_comp,
    ast.ExceptHandler: _s_except,
    ast.Global: _s_global,
    ast.Nonlocal: _s_global,
    ast.Import: _s_import,
    ast.ImportFrom: _s_import,
    ast.With: _s_with,
    ast.For: _s_for,
}


def _fn_binds(fn, outer):
    """函数本层绑定：参数 + 直接体内 Store/绑定（不含内层函数体）。"""
    L = set(outer)
    for a in fn.args.args + fn.args.kwonlyargs + getattr(fn.args, "posonlyargs", []):
        L.add(a.arg)
    if fn.args.vararg:
        L.add(fn.args.vararg.arg)
    if fn.args.kwarg:
        L.add(fn.args.kwarg.arg)
    stack = list(ast.iter_child_nodes(fn))
    while stack:
        n = stack.pop()
        h = FN_BINDERS.get(type(n))
        if h:
            sub = h(n, L)
            if sub is not None:
                stack.extend(sub)
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            L.add(n.name)
        elif isinstance(n, ast.Lambda):
            pass  # 参数由 _walk_scoped 的 lambda 子作用域收，体不进本层
        else:
            stack.extend(ast.iter_child_nodes(n))
    return L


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
    """推导式可用名：外层 + 各 generator 的目标绑定。"""
    L = set(outer)
    for gen in comp_node.generators:
        _bind_target(gen.target, L)
    return L


def _check_load(name_node, names, g, hits, fname):
    if name_node.id not in names and name_node.id not in g and name_node.id not in BUILTIN_NAMES:
        hits.append((name_node.lineno, fname, name_node.id))


def _visit_fn(fn, outer, g, hits):
    """函数下钻：外层闭包链 + 本层绑定集上做作用域感知遍历。"""
    _walk_scoped(fn, _fn_binds(fn, outer), g, hits, fn.name)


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


def _scan_py(path, root, hits):
    """单文件扫描：模块全局集 + 顶层函数/类方法逐个下钻。"""
    try:
        tree = ast.parse(open(path, encoding="utf-8", errors="replace").read())
    except SyntaxError:
        return
    g = _module_globals(tree, set(), os.path.dirname(path))
    rel = os.path.relpath(path, root)
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            fns = [n] if not isinstance(n, ast.ClassDef) else [
                m for m in n.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))]
            for fn in fns:
                fn_hits = []
                _visit_fn(fn, g, g, fn_hits)
                hits.extend((rel, line, fname, name)
                            for line, fname, name in fn_hits)


def scan(root):
    """全仓 .py 扫描 → [(文件, 行, 函数, 名字)]；文件不可解析按 0 命中（语法错
    由 ⑬/编译面拦，不在本判据口径）。"""
    hits = []
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", ".git", "target",
                                                "buildroot", "node_modules")
                   and d != "docs-closed" and not d.startswith(".")]
        if os.path.relpath(dirpath, root).startswith("rock3-docs"):
            dirs[:] = []
            continue
        for f in files:
            if f.endswith(".py"):
                _scan_py(os.path.join(dirpath, f), root, hits)
    return hits


def _self_test():
    """合成模块两例：应放行形态零命中、未定义引用逐字命中。"""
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
        "def outer(items):\n"
        "    seen = 3\n"
        "    total = max(t for t in items)\n"
        "    pick = min(items, key=lambda row: row[seen])\n"
        "    def inner():\n"
        "        return seen + MODE + struct.pack('@Q', 1) + total + pick\n"
        "    return inner()\n"
    )
    bad = (
        "def f(items):\n"
        "    return undefined_name_x\n"
    )
    with tempfile.TemporaryDirectory() as d:
        open(os.path.join(d, "good.py"), "w").write(good)
        case("闭包链/分支赋值/推导式/Lambda 参数放行", scan(d) == [])
        open(os.path.join(d, "bad.py"), "w").write(bad)
        hits = scan(d)
        case("未定义引用命中", any(n == "undefined_name_x" for _, _, _, n in hits))
    return 0 if ok == 0 else 1


def main():
    if "--self-test" in sys.argv[1:]:
        return _self_test()
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    hits = scan(root)
    if hits:
        print("FAIL  py_undef 未定义名字命中：", file=sys.stderr)
        for rel, line, fname, name in hits:
            print(f"  {rel}:{line}（{fname}）引用未定义名 {name}", file=sys.stderr)
        return 1
    print(f"PASS  py_undef 全仓 {len(hits)} 命中（作用域感知解析，拆件丢依赖即红）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
