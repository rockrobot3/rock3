#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 故障注入矩阵（S41）：把现场故障类别钉成可重复的测试行，CI 与本地同一入口。
# 每行一条真实单测/集成用例；任一行失败即整体失败并点名，禁止静默跳过。
#
# 用法：fault-matrix.sh（在伞仓根或任意子目录执行；需 cargo）
# 退出码：0 全部通过；1 任一行失败（输出该行测试尾部）。
set -euo pipefail

# 仓根按脚本自身定位（S49-518）：不依赖 .git 与 cwd，叶仓子目录/发布树同口径。
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$root"

log="$(mktemp "${TMPDIR:-/tmp}/rr3-fault-matrix.XXXXXX")"
trap 'rm -f "$log"' EXIT

run_row() {
  local name="$1" manifest="$2" pkg="$3" filter="$4"
  local -a cmd=(cargo test --locked -q --manifest-path "$manifest")
  [ -n "$pkg" ] && cmd+=(-p "$pkg")
  cmd+=(-- "$filter")
  if ! "${cmd[@]}" >"$log" 2>&1; then
    echo "FAIL  fault[$name] ($filter)"
    tail -20 "$log"
    exit 1
  fi
  local passed
  passed="$(sed -n 's/^test result: ok\. \([0-9][0-9]*\) passed.*/\1/p' "$log" |
    awk '{ s += $1 } END { print s + 0 }')"
  if [ "$passed" -eq 0 ]; then
    echo "FAIL  fault[$name] ($filter) 命中 0 用例（filter 失配或用例被改名/删除）"
    tail -20 "$log"
    exit 1
  fi
  echo "PASS  fault[$name] ($filter) 命中 $passed 例"
}

# 云端 429/401/超时：ASR 请求限流、鉴权失败与首调超时重试三条路径
run_row cloud-fault rock3-modules/rr3-brain/Cargo.toml rr3-brain "fault::asr_"
# 网络故障：超时/传输失败可重试判据与错误分类
run_row network rock3-base/runtime/Cargo.toml rr-cloud-proto timeout_net_retry
# 噪声干扰：VAD 自适应噪声分位环窗口与有界形状
run_row noise rock3-base/runtime/Cargo.toml rr-audio-mech percentiles_ramp
# 低电保护：电量低阈值与告警体形状
run_row low-battery rock3-modules/rr3-power/Cargo.toml rr3-power low_body_exactly
# 坏配置：清单缺槽/缺键 fail-closed 逐条点名
run_row bad-config rock3-base/runtime/Cargo.toml rrd "profile::tests::parse::miss_slots_errors"
# 存储写失败：凭据落盘失败时既有存储保持不动
run_row storage-fail rock3-modules/rr3-connect/Cargo.toml rr3-connect store_fail_untouched
# 并发冲突：分区文件并发写入的互斥/拒路
run_row concurrency rock3-base/runtime/Cargo.toml rr-ota concurrent_part_file
# 断电/换写保护：备份保留、临时文件清理与原子替换
run_row power-loss rock3-base/runtime/Cargo.toml rr-ipc cfg_swap_keeps_bak
# 升级回滚：OTA 回滚路径与错误命名
run_row ota-rollback rock3-base/ota/rr3-ota-ctl/Cargo.toml rr3-ota-ctl rollback_ok_env_file
# 执行器超时：舵机到点停轴事件形状
run_row servo-timeout rock3-modules/rr3-act/Cargo.toml rr3-act servo_due_stop_shape
# 时钟跳变/调度晚拍：补拍计数且不补跳
run_row clock-jump rock3-base/runtime/Cargo.toml rr-autonomy late_tick_catch_up
# SNTP 失同步：健康面如实透出 unsynced 不伪装 synced
run_row sntp rock3-base/runtime/Cargo.toml rr-autonomy sntp_unsynced_health
# 长稳冒烟：面板状态读 50 轮连续成功，无状态退化
run_row soak rock3-modules/rr3-interact/Cargo.toml rr3-interact soak_

echo "PASS  fault matrix 十三行全部通过"
