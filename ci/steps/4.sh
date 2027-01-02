#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# ④ 独立工程编译步骤体（批915 自 check.sh 编排区下沉）：独立 workspace 全量
# cargo check 循环（NUL 分隔防路径分词）+ 排除面显式 SKIP 行。判据总纲随册；
# step 标题与调用序仍住 check.sh。

# ④ 是独立工程编译步（不是测试步）：rock3-modules/、rock3-tools/、rock3-base/ota 各自成 workspace，①/①b 覆盖不到。
#    例外：rock3-tools/firmware/esp32-uart-echo 是 ESP32 固件工程（xtensa-esp32-none-elf 目标），编译需 esp fork
#    工具链（cargo +esp）+ Xtensa esp-gcc，宿主工具链 check 必红——它由专用门
#    ci/platform/esp-uart-echo-check.sh 覆盖（工具链缺位时本地 SKIP / CI 即红，编译成功还断言 ELF 出树）。
#    同例：rock3-tools/firmware/espidf-std-hello（0.0.5 增补轮四 批W1，xtensa-esp32-espidf 目标 + build-std +
#    esp-idf-sys，还须 ESP-IDF 克隆与乐鑫 esp-clang）——专用门 ci/platform/espidf-std-check.sh，
#    SKIP 纪律同上（本地 SKIP / CI 即红）。同例：rock3-tools/firmware/espidf-sentinel（0.0.7 批D1 层③ 哨兵，同款 espidf 工具链
#    + 主仓 rr-core/rr-ipc path 依赖）——专用门 ci/platform/espidf-sentinel-check.sh（甲面
#    xtensa 构建 = 双证之①），SKIP 纪律同上（本地 SKIP / CI 即红）；其宿主对手件是普通独立工程
#    rock3-tools/harness/rr3-sentinel-harness（不在哨兵目录内的原因见其 Cargo.toml 注记），照常进 ④/⑥。
#    同例：rock3-tools/firmware/esp32-periph-base（0.0.5 增补轮五 批B 外设底座档，同款 espidf
#    工具链，OLED/舵机/UART2 指令面）——专用门 ci/platform/esp32-periph-base-check.sh，
#    SKIP 纪律同上（本地 SKIP / CI 即红）。
#    批686：本地 check.sh 不运行这些专用门；④/⑥ 输出各打一行 `SKIP ④-esp/⑥-esp`
#    显式声明排除面（此前排除在输出里完全隐身，容易被读成"全部工程已覆盖"）。
#    同例（0.0.5 增补轮六 批N8 件三）：rock3-modules/rr3-act、rock3-modules/rr3-sense 是
#    **双档工程**——espidf 档专属依赖挂 Cargo.toml target 表（宿主构建不解析），
#    宿主 linux 档照常进本门 ④/⑥，**不**整目录排除（与上述 rock3-tools/ 专用工程不同）；
#    espidf 档编译面由专用门 ci/platform/rr3-act-sense-espidf-check.sh 执法（显式
#    --target，SKIP 纪律同上（本地 SKIP / CI 即红）。

rr3_step_4() {
  local found=0
  # 用 NUL 分隔 + 进程替换：for 循环的单词分割会在路径带空格时把一份工程拆成两个，
  # 而管道里的 while 在子 shell 中执行，fail 计数带不回来。
  while IFS= read -r -d '' manifest; do
    found=1
    if sh -c "cargo check --locked -q --all-targets --manifest-path '$manifest'"; then
      printf 'PASS  cargo check %s\n' "$manifest"
    else
      printf 'FAIL  cargo check %s\n' "$manifest"
      fail=1
    fi
  done < <(find rock3-modules rock3-tools rock3-base -name Cargo.toml -not -path "*/target/*" \
                      -not -path "rock3-base/runtime/*" -not -path "rock3-tools/firmware/esp32-uart-echo/*" \
                      -not -path "rock3-tools/firmware/espidf-std-hello/*" -not -path "rock3-tools/firmware/espidf-sentinel/*" \
                      -not -path "rock3-tools/firmware/esp32-periph-base/*" \
                      -print0 | sort -z)
  if [ "$found" -eq 0 ]; then
    printf 'FAIL  ④ 未发现任何独立 Rust 工程（find 打空属门禁失效，不放行）\n'
    fail=1
  fi
  # 批686：排除面必须**显式可见**。esp 条件工程（上列四件）本地不编译（本机无
  # xtensa/espidf 工具链），不给这一行时 ④/④b/⑥ 的排除在输出里完全隐身，容易被
  # 读成"全部工程都已覆盖"；它们的编译/clippy/测试由 CI platforms 腿的专用门执法。
  printf 'SKIP  ④-esp esp 条件工程 4 件本地不编译（无 xtensa/espidf 工具链）：编译/clippy/测试由 CI platforms 腿执法\n'

  # ④b 独立工程静态 lint（CI lint 同源）：fmt 已在 ①c 全量覆盖（esp 工程 fmt 不
  # 编译照跑），此处只补独立工程的 clippy。esp 条件工程宿主 stable clippy 必红，
  # 排除口径与 ④ 完全一致，编译执法归各自专用门（SKIP 纪律）。
}
