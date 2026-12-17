#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# ci-status 自检的注解域（批588 按判据拆分）：红作业 id 取数、注解根因选择与渲染。
# source 引入，不单独执行；依赖 ci_selftest.sh 的 st_fail/st_head 与 verdict_py。
# 注解排序口径（批1175，`7b873f8c` 实拍教训）：两条相隔最长的窗口转储（"test result: ok"
# 噪声）曾把真 FAIL 挤掉——"最长者胜"在这里等于指向噪声。两条断言钉住新排序：
# ① 噪声窗口 vs 简洁 FAIL → 取简洁的那条；② 带 `文件:行` 者优先。
st_ann_rank_cases() { # <夹具目录>
  local d=$1 hint
  printf '[{"annotation_level":"failure","title":"check.sh-red-step","message":" running 1 test . test result: ok. 1 passed; 0 failed; 0 ignored; PASS sh -c cargo test --locked -q --manifest-path rock3-base/build-support/Cargo.toml running 17 tests ................. test result: ok. 17 passed"},{"annotation_level":"failure","message":"FAIL  sh -c cargo test --locked -q --manifest-path rock3-tools/services/rr3-bridge/Cargo.toml"}]' \
    >"$d/ann-noise.json"
  hint=$(python3 "$verdict_py" --ann-hint "$d/ann-noise.json" 2>/dev/null)
  case "$hint" in
    *"rr3-bridge"*)
      printf 'PASS  self-test/注解排序跳过窗口噪声\n' ;;
    *) printf 'FAIL  self-test/注解排序跳过窗口噪声（实得 "%s"）\n' "$hint"; st_fail=1 ;;
  esac
  printf '[{"annotation_level":"failure","message":"解释很长但没有任何位置信息，只说 FAIL 了，%s"},{"annotation_level":"failure","message":"thread panic at src/link/tests/mod.rs:157:17"}]' \
    "$(printf '填充%.0s' $(seq 1 60))" >"$d/ann-loc.json"
  hint=$(python3 "$verdict_py" --ann-hint "$d/ann-loc.json" 2>/dev/null)
  case "$hint" in
    *"mod.rs:157"*)
      printf 'PASS  self-test/注解排序优先文件:行\n' ;;
    *) printf 'FAIL  self-test/注解排序优先文件:行（实得 "%s"）\n' "$hint"; st_fail=1 ;;
  esac
}

st_ann_cases() { # <夹具目录>
  local d=$1 ids hint ann_render old_tmpd hint_lines
  # 注解根因（批588）：真红作业才有 job id；注解多行压单行，渲染带 RED-HINT 前缀。
  printf '{"jobs":[{"id":101,"name":"conventions","conclusion":"failure","steps":[]},{"id":102,"name":"host-macos","conclusion":"cancelled","steps":[]},{"id":103,"name":"gate","conclusion":"success","steps":[]}]}' \
    >"$d/jobs-ids.json"
  ids=$(python3 "$verdict_py" --red-job-ids "$d/jobs-ids.json" 2>/dev/null)
  case "$ids" in
    *conventions*101*) printf 'PASS  self-test/红作业 id 取数\n' ;;
    *) printf 'FAIL  self-test/红作业 id 取数（实得 "%s"）\n' "$ids"; st_fail=1 ;;
  esac
  case "$ids" in
    *host-macos*) printf 'FAIL  self-test/取消作业不取注解读数\n'; st_fail=1 ;;
    *) printf 'PASS  self-test/取消作业不取注解读数\n' ;;
  esac
  printf '[{"annotation_level":"failure","message":"Process completed with exit code 1."},{"annotation_level":"warning","message":"noise"},{"annotation_level":"failure","title":"esp-uart-echo","message":"error[E0423]: bad\\n --> src/dump.rs:86:9"}]' \
    >"$d/ann-red.json"
  hint=$(python3 "$verdict_py" --ann-hint "$d/ann-red.json" 2>/dev/null)
  case "$hint" in
    *"src/dump.rs:86:9"*) printf 'PASS  self-test/注解根因取首条 failure\n' ;;
    *) printf 'FAIL  self-test/注解根因取首条 failure（实得 "%s"）\n' "$hint"; st_fail=1 ;;
  esac
  hint_lines=$(printf '%s\n' "$hint" | wc -l | tr -d ' ')
  if [ "$hint_lines" = "1" ]; then
    printf 'PASS  self-test/注解多行压单行\n'
  else
    printf 'FAIL  self-test/注解多行压单行（实得 %s 行）\n' "$hint_lines"
    st_fail=1
  fi
  # 排序口径（批1175）另立一册：随批次还会长，主册守住"函数 ≤50 行"的度量档。
  st_ann_rank_cases "$d"
  st_ann_render_case "$d"
}

# 渲染 + 取数形状（批588/662）：mock 同时记录调用侧声明的形状参数，并把假 annotations
# 落到 $2；退回默认 `jobs` 时真实注解裸数组会再被判 json——批661 的病根就在这条接线上。
st_ann_render_case() { # <夹具目录>
  local d=$1 old_tmpd ann_render
  old_tmpd="${tmpd:-}"
  tmpd="$d"
  ann_render=$(
    fetch_json_soft() { printf '%s' "${3:-jobs}" >"$d/ann-shape.txt"; cp "$d/ann-red.json" "$2"; return 0; }
    ann_hint_render platforms "$st_head" "$d/jobs-ids.json"
  )
  tmpd="$old_tmpd"
  case "$ann_render" in
    *"RED-HINT platforms"*"conventions"*"dump.rs:86:9"*)
      printf 'PASS  self-test/红 job 注解渲染\n' ;;
    *) printf 'FAIL  self-test/红 job 注解渲染（实得 "%s"）\n' "$ann_render"; st_fail=1 ;;
  esac
  if [ "$(cat "$d/ann-shape.txt" 2>/dev/null)" = "array" ]; then
    printf 'PASS  self-test/注解取数声明 array 形状\n'
  else
    printf 'FAIL  self-test/注解取数声明 array 形状（实得 "%s"）\n' \
      "$(cat "$d/ann-shape.txt" 2>/dev/null)"
    st_fail=1
  fi
}
