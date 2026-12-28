#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 文档门（check.sh ⑤）自检入口：把 steps/5.sh 的判据族（核心七 + 豁免三）接到 scripts 作业。
set -euo pipefail
# 仓根按脚本自身定位（S49-518）：不依赖 .git 与 cwd，叶仓子目录/发布树同口径。
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
# shellcheck disable=SC1090
. "$root/ci/steps/5.sh"
check_docs_selftest
