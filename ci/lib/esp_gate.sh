#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# esp 固件门骨架（批1007，机制单点）：仓内定位/三件套 source/PATH/elf 解析/
# rsproxy 构建/ELF 在树判是**机制**（本件单点）；各门的前置段（裸金属三段
# 工具链检查 vs esp-env preflight）、工程路径、triple、profile、门标签是
# **策略**（门脚本自留）。多模块循环门（rr3-act-sense）形状异，不并
# （批983 复用边界裁定）。

rr3_esp_gate_setup() { # <仓根> <crate 相对仓根路径>
  cd "$1/$2" || { echo "ERROR: 无法进入 $2" >&2; return 1; }
  # 产物定位共享单点：target-dir 由仓根 .cargo/config.toml 移出源码区，不得写死
  # crate 内 target/（否则编译成功也会被判"ELF 不在树"）。
  . "$1/ci/lib/cargo-artifact.sh"
  . "$1/ci/lib/cargo-net.sh"
  . "$1/ci/lib/skip.sh"
  export PATH="$HOME/.cargo/bin:$PATH"
}

rr3_esp_gate_build() { # <triple> <profile release|debug> <crate 名> <门标签>
  local triple="$1" profile="$2" crate="$3" label="$4" elf
  local rel=()
  [ "$profile" = release ] && rel=(--release)
  elf="$(rr3_cargo_artifact "$triple" "$profile" "$crate")" || {
    echo "FAIL  无法解析 cargo target_directory（metadata 不可用）" >&2
    return 1
  }
  if cargo +esp build --locked ${rel[@]+"${rel[@]}"} \
       --config 'source.crates-io.replace-with="rsproxy-sparse"' \
       --config 'source.rsproxy-sparse.registry="sparse+https://rsproxy.cn/index/"'; then
    if [ -f "$elf" ]; then
      echo "PASS  $label: $elf"
      return 0
    fi
    echo "FAIL  编译退出 0 但 ELF 不在树: $elf" >&2
    return 1
  fi
  echo "FAIL  $label 构建失败" >&2
  return 1
}
