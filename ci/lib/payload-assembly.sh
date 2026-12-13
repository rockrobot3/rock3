#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 注入载荷装配单点（批1026，2026-12-14）。
#
# 为什么需要它：deb 出包前的载荷目录形状（两轨同源约定
# `rr3-modules/<name>/{bin,manifest.toml}`）此前在 arm64-deb-check /
# install-smoke-setup / distro-smoke 三处各写一份逐字同构的装配循环——
# 目录形状是 rr3-pack 的输入契约，三副本漂移会让某一轨的出包面静默错形。
# 本文件只回答"一个合法注入载荷长什么样、怎么落盘"这一个问题；产物目录
# 与清单由调用方给定（机制与策略分离：哪个产物进载荷是各门的策略）。
#
# 用法（source 后调用；调用方在 set -e 下运行，cp 失败即红走各门 ERR trap）：
#   . ci/lib/payload-assembly.sh
#   rr3_payload_assemble "$WORK/payload" "$REL" "$MODULES"
rr3_payload_assemble() {
  local dest="$1" rel="$2" m
  rm -rf "$dest"
  mkdir -p "$dest/rr3-modules"
  cp "$rel/rrd" "$rel/rr3-ctl" "$rel/rr3-ota-ctl" "$dest/"
  for m in $3; do
    mkdir -p "$dest/rr3-modules/rr3-$m"
    cp "$rel/rr3-$m" "$dest/rr3-modules/rr3-$m/bin"
    cp "rock3-modules/rr3-$m/module.toml" "$dest/rr3-modules/rr3-$m/manifest.toml"
  done
}
