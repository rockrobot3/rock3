#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# rr3-interact 模块叶独立门禁（ADR-0032 P5）：判据在 ci/lib/leaf_module_check.py，
# 公共骨架在 ci/lib/leaf_common.sh——六模块同形，本文件只钉本仓根。
# 跨仓判据（总线主题登记、与基座的依赖边、模块集合钉数）留在伞仓 ci/check.sh。
set -uo pipefail
. "$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/../lib" && pwd)/leaf_common.sh"
rr3_leaf_module "rock3-modules/rr3-interact"
