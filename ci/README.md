# ci —— `check.sh`：规约检查的唯一入口

本地与 CI 跑**同一条命令**，避免"CI 绿本地红"的两套逻辑：

    bash ci/check.sh

本脚本是**伞仓统一门禁**：按 `rock3.toml` 定位伞仓根（`ROCK3_ROOT` 优先，其次从脚本
目录向上找清单），找不到清单即拒绝执行。各叶子仓的独立门禁集中在 `ci/leaves/`，
由本入口逐一聚合执行；叶子仓自身不再保留 `ci/`。

**目录地图（2026-11-25 分层）**：根目录只留入口与本文，其余按职责归四层——
新件按这张表落位，不再往根目录平铺。

| 目录 | 放什么 | 件 |
|---|---|---|
| 根 | 入口 | `check.sh`（伞仓规约门，先聚合 `leaves/` 再跑伞仓判据）、`ci-status.sh`（漂红巡检）、本文 |
| `leaves/` | 各叶子仓独立门禁（每叶一件，由 `check.sh` 逐一执行） | `rock3-*.sh`、`docs-*.sh`、`rr3-*.sh` |
| `steps/` | `check.sh` 的步骤体，由入口显式 source | `<门号>.sh` |
| `lib/` | 公共件与巡检专用件 | `skip.sh`、`cargo-artifact.sh`、`cargo-net.sh`、`fetch.sh`、`log-digest.sh`、`release-tag.sh`、`runtime-members.sh`、`esp-plan.sh`（N-33 固件构建计划单点：读 `fw_plan.env`，`rr3_fw_features`/`rr3_fw_part`/`rr3_fw_vars` 供 ESP 构建/烧录/门禁消费，装配单 `[enabled_slots]` 经 rr3-codegen 推导）、`esp-env.sh`（esp 门公共件：前置四查＋panic 形态能力探测、镜像与 venv 兼容、clippy、`RR3_ESP_MIRROR`/`RR3_ESP_TEST_RF` 常量、`rr3_esp_cargo`/`rr3_esp_build`/`rr3_esp_test_build`/`rr3_esp_release`/`rr3_esp_image` 五个判据档，批696 收敛两门复制体）、`check_lib.sh`（check.sh 通用助手：PASS/FAIL/注解/测试门/lang，批593；**批974 判红通路修复**——check.sh 头部 `set -o pipefail` 一处落地，此前 run_audit/run_tests 的 `命令 | tee` 管道被 tee 吞 rc，FAIL 行只显示不置 fail，⑪ 自批960 实际红 13 拍而判定恒绿的实证根因；**批1162 汇总面**——`step()` 顺带记置红段名与段耗时，汇总段压出「失败步」「最慢三步」各一行，40 步日志与 CI 注解 tail 都能直接落到"哪步红、慢在哪"）、`leaves.sh`（叶子门禁聚合：逐一执行 `leaves/*.sh`，check.sh 调用）；巡检件 `ci_verdict.py`（CLI 命令面：子命令分发与取数适配）/ `ci_runs.py`（runs 面判据，批594 拆分）/ `ci_jobs.py`（作业面判据：红作业/分类/五芯片腿/注解根因，批575/588）/ `ci_sched.py`（周程）/ `ci_release.py`（发布面：标签触发 run 的结论，批571）/ `ci_busy.py`（卡点：未收口腿的时长与在跑步骤，批572）/ `ci_cache.py`（缓存预算：分族占用/最旧项/90% 告警线，批694）/ `ci_fetch.sh`（取数）/ `ci_status_notes.sh`（渲染族：作业级点名、注解根因、五芯片覆盖与卡点渲染，批547/572/588）/ `ci_status_aux.sh`（辅助判据编排：卡点/周程/发布面与合流，批575 拆分）/ `ci_status_remote.sh`（远端面：推送状态、三远端一致性与叶钉可达，批569 拆分、批870 扩面）/ `ci_status_flow.sh`（取数/收口助手：补取记忆、文档面与 workflow 触发面、覆盖缺口、异常退出映射，批603 拆分）/ `ci_selftest.sh`（自检入口与通用件）/ `ci_selftest_assert.sh`（自检通用断言助手：退出码/输出断言与打印，批604 拆分）/ `ci_selftest_cover.sh`（本地头覆盖域自检，批546 拆分）/ `ci_selftest_fetch.sh`（取数域自检，批564 拆分）/ `ci_selftest_stuck.sh`（卡点域自检，批572 拆分）/ `ci_selftest_ann.sh`（注解域自检，批588 拆分）；发布面齐套 `release-verify.sh`（总账）/ `release-verify.image.sh`（镜像类判据：包名候选表与解析、打开镜像、三架构与证明面，批1073 按职责拆出守 ⑯ 400 管理档）/ `release-verify.firmware.sh`（固件成员判据：现行双分区表优先、v0.0.8 历史单表兜底，S49-377 按职责拆出守 ⑯ 400 管理档）/ `release-verify.selftest.sh` / `release-verify.fixture.py`（见下文专节）；**批1081 名册回填**（此前十件漏登，全部是历次拆件产物）：自检判定环 `case_ring.py`（批1006，try-call 判等＋逐例点名）、自检编排层 `ci_selftest_orbit.sh`（批1068）、前置命令判据 `cmd-require.sh`（批1026）、esp 固件门骨架 `esp_gate.sh`（批1007）、叶门禁四件 `leaf_common.sh`（公共骨架，批851）/ `leaf_parse.py`（可解析与必需件）/ `leaf_module_check.py`（模块叶结构）/ `leaf_admin.py`（管理仓叶名册，批855）、注入载荷装配 `payload-assembly.sh`（批1026）、发布面 manifest 读取 `release-verify.manifest.sh`（批911）。名册由 `audit/wiring_audit.py` 的对表判据执法（漏登即红） |
| `audit/dialog_core_gate.py` | 对话核心反回归门（R2-e） | 应用层无手写轮次事件/直调 `rr3_ev`；brain/ESP 错误码与轮次计数键同契约对账；由 `ci/platform/dialog-core-gate.sh` 调用并自检 |
| `audit/flash_coverage.py` | 烧录覆盖矩阵门（R3-a1） | 7 目标 × 9 命令显式矩阵（无空原因/无 deferred）、maturity 如实（board-tested 须带 board_evidence 且证据页存在）、适配器声明逐格对账、`rr3-flash targets --json` 实跑对账；由 `ci/platform/flash-coverage.sh` 调用并自检 |
| `audit/` | 静态审计与自检（Python，同目录平铺 import） | 度量 `metrics*.py`（自检夹具 `metrics_fixtures.py` 批986 自 metrics.py 按职责拆出；sh 档 `metrics_sh.py` 批990 对称归位——与 `metrics_py.py` 的 `.py` 档同构，均 400 管理档前瞻拆件）；流水线 `workflows_audit*.py` / `workflow_*.py`（**自检族**：入口 `workflows_audit_selftest.py` 只建夹具与编排（批1147 拆出断言族，从 397 行降到 98）、用例族 `workflows_audit_cases.py`、**契约族** `workflows_audit_act.py`（批1153：动作输入输出死面与空壳 step id 的用例，原用例族 402 行越档）、负例注入 `workflows_audit_bads.py`；**S29 负例族** `workflows_audit_s29.py`（删 job/改名/换 echo/浮动 tag/缺超时/死滤器六类 + 最小契约与触发面负例）；**S30 负例族** `workflows_audit_s30.py`（注入/权限/供应链/缓存/取消五类）、**S32 负例族** `workflows_audit_s32.py`（删腿/改 triple/换步骤 + 芯片账通用腿拒）、**S34 负例族** `workflows_audit_s34.py`（工具链/ESP 镜像/action 版本复述漂移必红 + 蓝图历史段不误伤）；锚定数据 `workflow_catalog.py` 批582 下沉（S30 补 `WRITE_JOBS`/`FAIL_OPEN_CACHE`，S34 补 `ACTION_TAGS`）；策略面拆件 `workflow_policy.py` 批947；**缓存面拆件** `workflow_cache.py`（S30-3：缓存键禁逗号 / esp 只缓存不可变面 + IDF 钉版自证 / 键带 `ImageOS`）；**边界面拆件** `workflow_boundary.py`（S24 越权/注入/取消/下载校验 + S30 写权限登记与失败显形例外）；**自检面再拆** `workflow_cover.py` 批1146——`cert_cover_problems`（带 `--self-test` 的判据件必须被 CI/门禁按名跑，或入 `ci/baseline/selftest-cover.txt` 写清谁在替它跑）；**过滤面再拆** `workflow_filter.py` 批1106——路径模式解析/活性/触达与"谁跳过纯文档"的策略表，那边到 405 行撞 ⑯ 管理档，`ci-status` 也只依赖它的 `--touch` 入口；**文档对表拆件** `workflow_docs.py` 批 S29——工具链复述（ci/README、ci-workflows、蓝图）与作业表逐 job 机械对表）；镜像面 `image_scope.py`；复合动作契约 `action_io.py`（批1151/1152：`with:` 哑参 / 读未声明输出 / 死输出 / **死输入**——`.github/actions/*` 不在 actionlint 扫面内，机制收进动作后断链只表现为"参数没人接、输出恒为空"）；**空壳 step id**（批1153，`workflow_policy.dead_id_problems`：`id:` 只承载"下游要读我"的承诺，没人 `steps.<id>.…` 即红——批1152 删掉 `cache-hit` 后三处 `id: cache` 当场成了空壳）；两轨对表 `two_track.py`；发布面 `release_sets*.py`（批584 拆分）；基线 `baselines_audit.py`；门清单 `gate_steps_audit.py`；锁内 I/O `lockio_audit.py`；unsafe `unsafe_audit.py`；仓面 `include_paths.py` / `path_scan.py` / `md_prose.py` / `commit_msg_audit.py`；依赖键 `cargo_deps.py`；稳态 `ci_steady.py`；判据件入口骨架 `gate_entry.py`（批981：self-test 分发/仓根/打空红/点名是机制，门号文案是策略载荷——read_face/stub_scan 同构 main 消重 13→5 窗口；批985：表驱动自检判定环 `run_scan_cases` 同点归并，A 族真同构件接线，形制各异的 B 族不并）；未定义名字 `py_undef.py`（批1056：作用域感知解析，拆件丢依赖机器拦截——probe_tty/doa_probe 双真阳性实证）；**批1087 拆出**：芯片表↔流水线覆盖账判据 `soc_ledger.py`（批1085 立账、1086 收紧行形、1087 收口自由文本豁免，`workflow_rules.py` 到 404 行撞 ⑯ 管理档后按职责独立成篇）；**批1089**：配置键读者面判据 `cfg_readers.py`（⑨-ac，键无读者 = 声明未生效）；**批1090**：文件头规范判据 `file_head.py`（⑨-ad，SPDX + 用途说明）；**批1093**：机型↔装配单三方对表判据 `machine_map.py`（⑨-ae，跨 hardware ↔ profiles）；**批1082 名册回填**（此前六件漏登，同批把名册判据扩到本片）：时长观测 `ci_dur.py`（audit.yml 的 durations 腿）、覆盖率棘轮门 `coverage_gate.py`、esp 逐档耗时读口 `esp_times.py`（批739）、开放项登记 → `status.md` 生成段 `openitems_render.py`（ADR-0022 6.3）、Windows 独立工程覆盖账 `windows_scope.py`（批738）、伞仓工作区文件枚举单点 `workspace_files.py`（ADR-0032 P4；批1123 起带 `--self-test` 五例，批1119 起提供 `--repos`）；**批1126**：正式镜像在位回读 `image_tags.py`（ghcr 版本 tag 与 `-amd64/-arm64/-riscv64` 是否齐；包名候选表 `rock3`/`rockrobot3` 兜住"仓改名后 ghcr 包不迁移"，输出三分支 在位/缺失/未定，`ci-status` 的 `IMAGE` 行只做渲染；**批1155 扩滚动通道** `--edge`：`publish` 每拍 main 推 `edge`+三架构 tag，版本面只证"发过的还在"，edge 才证"主干现在可发布"——两个通道分开核，渲染为独立的 `IMAGE-EDGE` 行，仍只诊断不改 rc；**批1156 补索引面**：tag 在 ≠ 制品齐套，单架构镜像重打成 `vX.Y.Z` 时 tag 面照样在位，故再核 OCI index 里 `linux/amd64|arm64|riscv64` 是否齐（attestation 条目的 `unknown/unknown` 平台按 `os==linux` 过滤）；**批1161 版本面扩 buildroot**：RK3566 完整镜像包同进每拍回读（裸版本号/v 前缀两候选），tag 误删不必等周程；distro 待其首次随 `v*` 发布后纳入））；**S49-233**：共享核形制 `esp_contract.py`（ESP 固件共享核接线/契约单源/旧重复符号静态判据，不依赖 xtensa 工具链，esp32/esp32s3 双门 preflight 前置执行，自检五例含好例零误报与四类回退反证）；**T1-3**：统一日志门 `esp_log_gate.py`（facade 契约/持久环/裸打印白名单——仅启动横幅观测与 ready/fail/halt 标记允许裸打印，自检含好例零误报与裸打印/facade 缺失必红）；**C3/C4**：宿主/Rust 日志门 `host_log_gate.py`（共享行契约/标签脱敏与注入清洗/失败卡点 scope-stage-code 字段，覆盖 supervisor/cloud/OTA/面板四域，自检含好例零误报与缺字段/脱敏/负例缺文件必红）；**质量项1**：测试面登记门 `xtensa_tests.py`（ESP 固件 `#[test]` 宿主实跑/xtensa-only 逐文件入账 `ci/baseline/xtensa-tests.txt`，条数漂移/未登记/陈旧必红）；**质量项2**：覆盖率按 crate 汇总 `coverage_sum.py`（读 cargo-llvm-cov JSON 输出每 crate 行覆盖并写 `ci/baseline/coverage-by-crate.json`；`--check` 按 crate/TOTAL 棘轮校验，自检含单 crate/TOTAL 下降/缺 crate 必红；本地由 `ci/platform/coverage.sh --check-baseline` 重放）；**质量项4**：unsafe 台账 `unsafe_ledger.py`（生产面 `unsafe` 按面入账 `ci/baseline/unsafe-ledger.txt`，机制核 mechanisms/kernel/atoms 必须 0，自检含机制核/未入账/漂移必红）；**G3**：门禁自身健康 `gate_health.py`（步骤函数全接线/pipefail 判红/禁静默 SKIP 与吞失败，自检四类反证必红）；**D3**：unsafe 允许面白名单 `ffi_boundary.py`（逐文件登记 `ci/baseline/ffi-boundary.txt`，未登记/陈旧/机制核/缺说明/缺台账必红）；**质量项6**：性能基线门 `perf_baseline.py`（sim-chain 稳态摘要 ↔ `ci/baseline/perf-baseline.toml` 上限逐键对账与观测差值，sim-chain 尾部接线，自检含越界/缺摘要/缺键必红）；**语义重复**：跨件 5 行同构扫描 `semdup.py`（W=5 跨文件窗口按对入账 `ci/baseline/semdup-baseline.txt`，新克隆/漂移/陈旧必红，自检含好例零误报与三类必红）；**S49-373**：面板应答构造单点判据 `panel_reply.py`（⑨-af，存量白名单只降不升，自检 10 例） |
| `baseline/` | 棘轮基线数据（只降不升） | `gate-*-baseline.txt`、`gate_steps.txt`、`metrics-baseline.json`、`unsafe-baseline.txt`、`commit-msg-allow.txt`（提交信息豁免清单，非数值基线）、`windows-indep-exclude.txt`（Windows 独立工程覆盖账，行形 `<路径> | <理由>`） |
| `platform/` | 工作流直调的平台腿、esp 专用门与自检 | `cross-*.sh`、`sim-*.sh`、`*-check.sh`、`matrix.sh`、`docs_gate_selftest.sh` 等 |

搬动规则：脚本文件名是工作流审计的判据锚（`workflow_rules.py` 的 `JOB_STEPS` /
`AUX_STEPS` / `CHIP_MATRIX` 按名钉住），改名须同批评审；基线内容不按路径登记，搬动不改数值。

**引用面审计方法（2026-12-01 批488）**：按文件名 grep 判"零引用"会漏两类活件——
① Python 同目录 import（`from workflow_common import …` 不含 `.py`）；② 动态名拼接
（`platforms.yml` 用 `${{ matrix.chip }}-periph-base-check.sh` 调
`esp32s3-periph-base-check.sh`）。故审计死入口时必须同时搜**模块名**与
`*-periph-base-check` 这类**后缀模式**。实审覆盖 `ci/**` 与 `rock3-tools/deploy/*`
的全部追踪入口（`git ls-files` 口径；件数以命令输出为准，不抄数字），结果为
**零死件**：5 个"代码面零命中"逐个裁定为
2 例 import 误报、1 例动态拼接、2 例 README 登记的真板手动工具
（`audio-rec.sh` 音频收流、`console-log.py` 串口采集）。

**步骤体拆分（2026-11-20）**：`check.sh` 保留 `step` 标题与调用序；各步实现按族放
`ci/steps/<id>.sh`，由入口显式 source。`gate_steps_audit.py` 仍解析入口的
`step` 行，步骤清单与顺序不因搬文件而失锚。当前已拆：`4b`（独立工程 clippy）、
`5`（文档门）、`6`（测试接线）、`7`（§13 静态断言五门）、`8`（件级判据三门）、
`9d`/`9e`（生成物一致性 / 行程真值单点）、`9y`（跨平台可编面）、`9a`（角色覆盖）、
`9n`/`9c`/`9r`/`9z`（四个静态门）、`9w`（依赖面禁令）、`10`（门 d 面板覆盖率）、
`13`（仓面卫生门）、`14`（装载门体量基线）、`16`（源文件行数门）、`17`（发布/
部署面清单对拍）、`18`（两轨启动参数对表）——20 件与 `check.sh` 的 source 行一一
对应（批563 复核）。

| 步 | 命令 | 覆盖 |
|---|---|---|
| ① | `cargo check --all-targets --workspace`（在 `rock3-base/runtime`） | 编译，含 `#[cfg(test)]` 目标 |
| ①b | `cargo test --workspace` | 全量测试，兜住未被点名的守护用例 |
| ①c | `cargo fmt --check`（`rock3-base/runtime` ＋ `rock3-modules`/`rock3-tools`/`rock3-base/ota` 下全部独立工程） | 代码风格门（与 CI lint 同源）：独立工程各自成 workspace，① 的 fmt 打不到；步骤体 `steps/1.sh`（批915 自编排区下沉） |
| ①d | `cargo clippy --locked --all-targets --workspace -- -D warnings`（`rock3-base/runtime`） | 静态 lint 门：警告即红，含测试目标 |
| ② | `cargo test -p rr-registry --test contract` | manifest schema 校验 + 注册表形状 pin |
| ②b | `cargo test --manifest-path rock3-tools/cli/rr3-mkmod/Cargo.toml` | mkmod 产物即契约（独立包，①b 覆盖不到） |
| ②c | `cargo test --manifest-path rock3-tools/cli/rr3-pack/Cargo.toml` | rr3-pack 装配用例真跑（批356 补盲）：④ 只做 `--all-targets` 类型面、不执行用例体，而装配面是两轨共用裁定（entry 改写/真值集/槽位读口）——"测试在册、机制空转"由本步封死 |
| ③ | `cargo test -p rr-registry topics_prefix` | 主题前缀归属（② 那个测试目标里的筛选子集） |
| ④ | 逐工程 `cargo check -q --all-targets --manifest-path <dir>/Cargo.toml`（`rock3-modules/` + `rock3-tools/` + `rock3-base/ota/`，显式排除 `rock3-base/runtime/*`） | 仓内**所有独立 Rust 工程**编译：它们各自成 workspace，①/①b 打不到 |
| ④b | 逐独立工程 `cargo clippy --locked --all-targets -- -D warnings`（排除口径与 ④ 全同；esp 条件工程归专用门） | 独立工程 lint 门：④ 只编译，clippy 才判警告——独立工程漂到警告面此前无人管 |
| ⑤ | 遍历 `ci/audit/workspace_files.py '*.md'`（伞仓 + 已拆叶 + 嵌套叶，无排除；**批1111**：原 `git ls-files` 只看得见伞仓索引——结构迁移后工作区 229 份 md 里只有 3 份进扫面，三条文档判据对叶仓实际空转，补齐时当场抓出 3 处断链 + 3 个导航漏链；闭源叶 `docs-closed` 未检出时打 `SKIP ⑤` 明说"其文档只在本机门禁覆盖"，批1112），逐个判 `[ -s ]`，取 markdown 链接括号里的相对路径目标判其是否存在（剥码单点在 `audit/md_prose.py`：围栏代码块与等长反引号行内代码——可跨行——先剥，证据引用不是链接，批445/454）；再把 `rock3-docs/README.md` 的链接归一成仓根路径，对每个已跟踪 README 查它在导航里有没有一条链接；第四判据查 rock3-docs/ 之外的 md 是否全为 `README.md`（`rock3-base/os/` 与仓根 `README_zh.md` 豁免），第五判据查 rock3-docs/ 根是否只留 `README.md` / `status.md` / `status-history.md` | 已跟踪 md **不得为空**、相对链接**不得断**、README **不得漏进 `rock3-docs/README.md`**、rock3-docs/ 之外与 rock3-docs/ 根**不得散落**专题文档（2026-11-25 批46 / 2026-11-27 批59）：四类违规逐条打印（`空文档` / `断链` / `导航漏链` / `散落文档`）后整步 FAIL；md 列表与 `rock3-docs/README.md` 的链接列表**打空即判门禁失效、不放行**（与 ④ 同口径） |
| ⑥ | 遍历 `modules tools base` 下各独立 Rust 工程 `cargo test -q`（find 口径与 ④ 全同，含 esp 两工程排除；brain 是 Python 无 Cargo.toml 自然跳过，其 tests/ 由 CI brain-unittest job 覆盖） | architecture §13 **格格双达标·接线 CI**（0.0.5 批E 立步，收口批 E' 扩全量）：全部独立工程的 tests 必须真跑在门禁里——批E 深挖发现 rock3-tools/sim/rr3-sim 的 #[test] 处于"④ 只 check 不跑"的死角，扩口径封死；0 测试工程在此红，≥1 通过断言与 ①b 同口径 |
| ⑥b | `bash rock3-tools/deploy/verify-board-config.sh --self-test` | 部署面配置漂移门的**工具自检**：仓内真值 ↔ 装机副本逐件 sha256（模块 config 含 esp32/pi4b 形态档 / 装配单 / systemd unit（口径忽略 `ExecStart=`）/ 板级资产），`PASS`/`DRIFT`/`MISS` 三态；本步只验判据自身，真比对在装机面由 build-onboard / runbook 调 |
| ⑥c | `bash ci/platform/flash-coverage.sh` | 烧录覆盖矩阵门（R3-a1）：7 目标 × 9 命令显式矩阵无空原因/无 deferred、maturity 如实（board-tested 须带 board_evidence）、适配器声明逐格对账、`rr3-flash targets --json` 实跑对账；含删格/空原因/deferred/声明缺失自检反证 |
| ⑦ | 五件静态扫描（详见脚本 ⑦ 段注释）：⑦-a 机制核与件面目录（rr-mech 全部（0.0.5 批M 起，MC-10 L-4 补）+ rr-core 全部 + rr-hal-api + rr-ipc protocol/ + transport/mod.rs + **`rock3-modules/*/atoms/*/*.rs`**，批K H2 起）剥行注释后 grep 厂商/产品/芯片/器件禁词与 `if.*(vendor\|product)`；⑦-b 遍历 `rock3-modules/*/composite.toml` 的 `[assemble].atoms` 逐成员判 `atoms/<名>/atom.toml` 存在；⑦-c 逐原子件按 module.toml `lang` 数据位选件形（只认 rust 五件套；python 两件式随 ADR-0016 裁定 3 退役，0.0.8 批338）+ 逐组合件判入口/实现实体；⑦-d `wc -l` 断言全部装配入口 ≤80 行（入口路径亦按 `lang` 推导——零件名零硬编码，0.0.5 批M MC-10 L-2）；⑦-e 门禁清单自指判等（⑦-a 扫面名集 A 逐名须在 conventions §2 与本文 ⑦ 行齐 + `rr-core-xtensa-check.sh` 的 `-p` 目标集 ⊆ A——代码唯一真值、文档向代码看齐，批M MC-10 L-4） | architecture §13 **静态执法子集**（0.0.5 批E）：零策略载荷 / `F⊗F` 非法+禁薄胶水存在性 / 五件套齐全 / 入口体量 / 门禁清单自指判等，全 **fail-closed**、逐条点名后整步 FAIL。"每格一件·不留空格"反向断言在 ② 步 rr-registry 仓扫描测试（查册真值处执法，不抄第二份）；契约冻结在 ①b/②、层界单向属链接图断言随主承载层实施批接线 |
| ⑧ | 三门（详见脚本 ⑧ 段注释）：⑧-a 两腿对拍计数门（格两轴读 `rock3-contracts/capability/slots.toml`：`status` 判分母 + `tier_scope` 记档位适用并校验非空/档名在册 join atom.toml provides——normal 格须 `fn parity_leg1_*` + `fn parity_leg2_*` 各 ≥1，placeholder 记不适用、retired 退出分母；件形按 module.toml `lang` 判（只认 rust；python 两件式随 ADR-0016 退役），不再用 `[ ! -f mech.rs ]` 存在性启发式；C10 stub 反例自证内置且须由**对拍计数**拦下，批M MC-10 L-2）；⑧-b 依赖闭包 grep 门（`rock3-modules/*/atoms/*/*.rs` 非 test 面，行注释与 `#[cfg(test)]` 块先剥——L0 = `std::`（含 `use std::`/`extern crate std`/全限定内联），L1 = L0 + `serde_json`）；⑧-c 注入面校验门（rr-registry contract injection 用例**显式过滤器**，打空即红——形状级含 **L-5 空面规则**：`handles`/`ops` 两数组均空须明写 `no_injection = true`） | architecture §4.0.3 判据② + §13 表（0.0.5 批K H2）：件级对拍可机器计数（只有腿一记未达标）/ 件面依赖分级执法（L0/L1 两级）/ 注入面永远有真值单点在门里，全 **fail-closed**、逐条点名后整步 FAIL |
| ⑨-d | `steps/9d.sh`（`cd rock3-tools/cli/rr3-codegen && cargo run --locked -q -- --check`） | 生成物一致性门（批N1 n1-8 建成，全案 §8 门 f；第十三批扩探针布局）：三份生成物同一判据——真值点 `rock3-contracts/{topics,face-expressions}.toml` → `rock3-tools/firmware/esp32-periph-base/src/topics_gen.rs`、`rock3-hardware/machines/axis/*.toml` → `axis_gen.rs`、`rock3-contracts/wire/envelope.schema.json` → `rock3-tools/probes/pi-periph-probe/envelope_gen.py`；重跑生成器 diff 为空，漂移即 FAIL 并点名重生成命令 |
| ⑨-w | 静态扫描（详见脚本 ⑨-w 段注释） | 依赖面禁令（基-35，0.0.5 增补轮六第 0.5 步建门，全 **fail-closed**、枚举打空即门禁失效）：① 逐单元 `rock3-modules/*/Cargo.toml` 必须直依 `rr-hal-api`——契约符号的依赖面在 Cargo 清单可证，不经 rr-hal re-export 隐性传递；② `rock3-modules/**` 全部 `.rs` 的 use 面（行注释先剥）`rr_hal::` 引用仅许**冻结白名单四类**（`backend::*` 装配选择函数／`sim` 承载／`provision_store` 第 8 能力面 trait 住实现 crate／`Rr3PcmStream` std 侧承载类型），白名单外（含 crate 根花括号多导 `rr_hal::{`——多导可把契约符号与白名单混进一行，扫描面不可分词）逐行点名即 FAIL；③ 板侧 `rock3-tools/firmware/esp32-periph-base/Cargo.toml` 禁实现 crate `rr-hal`/`rr-bus`/`rrd`（architecture §14 全量口径；`rock3-tools/sim/rr3-sim` 是 CI/无头开发承载工具，豁免）；④ 单元须直依 `rr-bus-api` 且不得列 `rr-bus`，use 面零 `rr_bus::`（白名单条目数对基线只降不升）；⑤ **依赖键 TOML 形态核**（批435）：`audit/cargo_deps.py` 按 TOML 语义收全 `dependencies/dev/build` 与 `target.*` 专属表的键名——`[dependencies.rr-hal]` 段形式、`dependencies.rr-hal = …` 点键不再旁路行匹配（负例实测曾判 PASS）。窄化两敞口（装配上移／`rr-bus` 契约面化）随收口行入 [status.md](../rock3-docs/docs-closed/status.md) 敞口表 |
| ⑨-n | 判据静态扫描（详见脚本 ⑨-n 段注释） | 注入路径唯一门 n 静态面执法位（n1-11，全案 §8 门 n / 施工图 Task 8 Step 2）：键名单自代码常量 `RR3_PIN_DERIVED_KEYS`（`rrd/src/profile.rs`）awk 导出——单真值点不抄第二份，键集扩缩自动跟随；扫面前件 fail-closed 四查（声明数非空 / 实解析数非零 / 两数判等 / profiles 份数非零，任一不成立即"门禁失效，不放行"）；逐 `rock3-profiles/*.toml` 扫 `[hardware]` 段（行注释先剥）出现物理键任一即逐行点名（file:line）后 FAIL——稳态＝物理键一律 `[pins]` 派生，`[hardware]` 只留非引脚键 `alsa_device`/`link_ifname`（批N3 件六 SPI 词形收口：`spi_device` 已进派生键集、扫面 8 键，敞口 18 行已结）；装载期判据实体与反例用例在 `rrd/src/profile.rs` 门 n 段（经步 ①b 进 CI） |
| ⑨-e | `steps/9e.sh`（`git grep --recurse-submodules`，批1009 起下钻嵌套叶） | 行程真值单点（门 g）：旧行程键/旧方向键/旧 tilt 区间与 DoA 手写 raw 角**全仓零命中**——档案（`rock3-docs` 历史账）是唯一真值；排除面是"历史账不改史"的文档与本文件自身（含字面量），扫面用 `git grep` 只用仓内追踪文件（`grep -r` 会在本地假红、CI 假绿） |
| ⑨-c | `cargo test --locked -p rrd --lib demand_budget`（`steps/9c.sh`） | 电流预算装载拒链（门 c）：校验 ⑨ per-instance 扩算与 `kind=power` 覆盖判据——预算单在装配期被拒的链要在用例面可证 |
| ⑨-r | `steps/9r.sh`（六模块生产码 `grep`） | 留痕不进被丢弃的流（门 r）：`rr3-{act,brain,connect,interact,power,sense}` 生产码 `println!`/`print!` 零命中——stdout 被 supervisor 接成 `Stdio::null()`，留痕按设计不可达；改走 `eprintln!`（stderr 落 `<socket>.log`/`<unit>.log`，批N4 件八定形） |
| ⑨-y | `steps/9y.sh`（`gy_windows` ＋ `gy_header`） | 跨平台可编面（门 y）：base 层 `x86_64-pc-windows-msvc` 红 crate 数按基线钉数（target 未装即 fail-closed，不把"没装目标"读成"零红"），另核 ESP 专用工程的协议头字段不漂 |

| ⑩ | `steps/10.sh`（读 contracts 快照与分母基线） | 面板覆盖率对账（门 d）：分子 = covers 申报 + applies 生效路径，分母 = 字段级五路并集；红账 0、分母下限 83，缩分母即红 |
| ⑪ | `python3 ci/audit/allow_ledger.py`（真值 `baseline/allow-ledger.txt`） | 豁免账（批699 立、批700 扩）：无条件 `#[allow(dead_code)]` 与 `#[allow(unused_imports)]` 逐项必须有理由与解除条件，判据是**逐文件逐 kind 条数相等**（只看总数会掩盖搬家）；账缺项 / 源码多出 / 条数不符任一即红，账打空即门禁失效。`cfg_attr(not(...), allow(...))` 是平台条件编译，不进账；内层 `#![allow(...)]` 计入 |
| ⑫ | `python3 ci/audit/metrics.py`（真值 `metrics-baseline.json`） | 质量度量门：重复率 ≤3%（**扫面含 `.rs`/`.py`/`.sh`**，批695：脚本面走同一张 W=10 窗口表、注释与引号内容折占位；**批984 起同文件互相重叠的滑窗（出现间距 < W）连成一条连续区，全部出现同属一条连续区的窗口不计重复**——断言表/路由表的行在引号折叠后同形、窗窗相叠，是数据表（去重终点）不是克隆；跨文件与同文件相离的重复仍全计；**批988 起绝对行数另钉棘轮 `dup_lines_max` 只降不升**——去伪后此数只含可去重重复，新克隆必须被看见，上调须评审）、CC 均值与单函数最大值按基线 `cc_mean_max`/`cc_max_fn` 棘轮（**生产面**口径，数值只读基线文件本文不复述）、生产函数 >80/>60/>50 行均 =0、生产 panic 落点 0（回涨时点名 file:line，批453）、>20B 生产函数名 0（**批971 起 `.py` 面同值同豁免接入**，独立基线 `py_long_names_max`；**批973 起 `.sh` 面接入**——script_lines 折注释/引号内容后行级匹配两种定义形态，行尾 `{` 锚让 awk 等内嵌单行函数放行，独立基线 `sh_long_names_max`；**批1028 起 sh 函数体量三档接入**——真解析器（函数头锚到行首 `}`，行数走原文行号差，与 Rust 面 `body.splitlines()` 同量纲；不走 significant——其纯标点行剔除会丢函数边界），独立基线 `sh_fn_over_max`/`sh_fn_over60_max`/`sh_fn_over50_max` 起钉实测值只降不升，数值只读基线文件本文不复述）、≥1000ms 长睡 0；CC/panic/体量与长睡是 Rust 口径；**Python 单列一档（批698）**：`.py` 全量按 `audit/metrics_py.py` 的同族判定点测 CC，基线 `py_cc_mean_max` / `py_cc_max_fn` 只降不升（数值只读 `metrics-baseline.json`，本文不复述——复述即漂移；批979 曾抓出本行复述 4.74/33 已漂移实况）、不与 Rust 的 2.5/8 合并；基线只降不升。**热点读口（批862）**：`--top-dup N` 在门禁结论后多印一段"重复在哪"（同一张窗口表按 `(文件, 文件)` 聚合，同文件内计 `A ↔ A`，相邻滑窗连续区＝表行不计），只读不改退出码——门禁只报总数时，每次整改都要另写临时脚本重扫。**全源面对账（批873）**：`--cc-all` 多印一行含测试面的 CC（数值以该行读数为准，本文不复述——复述即漂移），只读不进 ⑫——跨面目标（如"均值 ≤2.40"）必须先标口径，生产面与全源面的均值不是一回事 |
| ⑬ | `steps/13.sh`（git grep 含子模块下钻 + git status + 三条 audit） | 仓面卫生门：**全仓（含嵌套叶与基座叶，批1010 递归下钻）**追踪文件无本机绝对路径（规则正文/回执存档仅行内代码里的反例豁免 + 泄漏规则表词形本体，判据单点 `audit/path_scan.py` 剥围栏代码块与等长反引号配对，代码外出现即红，批447）、无构建目录、源码类新件必须入册、shell `$name` 后接非 ASCII 即红、提交信息与身份无本机标识、`.rs` 的 `include_str!/include_bytes!` 相对路径必须可解析（批430：搬层后路径落空是编译期才炸的错）、**脚本语法门**（批1110：`ci/platform/sh-syntax.sh` 按 `workspace_files` 枚举全部 .sh（含叶仓与嵌套叶）逐件 `bash -n`——CI 原先的 `git ls-files` 只是伞仓索引，叶脚本根本不在扫面里，写坏了只能等"跑到它"才炸） |
| ⑭ | `steps/14.sh` | 装载门体量基线门（裁-13/基-38）：装配单锚函数的块行数、`read_to_string` 样板数、rr-registry 同形函数数按 `gate-size-baseline.txt` 只降不升；锚函数缺失、基线形状坏、同形函数扫面打空或计数为 0 即红（fail-closed） |
| ⑮ | `python3 ci/audit/lockio_audit.py`（先 `--self-test`） | 锁内 I/O 门：`lock·log` 同行 / 条件位临时 guard 延寿到块体 / 直调会写待落盘日志的 registry 方法（单行与跨行方法链同禁）；扫面打空即门禁失效；gate `scripts` 同源执法 |
| ⑯ | `steps/16.sh` | 源文件行数门：每个 `.rs/.py/.sh` <500 行（铁律，2026-11-22 收紧）；按 `gate-lines-baseline.txt` 只降不升；2026-12-10 补 400 管理档（`warn_400`，方案 P0「无新增 400+ 行文件」——存量已清零，数值只读 `gate-lines-baseline.txt`，本文不复述：批1112 修掉原"存量 33"的漂移复述） |
| ⑰ | `steps/17.sh`（`python3 ci/audit/release_sets.py`，自检在 gate `scripts`） | 发布/部署面清单对拍：仓内真值（`rock3-modules/rr3-*/module.toml`）/ 发布策略（`PUBLISH_MODULES` + publish.yml 构建循环）/ 镜像（stage-image 两处装机 + image-smoke 起齐与阈值）/ 板侧派生（pack-bundle、pack-arm64 走 `runtime-members` 且留 brain 例外）必须同一集合；缺/多逐项点名 |
| ⑱ | `python3 ci/audit/two_track.py --self-test` ＋ `--root .`（`steps/18.sh`） | 两轨启动参数对表（批498）：出厂轨 S99rrd（`post-build.sh` heredoc）与发行版轨 `rrd.service` 的 `--socket/--contracts/--profile` 三参数、`RR3_REBOOT_OK=1`、`amixer -c Device sset PCM 100%` 必须同源——批469–476 的对表是一次性人工动作，只改一边此前不会红（buildroot 断言只核 S99rrd 自身接线串）；自检两例随步执行 |
| ⑲ | `python3 ci/audit/workflows_audit.py --self-test` ＋ 结构审计（批646）；`python3 ci/audit/wiring_audit.py --self-test` ＋ 接线审计（批858）；探针与名字面自检（批863/1054/1056） | 流水线结构审计本地入口：与 gate `scripts` 两步逐字同源（同一脚本，不抄规则）——并发组 / job 超时 / action 版本矩阵 / 权限与失败显形 / 五芯片矩阵腿 / 发布面完整性 / 制品托管 / 入口与命令钉住；此前只在 CI 跑，本地改 workflow 会"本地绿、推送后红"；python3 缺位按 SKIP 明说（同 ⑮）。**接线审计**（批858）：从入口（`check.sh` / `workflows`）做引用可达闭包，`ci/{audit,lib,steps,platform,leaves}` 下任一判据脚本不可达即红——"没人跑"的判据与"被判据删掉"在门禁输出里长得一样，只有可达性判据能把它们分开（批857 的孤儿 `arm64-cross-check.sh` 即此形状）；豁免表只收通配/矩阵拼名两类静态盲区，空理由与过期豁免同红；**叶名册 ↔ 叶门禁**：`.gitmodules` 每个子模块必须有 `ci/leaves/<名>.sh`——聚合器按 `*.sh` 通配执行，漏配一个门禁等于那个仓的独立判据静默不跑。**探针判据自检**（批863/1054）：`probe_common.py`（帧/段/PCM 合成流）与 `doa_probe_selftest.py`（judge 映射/验收输出快照/计分表）——板上才跑的探针面，其在门禁可验的判据部分接周期执法（批916 拆件丢 import 的实证教训）。**Python 未定义名字**（批1056 `py_undef.py`）：作用域感知解析（闭包链/顶层分支赋值/推导式/Lambda 参数/星号导入源），拆件丢依赖即红——同批实证 probe_tty 缺 struct、doa_probe 缺 parse_errors 两个真阳性。**门步清单 ↔ 文档双向对表**（批1101，`gate_steps_audit.py`）：`ci/baseline/gate_steps.txt` 的每个门步必须在本文出现（门在跑、表没写），本文表格行首的门号必须真在清单里（表在跑、门没有）——首跑即点名 9 个从未登记的门步（①c/①d/②c/④b/⑥b/⑨-e/⑨-c/⑨-r/⑨-y），补行后转绿 |
| ⑳ | `bash ci/platform/supply-audit.sh`（非 strict；无 cargo-deny 时脚本自带 SKIP 明说） | 供应链审计本地入口（批780）：许可证 / RustSec 公告 / 来源白名单 / 通配依赖，策略真值 `.cargo/deny.toml`，全部工程根逐项审计；CI `supply` 作业仍 `--strict` 执法（工具缺位判红，禁止 SKIP 冒充通过）。动机实证：2026-12-07 RUSTSEC-2026-0649 首拍红而本地门全绿（批778 修） |

## 机制取证台账（2026-11-30 批441）

自检夹具绿与"真实执法入口会红"是两件事：本表只登记**在真实路径上做过负例或
自检且当场红**的机制（逐条细节与还原方式见
[conventions-receipts](../rock3-docs/docs-closed/process/conventions-receipts.md)）。新增机制或
改判据须同批补一行，否则"门在跑"与"门会红"之间的账又会分开。

| 机制 | 判据位置 | 负例证据 |
|---|---|---|
| ⑨-w 依赖面 | `steps/9w.sh` ＋ `audit/cargo_deps.py` | 批435：板侧 `[dependencies.rr-hal]` 段、单元 `[dependencies.rr-bus]` 段均 exit 1；批464：解析自检四例接入 gate `scripts` |
| ⑩ 门 d 面板覆盖 | `steps/10.sh` | 批436：covers 注入 `ops/not_a_field` → 越界 1 笔、fail=1 |
| ⑪ 死码豁免账 | `audit/allow_ledger.py` | 批699 立门：账实 12 处/5 文件一致即 PASS；自检五例（账实一致 / 源码多出 / 账本多余 / 行形坏 / `cfg_attr` 不进账），实跑曾抓出内层 `#![allow(dead_code)]` 漏计一例；批974：管账口径扩 todo 后首例真执法——stub_scan.py 的判据词形 4 处入账（此前 13 拍实红被 runner 吞红，见 lib/ 行注）；批991：⑪ 扫描口径把判据词形本体件排除（stub_scan.py，与 allow_ledger 自身排除同构），该账同步删除，账面数值只读 `baseline/allow-ledger.txt` 不复述 |
| ⑭ 装载门体量 | `steps/14.sh` | 批436：锚函数注入读表行 20>19、失锚、扫面打空/计数为 0 均红（后两例同批修） |
| ⑮ 锁内 I/O | `audit/lockio_audit.py` | 批436：R1 临时件与 R3 跨行链（修前曾 PASS）均红；自检四负例 |
| ⑯ 源文件行数 | `steps/16.sh` | 批439：`git add -N` 造 500 行件 → 硬线 1>0 并点名文件；批872：400 管理档负例（临时把 `warn_400` 调 10 → `400 档新增` 逐件点名、fail=1），还原后 33=33 转绿 |
| ⑬ 仓面卫生 | `steps/13.sh` ＋ `audit/path_scan.py` ＋ `audit/commit_msg_audit.py` | 批439：`rock3-docs/status.md` 写入本机路径 → `rock3-docs/status.md:264` 点名；批447：回执里裸路径行号点名、跨行行内代码反例放行、剥除语义自检五例；批430 include 路径负例；批1116：展开截断门枚举从伞仓索引（110 件）换 `workspace_files`（130 件），叶仓 `audio-rec.sh` 注入 `$x（` 即点名（旧口径不在扫面）；批1117：构建目录门同批归一，叶仓 `git add -f target/probe.txt` → `rock3-tools/target/probe.txt` 点名；批1118：未入册源码门与提交面卫生扩到全部工作树——叶仓未追踪 `probe_untracked.rs`、叶仓含本机路径的空提交分别点名（前者旧口径整条 PASS），扩面捞出 3 条叙述型历史提交按历史入账；批1119：仓库清单收成 `workspace_files.py --repos` 单点 |
| ⑰ 发布/部署面 | `audit/release_sets.py` | 批437：临时根删装机循环 `power` → 行 50 点名；自检 13 负例 |
| 三远端一致性 | `ci-status.sh` 的 `rr3_remote_sync` | 自检两例（本地 bare 仓同哈希放行 / 一远落后点名）；真跑 `REMOTE 三远端同哈希：origin=… github=… gitcode=…`（批568）；批870 同面补**叶钉可达**（`rr3_leaf_pins`）：伞仓钉的 gitlink 必须已在叶仓远端分支历史里——叶仓漏推时递归检出会在六条流水线上同时红，而伞仓三远端一致看不出来；判据只读本地跟踪引用（不触网），三态 ok/ahead/unknown，自检四例（未推点名 / 未推文案给补法 / 已推放行 / 无跟踪引用按未定）；批882 扩到**嵌套叶**（一级叶自带 `.gitmodules` 时再列一层，名字带父前缀如 `rock3-modules/rr3-act`；父叶未检出时子叶不计数，不冒充已核），自检再补三例（嵌套未推点名 / 已推放行 / 无跟踪引用按未定）；真跑 `SUB  叶钉 16/16 已推（伞仓与嵌套叶的 gitlink 都在叶远端分支历史里）`，伞仓头已推且任一级叶钉未推时把结论提到未定；批944：**MIRROR 镜像钉**（`rr3_mirror_pins`/`rr3_mirror_note`）：逐叶 ls-remote atomgit 主仓头 ↔ github 镜像头同哈希（git 协议不耗 REST 限额），三态 ok/stale/unknown（stale 提未定并把补法写进文案），自检四例（取数层 mock），真跑 `MIRROR  镜像钉 7/7 已同步`；批956：范围口径显式化——嵌套叶七件（rock3-modules 下 rr3-*）经用户裁定保持仅 atomgit（CI 检出走 atomgit 匿名 HTTPS 已验证），`rr3_mirror_pins` 头注明只对顶层七叶核对、嵌套 `.gitmodules` 有意不入 |
| 流水线结构 | `audit/workflows_audit.py` | 批437：临时根削 `scripts` 超时 → job 级点名；批490：真仓删 buildroot 的 `scope` job 并把 `image` 的 `needs` 摘掉 → `缺 job scope（覆盖契约被削，改表须同批评审）` 独立命中（needs 悬空检查在摘 needs 后失效，这正是补钉的理由）；批491：scripts job 的 19 条逐件自检全部入册，真仓删 `ci-status.sh --self-test` 一行 → `job scripts 缺判据入口 ci/ci-status.sh（门禁空转）`；批492：buildroot 三条 job 的判据入口入册（scope 双命令 / image 的 `buildroot-image-check.sh` / release 的 `release-tag.sh`＋`oras push`＋`release-verify.sh`），真仓把 image 的判据命令换成 `echo` → `job image 缺判据入口 bash ci/platform/buildroot-image-check.sh（镜像面覆盖静默消失）`；批493：宿主/自治/对拍四腿（host-macos / host-windows / autonomy-face / ipct003）判据入口入册，**并修遍历面根因**（`JOB_STEPS` 原只随 `CHIP_MATRIX` 遍历，新表项永不被检查），真仓把 `autonomy-face` 换 `echo` → 点名一条，其余三腿不误报；恢复后 rc=0；条数以 `--self-test` 输出为准；批538：矩阵腿补钉目标 ISA 单测步骤（`cross-tests.sh` 与 `matrix.mode != 'native'`），自检正反两例（删步骤被抓 / 在场不误报）；批539：矩阵腿其余五条判据步骤（golden 对拍 / 包契约 / 装机负例 / 执行冒烟 / 产物上传）逐条入锚，自检改为"完整腿零误报 + 逐针移除必点名"（针表 import 自规则核，扩表自动纳入）；批540：锚只认活行——被 `#` 注释掉的步骤不算在场（自检两例：注释 step 仍点名、注释 paths-ignore 仍点名）；批541：活行口径下沉 `workflow_common.live_needle` 并覆盖发布面（build / riscv / merge / firmware / release-verify / distro / buildroot 入口 / 匿名回读），自检一例（注释出包步骤仍点名）；批574：**ESP 工具链消费者镜像钉版**入锚（引用 `./.github/actions/esp-toolchain` 的 job 必须 `runs-on: ubuntu-24.04`），真仓把 integration `matrix` 改回 `ubuntu-latest` → `job matrix 用 esp-toolchain 但 runs-on: ubuntu-latest（须钉 ubuntu-24.04…）`、rc=1，恢复后 rc=0；自检四例（钉版零误报 / 漂移 / 缺 runs-on / 注释掉的消费不算）；批942：GATE_STEPS 对称补课（scope/boot-check/boot-verify/actionlint 四条漏册补登记），真仓临时删 boot-verify 步 → `缺判据入口 …（门禁空转）` 当场点名，恢复即绿；批945：**双向对表反向防漏**——scripts 里 `--self-test` 步 token 未入 GATE_STEPS 即点名（夹具 bad6b：已登记的放行、未登记的 fake-selftest 点名），执法现状 21 token 全在册零漏；批947：反向防漏推广平台/集成腿（活行 bash 调用 token 未入步表即点名，ghost 夹具两负例）+ 实缺补登记（integration `matrix.sh` 步级、cross 腿 `pack-bundle.sh` 生产端）；批949：发布面反向对表收官（firmware `fw-set.sh`/`image-esp32.sh`、publish 五腿 `release-tag.sh` 版本同源、distro/buildroot 的 `cross-artifacts.sh`、buildroot release 的 `ota-bundle.sh` 五处入册），自检 72→77 例含五新负例；批1080：**文档作业表对表**——每个 `.github/workflows/*.yml` 必须在 `process/ci-workflows.md` 的作业表里有自己一行（只认表格行形态），真仓实测 `audit.yml` 整行缺失被抓（同型缺口批489 已有先例），补行后转绿；文档未检出（CI 略过闭源叶）时 CLI 打 `SKIP` 明说，自检 77→81 例含"缺行被抓 / 补行不误报"两例；批1085：**芯片表覆盖账**——`rock3-hardware/soc/*.toml` 每张平台表须在 `ci/baseline/soc-coverage.txt` 登记覆盖腿或豁免理由，真仓首跑即抓"缺账"（fail-closed：账先于判据不存在），五表五账（Pi 行显式豁免），自检 81→83 例；批1086：**行形收紧**——自由文本改成 `jobs: <job 名列表>` / `exempt: <理由>`，每条腿逐名在真流水线 job 里验在场（腿删/改名即红），真注入实证（副本里把 `esp32-classic-aux` 改名 → `ci/baseline/soc-coverage.txt:12 覆盖腿 esp32-classic-aux 在流水线里不存在（job 已删或改名，台账过期）`），自检 83→85 例（腿名不存在 / 豁免留白两例）；批1087：**收口自由文本豁免**——`exempt:` 只认"理由非空"，写了不存在的钻取也照过（真实事故：Pi 行写"gate ①b 的 pi4b / pi4b-host / pi4b-solo drills"，`ci/` 下无此物），故行形收成唯一一种 `jobs:`，豁免必须指名"谁在验"（Pi 改指 `conventions`——①b 全量测试里 rrd 装载期用例走真仓平台册 `surgery_pins.rs::pi_adc_set_rej`）；注入实证旧豁免行被判非法、自检 85 例仍全 PASS；批1088：**收口"通用面冒充芯片覆盖"**——`SOC_GENERIC` 清单（host-*/autonomy-face/ipct003/sim-*/buildroot-assembly/matrix/install-smoke/distro-smoke/ota-sign）里的作业真跑但不验芯片，写进芯片行即红（事故：autonomy-face/sim-chain/buildroot-assembly 曾被记到 esp32/rk3566 名下），注入实证三条全被抓、自检 85→86 例；批1091：**文档作业表反向对表**——表里每一行的 `*.yml` 必须真有对应文件（单向门抓不到"workflow 删了文档行还在"），真仓注入 `zz-gone.yml` 行 → `process/ci-workflows.md:491 行 ... 不存在（过期行）`、rc=1，删掉即绿；自检 86→87 例；批1095：**子模块检出必须走重试动作**——`submodules: recursive` 一次 136s 超时就把 14 min 的 ESP 腿判死（2026-12-16 实证），判据拒该项并指路 `./.github/actions/submodules`；全仓 36 站已推平、注入回收即红，自检 87→88 例；批1097：**纯文档跳过的 gitlink 行**——文档住 `rock3-docs` 叶仓后，伞仓只看得见 `rock3-docs` 这一行 gitlink，`rock3-docs/**` 匹配不到它（2026-12-16 实证：计划册落册头跑了五线、白等 19 分钟芯片腿），判据要求 `paths-ignore` 同时含裸 `"rock3-docs"`，注入回收即红；自检 88→89 例；批1099：**路径滤器活性**——`paths`/`paths-ignore` 每项须命中追踪文件或子仓 gitlink（块列表与行内流式两种写法都认），零命中点名"死滤器"（拆叶仓会让旧路径滤器静默失效：该跑不跑=假绿、纯文档白跑）；首版只认块列表，失效注入实测审计全场空转，补流式解析后自检 89→95 例；批1100：**触达判据单点**——`rr3_touch_wf` 的私有解析（只认 4 空格块列表）退场，改调 `workflow_policy.py --touch`（push/pull_request 各取各的 `paths`，0=触达/不可判、1=不触达），判据件按 `ci_dir` 定位（`wf_judge`），自检 95→96 例；批1102：**publish 也跳过纯文档**——`DOC_SKIP` 策略表（文件 → 触发面）收编 publish 的 push 面（tag 面不评估 `paths`，发版面不受影响），纯文档推送从"gate+publish"降到只剩 gate；自检 96→98 例；批1106：**gate 反向——不得路径过滤**（`gate_full_problems`）：`paths`/`paths-ignore` 一出现即红，理由与跳过面相反（纯文档推送被 gate 跳过 = 文档门 ⑤ 与规约门静默失守），真仓注入点名、还原即绿；自检 98→100 例；批1107：**路径白名单须含自身**（`self_path_problems`）——带 `push.paths` 的流水线漏列自己的 yml 时"改了定义没人跑"，真仓注入删掉 audit.yml 自身行即点名；自检 100→102 例；批1108：**子模块检出补 `--force`**——首次尝试断网会留下"gitdir 在、HEAD 对、工作树没检完"的半截子模块，重试按 HEAD 判"已就绪"以 0 退出却不补文件（2026-12-16 gate scripts 腿实测：`sh: cannot open rock3-base/.../rrd-supervise.sh`，注解只有一条"第 1/3 次失败"）；本地复现确认无 force 不恢复、有 force 恢复；批1109：**每条流水线必须可手动 dispatch**（`dispatch_problems`）——`ci-status` 的取消恢复面与人工补拍都指向 workflow_dispatch，删掉不会有门变红（注入删 coverage 的 dispatch 即点名）；自检 102→104 例，同时把本审计的 PASS 汇总行与 ⑲ 步标题补齐到真实判据面；批1115：**缓存入口收成复合动作** `./.github/actions/rust-cache`——workflow 直接引用 `Swatinem/rust-cache` 即红（21 处各抄一份参数 = 漏一处没有门变红，批1114 实测 12 处全漏），参数判据改认动作输入 `workspaces`/`all-crates`，自检 104→108 例（注入"回退直接引用"与"删 workspaces"两例均点名）；批1119：`workspace_files.py --repos` 成为逐仓判据的唯一仓库清单来源；批1120：子模块检出加 `--jobs 8`（ESP 三腿检出 6.07/6.50/8.57 → 0.48/0.28/0.42 min），`policy_problems` 仍禁止 `submodules: recursive` 直写；批1126：**正式制品面进巡检**——`audit/image_tags.py` 回读 ghcr 的版本 tag 与三架构（包名候选 `rock3`/`rockrobot3` 兜住"仓改名后包不迁移"），三分支 在位/缺失/未定 由 `ci-status` 的 `IMAGE` 行渲染（正常巡检与 `--head` 取证面都打，只诊断不改 rc）；批1128：tag 口径改**候选列表**（`rockrobot3-ota` 历史 tag 无 `v`、现行 `buildroot.yml` 推 `v${VER}`，只认一种会造假红），命中输出带 `pkg:tag`；批1134/1136：**自检面反向对表** `cert_cover_problems`——`ci/audit/*.py` 里真实现了 `--self-test` 的件必须被 CI/门禁按名跑，否则入 `ci/baseline/selftest-cover.txt` 写清"谁在替它跑"（过期豁免与理由留白也红）；实测一次抓到 5 件只在本地跑过（py_undef / image_tags / ci_dur / openitems_render / status_view），已全部补进 scripts job，自检 109→110 例；批1138：判据矩阵自查（同面变异对表命中集合，确认 gate 全量 × 白名单含自身这类互补判据确实并行执法、无互相遮蔽）；批1139：**esp32 六条可部署件入锚**（`esp32s3-solo-firmware-release` / `-solo-firmware` / `esp32-classic-solo-firmware` / `-nohttp-firmware` / `-merged-image` / `esp32s3-merged-image`）——此前删掉"整片烧录镜像"上传步 job 仍绿而产线直烧件静默消失，注入即点名；批1143：**产物面缺件策略从文本派生**（`workflow_policy.upload_problems`）——逐名入锚只护已登记的名字，新加的腿照抄 `- uses: actions/upload-artifact` 而不写缺件策略时 action 缺省 `warn`，没产出也绿、发布件静默消失；判据改为"出现 upload 步就必须显式 `if-no-files-found: error`（`ignore` 仅限 `if: failure()` 的诊断上传）+ download 点名的产物须有同文件生产端"，注入两例（删缺件策略 → 点名 `coverage-summary`；生产端产物改名 → 点名消费断链）均 rc=1，还原即绿，自检 110→115 例；批1192：**外部下载面必须自带重试**——workflow 里每个 `curl` 都要带 `--retry`（判据先拼续行，`--retry` 写在下一行也认），裸 curl 即点名并给出补法（形态：批1189 的 actionlint 下载一次 CDN 抖动把整条 gate 记红）；注入实证 `.github/workflows/platforms.yml:457` 当场点名、还原即绿，自检三例（裸 curl 点名 / 续行里带重试零误报 / 合规写法不改变其它策略面判据）；批1197：**包管理面同族**——workflow 里裸调 `apt-get update/install` 即点名（机制单点在 `./.github/actions/apt-retry`：3 次有界重试 + 索引自愈 + 末轮归因注解；注释行不算执行面），真仓 buildroot 的 brain 加载自证里那处"缺了才内联装 qemu-user-static"改为动作步 + 在场断言，自检两例（裸调点名 / 走动作零误报）|
| 镜像面清单同源 | `audit/image_scope.py`（经 workflows_audit 调用） | 批480：临时删 `buildroot.yml` 的 `rock3-tools/deploy/ota-bundle.sh` paths 项 → `镜像面清单失配：…paths 有 …scope 未覆盖`；反向删 scope 分支 → `…的镜像面有 …paths 未列`；批481：paths 与 scope 同时删该项、只留 job 引用 → `…job 引用 rock3-tools/deploy/ota-bundle.sh，paths 未列`；三向注入均精确点名，恢复后 rc=0；批557：`buildroot-scope.sh` 移出触发面后经 `REF_EXEMPT`（带理由）放行、真仓审计 PASS，批555 漏 marker 的 scope 真红（gate 点名）为负例实证 |
| 两轨启动参数 | `audit/two_track.py`（check.sh ⑱） | 批498：真仓把 `rrd.service` 的 profile 改 `default.toml` → `--profile unit=…default.toml 出厂=…distro.toml`；出厂侧 amixer 电平改 90% → `缺 amixer 预置（amixer -c Device sset PCM 100%）`；两向注入精确点名，恢复后 rc=0。批506 补盲区：板级 drop-in（`boards/*/etc/systemd/system/rrd.service.d/*.conf`）重定义 `ExecStart`/`ExecStartPre`/`ExecStartPost` 时 unit 文本不变、对表会照旧判绿——现逐条点名 `文件:行`；真仓注入 `ExecStart=` 到 `pi4b-solo.conf` → rc=1 并精确点名，恢复后 rc=0。批507 再补"同源但都错"：`--profile` 的装机名必须在仓内有 `rock3-profiles/<名>`——两侧同时改成 `distro-bogus.toml` 时旧判据会绿，现在 rc=1 点名"仓内不存在"；自检共四例 |
| 生产面整读点（⑨-aa，批823/824/827/828/829/831） | `audit/read_face.py`（`check.sh` ⑨-aa） | 自检四例（`read_to_string` 命中 / 整文件 `read` 命中 / `cfg(test)` 块放行 / 注释放行）；真仓往 `rrd/src/axis.rs` 生产段注入 `std::fs::read_to_string` → `rock3-base/runtime/services/rrd/src/axis.rs:41` 点名、rc=1；批827 扩 `rock3-base/ota`、批828 扩 `rock3-tools/cli/rr3-ctl`、批829 扩板侧 `rock3-tools/firmware/pi-periph-base`、批831 扩 `rock3-tools/cli/rr3-pack`，生产源零命中 rc=0（份数以实跑为准） |
| 生产面桩标记（⑨-ab，批960） | `audit/stub_scan.py`（`check.sh` ⑨-ab） | 严禁桩实现的静态面：生产源禁语言级桩原语 `todo!(` / `unimplemented!(`（FIXME 等注释约定由 ⑪ 待办账执法——批965 订正批960 首版"不在门"的错读）。自检五例（两宏命中 / 注释放行 / 字符串放行 / `cfg(test)` 块放行）；真跑全扫面生产源零命中 rc=0（份数只读判据输出——文件增删即静默失真，批994 去复述）；扫描面/归一化与 metrics 同源（同批注册，批959 第四查纪律） |
| 门禁步骤清单 | `audit/gate_steps_audit.py` | 批437：清单追加 `⑳ zz` → 第 32 步缺失 |
| 配置键读者面（⑨-ac，批1089） | `audit/cfg_readers.py`（`check.sh` ⑨-ac） | 配置键无读者 = **声明未生效**：`rock3-modules/*/config.toml` 的每个键要么被生产源按名取用（字面量读者），要么被装配槽 `src_key` 点中。真实缺陷：`rr3-brain` 的 `[rr3-brain] log_level` 自 0.0.5 起无读者（同批 rr3-power 同名键已删，brain 漏行）——本批删键 + 立门。读者面与 ⑨-ab 同源：测试路径/`#[cfg(test)]` 块裁除（夹具提到键名不算读者）。自检四例（生产读者放行 / 仅夹具读者必红 / 装配槽引用放行 / 行号与点路径点名）；失效注入实证：把 `log_level` 写回配置 → `rock3-modules/rr3-brain/config.toml:10 key=rr3-brain.log_level`、rc=1，删掉即 rc=0 |
| 文件头规范（⑨-ad，批1090） | `audit/file_head.py`（`check.sh` ⑨-ad） | Linux 社区规范的最小可执行面：`.rs/.py/.sh` 头部 5 行内须有 `SPDX-License-Identifier`、12 行内须有**用途说明**（`//` `#` `//!` 或 Python 模块文档串；SPDX 行与 shebang 不算——shebang 只说怎么跑，不说干什么）。此前只是人工约定：实测 1019 个源文件都有 SPDX、只有一个缺用途说明（`rr-ota/src/sign/tests.rs`，本批补头）。扫面走 `workspace_files`（伞仓 + 已拆叶子 + 嵌套叶子追踪面），未入册文件由 ⑬ 另判。自检七例（规范头放行 / 缺 SPDX 必红 / 缺用途必红 / py 文档串放行 / 仅 shebang 不算 / sh 规范头放行 / sh 仅 SPDX 必红，批1092 补 sh 两面）；失效注入实证：删掉已入册件 `cfg_readers.py` 的 SPDX 行 → `ci/audit/cfg_readers.py（头部 5 行内缺 SPDX-License-Identifier）`、rc=1，还原即 rc=0 |
| 面板应答构造单点（⑨-af，S49-373） | `audit/panel_reply.py`（`check.sh` ⑨-af） | 判据：`rock3-modules/rr3-interact/src/adapters/panel/` 生产面禁新增 `Rr3PanelReply::json/err` 裸构造（`exec.rs` 语义构造器单点豁免，测试面/注释裁除）；存量 27 处已于 S49-374 全部改走语义构造器、基线清零（`ci/baseline/panel-reply-baseline.txt` 仅保留注释），此后任何裸构造出现即红；自检 11 例（裸 json/err 命中、结构体字面量绕过命中、exec.rs 豁免、cfg(test)/注释/域外放行、回弹红、持平放行、收紧提示） |
| 机型对表（⑨-ae，批1093） | `audit/machine_map.py`（`check.sh` ⑨-ae） | "跨芯片平台快速部署"的数据面：`rock3-hardware/index.toml` 的 `[[machine]]` 机名 ↔ `rock3-profiles/**/<名>.toml` 装配单 ↔ 装配单 stem 与自身 `machine` 字段，三向任一不齐即红——**机器无装配单 = 这块板装不起来**，装配单指向未登记机名 = 在说一台不存在的板，stem≠machine = 装载按 stem 定位必读错档。跨仓（hardware ↔ profiles）这一层此前无人判：两叶判据各自只守本仓内部引用。真仓实测 10 机 ↔ 10 单三向一致（出生即绿）；自检四例（一致放行 / 机无单 / 指向未登记机 / stem 不一致）；失效注入实证：把 `products/esp32s3-mini.toml` 移走 → `⑨-ae 机型/装配单对表 esp32s3-mini（机型无装配单（这块板装不起来…））`，还原即绿。**批1105 补 index 外键族**：`[[board]]` 的 `soc`（且 `[[soc]]` 的 `file` 必须在位）、`[[machine]]` 的 `board`/`harness` 三向外键任一悬空即红——外键是装载面取板/接线档事实的入口，悬空时 rrd 读不到档，症状是"这块板起不来"而四门全绿；真仓 5 芯片 ↔ 5 板 ↔ 10 机逐项可解析（出生即绿），自检四→七例，注入实证把板 `rk3566-zero3` 的 `soc` 改成 `rk3566x` → `板 rk3566-zero3（soc=rk3566x 未在 [[soc]] 登记（这块板没有芯片事实表））`、还原即绿。**批1185 补部署链反向核**（`ci/leaves/rock3-hardware.sh`）：上面全是"引用方指得着吗"（正向），反向那半边此前无人判——`[[soc]]` 无任何 `[[board]]` 引用即红（芯片表在册、流水线也在验，却没有一块可部署的板），`[[board]]` 无任何 `[[machine]]` 引用即红（板在册却无装配单可定位）；两条注入各自点名、还原即绿，真仓五芯片五板十机出生即绿 |
| 判据脚本接线 | `audit/wiring_audit.py`（check.sh ⑲） | 批858 立门：自检五例（接线完整零误报 / 孤儿点名 / 空理由豁免 / 过期豁免 / 入口缺失）；真仓塞 `ci/platform/zz-orphan-probe.sh` → `判据脚本不可达 ci/platform/zz-orphan-probe.sh`、rc=1，删掉即 rc=0；生产面无孤儿（两条豁免 = 通配执行 `docs-rock.sh`、矩阵拼名 `esp32s3-periph-base-check.sh`，均带理由且反查"已过期"即红）。批859 扩叶名册判据：自检七例（新增"子模块缺门禁点名 / 补齐后转绿"）；真仓临时移走 `ci/leaves/rock3-profiles.sh` → `叶门禁缺失 ci/leaves/rock3-profiles.sh`、rc=1，还原即 rc=0；批1081 扩**判据件名册**判据：`ci/lib/*.sh|*.py` 每件须在 `ci/README.md` 按名登记，真仓首跑即点名十件漏登（`case_ring.py` / `leaf_*.py` 四件 / `release-verify.manifest.sh` 等，全是拆件产物），补册后转绿；自检七→九例（"名册漏项点名 / 补齐后不再点名"）；批1082 名册判据扩到 `ci/audit/*.py`（六件漏登：`ci_dur.py` / `coverage_gate.py` / `esp_times.py` / `openitems_render.py` / `windows_scope.py` / `workspace_files.py`），并认 `前缀*.py` 归族登记（`metrics*.py` 一族不再逐件登记），自检 9→11 例（审计件漏项 / 归族放行）；批1085 补**芯片表覆盖账**：`rock3-hardware/soc/*.toml` 每张平台表须在 `ci/baseline/soc-coverage.txt` 登记覆盖腿或豁免理由（理由空/指向不存在的表都红），真仓首跑即抓"缺账"、建账后转绿，自检 11→13 例（缺行点名 / 补行不误报） |
| 漂红巡检 | `ci-status.sh` ＋ `lib/ci_verdict.py` | 批440：真红 run `46409385131` 点名 2 个 job 与失败步骤；批466：真取消作业（run `46479246006` 的 `host-macos`，runner 未获取）点名并标因；批471：真取消 run `46507810837` 分类 rc=2（仅取消作业计未定、打印"覆盖未发生"）；批479：真实 platforms run 逐腿配名打印 `CHIPS  五芯片具名腿 5/5`（缺腿夹具自检 rc=2）；批484：真实巡检打印 `RATE  剩余 12/60（匿名）`，自检两例（头缺失明说未知）；批486：真实巡检打印 `SLOW  最慢腿 esp32-gates / ESP32（classic）  19.1 min`（取数同 jobs 响应），自检两例（取最长/在跑不参与）；批694：真实巡检打印 `CACHE  9.76/10 GB（esp 8.64 / rust 0.79 / apt 0.31 / docker 0.03）最旧未访问 3 天：…`，越 90% 追加一行告警，判据住 `lib/ci_cache.py`（自检四例：分族/告警线/坏时间戳/空表），条数以输出为准；批805：真实 outage 期间打印 `OUTAGE  GitHub Actions: major_outage（外部故障；缺 run 按未定计，不是覆盖缺口）`，自检三例（operational/outage/坏档）；批860：补 85% 管理目标档（自检三例：86% 出"该清了" / 不冒充 90% 的"静默驱逐" / 84% 静默）；批1098：**纯文档推送不再报"覆盖未定"**——文档住 `rock3-docs` 叶仓后伞仓只多一行 gitlink，`rr3_only_docs` 补认裸 `rock3-docs`（三条带过滤的每拍腿缺席合法），`chip_note` 对这一形态打 `CHIPS 纯文档推送（platforms/publish 按 paths-ignore 跳过；按缺口记，不是缺腿）` 并放行；抽 `chip_doc_skip` 守住 ⑫ 的 ≤50 行（chip_note 曾到 56 行被当场抓红）；实证：落册头 `c899531` 由 rc=2 转 **rc=0** 且只跑 gate/publish |
| 红拍取证（批661） | `ci-status.sh --head <sha>` | 按 `head_sha` 直查历史头 runs（滑出分支 20 条窗口后仍可审计；跳过周程/远端面，只回答该头结论 + 红作业 + 注解原文）。实证 `bc5df39` 的 gate release 红：`RED-HINT` 逐字复现手工四步（失败用例 + `conn.rs:214:10`），rc=1；绿头 `b552941` rc=0、默认模式不变。同批根因修复：`fetch_json_soft` 旧实现只认含 `jobs` 数组的对象，annotations 端点裸数组被误报 `json`——`RED-HINT` 对真实 API 从未成功（自检把取数层 mock 掉）；现按端点声明形状（`jobs`/`array`）走 `rr3_json_shape` 单点，自检补四断言。批664 结构收口：取证面收成 `rr3_audit_exit` 入口早退（正常流程零门，新增补取块结构上进不了取证面），判决/渲染共用 `rr3_verdict_report`；窗口验形抽 `rr3_window_ok` 并补两例自检（条数以 `--self-test` 输出为准） |
| 周程结论 | `lib/ci_sched.py` ＋ `ci-status.sh` 的 `rr3_aux_merge`（批571 起与发布面共用） | 批570：自检十例（真红/未收口/取消/失活且红时红优先）＋合流六例；真跑五条周程打印 `结论 success` 且 rc 不变——此前同一份响应只读 `created_at`，红 run 出窗口后无人判 |
| 发布面结论 | `lib/ci_release.py` ＋ `rr3_aux_merge` | 批571：自检六例（绿/真红/取消/未收口/无 run/形状坏）＋CLI 两例；真跑打印 `REL  发布面 publish 最近 run（workflow_dispatch @ dev/hubs-01）：结论 success`——此前标签构建红无判据消费 |
| 卡点 | `lib/ci_busy.py` ＋ `ci_status_notes.sh` 的 `stuck_note` | 批572：自检六例（阈值/排序/在跑步骤/全排队/已收口/错误体）＋壳面四例（时长/跳过 platforms/渲染两态）；真跑 `RUNNING` 行带 `已运行 Nm`，超过 20 分钟的非 platforms 腿打印 `STUCK … job … 步骤 …`——此前只有 platforms 有 `SLOW` |
| 质量度量 | `audit/metrics.py` | 批426：60 行长函数与新增 unwrap 当场红；批962：main 顶层 catch OSError（git 并发锁瞬态）打清晰 FAIL 行（此前裸 traceback 且 stderr 被吞，归因不可见）；批967：兜底放宽到 Exception 全归因（类型+消息落地，瞬态重跑即恢复则记录、连发两拍按根因修，fail-closed 不变）；批971：函数名档扩 `.py` 面（同值 20B、同 FFI 豁免，独立基线 `py_long_names_max`=0），自检夹具 `longname.py` 超名当拍点名（自检 14→15 例）；整改前真仓 py 面 5 处 + sh 面 6 处超档（21–26B）全量重命名清零，改名后 workflows_audit 自检 77 例与 gate 全量 rc=0；批973：函数名档扩 `.sh` 面（`sh_functions`：script_lines 折注释/引号后行级匹配 `name() {` / `function name {` 两形态，行尾 `{` 锚放行 awk 内嵌单行函数；全仓 466 行命中三抽样与真实定义零误报零漏报，独立基线 `sh_long_names_max`=0），自检夹具 `longname.sh` 含超名真例 + awk 内嵌伪定义放行例（自检 15→16 例） |
| 稳态实时性门 | `audit/ci_steady.py`（`--summary` 由 `sim-chain.sh` 在 job 内调用） | 批487：稳态段开启而日志无「稳态摘要：」行 → `::error title=sim-chain 实时性::…判据前件缺失（fail-closed）`；`RR3_SIM_HOLD_MS=0` 只打印 `SKIP` 不判（显式关闭 ≠ 静默失效） |
| ⑤ 文档门 | `steps/5.sh` | 批442：`rock3-docs/status.md` 写断链 → `断链 rock3-docs/status.md -> nope-442.md`、fail=1；批445：代码块/行内代码里的字面链接不误报（自检十例）；批697：新增 `⑤-s 敞口表 ↔ 分类视图对表`（`audit/status_view.py`，自检七例）——敞口表"状态"列（`结项`/`敞开`）的编号集合必须与表尾视图名单相等，实测把 `#1` 从 `结项` 改成 `敞开` 即点名"视图列了但表里不是结项：[1]" |
| unsafe 注释审计 | `audit/unsafe_audit.py` | 批442：临时未注释 `unsafe` → `1 > 基线 0` 并点名 file:line |
| 基线只降不升 | `audit/baselines_audit.py` | 批442：`hard_500 0 → 5` → `FAIL …（只降不升）`、rc=1 |
| 提交面审计 | `audit/commit_msg_audit.py` ＋ `steps/13.sh` | 批463：临时工作树造"提交信息含本机用户目录绝对路径"的提交 → `NEW 47779aa9`、rc=1；主仓同判据 rc=0 |
| 部署包契约 | `platform/bundle-contract.sh` | 批464：自检五例接入 gate `scripts`；缺 `config.toml`、非 ELF、commit 不符均退 1 |
| 多架构清单 | `platform/manifest-platforms.py` | 批464：自检三例接入 gate `scripts`；缺架构与非 index 均按预期拒绝（退 1） |

**尚未负例取证（排期）**：⑥ 测试接线与 ①b/④ 编译面（由真实红暴露，无独立
负例，本地不许构建）、release-verify 实跑（需 tag 与凭据窗口，归批345 发布窗；
**批1077 起"实跑面"不再只等发布窗**——release-anon 增加判据单点 push 触发，
改判据脚本的那一拍就在真网真跑一遍，缺件/签名这类**负例**仍待发布窗）。

**基线只降不升审计（`baselines_audit.py`，gate `scripts` job）**：把 `ci/baseline/*-baseline.*`
与 base ref 的同名文件逐键比对——已存在的键上调即红；新键/缺键告警；未登记基线文件即红。
比对点取 `merge-base(HEAD, base)`，避免把 base 分支自身的前进误判成回涨。

**SKIP 纪律（`skip.sh`，gate `scripts` job）**：esp 专用门的工具链缺位判据统一走
`rr3_skip`——本地开发机缺工具链 = SKIP（exit 0），CI 内缺工具链 = FAIL（exit 1）。
理由：这些工程被 `check.sh` ④/⑥ 显式排除，专用门是唯一编译执法位；门一 SKIP，
它们就变成"零覆盖但流水线绿"。

**发布点执法（`release-tag.sh`，gate `scripts` job 自检）**：publish / buildroot 的发布腿
经它取 `tag=` / `version=`——tag 必须与仓根 `VERSION` 同源且指向 `release(vX.Y.Z)` 提交，
否则非 0 退出。版本纪律全文见 [conventions §7](../rock3-docs/docs-closed/process/conventions.md)。

**门禁步骤清单（`gate_steps_audit.py`，gate `scripts` job）**：把 `check.sh` 的
`step`/`printf` 出口解析成有序清单，与 `gate_steps.txt` 逐字比对——删除、新增、
改名、换序任一发生即红；并断言门号唯一（同一 token 两次即双义红，子号 `①b`/`⑨-a`
各有独立身份）。它是"删掉一个 step 不会红"与"一号两门"两个盲区的机器判据。

**⑨-a…⑨-z 各门**（门 a/c/r/y/z 等，后续批次续增）：判据以 `check.sh` 各 `step`
段注释为唯一真值，本表不逐行抄录——抄一份就多一处漂移面。

**CI 稳态取数（`ci_steady.py`，只读，无需 token）**：`python3 ci/audit/ci_steady.py
[--head <sha>] [--repo owner/name] [--assert] [--summary <file|->]` 按 head 找 `sim-chain`
check-run、读 annotations 打出一行稳态摘要（since / 续命峰值 / 看门狗下限 / 写超时 /
慢写 / 落盘峰值 / `boot_max`）；`--assert` 按定稿阈值判该摘要（缺键/越界退 3），
`--summary` 判本地摘要文件（`sim-chain.sh` 在 job 内用它做硬门，不依赖注解上传时序）。
job 日志匿名 403，注解是唯一无需凭据的取数通道；**取不到数值即非 0 退出**——不拿
"没查到"当"健康"。同一纪律在 job 内（批487）：`sim-chain.sh` 的实时性硬门只在
`RR3_SIM_HOLD_MS=0`（显式关闭稳态段）时打印 `SKIP` 并跳过；**稳态段开启而日志无
「稳态摘要：」行即红**（fail-closed）——旧实现按"摘要为空就跳过"，摘要一旦因 sim
改动或输出截断消失，整道实时性门静默变绿。

**每步跑多少条测试不在本文件登记**：唯一落点是
[`rock3-docs/process/conventions.md`](../rock3-docs/docs-closed/process/conventions.md) §2（含两平台条数为何不等的
逐条解释）。本文件只写"跑什么命令、为什么这么跑"。

两处设计约束（改动前请读脚本头部注释）：

1. **① 必须带 `--all-targets`**：普通 `cargo check` 不编译测试目标，测试代码里的类型错误
   会一路绿灯（实测注入 E0308 后裸 check 退 0）。
2. **测试步不止看退出码**：`cargo` 对打空的过滤器仍以 0 退出（fail-open）。所以每步还须
   在输出里同时出现行首的 `running N tests`（N≥1）与 `test result: ok. N passed`（N≥1）
   才判 PASS，封死"过滤器笔误/测试集改名"造成的静默放行。

CI 单一事实源在 [`.github/workflows/`](../.github/workflows)（目录本身即清单——
workflow 增删改名单，本文件不抄）
（R30 裁定，2026-10-11：atomgit 无流水线功能，CI 改走 GitHub Actions；R27 时代
`.gitcode/workflows/` 路径作废，`.gitcode/` 已删除），本脚本才是实际门禁。
**合入前必须本地跑绿**，退出码非 0 即不合入。

## 供应链审计入口：`supply-audit.sh`

[supply-audit.sh](platform/supply-audit.sh) 不发散策略，只枚举工程根并逐项调用
`cargo deny check --locked`：工程根 = `rock3-base/runtime` 工作区 + `rock3-modules/`、`rock3-tools/`、
`rock3-base/ota/` 下各自带锁文件的独立工程（工作区成员不重复执法）。判据唯一真源是
[`.cargo/deny.toml`](../.cargo/deny.toml)——许可证显式白名单、RustSec 公告、来源白名单、通配依赖。
本机未装 cargo-deny 时 SKIP 并明说；CI 以 `--strict` 执法，工具缺位即红（不由 SKIP
冒充通过）。

## CI 漂红巡检入口：`ci-status.sh`

[ci-status.sh](ci-status.sh) 把"每拍核对漂红"固化成一条只读命令（批482 按职责下沉：
主脚本只留编排，取数住 [lib/ci_fetch.sh](lib/ci_fetch.sh)、渲染住
[lib/ci_status_notes.sh](lib/ci_status_notes.sh)（红 run 作业级点名、五芯片覆盖与
卡点，批547/572 按职责拆分）、后置辅助面编排住
[lib/ci_status_aux.sh](lib/ci_status_aux.sh)（卡点/周程/发布面的调用与合流，
批575）、取数/收口助手住 [lib/ci_status_flow.sh](lib/ci_status_flow.sh)（补取记忆、
文档面与 workflow 触发面、逐 workflow 覆盖缺口、异常退出映射，批603）、自检夹具住
[lib/ci_selftest.sh](lib/ci_selftest.sh)（自检入口与域用例编排）、
[lib/ci_selftest_assert.sh](lib/ci_selftest_assert.sh)（通用断言助手，批604）、[lib/ci_selftest_cover.sh](lib/ci_selftest_cover.sh)（按判据域拆分）与 [lib/ci_selftest_pins.sh](lib/ci_selftest_pins.sh)（钉面域：叶钉与镜像钉，批1069）、判据住 `lib/ci_verdict.py`（runs 面）／
`lib/ci_jobs.py`（作业面，批575）／`lib/ci_sched.py`，
主文件只留扩展余量）：**两级取数**——先取目标分支最近 20 条 run（1 次请求），每拍必跑的六条门禁流水线
（gate/integration/platforms/buildroot/hosts/publish；publish 批1104 入册——main 推送发
edge 也是每拍腿，不在册时"发布腿根本没跑"与"没进窗口"读不出来）若不在窗口里，再按
workflow 各补一条
`per_page=1`。HTTP 403/429 在取数层直接点名"限流"并退 2（不落到"响应不可解析/
合并失败"，批551）。**逐 workflow 覆盖缺口**（批536，取代批525 的"本地头共有几条 run"）：
每拍腿的最新 run 不在本地头时，按 `git diff <该头> <本地头>` 判改动面——全为
`rock3-docs/**` 或 `*.md` 则缺席合法（paths-ignore 会跳过它；publish 自批1102 起
同口径），否则记缺口并打印
`COVER  本地头 … 缺 … 的 run`（rc 由 0 提为 2）；gate 无 paths-ignore，停在旧头
永远算缺口。buildroot 是 paths 白名单（批548）：缺席是否合法按改动是否触达其
`on.push.paths` 判（模式真值读 `.github/workflows/buildroot.yml`，不维护第二份
名单；解析与匹配由 `workflow_filter.py --touch <wf> push` 单点提供，stdin 吃文件
列表、0=触达/不可判、1=不触达——批1100 收口：shell 侧曾自写一份只认"4 空格块
列表"的解析，工作流改写行内流式后会静默判成"无过滤"）——触达且停在旧头才记缺口，
纯文档或不相关改动跨过旧头不算；`COVER` 文案
按族分述（buildroot 说触发面，每拍腿说文档过滤，批549）。提交 30 分钟内
且有缺口时先按 workflow 各补一条并重新合并（打印
`RETRY  本地头 … 覆盖不全（缺 …）`）——索引按 workflow 分别滞后，只数总数会把半覆盖
读成覆盖；缺口含 buildroot 时复核循环按需补取它一条（批549）。复核第一步取
**无 branch 的全局 runs**（`per_page=100`，客户端按 `head_branch` 过滤，批608）——
`?branch=` 与 workflow+branch 端点实测滞后 30min+，全局列表一次请求即可见本地头；
逐 workflow 补取保留为兜底。复核仍有缺口则记
一笔 300s 记忆（批529），期内再问直接打印"本轮跳过（省匿名限额）"，新 run 最多晚
一个 TTL 被看见（窗口仍是主取数面）。**未推送本地头**（批545）：
`HEAD` 领先全部 `refs/remotes/*/<branch>` 时打印
`UNPUSHED  本地头 … 尚未推送到任何远端（跟踪引用在 …）`，跳过本轮补取与 `COVER`
（没推就没有 run，不是覆盖缺口）；无远端跟踪引用按 unknown 走原逻辑。**三远端
一致性**（批568）：对已配置的 origin/github/gitcode 各 `ls-remote` 同分支，
同哈希打印 `REMOTE  三远端同哈希：origin=… github=… gitcode=…`；不一致/缺分支/
不可达点名并把 rc=0 提为 2（未定）；未配置的远端跳过。git 协议不占 REST 限额——
这条把"每批手工核三指针"的铁律并进巡检。合并后交给判据（[lib/ci_verdict.py](lib/ci_verdict.py) 的 `--merge`，
`--self-test` 不触网：覆盖判据、合并、清单自守、作业点名、红 run 分类、五芯片覆盖
与周程活性/结论、发布面结论各面——条数以 `--self-test` 输出为准，本文件不抄；含
"两文件
合并后仍判红"的跨 workflow 回归钉与"清单与仓内 workflow 集合相等"自守）：任一最新一条
`failure` / `timed_out` /
`action_required` / `stale` 退出 1（作业级取数证实其中有真失败作业）；**周程最新
run 真红也退 1**（批570：周程判据此前只看活性，coverage 与 release-anon 的结论
没有任何判据消费）；**发布面 publish 最近一条真红也退 1**（批571：标签 run 不在
分支窗口，标签构建红会静默留在 ghcr 之外）；任一最新一条
仍在跑、本地头没有任何 run、某条每拍腿缺本地头的 run（COVER，批536）、本地头最新
一条被取消、红 run 的作业**全是 cancelled**
（runner 未获取/上游连带，覆盖未发生，批471）、或周程失活/最新 run 未收口/取数失败、
发布面未收口/取消/无 run/取数失败（批571）
退出 2
（未定不冒充绿——纯文档提交被 paths-ignore 跳过时，上一头的平台腿可能还在跑；取消只
允许由更新的本地头 run 覆盖，不能直接充当结论，批424 根因）；
全 success 退出 0。`cancelled` 不算红（同 ref 新推送由并发组取消，由下一拍补覆盖）。
**异常退出不冒领红**（批542）：脚本自身崩掉（`set -u` 未绑定变量、子命令异常等）也
会以 1 退出，那会被读成漂红；统一收尾把"收口标志未置位且原码 1"映射为 2（未定）并
打印"巡检脚本异常退出"，只有走完判据的 1 才是确证红。
**未收口状态**（批534）：`RUNNING` 行在头部注记状态——`queued` 打印
`（queued：尚未分配 runner）`，与 `in_progress` 分开：前者等 runner 容量，后者在跑
（耗时看 `SLOW`），其余非 `in_progress` 状态回显原词；两种卡法处置入口不同，不能
同形显示。**已运行时长**（批572）：未收口行尾注 `，已运行 Nm`（`created_at` 零额外
请求）——"没结论"与"等了半小时"必须一眼可分。**卡点**（批572）：非 platforms 的腿
超过 `STUCK_MIN=20` 分钟时，单取一次作业列表打印
`STUCK  gate（head …，已运行 32m）：job host-macos 步骤 "Run cargo test" 已运行 12m；
未完成作业 3 个（1 个排队）`；全部在排队则明说 runner 容量；platforms 的卡点由
`SLOW` 行用同一份 jobs 响应覆盖，不重复取数。该行只诊断、不改退出码（未收口已由
判据计未定）；取数失败按 `HTTP 403/429（限流）`、`curl rc=N`、`json` 归因。
常见巡检只花 1–2 次匿名请求（限额 60 次/小时）；逐 workflow 全取（7 次）会在频繁
巡检下打满限额，故只在门禁流水线缺席窗口时补取。**限额余量**（批484）：每次巡检
打印 `RATE  剩余 N/60（匿名）`，取自窗口响应的 `x-ratelimit-remaining` 头（零额外
请求）；低于 10 追加一行"接近限额"提示——取数失败时先分清是限流还是网络，这是
60 次/小时被打满过的教训（批423），余量未知时明说未知而不当满额；重置时刻取
`x-ratelimit-reset` 头（批560，零额外请求），打印准确的本机时刻而不是"下个整点"
（GitHub 按滚动窗口算，不保证整点）。**缓存预算**（批694）：每拍打印
`CACHE  <已用>/10 GB（分族）最旧未访问 N 天：<键>`，越 90% 追加一行"新缓存会被
静默驱逐"——预算打满后 `actions/cache` 写入失败不报错，构建退化为冷编而 run 仍是
绿的，唯一症状是"这拍突然慢了"。**管理目标线**（批860，方案 P0「缓存 <85%」）：
≥85% 但未越 90% 时追加一行"预算 N% ≥ 管理目标 85%——先按 cache-prune 清单清陈旧
大键"，措辞刻意不借用"静默驱逐"：85% 是"该动手了"的决定，90% 才是"下一次写入
可能失败"的事实，两条线不可合并。分族按键前缀（esp 工具链 / cargo 注册表 / rust /
apt / kernel / docker / 其他，批707 改为前缀表：`cargo-esp-…` 不再混进 esp 族），
越线那行还带驱逐预计（`最旧键 N 天未访问，预计 M 天后释放 X GB`，7 天驱逐线）。
**换代写窗口**（批783）：未越 90% 但余量小于现存最大单键时，另起一行点名
`余量 X GB < 最大单键 Y GB（族：键）`——换代新键写入会瞬时越预算，GitHub 按最近
访问 LRU 驱逐，可能把仍在用的族挤掉而这一拍 run 照样是绿的；该行提示换代选低频
窗口并在下一拍核对 CACHE 行。两种风险同源、触发条件不同，同拍只渲染更靠前的一条
（越 90% 时余量行不再叠加）。**分页下界**（批792）：`/actions/caches` 单页上限
100 条，响应被截断时另起一行明说"仅统计前 N 条（共 M 条），总量/余量为下界"——
不能让"看着没越线"掩盖被截掉的那部分（越线判据可能恰好被它打穿）。判据与渲染
单点在 `lib/ci_cache.py`；该行**只诊断、不改退出码**（容量事实不是代码结论），
取数失败明说未知。取数 1 次/拍。**清陈旧大键的机制面（批727）**：
`ci/audit/cache_prune.py` 按 `ci/baseline/cache-prune.txt`
（`<键前缀> | <理由>`，只收无生产者键；前缀禁通配 `*`，不做按年龄通用清扫）删除缓存，`cache-prune.yml` 在清单/机制/
自身变更时跑（也可手动 dispatch，`dry_run` 可只列不删）；凭据是仓库自带
`github.token`（job 级 `actions: write`），本地不需要也不应持有长期 PAT。**取数失败可归因**
（批543）：请求失败行回显 `curl rc=`（23 写盘 / 28 超时 / 6 DNS / 7 连接）；临时
目录建不起来先点名 TMPDIR 并按未定计——不把落盘问题报成网络/限流。403/429 的
限流行直接带响应头里的重置时刻（批561：最需要它的时候恰恰是已打满，走不到正常
收口的 `rate_note`）。**最慢腿耗时**
（批486）：`SLOW  最慢腿 <作业名> N.N min`，取自同一份 platforms jobs 响应（零额外
请求）——platforms 的墙钟由最慢腿决定；run 未收口时同一行带
`（run 未收口：另有 N 个作业未完成：<腿名…>；此值为已完成作业的最大值）`
（批526 加标记，批531 点名到腿——卡在哪条腿不必再翻作业页面），
半程读数不会被当成终值；未完成里若有 `status=queued` 的作业，追加
`；其中 N 个仍在排队（runner 未分配）`（批534，等容量不等于编译慢）；已收口但
无起止的 skipped 作业没有执行，不再计入"未完成"。ESP32 两腿实测 8–19 分钟而
`cargo_cache=hit`、`target=4.6G`，慢在编译量本身，故**不缓存 target 树**
（4.6 GB 上传下载净亏）也**不拆 job**（每个 job 要重编依赖，编译量翻倍）；耗时
异常（如突然 >30 分钟）从此每拍可见。

**红时作业级点名（2026-11-30 批440，批466 补取消作业）**：workflow 结论只说"这条腿红了"，
而作业列表匿名可读（job 日志仍要鉴权，本脚本不碰）。退出 1 时按红 run 各取一次
`runs/{id}/jobs`，打印 `RED-JOB <workflow>（head）：job <名> 红，失败步骤 <名>`
——定位从"哪条流水线"下探到"哪个 job/步骤"；**结论为 `cancelled` 的作业单列**
（`取消不是结论：runner 未获取或上游失败连带，均非本作业失败；须下一拍补覆盖`）
——runner 容量不足时 steps 为空，旧实现只收红结论，会把取消打印成"作业级未命中"；
具体是容量还是连带须看 check-run 注解，**不武断归因**。取数后按作业结论分类
（`--classify`，批471）：**红 run 的作业全是 `cancelled` 时改计未定（rc=2）**并打印
"覆盖未发生，须下一拍补覆盖"——外部容量不该记成产品红，但也绝不冒充绿。取数失败、
限额、响应不可解析或作业列表尚未更新都按"未定"附注，不改变巡检退出码（无法分类时
保守维持红）。该取数只在有红时发生，稳态不增匿名请求。**软取数失败可归因**
（批544）：`RED-JOB`/`CHIPS` 的取数失败行带 `curl rc=N` 或 `json`——红时也能
分清限流、网络与响应形状。

**红作业注解根因（2026-12-02 批588）**：`RED-JOB` 只到"哪个 job/步骤失败"，
具体错误行仍在 check-run 注解里（job 日志需鉴权，注解是唯一匿名读通道）。巡检对
真红作业逐个取 `check-runs/{job_id}/annotations`（每 run 上限 3 个作业，取消作业
不取），打印 `RED-HINT <workflow>（head）：job <名> 注解 <failure 原文>`；
GitHub 自带的 `Process completed with exit code N` 不算根因——跳过它，其余按
**可操作度**排序（批1175）：带 `文件:行` 者先（可直接跳），其次带失败词，再次无
`test result: ok` 窗口噪声者，同档取短；多行压单行、截断 400 字符。排序口径来自
`7b873f8c` 的实拍教训——"取最长"把巡检指向了 `check.sh` 的窗口转储，真 FAIL 在
较短的注解里，人只能再手工翻 API。取数失败打一行显形，**不反噬** `RED-JOB` 的
分类与巡检退出码。稳态无红时不增请求。

**五芯片具名腿覆盖（2026-12-01 批479）**：run 结论绿只证明"跑过的都绿"，不证明
"该跑的都跑了"——腿被 `if:`、改名或矩阵裁剪静默跳过时，platforms 仍是 success，
巡检与门禁一起读成绿。巡检取 platforms 最新一条 run 的 `jobs`（默认开，1 次请求；
`--no-chips` 仅供应急省限额），按显示名前缀逐条配五条具名腿
（`cross / 英特尔 / AMD`、`cross / 瑞芯微`、`cross / 进迭时空`、
`esp32-gates / ESP32（classic）`、`esp32-gates / ESP32-S3`，判据在
`ci_jobs.chip_legs`，批575 拆分）：齐则打印 `CHIPS  五芯片具名腿 5/5`，缺一条打印
`MISSING  <腿>`（不在 jobs 列表）或 `SKIPPED  <腿>`（在列表但 `conclusion=skipped`，
job 级条件跳过）并计未定（rc=2）——两种都是"没执行"；覆盖缺失既不是绿也不是
产品红；取数失败或
本分支未见 platforms run 同样计未定，绝不读成绿。**读数归属**（批537）：最新
platforms run 不在本地头时，`CHIPS` 行尾注 `（最新 run 在旧头 …，不代表本地头 …）`
——纯文档推送会合法跳过平台腿，覆盖由 `COVER` 按改动面判；这行只负责不让旧头的
5/5 冒充新头。**刚起的 run 作业尚未展开**时
（`status != completed` 且 jobs 列表为空，批530）打印
`CHIPS  五芯片具名腿尚未展开（run status=…，作业列表为空），覆盖未定`——"还没
展开"不是"腿没跑"，一次 pending 的 run 曾假报五条 MISSING。默认开而非 opt-in：
默认关的门等于不存在，本仓已有"加了检查但从不生效"的病形。

**周程活性与结论（2026-11-30 批421 立；2026-12-02 批570 补结论面，判据在
[lib/ci_sched.py](lib/ci_sched.py)）**：
`schedule:` 触发的流水线不跑不会有任何门变红——runs 列表里没有它，巡检按"本分支
无新 run"放过；GitHub 还会在仓库长期无活动后停用 schedule，失活是静默的。故对仓内
每个带 `schedule:` 的 workflow 取最新一条 run 作锚（从未跑过则以工作流入册日
`git log --diff-filter=A` 为锚），锚龄超过 `STALE_DAYS=14`（两倍周期间隔，含实测
5–6 小时调度延迟）即判失活、退出 2。
**结论面（批570 根因）**：周程取数本已拿到 `workflow_runs`，但旧判据只读
`created_at`——一条真红的周程 run 被连续推送挤出 20 条窗口后，coverage /
release-anon（不在每拍补取清单里）的结论就再没有任何判据消费，巡检把"上周边红了"
报成 `OK 周程 … 最近 run 7 天前`。现同一份响应里判 conclusion：`success` 在 OK 行
尾注 `结论 success`；`failure`/`timed_out`/`action_required`/`stale` 单列
`FAIL 周程 … 最新 run 真红` 并以退出码 3 交给巡检合流（→ 漂红 rc=1）；未收口与
`cancelled` 不是结论，打 `NOTE … 未定，不冒充绿` 并退 2；失活与红同时出现时红优先
（红比失活更具体）。结论面只对**巡检不逐拍覆盖**的周程开启（主脚本按
`GATE_WORKFLOWS` 置 `verdict:false`）：gate/hosts/platforms 的最新 run 已由漂红
判据逐拍判定，周程面重复判会把推送触发的在跑 run 渲染成"周程未收口"（首跑实测
抓到），故只判活性；无此标注的周程按 fail-closed 照判。周程以"天"为尺度，取数结果落
`$TMPDIR/rr3-ci-sched/` 缓存 30 分钟（批423：每拍重取是白烧匿名限额，实测巡检
与人工 curl 叠加会把 60 次/小时打满）；缓存键含 repo。**负结果短 TTL（批758）**：
缓存里最新 run 非 success（真红/未收口/无 run）时只信 5 分钟——周程恢复绿后巡检
不必再等满 30 分钟才改口（coverage 修复后实测过假红窗口）；success 结果仍按 30
分钟省配额。缓存与写入都先验形
（含 `workflow_runs` 列表，批552）：限流错误体不进缓存，坏缓存当场丢弃重取——
否则一次限流会被固化半小时，配额恢复后仍每拍报"周程取数失败"。`schedule` 探测
打空按 fail-closed 退出 2。自检覆盖（条数以 `--self-test` 输出为准）：边界 14 天
放行、15 天失活、无 run 新入册放行、无锚点 fail-closed、真红、未收口、取消、
失活且红时红优先、每拍门禁腿只判活性；随 `--self-test` 进 gate scripts 步。

**发布面结论（2026-12-02 批571，判据在 [lib/ci_release.py](lib/ci_release.py)）**：
publish 只由 `v*` 标签 / main / 手动触发，分支窗口永远看不到它；此前标签构建红
没有任何判据消费（release-anon 周程验证的是"已发布制品可匿名回读"——旧标签仍可
读，它不回答"这一次标签构建有没有成功"）。巡检每拍单独取 publish 最近一条 run
（不加 branch 过滤，一次请求；不做缓存——发布面时间敏感，刚打标签就要看到在跑/
红），判 conclusion：success 打 `REL  发布面 publish 最近 run（<event> @ <目标>）：
结论 success（head …，N 天前）`；真红打 `FAIL … 真红` 并以退出码 3 交给
`rr3_aux_merge`（→ 漂红 rc=1）；未收口/取消打 `NOTE … 未定`、无 run 按 fail-closed
计未定（rc=2）。`<目标>` 取 `head_branch`：标签推送时即标签名，手动触发时为分支。
自检覆盖（绿/真红/取消/未收口/无 run/形状坏）＋ CLI 两例随 `--self-test` 进 gate
scripts 步。

**为什么不是"取最近 N 条再按名分组"**（2026-11-30 批399 根因）：每拍推送产生
gate/integration/platforms 三条 run，连续几次推送就会把小时级的 buildroot run 挤出
窗口——实测 image job 仍 `in_progress` 时它已不在最近 10 条里，巡检报"全 OK"，
对最长最重的流水线失明。门禁流水线缺席窗口时按 workflow 补取，与推送次数无关；
新增 workflow 须同批加进脚本的 `WORKFLOWS` 清单，否则判据看不到它（漏列即静默
放过——self_test 的集合比对照守正是为此）。

匿名可读 runs 列表；job 日志需鉴权（403 已实证），脚本不碰。`GITHUB_TOKEN` 可选，
仅用于提高 API 限额。

**取数端点 → 期望形状（批662 对表；新增端点须在此登记）**：

| 取数函数 | 端点 | 期望形状 | 校验点 |
|---|---|---|---|
| `fetch_json`（硬） | `actions/runs?branch=/head_sha=`、`workflows/<名>/runs` | 含 `workflow_runs` 列表 | 窗口由 `ci-status.sh` 内联验形；周程结果写缓存前过 `rr3_runs_ok`；全局复核由 `--filter-branch` 解析兜底 |
| `fetch_json_soft`（软） | `actions/runs/<id>/jobs`（作业点名/五芯片/卡点） | 含 `jobs` 列表 | `rr3_json_shape <file> jobs`（缺省） |
| `fetch_json_soft`（软） | `check-runs/<id>/annotations`（RED-HINT） | **裸数组** | `rr3_json_shape <file> array`——调用侧必须显式声明；自检钉"调用侧传 array"（批662），mock 不再掩盖 |
| `fetch_runs_soft`（软） | `actions/runs?event=…`（发布面） | 含 `workflow_runs` 列表 | `rr3_runs_ok` |

规则：**软取数必须声明形状**（缺省 `jobs` 只为兼容旧调用）；新增端点先在此表
登记形状与校验点，再写调用——批661 的 annotations 就是"端点形状未登记、形状
校验只认一种"导致 RED-HINT 从未生效；自检若把取数层 mock 掉，必须同时断言
传下去的形状参数。

## 发布面齐套巡检入口：`lib/release-verify.sh`

[release-verify.sh](lib/release-verify.sh) 是发版后的**总账**（2026-11-27 批178）：
一条只读命令按 tag 核对五类 ghcr 制品——运行镜像三架构与 in-toto 证明面、固件九件、
distro 两件、OTA 六件（含 `keys/*.pub`）、buildroot 四件；**四类非镜像制品的
artifactType 逐类核对**（批1160：成员齐但类型被写成默认 OCI 时，按类型选件的安装器/
OTA 客户端装不上，而 tag 与成员判据都看不见）；缺件/不合规
逐项点名并打印 digest，不发写请求。镜像类判据（包名候选表与解析、打开镜像、
三架构与证明面）住 `lib/release-verify.image.sh`（批1073 按职责拆出，守 ⑯ 400
管理档）；固件成员判据住 `lib/release-verify.firmware.sh`（S49-377 按职责拆出：
现行发布为 classic/s3 双分区表，v0.0.8 首发为单表 `rr3-partitions.csv`——同 tag
候选纪律"现行优先、历史兜底"，缺双表且无双表单表兜底时逐名点名）。`--classes` 供两条发布流水线分账（publish 核
image/firmware/distro，buildroot 核 ota/buildroot），默认五类给操作者做发版总检；
周程匿名回读核 **image/firmware/ota/buildroot**（批1159 补后两类——公开可下载的承诺
要按发布端产出的每一类来核；distro 待其首次随 `v*` 发布后纳入）。
**镜像包名候选表**（批1071）：仓由 `rockrobot3` 更名 `rock3` 后 ghcr 包**不随迁**——v0.0.8
及更早的镜像仍住旧名包 `rockrobot3`，新制品落新名包 `rock3`。判据只回答"该 tag 的制品在
不在 registry"，包名是策略（`IMAGE_PKGS="rock3 rockrobot3"`，顺序即优先级）；`--tag auto`
取两包 tag 并集的最高正式版，签名身份正则同步放宽到同一 `publish.yml` 的两仓任一（身份
约束的其余部分——工作流路径与正式 tag 形态——不变）。钉死任一单名都会对另一半失明。
退出码：`0` 所选类别齐套 / `1` 缺件或不合规（远端明确 `not found` 也算缺件）/
`2` 用法错误或取数失败（401/403/网络——"看不到"不等于"没有"，按未定处理，不与缺件
混成同一结论）。**批1078 把这条纪律补到 `--tag auto` 的取数面上**：候选包逐个
`oras repo tags`，`not found` 族只算"该包不带正式 tag"（继续下一个候选），其余
错误记一行 `NOTE … 取数失败 … 看不到 ≠ 没有` 并把结论升级成"取不到（凭据/网络/
可见性，未定）"——与"两包都没有正式 tag"的话术分开，避免把凭据问题指成"没发"。
`--with-signature` 追加 cosign keyless 验签（镜像总账/固件/distro，
身份约束与 runbook B.1 同源，缺 cosign 即退 2，不放宽）；platforms 周程腿已启用它，
公开签名匿名可验。`--tag auto` 取 registry 上
最新的正式 semver tag——周程用它，避免"VERSION 已 bump、tag 未推"的发布前窗口常红。
结尾输出"制品 digest 汇总表"（逐类 ref + digest），发版回执（runbook B.2）直接引用。
`--deep` 追加 distro 深检：从 registry 拉回 tar 再过 A10 契约（按 `any` 跳 commit 锚，
tag 真伪由签名背书），层名对不等于内容可装。
`--self-test` 用假 oras/manifest/cosign 夹具跑**二十三例**（含类别过滤、缺件/未定分账、
签名、auto 取 tag（旧名包兜底 / 首包 404 不中断 / tags 取数失败报未定）、镜像包名
兜底与两包皆无、digest 表、深检三例、拼错即拒），在 gate 的 scripts 步实跑；
公开包可匿名回读，私有包需 ghcr 凭据（runbook B）。

## 构建失败归因入口：`log-digest.sh`

[log-digest.sh](lib/log-digest.sh) 是 CI 失败日志的**单点归因**（2026-11-17 立）：
信号提取（error/fatal/failed/…）→ 噪音过滤（`Error 1 (ignored)`、makeinfo 版本
提示、`pyerrors.h` 等不指向失败的命中）→ 单行 `::error` 注解 → 末段回显。
buildroot 轨的 `stage-build`/`br-defconfig`/`br-uboot`/`br-build`/`ota-build`
与 gate 轨的 `check.sh`/`supply`/`clippy`/`alsa`/`apt-alsa` 都用它，workflow
只传标题、日志路径与信号面（策略），正则不再逐 step 复制。
判据自检由 `--self-test` 给出（正例 + 缺日志/截断/回显/取首条四条负例），gate
流水线 `scripts` job 执法；自检走 `--plain`，不产生假注解。gate 的
check.sh / supply / clippy / alsa / ota-build 各步也用同一入口，`--head` 用于
"命令级错误在前、逐项 FAIL 在后"的日志（供给审计）。

### 失败归因速查（2026-12-01 批494 审计后立）

"卡住了先看哪一行"的单页入口；每一档都不需要凭据（job 日志匿名 403，注解是
唯一公开通道）。审计结论：integration 八个 job **全部**有归因（七条判据腿经
`guarded-run` → `log-digest`，`matrix` 出数腿自压 `title=matrix::` 末 4 条 FAIL），
buildroot 用 `log-digest`（`br-*`/`stage-build`/`ota-build`）与逐点 `::error`，
**无归因缺口**。

| 症状 | 先看哪一行 | 取数面 |
|---|---|---|
| 不知道哪条流水线红 | `ci-status.sh` 输出的 `OK / RUNNING / RED` 列表 | 巡检（匿名 runs 列表） |
| 知道流水线、不知哪个 job/步骤 | `RED-JOB  <workflow>（head）：job <名> 红，失败步骤 <名>` | 巡检（`runs/{id}/jobs`） |
| 知道 job、不知具体错误行 | `RED-HINT … job <名> 注解 <编译/断言原文>`（跳过通用退出行；排序＝文件:行 > 失败词 > 无窗口噪声 > 短，批1175；多行压单行） | 巡检（`check-runs/{id}/annotations`） |
| job 被取消 | `RED-JOB … 被取消（取消不是结论…）`；全是取消则打印"覆盖未发生"并 rc=2；**恢复面写在末行**（批517，批519 改派生）：手动 dispatch 点名的流水线（名单＝带 `workflow_dispatch` 的门禁腿，dispatch 不走 paths 过滤），或下一次触达其路径的推送——纯文档推送不会触发带 `paths-ignore` 的那几条（现为 integration/platforms/hosts/publish 的 push 面） | 同上 |
| 巡检自己取不到数 | `RATE  剩余 N/60` 或 `限额余量未知` | 窗口响应头（零额外请求） |
| 这拍莫名变慢 | `CACHE  9.76/10 GB（esp 8.64 / …）最旧未访问 N 天：<键>` ＋ 越 90% 的告警行 | 巡检（`/actions/caches`，匿名可读） |
| platforms 慢 | `SLOW  最慢腿 <名> N.N min`（run 未收口时带"另有 N 个作业未完成：<腿名…>"；有 queued 作业时再带"其中 N 个仍在排队"） | 同一份 jobs 响应 |
| 五芯片腿没跑 | `CHIPS  五芯片具名腿 N/5` ＋ `MISSING`/`SKIPPED` 行；run 刚起时打印"尚未展开（作业列表为空），覆盖未定"（批530，不是缺腿） | 同上 |
| integration 腿红 | `title=<腿>::` 的 `::error` 注解（`guarded-run` → `log-digest`，错误行＋3 行上下文，900 字符内） | check-run annotations |
| buildroot 红 | `title=br-*/stage-build/ota-build/dtb-*` 注解 | 同上 |
| 改镜像面漏 `[buildroot-full]` | `title=br-full-required`（附补法） | 同上 |
| 发布面缺件/签名 | `title=release-anon::匿名回读失败：…`（前 5 条 FAIL 压成一行） | 同上 |
| 稳态越界 | `title=sim-chain 实时性::…`（越界项＋实值，单行） | 同上 |
| 装机面漂移 | `verify-board-config` 的 DRIFT 行；脚本意外退出由 ERR trap 点名命令与行号 | job 输出/注解 |
| 不确定"这条腿有没有被判据覆盖" | `python3 ci/audit/workflows_audit.py --root .`（自检 ＋ 真仓审计；条数以 `--self-test` 输出为准） | 本地，秒级 |

## unsafe 注释审计入口：`unsafe_audit.py`

[unsafe_audit.py](audit/unsafe_audit.py) 静态扫描 `rock3-base/`、`rock3-modules/`、`rock3-tools/` 的生产面
`.rs`（跳过测试路径），要求每个 `unsafe` 关键字上方有 `SAFETY` 前言（同一行或紧邻
注释段，到空行为止；`unsafe fn` 的 `/// # Safety` 调用方契约同权）。允许条数住
[unsafe-baseline.txt](baseline/unsafe-baseline.txt)，**只降不升**：新增未注释 unsafe 即红。
基线现为 **0**（Linux 目标面、esp32 板侧与 macaudio 开发面均已补前言）；gate 的
`scripts` job 先跑 `--self-test`（生产/测试/extern 三类扫描面各一条夹具）再执法。
`--report` 是**只读扩面报告**：单列测试路径未注释 unsafe 与生产面 `extern "C"`
声明缺 SAFETY 的清单，不计基线、不改退出码——扩面观察不制造假红，清理对象进下一批。
首份报告 6 处声明块（bridge `conn.rs`、rrd `ctl.rs`、pi `ports.rs`×2、ipc `excl.rs`、
macaudio `ffi.rs`）已逐块核对：调用点 SAFETY 全覆盖（生产面审计 0 即证），结论＝
**豁免**（声明面契约住调用点）；报告保留为信息项，新增声明块即须复核。

## 流水线结构审计入口：`workflows_audit.py`

[workflows_audit.py](audit/workflows_audit.py) 把 CI 自身的结构面纳入门禁（2026-11-17 立）：
每个 workflow 必须有顶层 `on:` 与 `concurrency:`、每个 job 必须有 `timeout-minutes:`、
第三方 `uses:` 必须命中 `ACTION_MATRIX`（`checkout@v7`、`upload-artifact@v7`、
`download-artifact@v8`、`cache@v5`、`setup-qemu@v4` 等）；本地 action（`./`）不查。
规则核按职责拆件：[workflow_common.py](audit/workflow_common.py) 文本切分、
[workflow_release.py](audit/workflow_release.py) 发布面/正式制品面、[workflow_rules.py](audit/workflow_rules.py)
结构面与入口；[workflow_policy.py](audit/workflow_policy.py) 策略面、
[workflow_boundary.py](audit/workflow_boundary.py) 边界面、
[workflow_cache.py](audit/workflow_cache.py) 缓存面、
[workflow_docs.py](audit/workflow_docs.py) 文档对表；切法单点，不各写一套扫描。
**版本升级 = 显式改矩阵**，同一工作流两版 action 并存即红（首查抓到 ipct003 的
qemu v3 残留并修复）。**触发与依赖图**：`push:` 必须收窄到 `branches`/`tags`
（全分支推送会白烧 CI），`publish.yml` 必须由 tag 触发；job `needs` 不得指向
不存在的 job、不得成环。**新结构政策**（真源 = [ci-workflows.md](../rock3-docs/docs-closed/process/ci-workflows.md)）：
`dtolnay/rust-toolchain` 必须 `with.toolchain: "1.100.1"`；**缓存入口单点**
（批1115）：workflow 只能用复合动作 `./.github/actions/rust-cache`（直接引用
`Swatinem/rust-cache` 即红——每处各抄一份参数时，漏一个不会有门变红，批1114
实测 12 处全漏 `extra-dirs`、缓存条目 38–40MB = 每拍冷编），必须带 `workspaces`，
跨清单构建作业另须 `all-crates: "true"`。**子模块远端策略单点**（批1145）：workflow
不得自带 `GIT_CONFIG_KEY_*` 的 `url.*`/`submodule.*` 改写（此前 10 条流水线各抄一份
5 行 env，改一处必漏九处），策略住 `./.github/actions/submodules` 的第一条步骤——
七个一级叶优先走 GitHub 镜像（runner 同网、避开 atomgit 跨境连接超时），嵌套叶
`rr3-*` 走 atomgit 匿名 HTTPS，`docs-closed` 递归检出略过；**镜像只是更快、不是前件**：
首次失败即退回 atomgit 直连（`submodules-fallback` 注解明示），镜像缺 pin 或私有不可读
不会把覆盖判死。**`extra-dirs`（把 target 落点一并缓存）
默认不给**：批1113/1114/1115 三拍实测是零到负收益——cross 腿条目 4.7→118.8MB 而
时长持平、publish build 省 39s/6s（<30s 阈值）、gate conventions **+8.6 min**
（还原 2485MB 后指纹失配，解压 + 重写双倍代价）；要开须先给实测差值。每条 workflow
job 定义 ≤10；integration/platforms/hosts 的 push/PR 必须 `paths-ignore` 含 `rock3-docs/**`、
`"rock3-docs"`（子模块 gitlink）与 `**.md`；**publish 的 push 面同表**（批1102：
main 推送只发 edge，镜像内容只由代码/脚本决定，纯文档重发同字节镜像没有验证价值；
tag 推送不评估 `paths`，发版面不受影响——纯文档推送因此只剩 gate 一条腿）；
publish 必须 `cancel-in-progress: false`。**gate 反向**（批1106）：gate.yml 的
`push`/`pull_request` 出现 `paths` / `paths-ignore` 即红——跳过面在别的流水线是省时，
在 gate 是失守（纯文档推送跳过文档门 ⑤ 与规约门，改一行不会有任何门变红）。
**路径白名单须含自身**（批1107）：带 `push.paths` 的流水线必须把自己的
`.github/workflows/<名>.yml` 列进白名单——改了定义不触达自身，等于"定义改坏了
要等下一次别的改动才验证"（buildroot/audit/cache-prune/coverage/release-anon 五条
都已在册；新增白名单流水线漏列即红）。**触发面矩阵**（S29-3）：audit/coverage/
cache-prune 必须有窄 `paths`（禁止通配/整树退化）；audit/coverage 的 PR 面同样带窄
`paths`；release-anon 为周程 + 判据单点 push；publish push 必须同时含 tag `v*` 与
`branches: main`；buildroot 的 push 必须带 `paths` 白名单与 tag，`image` job 必须
`needs: scope` 且 `if` 读 `needs.scope.outputs.image`。
**手动 dispatch 可补拍**（批1109）：每条流水线必须带 `workflow_dispatch`——
`ci-status` 的取消恢复面（"对下面点名的流水线手动 dispatch"）与人工补拍都靠它，
删掉不会有任何门变红，只会让恢复指引少一条腿；注入删 coverage 的 dispatch 即点名。
**路径滤器活性**：`paths` / `paths-ignore` 的每一项（块列表与行内流式两种写法都认）
必须命中至少一个追踪文件或子仓 gitlink，零命中即点名"死滤器"——结构迁移（拆叶仓）
会把按旧路径写的滤器静默废掉：该跑的腿不跑（假绿）或纯文档推送白跑；子仓在伞仓索引
里只是一行 gitlink，`iter_files` 不列它，但 GitHub 的滤器认它，故按 `.gitmodules`
的 `path=` 单独放行。**五芯片覆盖**：platforms.yml
的 `cross-artifacts` 必须含英特尔/AMD `x86_64-unknown-linux-gnu`、瑞芯微
`aarch64-unknown-linux-musl`、进迭时空 `riscv64gc-unknown-linux-gnu` 三条腿，
`esp32-gates` 必须含 `esp32`/`esp32s3` 两腿；每腿的验证脚本（`periph-base-check.sh`
等）也按名钉住——腿在而步骤被删即"名存实亡"红；上板入口的干跑面
（`flash-artifact-check.sh`，批1184：发布件上板唯一入口的五条输入校验）同样入锚；
`riscv-image` 构建门（腿 +
`build-riscv-image.sh`）同样钉住。S32 新增 `k3-profile`（读 `spacemit-k3` 表/装配档，
跑 `spacemit_k3_shape` + `spacemit_k3_drill`）与 `pi64-arm`（原生 `ubuntu-24.04-arm`
读 `raspberry-pi-4` 表/档 `pi4b_*` + 真装 `install-smoke.sh`），同样入
`CHIP_MATRIX`/`JOB_STEPS`；通用 riscv64/aarch64 腿不冒充 K3/树莓派覆盖。**权限与失败显形**：顶层
`permissions:` 必须存在、且只许 `contents: read`（不得 `write-all` 或额外 scope）；写权限只在
job 级按需声明并逐项登记在 `workflow_catalog.WRITE_JOBS`（带理由，未登记即红）；每个 job 必填
正整数 `timeout-minutes:`；顶层 `concurrency:` 必须带 `group:`；任何
`continue-on-error` 非 `false` 即红（掩码会把漂红巡检变成假绿），唯一登记例外是
`apt-retry` 的 `actions/cache` 恢复步（`workflow_catalog.FAIL_OPEN_CACHE`，加速面非判据面）。
**S30 缓存与注入面**：`actions/cache` 键禁逗号；esp-toolchain 只缓存不可变工具目录 + 钉版 IDF
源码树（`esp-tools-<ImageOS>-<targets>-v0.17.1-idf5.2.2` / `idf-src-<ImageOS>-v5.2.2`，
`--depth 1 -b v5.2.2` + `git describe --exact-match` 自证）；`inputs.*`/`secrets.*` 不得直接
插值进 `run:`；tag 构建条件化不取消、publish/cache-prune 恒 `cancel-in-progress: false`；
`pull_request_target` 禁用；`cache-prune` 前缀禁通配 `*`、不做按年龄通用清扫。
**S34 文档复述对表**：`doc_ver_problems` 单点读取 `workflow_catalog.TOOLCHAIN` / `ESP_IMAGE` /
`ACTION_TAGS`，核 `ci/README.md`、`ci-workflows.md` 与蓝图 §0.12–§0.14 关键复述；蓝图历史
留痕段不参与（避免旧版本记录误伤）。`--self-test` 给
好例 + 缺并发/缺超时/版本漂移/needs 悬空/needs 成环/push 无范围/工具链未钉版/
缓存缺参/paths-ignore 缺失/路径滤器零命中/流式滤器漏认/gate 设路径过滤/路径白名单缺自身/publish 可取消/job 超限/
continue-on-error/缺 permissions/
芯片矩阵缩水/芯片 job 缺失/芯片验证步骤缺失/riscv 镜像腿缺失/发布面缺腿/发布矩阵缺 arm64/
发布镜像冒烟缺失/门禁 job 缩水/固件缺 S3/制品面缺名/制品标签漏 v/匿名回读命令与周程被削/集成与门禁入口空转/覆盖率入口被削/S29 六类负例/S30 五类负例/S32 三类负例/S34 工具链·ESP 镜像·action 版本复述漂移等断言族（条数以 `--self-test` 输出为准），gate 的 `scripts` job
先自检后执法。
**作业覆盖契约**：gate / integration / platforms / publish / buildroot / coverage /
hosts / release-anon / audit / cache-prune 的 job 名全部按 `REQUIRED_JOBS` 钉住（删名即红、
整文件删也红，改名须同批评审）；hosts / audit / release-anon / cache-prune 的步级判据入口
按 `AUX_STEPS` 钉住（换 echo 即点名到 job 与入口）；coverage 两腿的**覆盖率入口**按名钉住（`cargo llvm-cov` 被换掉或上传步被删 =
数据静默消失）；**产物面缺件策略从文本派生**（`upload_problems`，批1143）：每条
`upload-artifact` 必须显式 `if-no-files-found: error`（只有 `if: failure()` 的诊断上传可
`ignore`），download 点名的产物须有同文件生产端 upload——新加的腿不写策略时 action
缺省 `warn`，没产出也绿、发布件静默消失；**凡触及 `.github/workflows/buildroot.yml` 的
提交都必须带 `[buildroot-full]`**（该册本身在镜像面准入清单内：改流水线定义同样算"动了
镜像面"，缺 marker 时 scope 直接红——这条已两次踩中，注释/超时/缓存这类不改字节的编辑
也要带，或者把编辑并进一次本来就带 marker 的提交）；gate 主线各 job 的**判据入口**也按名钉住（conventions→`check.sh`、
supply→`supply-audit.sh --strict`、ota-bundle→`ota-bundle.sh`、scripts→逐件自检（`GATE_STEPS` 表）、
release/alsa 的 cargo 判据——入口被换掉即红，整套门禁不得空转）；集成腿的**验证脚本**按名钉住（distro-smoke / install-smoke / ota-sign /
rk3566-onboard / buildroot-assembly / sim-assemble / sim-chain——step 换成 echo 即红）；`release-anon` 的**命令**也按判据钉住（必须复用 `release-verify.sh`、带
`--with-signature`、`--tag auto`、`--classes image,firmware,ota,buildroot`——只删类别或改固定 tag
等于公开面覆盖静默消失；批1159 把 OTA/buildroot 纳入周期核，同时给判据补 tag 候选：
首发 0.0.8 推裸版本号、现行推 `v` 前缀，只认一种会在另一侧假红；distro 不纳入
（v0.0.8 时该包尚未入发布面，纳即真缺件））；发布面完整性：`publish.yml` 必须有 build / build-riscv64 / merge / firmware /
distro-bundle 五条产出腿与 release-verify 总账腿；build 矩阵必须
含 amd64/arm64 原生腿与 `ubuntu-24.04-arm`；build 必须走 `stage-image.sh` 与
`image-smoke.sh file|run`（发布镜像按装机面验证）；build-riscv64 必须复用
`build-riscv-image.sh` 并推送；merge 必须等两条构建腿、合并命令含三架构单镜像并
对合并清单跑 `image-smoke.sh file`；
firmware 必须带 `packages: write`、推 `rockrobot3-firmware`，且 S3 目标
（`xtensa-esp32s3-espidf` + `MCU=esp32s3` + `esp32s3` feature）与双 ELF 资产按名
钉住——双芯片发布面不得缩成单芯片，发布路径不得分叉。**制品托管**：`buildroot.yml` 的 `release` 腿必须 tag 门、
登录 ghcr、带 `packages: write`，并以 oras 推 `rockrobot3-ota` 与
`rockrobot3-buildroot`——正式制品只发 release asset 不算托管完成；两包标签口径必须
`v<VER>`（v0.0.8 首发曾漏 v 推成 `0.0.8`，现由审计当场拦）。

## 发布/部署面清单对拍：`release_sets.py`

[release_sets.py](audit/release_sets.py)（2026-11-28 批250 立）只核一件事：模块清单
在四处写法里是否同一集合——仓内真值 `rock3-modules/rr3-*/module.toml`
（[runtime-members.sh](lib/runtime-members.sh) 派生）、发布策略
（`workflow_release.PUBLISH_MODULES` 与 `publish.yml` 构建循环）、镜像面
（`stage-image.sh` 两处装机循环、`image-smoke.sh` 起齐循环与计数阈值）、板侧包
（`pack-bundle.sh` / `pack-arm64.sh` 必须派生并保留 brain 例外，出现字面量清单即红）；
并核真值面成对——`rock3-modules/rr3-*` 的 `Cargo.toml` 与 `module.toml` 缺一即点名。
判据是**集合相等**而非包含：新增模块不入选发布集必须显式改策略，不许默默漏件。
`python3 ci/audit/release_sets.py [--root DIR]`；`--self-test` 给正例与负例族
（条数以输出为准）。
门位：check.sh ⑰（本地与 gate `conventions` 同源执法），自检与即时执法另在 gate
`scripts` job 跑一遍（不编译，秒级），失败归因不再混进度量门。

## 镜像面三源对表：`image_scope.py`

[image_scope.py](audit/image_scope.py)（2026-12-01 批480/481 立）核镜像面的三份
事实源同集：**触发面**（`buildroot.yml` 的 `push.paths`）、**判定面**
（`buildroot-scope.sh` 的 `rr3_scope_hit` 正则）、**消费面**（`buildroot.yml` 各 job
真实引用的脚本，注释行不计）。为什么需要：前两份手工维护（脚本注释写着"两处同改"），
漂移后果不对称——**paths 少一项 = 该路径改动既不触发 buildroot、也不跑 scope 判定**，
漏标记完全静默（批350 run `46179219176` 只跑 dtb 仍 success 的假绿形态换层复发）。
判据是集合差：paths 与 scope 双向、引用面正向（引用 − paths − 豁免表）；
scope 侧的正则分组（`release-(tag|verify)\.sh`）先展开成字面量再比，任一侧解析为空
即 fail-closed。豁免表 `REF_EXEMPT` 必须带理由：`log-digest.sh`（只做失败归因、
不改镜像字节也不参与判据，批458）与 `buildroot-scope.sh`（准入判据只决定是否跑
镜像、不改镜像字节；七例自检由 gate `scripts` 每次跑，批557 移出触发面）。
门位：`workflows_audit.py --root .`
在 gate `scripts` job（gate 全量触发，改任何一边都当场红）；本脚本自身**没有**
`--self-test`，判据负例（paths 多、scope 多、引用漏列三类）住
[workflows_audit_selftest.py](audit/workflows_audit_selftest.py)，随同一 job 跑。

## 平台覆盖矩阵（2026-11-17 首立，按 workflow 事实源抄录）

"每个芯片平台都在流水线里验证"的对照表（**结构真源** =
[`rock3-docs/docs-closed/process/ci-workflows.md`](../rock3-docs/docs-closed/process/ci-workflows.md)；本表只映射"哪个平台
被哪条腿覆盖"）。**编译腿**只证明目标 ISA 能构建，**执行腿**才证明产物在目标环境
跑得起来；两者都缺的格子必须如实留空。

| 平台 | 编译/构建腿 | 目标环境执行 | 契约字节面 | 发布制品 | 缺口（不冒领） |
|---|---|---|---|---|---|
| 英特尔 / AMD（x86_64） | gate + integration 全量；`cross` x86_64 | 原生直跑 `rrd` / `rr3-ctl` | `ipct003_dump` golden | `publish` linux/amd64 镜像 | 工控真板未上（A 轨） |
| 瑞芯微 RK3566/RK3588（aarch64） | `cross` aarch64-musl 七件；`arm64-deb` gnu 六模块结构门；`buildroot` 全量镜像（aarch64） | alpine arm64 容器真跑；`arm64-install` 原生 arm64 宿主真装 aarch64 glibc deb（systemd 起 rrd 六模块 + 真包换树/坏包回滚）；`distro-smoke-arm` 原生 aarch64 上的容器冒烟（容器内构建 → rr3-pack 单测 → deb → rrd 六模块） | 容器内 `ipct003_dump` golden | buildroot 镜像 artifact；`publish` linux/arm64 | 实烧/串口 shell 不在 CI |
| 进迭时空 K1（riscv64） | `conventions` 装载 `spacemit-k1` 表/档（真实消费）；通用 riscv64 基线 `cross` riscv64-gnu 七件、`riscv-image` QEMU 构建门（不读 K1 表、不构成芯片覆盖） | `qemu-riscv64` 目标 ISA 冒烟（QEMU 非真板） | qemu 内 golden 对拍（第 5 路编译期 const 已接） | `publish` linux/riscv64（并入三架构清单） | 真板环境缺（上板归板批次）；通用 riscv64 腿不读 K1 表、不构成芯片覆盖 |
| 进迭时空 K3（riscv64） | **`k3-profile`** 真实消费 `spacemit-k3` 表/装配档（`spacemit_k3_shape` + `spacemit_k3_drill`）；通用 riscv64 基线 `cross` riscv64-gnu 七件、`riscv-image`（不读 K3 表、不构成芯片覆盖） | `qemu-riscv64` 目标 ISA 冒烟（QEMU 非真板；标量基线） | qemu 内 golden 对拍 + K3 装载门正反例 | `publish` linux/riscv64（同架构通用腿） | 真板环境缺；RVA23 向量/AI 未验（可选官方工具链/Bianbu 3.x）；通用 riscv64 腿不读 K3 表 |
| 树莓派 4B / 64-bit（aarch64） | **`pi64-arm`** 在原生 `ubuntu-24.04-arm` 上跑 `soc-profile-check.sh` 的 `pi4b_*`（读 `raspberry-pi-4` 表/档）+ `install-smoke.sh` 真装；同架构通用腿 `cross` aarch64-musl、`arm64-deb` 结构门（不构成 Pi 专属覆盖） | `arm64-install` / `pi64-arm` 原生 arm64 真装；`distro-smoke-arm` 容器冒烟（复用） | 容器内 `ipct003_dump` golden | `publish` linux/arm64（同架构通用腿） | 真板/W8 归证据册与 §0.10 敞口，不冒充真板 |
| ESP32（classic） | `esp32-gates`：periph-base ＋ `esp32-classic-aux`：uart-echo / espidf-std / 哨兵 / act-sense（批511 拆腿、批728 再平衡）＋ 上板入口干跑（`flash-artifact-check.sh`，批1184） | **无运行腿**（xtensa 无 qemu，运行归真板） | 编译期 const + `ipct003` 第④路 | tag release 固件 ELF（`firmware` job） | 真板运行证据不在 CI |
| ESP32-S3 | `esp32-gates`：periph-base S3 / act-sense S3 / 上板入口干跑（`flash-artifact-check.sh`，批1184） | **无运行腿** | xtensa 编译期 | tag release 固件 ELF（`firmware` 双芯片 + ghcr） | 真板运行证据不在 CI |
| 宿主 Windows x86_64 | `hosts.yml` / `host-windows`：workspace check + test；独立工程中性子集（`cli/rr3-mkmod` / `cli/rr3-codegen` / `cli/rr3-ctl` / `cli/rr3-pack`） | 原生 | 由测试面覆盖 | — | 依赖 UDS/termios/HAL 实现面的独立工程按平台缺省排除（理由在缺口④） |
| 宿主 macOS | `hosts.yml` / `host-macos`：workspace 全量测试 + 独立工程测试（单腿串行，续轮二十五合并；批518 起独立成册，macOS 执行位争用不再染红 platforms） | 原生 | 由测试面覆盖 | — | esp 条件工程按门禁口径排除 |

**五族 CI 标准环境可验面 vs 真板待验面（S33 分账，2026-12-20）**：

> 本表逐族把 CI 能证明的面与真板待验面分账；CI 只证构建/结构/QEMU 目标 ISA/原生 runner/干跑，
> 真板结论只认证据册与 `status.md` 敞口表。QEMU 不冒充真板，通用架构腿不冒充芯片覆盖；
> 敞口归属只引用既有编号/尾单步骤，不新增敞口编号。

| 芯片族 | CI 标准环境可验面（构建/结构/QEMU/原生 runner/干跑） | 真板待验面（启动/串口/外设/分区/OTA/功耗/时序） | 敞口/归属 |
|---|---|---|---|
| ESP32 classic | `esp32-gates` classic 腿（`periph-base`、整片镜像装配、上板入口 `flash-artifact.sh --check-only` 干跑）+ `esp32-classic-aux`（uart-echo/espidf-std/哨兵/act-sense）+ `publish` firmware classic safe ELF/整片/bootloader；xtensa 编译期契约；**无运行腿** | 真板启动/串口日志、双麦/OLED/舵机/GPIO 外设读数动作、分区表与烧录后自检、OTA（重烧/NVS 语义）、功耗/时序；终态 classic safe 档（TLS 全链 No-Go），证据 0013/0014/0023–0025 | 烧录后自检自动化归 #28 等既有敞口；不新增编号 |
| ESP32-S3（N16R8） | `esp32-gates` S3 腿（`periph-base` 含 16MB 整片装配、`act-sense`）+ `publish` firmware S3 full ELF/整片/同版 bootloader + 上板入口干跑；`autonomy-face` 为宿主机制面不计 S3 运行；**无运行腿** | 真板启动/串口、麦克风/功放/OLED/舵机/外设、PSRAM/分区与烧录后自检、OTA、功耗/时序；证据 0015/0018/0019/0021/0022 | 烧录后自检自动化归 #28 等既有敞口；不新增编号 |
| 瑞芯微 RK3566 | `cross-artifacts` aarch64-musl 七件+静态断言；`arm64-deb` 结构门；`arm64-install` 原生 `ubuntu-24.04-arm` 真装（deb→systemd→换树→回滚）；`rk3566-onboard` 静态点验；`buildroot` dtb-backport/image（`ubuntu-22.04` 全量镜像+六分区/内容断言）；`publish` build arm64 镜像冒烟；`buildroot-assembly`/`distro-smoke-arm` 为通用装配/架构腿，不计芯片覆盖 | Radxa ZERO 3 未采购；真板启动/U-Boot/串口 shell/maskrom 实烧、GPIO/I2C/PWM/电池/链路外设读数动作、分区终判、M6 OTA 板上件、出厂轨装载门真跑、功耗/时序 | #6（M1 板上四件）/#10（M6 OTA 板上件）/#20（出厂轨装载门真实运行证据）；外设/标定另见 #7/#12/#17/#19 |
| 进迭时空 K1 | `gate conventions` 真实消费 `spacemit-k1` 表/装配档（①b 全量测试 + ② rr-registry 契约 + rrd 装载 drill）；通用 riscv64 腿（`cross-artifacts`、`riscv-image` QEMU 两段、`publish` build-riscv64、`ipct003` 编译期对拍）不读 K1 表、不构成芯片覆盖 | 真板启动/引导链（U-Boot/OpenSBI）、串口日志、外设取值与绑定实录、分区/安装链、M2/M5/M6 验收、功耗/时序全部待硬件 | 到板转实或登记未覆盖归 S15 纪律（尾单）；不新增编号 |
| 进迭时空 K3 | `platforms`/`k3-profile`（S32）跑 `soc-profile-check.sh` 的 `spacemit_k3_shape` + `spacemit_k3_drill`，真实读 `spacemit-k3` 表/装配档；`gate conventions` 兜底；通用 riscv64 腿不读 K3 表、不构成 K3 覆盖；RVA23 向量/AI 未验（另列可选官方工具链/Bianbu 3.x） | 真板启动/串口/外设/分区/OTA/功耗/时序全部待硬件；外设键全待器件；引导链与分区布局未定 | 到货按 S15 同纪律；不新增编号 |
| 树莓派 4B / 64-bit | `platforms`/`pi64-arm`（S32，原生 `ubuntu-24.04-arm`：`soc-profile-check.sh` 的 `pi4b_*` 读 `raspberry-pi-4` 表/档 + `install-smoke.sh` 真装）；`cross-artifacts` aarch64-musl、`arm64-deb` 结构门、`distro-smoke-arm`、`publish` build arm64（同架构通用腿，不构成 Pi 专属覆盖） | 真板启动/串口/外设（真麦/真舵机/电池 INA219 等）与 OTA/功耗/时序；W8 干净机器到能对话记录（S14-3）；真板已实测证据 0008/0010/0016/0017/0020，`soc/raspberry-pi-4.toml` 部分键待器件；同族 Pi 5 等未在册/评估中 | W8/S14（尾单）；外设/标定/OTA 另见 #7/#12/#17/#19/#10；不新增编号 |

**已知缺口两条**（下一轮补腿对象，不冒充已覆盖）：① 五族真板运行证据（ESP32 classic/S3、
RK3566、K1、K3、树莓派 4B）不属 CI 能力，归板上批次与证据册；树莓派 4B 真板/W8 干净机记录
同样归证据册与 §0.10 敞口，`pi64-arm` 只证原生 arm64 装机与 Pi 表/档装载；② Windows 独立工程门**部分收口**
（续轮十六起，续轮十八扩面）：
已覆盖 4 个可跨平台编译的工程（`rock3-tools/cli/rr3-mkmod` / `rock3-tools/cli/rr3-codegen` /
`rock3-tools/cli/rr3-ctl` / `rock3-tools/cli/rr3-pack`，Unix 专属动作各自 `cfg` 门控；rrctl 的 UDS
查询在非 Unix 如实返回"仅 Unix 可用"）；
`rock3-tools/harness/rr3-sentinel-harness` 依赖 `rr_ipc::transport::uart`（仅 linux/macos 编译，
raw termios），`rock3-base/ota/rr3-ota-ctl` 依赖 `rr-ota::bootenv`（模块实现按 `cfg(unix)`
收口，CLI 子命令尚无非 Unix 分支），`rock3-modules/*`、`rock3-tools/sim/rr3-sim`、`rock3-tools/services/rr3-bridge`
等依赖 UDS 或 HAL 实现面，按平台缺省不纳入 Windows 腿——纳入前先要它们各自具备
非 Unix 编译面。

## 点验矩阵出数入口：`matrix.sh`

[matrix.sh](platform/matrix.sh) 不改判据、只出数（0.0.5 批K H3/C12/C11）：按 architecture §12.6
七列（①字节契约 ②机制核编译面 ③供给自证 ④描述符装载 ⑤安全核生效 ⑥生命周期
⑦时序达标）把"本环境实跑了什么"记成一行矩阵，每行带环境指纹三件套（载体/镜像
+ `rustc -Vv` + 目标三元组）。`--strict` 口径下 SKIP/无载体计未跑、不放行（退 2）；
人工实测走 `--manual <列号> --evidence <仓内证据文件>` 回填（证据三样：环境指纹/
采样窗口与样本数/原始数据，缺一判证据不足；手测行不覆盖自动 FAIL 格）。
判据唯一真源仍是本目录各 `*.sh` 脚本，矩阵只是出数入口。

**CI 接线（0.0.5 批M MC-10 L-1）**：本脚本此前**无任何调用方**（不在 `check.sh`、不在任何工作流里），
0.0.5 批M 起由 `.github/workflows/integration.yml` 的 `matrix` job（ubuntu-latest）调用——**非 `--strict`**
（⑦ 时序达标无固定载体，默认口径如实记"未跑"、退 0；出现 FAIL 列才退 1），产出**人工搬进**
`rock3-docs/status.md` 矩阵行。出数 ≠ 判据：判据真源仍 `check.sh` 全步 + 本目录各专用门。
