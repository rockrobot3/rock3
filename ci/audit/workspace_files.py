#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""伞仓工作区文件枚举单点（ADR-0032 P4）。

为什么单独一件：`base` / `hardware` / `profiles` / `tools` 拆为独立叶子仓后，
伞仓自己的 `git ls-files` 不再列出它们的内容；而 ⑪ 豁免账、⑫ 质量度量、⑯ 行数门
判的是**装配后的产品**。若各步仍只扫伞仓索引，扫面会静默缩水——P4 首跑实测：
⑫ 均值从 2.48 漂到 2.53、Python 度量面打空、⑪ 把仍在场的豁免误报成"源码已无豁免"。

口径：伞仓索引 + 各固定挂载点的已拆叶子仓索引，统一映射成伞仓相对路径。
挂载点按目录递归发现（P5 起 rock3-modules/ 是管理仓、六个 rr3-* 是二级嵌套叶子仓，
P6 起 rock3-docs/ 同样两级）；未拆出的叶（尚无 `.git`）仍由伞仓索引覆盖，不重复计入。
输出排序去重。

用法：
  workspace_files.py '*.rs' ['*.py' ...]    # pathspec：无斜杠按文件名匹配，有斜杠按路径匹配
  workspace_files.py                        # 全部文件
退出码：0 = 枚举完成；2 = git 不可用（fail-closed，调用方不得当空面放行）。
"""

import os
import pathlib
import subprocess
import sys

# 递归发现挂载点时剪掉的目录：元数据与构建产物永不承载产品源码。
_SKIP_DIRS = {".git", "target", "build", "node_modules", "__pycache__", ".embuild"}


def _git_ls(cwd):
    """单仓索引 → 相对路径列表（`-z` 避开中文名转义）。

    子模块（mode 160000）在父仓索引里只是一个 gitlink，路径上是目录；
    它不是可读文件，跳过——其内容由 `_repo_dirs` 递归进入子仓索引枚举。
    """
    out = subprocess.run(
        ["git", "-c", "core.quotepath=false", "ls-files", "-z", "--stage"],
        cwd=cwd,
        capture_output=True,
        check=False,
    )
    if out.returncode != 0:
        raise OSError(f"git ls-files 失败于 {cwd}: {out.stderr.decode('utf-8', 'replace')}")
    rels = []
    for rec in out.stdout.split(b"\0"):
        if not rec:
            continue
        meta, _, rel = rec.partition(b"\t")
        if meta.split(b" ", 1)[0] == b"160000":
            continue
        rels.append(rel.decode("utf-8", "surrogateescape"))
    return rels


def _is_repo(path):
    return (path / ".git").exists()


def _match(rel, specs):
    """git pathspec 近似：无斜杠比文件名，有斜杠比路径（`*` 不跨 `/`）。"""
    if not specs:
        return True
    pure = pathlib.PurePosixPath(rel)
    for spec in specs:
        if "/" in spec:
            if pure.match(spec):
                return True
        elif pathlib.PurePosixPath(pure.name).match(spec):
            return True
    return False


def _repo_dirs(root):
    """root 及递归发现的全部嵌套仓库目录（管理仓下的叶子仓是二级挂载）。"""
    root = pathlib.Path(root)
    yield root
    for dirpath, dirnames, _files in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS)
        path = pathlib.Path(dirpath)
        if path != root and _is_repo(path):
            yield path


def repo_dirs(root):
    """root 与全部**已初始化**的嵌套仓库（管理仓下的叶是二级挂载），排序稳定。

    逐仓操作的判据（未入册源码、提交面卫生）共用这一份发现逻辑：各自写一遍
    `git submodule status` 会在"未初始化/缺席"的语义上漂移，且新增判据时容易
    再抄一份（批1118 收敛为单点）。
    """
    return list(_repo_dirs(root))


def iter_files(root, specs=()):
    """伞仓相对路径列表（含已拆叶子与嵌套叶子的内容）。"""
    root = pathlib.Path(root)
    found = set(_git_ls(root))
    for repo in _repo_dirs(root):
        if repo == root:
            continue
        prefix = repo.relative_to(root).as_posix()
        for rel in _git_ls(repo):
            found.add(f"{prefix}/{rel}")
    return sorted(rel for rel in found if _match(rel, specs))


def repo_root():
    """当前所在伞仓根（由 cwd 向上找 rock3.toml；找不到退回 git 顶）。"""
    here = pathlib.Path.cwd().resolve()
    for path in (here, *here.parents):
        if (path / "rock3.toml").is_file():
            return path
    out = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=False
    )
    if out.returncode != 0:
        raise OSError("不在伞仓或任何 git 仓库内")
    return pathlib.Path(out.stdout.strip())


def _self_test():
    """钉住枚举器语义：本地造主仓 + 两级嵌套叶，验证"谁被枚举、谁被剪掉"。

    为什么要自检：⑫/⑯/⑤/⑬/语法门/提交面六条判据都建在本枚举器上——它把面算错
    （漏叶、误收构建目录、pathspec 失效），六条判据会**一起**静默缩水，而每条的
    输出仍是 PASS。空转风险在底座件上最高，故必须有独立于真实仓的钉住例。
    """
    import subprocess
    import tempfile

    bad = 0

    def case(name, cond):
        nonlocal bad
        print(("PASS  " if cond else "FAIL  ") + "workspace_files/" + name)
        bad += 0 if cond else 1

    def make_repo(path):
        path.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "init", "-q"], cwd=path, check=True)
        return path

    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        make_repo(root)
        (root / "a.rs").write_text("fn main() {}\n", encoding="utf-8")
        (root / "b.sh").write_text("echo b\n", encoding="utf-8")
        (root / "docs").mkdir()
        (root / "docs" / "c.md").write_text("# c\n", encoding="utf-8")
        (root / "target").mkdir()
        (root / "target" / "junk.rs").write_text("junk\n", encoding="utf-8")
        leaf = make_repo(root / "leaf")
        (leaf / "d.rs").write_text("fn d() {}\n", encoding="utf-8")
        sub = make_repo(leaf / "sub")
        (sub / "e.py").write_text("x = 1\n", encoding="utf-8")
        # 逐仓 add 自己的文件：主仓 `add -A` 会把内嵌的 leaf/ 当子模块并要求它已有
        # 提交（自检首版就这样红过）——枚举器只认索引，所以必须真的 add。
        for repo, paths in ((root, ("a.rs", "b.sh", "docs", "target")),
                            (leaf, ("d.rs",)), (sub, ("e.py",))):
            subprocess.run(["git", "add", *paths], cwd=repo, check=True)

        files = set(iter_files(root))
        case(
            "主仓与两级叶都在枚举面",
            {"a.rs", "b.sh", "docs/c.md", "leaf/d.rs", "leaf/sub/e.py"} <= files,
        )
        case(
            "索引里有就列出（含被误追踪的构建产物）",
            "target/junk.rs" in files,
        )
        case("pathspec 只留 .sh", iter_files(root, ("*.sh",)) == ["b.sh"])
        case("仓发现含两级叶", len(repo_dirs(root)) == 3)
        # 仓发现剪掉构建目录：target/ 下即使有成形的仓库也不该被当成叶（`_SKIP_DIRS`）。
        (root / "target" / ".git").mkdir()
        case("target 下的目录不当叶", len(repo_dirs(root)) == 3)
    return 0 if bad == 0 else 1


def main(argv):
    try:
        if "--self-test" in argv:
            return _self_test()
        if "--repo-root" in argv:
            print(repo_root())
            return 0
        if "--repos" in argv:
            root = repo_root()
            for path in repo_dirs(root):
                print("." if path == root else path.relative_to(root).as_posix())
            return 0
        specs = tuple(a for a in argv if not a.startswith("-"))
        for rel in iter_files(repo_root(), specs):
            print(rel)
        return 0
    except OSError as exc:
        print(f"FAIL  工作区文件枚举失败：{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
