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
#   推送凭据：credential store（~/.git-credentials）或传入 token 路径经
#   GIT_ASKPASS 临时脚本注入（token 不进命令行 argv / 进程列表）。
#
# 分支映射（与各叶工作分支一致，改分支先改这里）：
#   伞仓 rock3 → main；contracts/base/tools/profiles/hardware → dev/hubs-01；
#   modules/docs → main。docs-closed 是闭源叶，**只进 atomgit，永不镜像**。
set -euo pipefail

# 仓根按脚本自身定位（S49-518）：不依赖 .git 与 cwd；本脚本在 ci/ 下，仓根为其上一级。
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
token_file="${1:-$HOME/.config/rock3/github.token}"
askpass=""
if [ -n "$token_file" ] && [ -f "$token_file" ]; then
  RR3_GH_TOKEN="$(cat "$token_file")"
  export RR3_GH_TOKEN
  askpass="$(mktemp)" || {
    echo "ERROR: mktemp 失败，无法创建 GIT_ASKPASS 临时脚本" >&2
    exit 1
  }
  cat >"$askpass" <<'EOF'
#!/bin/sh
case "$1" in
  *Username*) printf '%s' "x-access-token" ;;
  *) printf '%s' "$RR3_GH_TOKEN" ;;
esac
EOF
  chmod 700 "$askpass"
  trap 'rm -f "$askpass"; unset RR3_GH_TOKEN' EXIT
fi

# 推送顺序：先全部叶仓、最后伞仓（main）。GitHub Actions 在伞仓推送瞬间即按
# 伞仓 gitlink 检子模块；若伞仓先推、叶仓新 pin 尚未上镜像，runner 只能回落
# atomgit 直连（2027-01-02 实测 submodules-fallback），故顺序不可反。
repos=(
  "rock3-contracts dev/hubs-01"
  "rock3-base dev/hubs-01"
  "rock3-tools dev/hubs-01"
  "rock3-profiles dev/hubs-01"
  "rock3-hardware dev/hubs-01"
  "rock3-modules main"
  "rock3-docs main"
  "rock3 main"
)

push_repo() { # 仓 分支
  local repo=$1 branch=$2
  local remote="https://github.com/rockrobot3/${repo}.git"
  local workdir="$root" head_local head_remote ls_out ls_rc=0 push_rc=0
  [ "$repo" != "rock3" ] && workdir="$root/${repo}"
  if ! git -C "$workdir" rev-parse --git-dir >/dev/null 2>&1; then
    echo "FAIL  ${repo}：${workdir} 不是 git 工作树（无法比对本地分支）" >&2
    return 1
  fi
  head_local="$(git -C "$workdir" rev-parse --verify --quiet "refs/heads/${branch}" 2>/dev/null)" || head_local=""
  if [ -z "$head_local" ]; then
    echo "SKIP  ${repo}：本地分支 ${branch} 不存在"
    return 0
  fi
  local origin_url origin_out head_origin
  origin_url="$(git -C "$workdir" remote get-url origin 2>/dev/null || true)"
  if [ -n "$origin_url" ]; then
    origin_out="$(git ls-remote "$origin_url" "refs/heads/${branch}" 2>/dev/null)" || {
      echo "FAIL  ${repo}@${branch}：atomgit 真值端不可读（无法确认本地=真值），拒绝镜像" >&2
      return 1
    }
    head_origin="$(printf '%s\n' "$origin_out" | cut -f1)"
    if [ "$head_origin" != "$head_local" ]; then
      echo "FAIL  ${repo}@${branch}：本地 ${head_local} ≠ atomgit ${head_origin:-<无>}（先 push origin 再镜像）" >&2
      return 1
    fi
  fi
  ls_out="$(git ls-remote "$remote" "refs/heads/${branch}" 2>/dev/null)" || ls_rc=$?
  if [ "$ls_rc" -ne 0 ]; then
    echo "FAIL  ${repo}：git ls-remote 失败（rc=${ls_rc}，网络或凭据不可用），无法判定镜像状态" >&2
    return 1
  fi
  head_remote="$(printf '%s\n' "$ls_out" | cut -f1)"
  if [ "$head_remote" = "$head_local" ]; then
    echo "SKIP  ${repo}@${branch}：镜像已是最新（${head_local}）"
    return 0
  fi
  if [ -n "$askpass" ]; then
    GIT_ASKPASS="$askpass" GIT_TERMINAL_PROMPT=0 \
      git -C "$workdir" push "$remote" \
      "${head_local}:refs/heads/${branch}" --force-with-lease="refs/heads/${branch}:${head_remote:-}" 2>&1 \
      | sed 's|//[^@]*@|//***@|g' || push_rc=$?
  else
    git -C "$workdir" push "$remote" "${head_local}:refs/heads/${branch}" \
      --force-with-lease="refs/heads/${branch}:${head_remote:-}" 2>&1 \
      | sed 's|//[^@]*@|//***@|g' || push_rc=$?
  fi
  if [ "$push_rc" -ne 0 ]; then
    echo "FAIL  ${repo}@${branch}：推送失败（rc=${push_rc}，未更新镜像）" >&2
    return 1
  fi
  local try after
  for try in 1 2 3; do
    after="$(git ls-remote "$remote" "refs/heads/${branch}" 2>/dev/null | cut -f1)"
    if [ "$after" = "$head_local" ]; then
      echo "PUSH  ${repo}@${branch} → ${head_local}（回读一致）"
      return 0
    fi
    sleep 1
  done
  echo "FAIL  ${repo}@${branch}：推送后回读不一致（期望 ${head_local}，实得 ${after:-<空>}）" >&2
  return 1
}

rc=0
for entry in "${repos[@]}"; do
  push_repo "${entry%% *}" "${entry#* }" || rc=1
done
exit $rc
