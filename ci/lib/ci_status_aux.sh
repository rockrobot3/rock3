#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 巡检的辅助判据编排（批575 从主脚本按职责拆出，守 500 行硬线）：卡点行、周程
# 结论、发布面结论三个后置面共用"红提 1、未定提 2"的合流；主脚本只留一次调用。
# source 引入，不单独执行。
#
# 依赖主脚本在 source 后、调用前设好的全局（函数体在调用时解析，定义时不求值）：
#   sched_py / release_py  判据脚本路径（lib/ci_sched.py、lib/ci_release.py）
#   repo                   owner/name
#   tmpd                   本拍临时目录（取数与 spec 落盘处）
#   STUCK_MIN              卡点阈值（策略住主脚本）
#   stuck_note             卡点渲染（lib/ci_status_notes.sh）
#   build_sched_spec       周程取数清单（lib/ci_fetch.sh）
#   fetch_runs_soft        软取数（lib/ci_fetch.sh）

# 辅助判据与漂红判据的合流（批570 周程；批571 发布面共用）：辅助判据的 3 = 最新
# run 真红（确证红），1/2 = 失活/未收口/取数失败（未定）。红比未定更具体：辅助红
# 一律提到 1；其余只把 0 提到 2，不覆盖已有结论。纯函数，自检直接调。
rr3_aux_merge() { # <当前 rc> <辅助判据 rc>
  if [ "$2" -eq 3 ]; then
    printf 1
  elif [ "$1" -ne 0 ]; then
    printf '%s' "$1"
  elif [ "$2" -ne 0 ]; then
    printf 2
  else
    printf 0
  fi
}

# 周程结论（批570）：构建取数清单 → 判据 → 打印 OK/FAIL/NOTE 行；结论写
# rr3_sched_rc（0/1/2/3），由调用方合流。取数清单建不起来按未定计。
rr3_sched_verdict() { # <merged.json>；输出行进 stdout，结论写 rr3_sched_rc
  local spec="$tmpd/sched.json"
  rr3_sched_rc=0
  if build_sched_spec "$spec"; then
    python3 "$sched_py" "$spec" || rr3_sched_rc=$?
  else
    rr3_sched_rc=2
  fi
}

# 发布面结论（批571）：publish 只由 v* 标签 / main / 手动触发，分支窗口永远看不到
# 它；最近一条的结论必须有人判，否则标签构建红会静默留在 ghcr 之外（release-anon
# 只验证已发布制品可匿名回读，旧标签仍可读）。不做缓存：发布面时间敏感，刚打标签
# 就要看到在跑/红。取数走软面：取不到只让发布面未定，不吞掉已算出的其余结论。
# 结论写 rr3_release_rc（0/2/3），由调用方合流。
rr3_release_verdict() { # 输出行进 stdout，结论写 rr3_release_rc
  rr3_release_rc=0
  if fetch_runs_soft \
    "https://api.github.com/repos/${repo}/actions/workflows/publish.yml/runs?per_page=1" \
    "$tmpd/publish.json"; then
    python3 "$release_py" "$tmpd/publish.json" || rr3_release_rc=$?
  else
    printf 'NOTE  发布面 publish 取数失败（%s）——未定，不冒充绿\n' \
      "${rr3_fetch_err:-未知}"
    rr3_release_rc=2
  fi
}

# 版本化正式镜像在位（批1126）：正式制品托管 ghcr 此前只有发布时 `release-verify`
# 验一次——发布之后 tag 是否还在，巡检看不见；2026-12-16 本机回读还误判过一次
# "v0.0.8 主镜像缺失"，真实原因是**仓改名后 ghcr 包不随仓迁移**（批1071：旧制品住
# `rockrobot3`，新制品落 `rock3`）。取数件 = `ci/audit/image_tags.py`（候选包表 +
# 三架构 tag 齐），本行只渲染。**只诊断不改 rc**：ghcr 不可达是外部事实；但缺 tag
# 必须点名——那是"正式制品不在托管面"的职责缺口。
rr3_image_note() {
  local ver out edge
  [ -r "$repo_root/VERSION" ] || return 0
  ver="$(tr -d '[:space:]' <"$repo_root/VERSION")"
  [ -n "$ver" ] || return 0
  if ! out="$(python3 "$repo_root/ci/audit/image_tags.py" "v${ver}" 2>/dev/null)"; then
    printf 'IMAGE  版本化镜像回读失败（未定；ghcr 可达性/限流）\n'
    return 0
  fi
  case "$out" in
    在位*) printf 'IMAGE  正式制品 v%s 在位：%s\n' "$ver" "${out#在位|}" ;;
    缺失*) printf 'IMAGE  ⚠ 正式制品缺 tag——%s\n' "${out#缺失|}" ;;
    *) printf 'IMAGE  %s\n' "${out#未定|}" ;;
  esac
  # 滚动通道（批1155）：版本面只证明"发过的还在"，`edge` 才是"主干现在可发布"的连续
  # 证据（`publish` 每拍 main 推它）。发布腿静默停推时版本面仍全在位，两个通道分开核。
  # 只诊断不改 rc：发版面的结论归 `release-anon` 与 tag 门。
  if edge="$(python3 "$repo_root/ci/audit/image_tags.py" --edge 2>/dev/null)"; then
    case "$edge" in
      在位*) printf 'IMAGE-EDGE  主干滚动通道在位：%s\n' "${edge#在位|}" ;;
      缺失*) printf 'IMAGE-EDGE  ⚠ 主干滚动通道缺 tag——%s\n' "${edge#缺失|}" ;;
      *) printf 'IMAGE-EDGE  %s\n' "${edge#未定|}" ;;
    esac
  else
    printf 'IMAGE-EDGE  滚动通道回读失败（未定；ghcr 可达性/限流）\n'
  fi
}

# 后置三面编排：卡点行（只诊断）→ 周程结论 → 发布面结论，逐层合流。结论写
# rr3_aux_rc，主脚本一次取回（函数内赋值出不了子 shell，故用全局而非 stdout）。
rr3_aux_checks() { # <merged.json> <当前 rc>
  local merged=$1 rc=$2
  stuck_note "$merged" "$STUCK_MIN"
  rr3_sched_verdict "$merged"
  rc=$(rr3_aux_merge "$rc" "$rr3_sched_rc")
  rr3_release_verdict
  rr3_aux_rc=$(rr3_aux_merge "$rc" "$rr3_release_rc")
}
