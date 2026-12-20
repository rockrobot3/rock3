# SPDX-License-Identifier: Apache-2.0
"""流水线结构审计·缓存面判据（S30-3）：缓存键与 esp 工具链缓存面。

判据（文本扫描，与 workflow 独占维护口径一致）：
- `actions/cache` 的 key 禁止逗号（v0.0.16 实锤：逗号会被拆成多键导致错配）；
- `esp-toolchain` 缓存键必须带 `ImageOS` 镜像谱系（经 `ck` 步归一输出），
  `targets` 的逗号在动作内归一，不得让调用方清洗；
- esp-toolchain 只缓存不可变工具目录 + 钉版 IDF 源码树（`--depth 1 -b v5.2.2`），
  并在使用前 `git describe --exact-match` 自证钉点；python_env / 整棵 `~/.espressif`
  不得入缓存（同键多版本堆积曾撑爆 10 GB 预算）。
"""

import re

CACHE_KEY = re.compile(r"^\s+key:\s*(.+?)\s*$", re.M)
PATH_ONE = re.compile(r"^\s+path:\s*(~/[^\s]+)\s*$", re.M)
PATH_LINE = re.compile(r"^\s+(~/[^\s]+)\s*$", re.M)
ESP_REL = ".github/actions/esp-toolchain/action.yml"
# 允许入缓存的路径面：工具目录（不可变） + 钉版 IDF 只读源码树。
ESP_PATHS = {
    "~/.local/bin/espup",
    "~/.rustup/toolchains/esp",
    "~/.espressif/tools",
    "~/.cargo/bin/ldproxy",
    "~/.espressif/frameworks/esp-idf-v5.2.2",
}
IDF_PIN = ("--depth 1", "-b v5.2.2", "--exact-match")
KEY_TARGETS = re.compile(r"^\s+key:.*inputs\.targets", re.M)
ESP_REQUIRED = (
    ("ImageOS", "缓存键缺 ImageOS 谱系（镜像漂移会复用错谱系缓存）"),
    ("steps.ck.outputs.key", "缺 tools 缓存键的 ImageOS 谱系输出"),
    ("steps.ck.outputs.idf_key", "缺 IDF 缓存键的 ImageOS 谱系输出"),
) + tuple((token, f"缺 IDF 钉版浅克隆/自证标记 {token}") for token in IDF_PIN)


def cache_key_problems(text, rel):
    """所有缓存键禁逗号（S30-3）：逗号会被 actions/cache 当作多键分隔。"""
    bad = []
    for m in CACHE_KEY.finditer(text):
        if "," in m.group(1):
            no = text.count("\n", 0, m.start()) + 1
            bad.append(
                f"{rel}:{no} 缓存 key 含逗号（actions/cache 键会截断/错配）："
                "在动作内归一（逗号→短横）后再入键"
            )
    return bad


def _path_lines(text):
    """缓存步 `path:` 的 `~/` 路径值（单行与块列表两种写法）。"""
    return PATH_ONE.findall(text) + PATH_LINE.findall(text)


def esp_cache_problems(text, rel=ESP_REL):
    """esp-toolchain 缓存面（S30-3）：键含 ImageOS、只缓存不可变面、钉版自证。"""
    bad = []
    for token, message in ESP_REQUIRED:
        if token not in text:
            bad.append(f"{rel} {message}")
    if KEY_TARGETS.search(text):
        bad.append(f"{rel} 缓存 key 直接插值 targets（逗号未归一）")
    for path in _path_lines(text):
        if path not in ESP_PATHS:
            bad.append(
                f"{rel} 缓存了非不可变面 {path}（esp-toolchain 只许工具目录 + 钉版 IDF 树）"
            )
    return bad
