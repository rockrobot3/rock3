#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# GitHub 镜像一键同步（atomgit 为真值，GitHub 为镜像与 CI 运行面）。
#
# 背景：CI runner 在 GitHub 内网拉七个一级叶（.github/actions/submodules 注入的
# 远端策略），镜像滞后 = 流水线测到旧码。此前同步靠逐仓手工 push，本脚本把它
# 变成一条命令：逐仓比对 GitHub 与本地的分支头，**只在有差异时推送**（带
# --force-with-lease 防竞态），无差异的仓显式 SKIP，不做静默空推。
#
# 用法：ci/mirror-sync.sh [token 路径缺省 ~/.config/rock3/github.token]
#   推送凭据：credential store（~/.git-credentials）或传入 token 路径逐仓注入。
#
# 分支映射（与各叶工作分支一致，改分支先改这里）：
#   伞仓 rock3 → main；contracts/base/tools/profiles/hardware → dev/hubs-01；
#   modules/docs → main。docs-closed 是闭源叶，**只进 atomgit，永不镜像**。
set -euo pipefail

root="$(git rev-parse --show-toplevel 2>/dev/null)" || {
  echo "ERROR: 不在 git 仓库内" >&2
  exit 1
}
token_file="${1:-$HOME/.config/rock3/github.token}"

repos=(
  "rock3 main"
  "rock3-contracts dev/hubs-01"
  "rock3-base dev/hubs-01"
  "rock3-tools dev/hubs-01"
  "rock3-profiles dev/hubs-01"
  "rock3-hardware dev/hubs-01"
  "rock3-modules main"
  "rock3-docs main"
)

push_repo() { # 仓 分支
  local repo=$1 branch=$2
  local remote="https://github.com/rockrobot3/${repo}.git"
  local workdir="$root" head_local head_remote
  [ "$repo" != "rock3" ] && workdir="$root/$repo"
  head_local="$(git -C "$workdir" rev-parse "$branch" 2>/dev/null || true)"
  if [ -z "$head_local" ]; then
    echo "SKIP  ${repo}：本地分支 ${branch} 不存在"
    return 0
  fi
  head_remote="$(git ls-remote "$remote" "refs/heads/$branch" 2>/dev/null | cut -f1 || true)"
  if [ "$head_remote" = "$head_local" ]; then
    echo "SKIP  ${repo}@${branch}：镜像已是最新（${head_local}）"
    return 0
  fi
  if [ -n "$token_file" ] && [ -f "$token_file" ]; then
    git -C "$workdir" push "https://x-access-token:$(cat "$token_file")@github.com/rockrobot3/${repo}.git" \
      "$head_local:refs/heads/$branch" --force-with-lease="refs/heads/$branch:${head_remote:-}" 2>&1 | sed "s|x-access-token:[^@]*|x-access-token:***|g"
  else
    git -C "$workdir" push "$remote" "$head_local:refs/heads/$branch" \
      --force-with-lease="refs/heads/$branch:${head_remote:-}" 2>&1 | sed 's|//[^@]*@|//***@|g'
  fi
  echo "PUSH  $repo@$branch → $head_local"
}

rc=0
for entry in "${repos[@]}"; do
  push_repo $entry || rc=1
done
exit $rc
