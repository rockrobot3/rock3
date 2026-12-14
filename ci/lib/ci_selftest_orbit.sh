# SPDX-License-Identifier: Apache-2.0
# ci-status 自检的编排层（批1068 自 ci_selftest.sh 按职责拆出）：五个判据域的
# 用例串联。用例函数体与 self_test 入口仍在 ci_selftest.sh，本件只提供编排——
# 编排函数也守 <50 行，用例顺序即执行顺序，加例只动一处。
# source 引入，不单独执行；依赖主脚本的 st_fail 全局与各域用例函数（调用时解析）。

st_orbit_ci() { # <夹具目录> 结论/待定/覆盖/缺口/buildroot 判据域
  local d=$1
  st_verdict_cases "$d"
  st_pending_cases "$d"
  st_cover_cases "$d"
  st_gap_cases "$d"
  st_buildroot_cases "$d"
  st_cover_note_cases
}

st_orbit_remote() { # <夹具目录> 远端/推送/叶钉/镜像钉面
  local d=$1
  st_remote_cases
  st_push_cases
  # 叶钉可达（批870）：伞仓 gitlink 相对叶仓远端跟踪引用的三态。
  st_pin_cases
  # 镜像钉（批944）：atomgit 主仓 ↔ github 镜像的叶分支头同哈希三态（取数层 mock）。
  st_mirror_cases
}

st_orbit_gates() { # <夹具目录> 作业/注解/五芯片/限流/重试/取数/时窗判据域
  local d=$1
  st_jobs_cases "$d"
  # 注解域（批588）：红作业 id 取数、注解根因选择与 RED-HINT 渲染。
  st_ann_cases "$d"
  st_chips_cases "$d"
  st_rate_cases "$d"
  st_retry_cases "$d"
  st_exit_cases
  st_fetch_soft_cases "$d"
  st_json_shape_cases "$d"
  st_window_ok_cases "$d"
  st_outage_cases "$d"
  st_fetch_hard_cases "$d"
  st_runs_ok_cases "$d"
  st_runs_ok_now_cases "$d"
  st_runs_soft_cases "$d"
}

st_orbit_stuck() { # <夹具目录> 卡点域（批572）：未收口时长/候选/在跑/渲染。
  local d=$1
  st_age_cases "$d"
  st_stuck_cases "$d"
  st_busy_cases "$d"
  st_render_cases
  st_slow_cases "$d"
}

st_orbit_sched() { # <夹具目录> 缓存预算/周程/发布面判据域。
  local d=$1
  # 缓存预算判据（批694）：分族/告警线/坏时间戳/空表四例，纯判据不触网。
  python3 "$cache_py" --self-test || st_fail=1
  # 周程判据自检（批421 活性；批570 补结论面）：只喂夹具、不触网。
  python3 "$sched_py" --self-test || st_fail=1
  st_aux_merge_cases
  st_sched_spec_cases "$d"
  st_sched_cache_cases "$d"
  # 发布面判据（批571）：纯判据六例 + CLI 两例。
  python3 "$release_py" --self-test || st_fail=1
  st_release_cases "$d"
}
