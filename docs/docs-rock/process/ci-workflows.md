---
visibility: public
owner: rock3
review: 2026-12-08
---

# GitHub Actions 工作流（.github/workflows）

CI 单一事实源在 GitHub Actions（R30 裁定：atomgit 无流水线功能；R27 时代
`.gitcode/workflows/` 单真源路径作废，`.gitcode/` 已删除）。判据仍以
`tools/ci/*.sh` 为唯一真源，工作流只负责装工具、跑脚本、把失败压成注解。

## 作业组织（2026-11-17 结构治理，2026-11-27 批82 去手抄计数）

- **每条流水线 ≤ 10 个作业**（含矩阵腿的执行实例口径）。**现行条数不在这里抄**：
  唯一真源是 [`tools/ci/audit/workflows_audit.py`](../../../tools/ci/audit/workflows_audit.py)
  的 `REQUIRED_JOBS`（删/改一个 job 即红），job 名逐条列在下表。此前正文手抄过
  一组条数，随 job 增删漂成了两套数（2026-11-27 实测 gate 6 / integration 7 /
  platforms 7 / publish 4 / buildroot 3 / coverage 2）——这正是"会漂的数字不抄进
  文档"那条纪律的反面教材。**2026-12-01 批489 复发实证**：下表首列曾再抄一轮
  `(6)/(8)/(2)/(4)/(3)`，三处已漂——publish 实为 6（漏 distro-bundle /
  release-verify）、buildroot 实为 4（漏 scope）、release-anon 整行缺失；该轮
  已把首列计数整体删除，此后**首列只写文件名**，条数一律按 `REQUIRED_JOBS` 与
  `工作流文件` 现算。新作业先论证归属流水线，塞不下就拆新流水线，
  不回流"一条大 ci.yml"。
- **职责域七分**：门禁（gate）／平台（platforms）／集成（integration）／
  发布（publish）／出厂轨（buildroot）／覆盖率（coverage）／发布回读
  （release-anon），互不混装；缓存预算治理（cache-prune，批727）是辅助面——
  只按清单删除无生产者缓存键，不构建、不发制品。
- **触发面按需**：gate 永远全量（规约门含文档门 ⑤，不设路径过滤）；
  integration、platforms 与 hosts 对纯文档改动跳过（`paths-ignore: docs/**`、
  `**.md`——集成/平台/宿主面对文档零敏感，文档变化由 gate 全量把守；
  `workflows_audit` 按名钉住这三条的跳过面，批524 补上 hosts）；
  buildroot 按自身路径白名单触发；publish 只吃 tag / main。
- **缓存面口径**：`Swatinem/rust-cache` 一律显式 `workspaces:`（缺参即扫
  仓库根，本仓根无 `Cargo.toml`，等于空转）；凡跨多清单共写仓根
  target-dir（`/tmp/rr3-build`，见 `.cargo/config.toml`）的作业再加
  `cache-all-crates: "true"`，否则共享依赖每拍冷编。esp 工具链缓存在
  `.github/actions/esp-toolchain` 内三处，单点维护。预算实况以 `ci-status`
  的 CACHE 行为准（2026-12-07 复核：8.25/10 GB，esp 两键 5.91 占七成；
  余量小于单键 ≈2.96 GB，键换代的新键写入窗口可能瞬时越界触发 LRU，换代后
  一拍须核对 CACHE 行与 br-dl/rust 是否被误伤）。apt 安装（归档偶发单包
  404/索引滞后）统一走 `.github/actions/apt-retry`（三次有界重试，末次经
  log-digest 压注解）——workflow 只给包名、标题与日志名。托管 macOS 腿的依赖
  预取走 `tools/ci/lib/fetch.sh`（三次有界重试；2026-11-27 实测 runner 偶发
  `index.crates.io` DNS 解析失败，cargo 自带 retry 不覆盖解析失败）。
- **矩阵并行**：跨平台按芯片/架构拆腿（cross ×3、esp 按芯片 ×2、publish
  原生架构 ×2），fail-fast: false 保证单腿红不掩盖其余腿结论；host-macos
  **合并为单腿**（workspace + 独立工程串行，续轮二十五）——托管 macOS arm64
  执行位长期紧张，第二腿反复以 "The job was not acquired by Runner of type
  hosted" 被取消并把整个 run 判红；一个 job 只发一次执行位请求，覆盖不变，
  代价是该腿墙钟变长（超时上调到 75min）。**批518 起宿主两腿整体迁出
  `hosts.yml`**：争用仍会发生，但不再把芯片覆盖面（platforms）判红。
- **并发组**：全部流水线顶层 concurrency 同 ref 互踩即取消；publish 例外
  （cancel-in-progress: false，发布不可中断）。
- **死重不留**：构建不经过宿主侧的作业不装宿主工具链、不挂缓存
  （如 distro-smoke 全程在容器内）；大体量外部源码包按版本钉 key 缓存
  （如 buildroot dtb 门的内核 tarball），解包与补丁每拍重做保确定性。

| 工作流 | 作业 | 职责 |
|---|---|---|
| `gate.yml` | conventions / release / supply / alsa / ota-bundle / scripts | 门禁主线（与本地 `tools/ci/check.sh` 同一入口）：规约全步（含 rustfmt/clippy、质量度量与仓面卫生）、release 档溢出检查测试、supply 供应链审计（cargo-deny --strict，周程定时复核公告）、ALSA 真后端编译门、OTA bundle 装配门、脚本卫生与基线棘轮审计、SKIP 纪律自检、门禁步骤清单审计；`scripts` 逐件自检覆盖判据件（含批464 补入的依赖键形态核 / 部署包契约 / 多架构清单三件）。风格/lint 不单列 job：判据体只在 check.sh ①c/①d/④b，避免第二份 find/clippy 形状 |
| `platforms.yml` | cross-artifacts ×3 / riscv-image / arm64-deb / esp32-gates ×2 / esp32-classic-aux / autonomy-face / ipct003 | 跨平台与跨架构面：交叉编译矩阵、RISC-V 运行镜像构建门（交叉产物 → stage → QEMU 两段冒烟，不推送）、瑞芯微 aarch64 deb 结构门（交叉 gnu 六模块出 deb，正例 + 三条负例只验包结构与 ELF 架构，不冒充安装）、ESP32 专用门（含 autonomy/tts 双档构建腿 + 双芯片整片烧录镜像装配；classic 的辅助面——uart-echo / espidf-std / 哨兵 / act-sense——独立成腿，批511 拆出、批728 再平衡）、自治健康面真跑（30 s 模拟 + 复位闸门）、ipct003 跨架构对拍（--strict）。**宿主等价面已迁出**（批518）——本册只回答"每个芯片平台能不能编/能不能跑" |
| `hosts.yml` | host-windows / host-macos | 宿主等价面（批518 从 platforms 分出）：证明"同一份代码换个宿主仍成立"，**不计入芯片覆盖**。分册理由：macOS 执行位争用会让作业被取消并把整条 run 判 failure，留在 platforms 里等于用宿主容量给五芯片覆盖判红（2026-12-01 连续两拍实测）；判据与步骤原样搬家，入口仍由 `workflows_audit` 按 job 名钉住。**批736/737/738**：Windows 腿的独立工程"中性子集"（mkmodule / periph-mech / rr3-codegen / rr3-pack / rrctl）逐条入 `JOB_STEPS` 锚，删行即红；`rr3-sentinel-harness` 经审计不纳入（直接用 `rr_ipc::transport::uart`，Windows 无 termios 实现）；**批738** 起每个独立工程必须"真编或带理由排除"——`tools/ci/baseline/windows-indep-exclude.txt`（16 条）由 [windows_scope.py](../../../tools/ci/audit/windows_scope.py) 对账，未决策/重叠/账上多余/子集为空/坏行都红 |
| `integration.yml` | distro-smoke / install-smoke / ota-sign / rk3566-onboard / buildroot-assembly / sim-assemble / sim-chain / matrix | 集成面：deb 装机冒烟、装机器正例（真 deb → systemd 起 rrd → 真 bundle 换树 → 装机面漂移门正例 → 坏包回滚）、OTA 签名链、板面装配断言、装配与全链闭环演练（含 60s 稳态与阻塞面判据；稳态摘要缺失即红，批487 fail-closed）、点验矩阵出数；七条判据腿的脚本步骤统一经 `guarded-run`——失败压单行注解，匿名读面可归因（批450 补齐 ota-sign / rk3566-onboard / buildroot-assembly / sim-assemble / sim-chain 五腿） |
| `coverage.yml` | workspace / independent ×9 | 覆盖率观测面：周程/手动跑 `cargo llvm-cov`，workspace 与独立工程（六模块 + rrctl / ota-ctl / pack）分开出 summary，artifact 留存；非阻断，先积累趋势再决定 ratchet |
| `publish.yml` | build ×2 / build-riscv64 / merge / firmware / distro-bundle / release-verify | 发布面：原生架构双腿构建 + riscv64 交叉腿（QEMU）→ merge 去重（三架构）→ firmware 双芯片（release asset + ghcr OCI）→ distro-bundle（RK3566 快路轨 bundle：release 资产 + ghcr OCI + keyless 签名，批174）→ release-verify 发布总账（tag 窗齐套对拍）。批489 补记：本行此前只列四腿，漏记 distro-bundle / release-verify |
| `buildroot.yml` | scope / dtb-backport / image / release | Buildroot 装配轨：scope 做镜像面准入（`buildroot-scope.sh` 判定 + 七例自检，漏 `[buildroot-full]` 直接红，批351；自检由 gate 的 `scripts` 腿每次跑，判据脚本自身不在触发面，批557）→ dtb-backport（Linux 6.6 + v6.12 dts 回移编译）→ image（全量镜像 + 内容断言）→ release（tag 窗 oras 推 ghcr）。批489 补记：本行此前漏记 scope |
| `release-anon.yml` | anon | 发布面匿名回读（周程）：`release-verify.sh --tag auto --with-signature --classes image,firmware` 无凭据回读 ghcr 三架构镜像与固件资产；红经 error 注解压前 5 条 FAIL（判据仍在脚本）。批489 补记：本行此前整条缺失 |
| `cache-prune.yml` | prune | 缓存预算治理（批727）：按 `tools/ci/baseline/cache-prune.txt` 的「无生产者键前缀」清单删除对应缓存（每条带理由），机制在 `tools/ci/audit/cache_prune.py`（自检五例随 `check.sh` ⑲）。推送清单/机制/本文件即触发，也可手动 dispatch（`dry_run` 默认 false）；凭据只用仓库自带 `github.token`（job 级 `actions: write`），不需要长期 PAT。**不做按年龄的通用清扫**：低频但仍在用的工具链缓存被误删的代价是下次全量重下 |

**数值回传面（续轮二十八；续轮四十三起加丢帧面）**：job 日志匿名不可读（403 已实证），
check-run annotation 是唯一无需凭据的取数通道。`sim-chain` 的稳态摘要（`since_max` /
`peak_max` / `wd_min` / `fd` / `wr` / `slow` / `log_max_us` / `boot_max`）以 notice
注解回传（失败拍以 error + 失败拍摘要回传）；读法 = `GET /repos/{owner}/{repo}/
check-runs/{id}/annotations`，无需 token；取数收成单点
`python3 tools/ci/audit/ci_steady.py [--head <sha>] [--assert] [--summary <file|->]`（只读；
`--assert` 按定稿阈值逐键判据，缺键/越界退 3——积压丢帧/写超时/慢写必须为 0；
`log_max_us` 只观测不判（共享 runner 落盘峰值长尾，slow 计数已按 50ms 慢写线执法）；
`--summary` 判本地摘要，`sim-chain.sh` 在 job 内用它做硬门，越界即红——阈值口径见
status 的"实时性基线"段）。**周程 `release-anon` 同口径（2026-11-30 批393）**：job 日志
匿名不可读，故成功打 `notice`、失败把前 5 条 `FAIL` 行压成一条 `error` 注解（判据仍在
`release-verify.sh`，注解段只压缩输出），无凭据侧可据 check-run annotations 定位缺件/
签名问题。

## 版本纪律与发布点执法（2026-11-25）

版本唯一真源是仓根 `VERSION`（现 `0.0.8`），它只能在标题为 `release(vX.Y.Z)` 的提交内变更；
tag 与它同名并打在该提交上。atomgit 是主仓，github 是镜像仓（只借流水线），
tag 先推 atomgit 再镜像 github。口径全文见 [conventions §7 版本纪律](conventions.md)。

执法点只有一处：`tools/ci/lib/release-tag.sh`——publish 的五条产出腿
（build / build-riscv64 / merge / firmware / distro-bundle）与 buildroot 的 release 腿
都先调它取 `tag=` / `version=`；
tag 与 `VERSION` 不同源、或 tag 未指向 release 提交即非 0 退出，不出制品。firmware
腿 2026-11-27 批142 补齐（此前与 build 并行且只判 `refs/tags/v`，版本纪律可被绕开）。`workflow_dispatch`
与分支推送两条路径不做版本判定（它们不发 Release，行为不变）。自检
`release-tag.sh --self-test` 挂在 gate `scripts` job。

## 工具链

各工作流一律显式钉版 `toolchain: "1.100.0"`（`dtolnay/rust-toolchain` 的
with 入参），不依赖 runner 镜像预装版本；交叉 job 同时显式声明所需
`targets`。例外：`distro-smoke` 全程在 `rust:bookworm` 容器内构建，宿主侧
不编一行 Rust，故不装宿主工具链。本地开发者对应执行
`rustup toolchain install 1.100.0`（交叉目标按需 `rustup target add`）。

**ESP 腿镜像钉版与 pip 源策略（2026-12-02 批573，红 run `46779624330` 根因处置）**：
红的面是 `esp32-gates / ESP32（classic）` 的 clippy 首步——esp-idf-sys 的 build
script 每次构建都重跑 `idf_tools.py install-python-env`，该步走 pip；GitHub runner
不在国内，`PIP_INDEX_URL` 默认的国内镜像一旦被限流/屏蔽，整腿就红在
esp-idf-sys（表面症状是 "`cargo metadata` 在 `/tmp` 找不到 Cargo.toml"），而同
run 的 S3 / UART / ipct003 腿仍绿——归因跨三层、极易误判。时间线佐证外部源抖动：
同镜像的前 30 分钟 run 仍绿，00:31Z 起两连红。处置五条：① `tools/ci/lib/esp-env.sh`
按环境分策略——CI 显式用官方 PyPI，本地保留国内镜像，显式 `PIP_INDEX_URL`
永远优先；② 全部 ESP 工具链消费者（platforms 的 `esp32-gates` /
`esp32-classic-aux` / `ipct003`、integration 的 `matrix`、publish 的 `firmware`）
`runs-on` 钉
`ubuntu-24.04`（工具链敏感腿不跟 latest 漂移；IDF v5.2.2 的依赖轮子也未覆盖
Python 3.13/3.14；`matrix` 在护栏落地后即红，证明"漂移面不止一条腿"）；③
`esp-toolchain` 的缓存键带 `ImageOS`（镜像谱系隔离，旧
`python_env` 不跨镜像复用）；④ 动作内加 Python 版本护栏（>3.12 直接
`::error title=esp-python` fail-fast）；⑤ `guarded-run` 的信号词形补
`^Error:`/`^ERROR`（anyhow 与 pip 的错误是大写，旧词形只认 lowercase
`error`，这条真红的第一版注解因此丢了根因行）。**升级须同批复核五处，且
"ESP 工具链消费者必须钉受支持镜像"已由 `workflows_audit` 机器执法（批574）**：
任何引用 `./.github/actions/esp-toolchain` 的 job，`runs-on` 不是
`ubuntu-24.04`（或缺 runs-on）即红——批573 首轮只钉了 platforms 三条腿、
漏了 integration `matrix`，靠护栏才抓到；现在漏钉会在 gate 直接点名。

步序与每步判据见 `conventions.md` §2；脚本说明见
[`../../tools/ci/README.md`](../../../tools/ci/README.md)。

本文件的**结构判据**由 [`tools/ci/audit/workflows_audit.py`](../../../tools/ci/audit/workflows_audit.py)
在 gate `scripts` job 执法（工具链钉版 / 缓存参数 / 触发过滤 / 作业上限 / needs 图 /
并发语义 / 权限面 / 失败显形 / 五芯片矩阵腿 / 矩阵腿验证步骤（构建 / golden 对拍 /
ISA 单测 / 包契约 / 装机负例 / 执行冒烟 / 产物上传，批538/539 逐条入锚）/
作业覆盖契约 / 发布面与正式制品托管 / ESP 工具链消费者镜像钉版，批574），
政策变更须同批改脚本与自检夹具；本地 `check.sh` ⑲ 跑同一脚本的同样两步（自检 +
结构审计，批646），改 workflow 不再"本地绿、推送后红"。
**锚只认活行**（批540/541）：步骤被 `#` 注释掉
不算在场——旧实现按子串判，`# - run: …` 仍能让已死步骤继续"满足"锚；口径已下沉到
`workflow_common.live_needle`，结构面与发布面共用。**作业覆盖契约（2026-11-20 补，2026-11-27 批90 收编 coverage）**：gate /
integration / platforms / publish / buildroot / **coverage** 的 job 名按 `REQUIRED_JOBS` 钉住——
删一个 job 就是某类验证静默停跑，必须同批评审改表，不得只靠记忆。coverage 两头
（`workspace` / `independent`）是非阻断的观测面，但"非阻断"不等于"可以被悄悄摘掉"：
它此前不在契约表里，两个 job 一起消失没有任何判据会红。
**YAML/表达式语法面（2026-11-24 补盲）**：`workflows_audit` 是文本扫描器，workflow
被改坏缩进或表达式类型时 GitHub 会直接不跑/整文件失败，而文本判据仍绿——gate
`scripts` job 因此增 `actionlint`（官方 schema 解析；关 shellcheck/pyflakes，只留
语法与上下文判据）。现行基线 **actionlint 1.7.7**（`gate.yml` 的
`ACTIONLINT_VER` 单点，官方 release + sha256 校验）；升级走显式提交改该 env。

**五芯片覆盖（2026-11-20）**：`platforms.yml` 的 `cross-artifacts` 必须含
英特尔/AMD `x86_64-unknown-linux-gnu`、瑞芯微 `aarch64-unknown-linux-musl`、
进迭时空 `riscv64gc-unknown-linux-gnu` 三条腿；`esp32-gates` 必须含 `esp32` 与
`esp32s3` 两腿。矩阵腿是"该芯片环境仍被验证"的唯一回执，删除/改名即红。

**覆盖矩阵（2026-11-27 批74 落表；一格 = 该芯片在哪条腿、拿什么判据）**：

| 芯片 | 环境（target / 运行面） | 每次 push 的腿 | 发布面腿 | 判据 |
|---|---|---|---|---|
| 英特尔 / AMD（x86_64） | `x86_64-unknown-linux-gnu`（native，带 `with-brain`） | `platforms` / `cross-artifacts` 该腿 | `publish` / `build` amd64（`ubuntu-latest` 原生） | 交叉产物 + ISA 单测（`assert: any`）；发布腿过 `stage-image.sh` 与 `image-smoke.sh file\|run` |
| 瑞芯微 RK3566 | `aarch64-unknown-linux-musl`（static 断言）；板档另走 Buildroot 交叉树 | `cross-artifacts` 该腿 + `integration` / `rk3566-onboard`（静态点验）+ `buildroot-assembly` + `buildroot.yml` / `dtb-backport` | `publish` / `build` arm64（`ubuntu-24.04-arm` 原生）；`buildroot.yml` / `image` 出整机镜像 | musl 静态可执行断言；装机面装配断言；镜像六分区与内容断言（实烧仍缺载体，见 status 敞口 6） |
| 进迭时空（SpacemiT K1/K3） | `riscv64gc-unknown-linux-gnu`（apt 交叉 gcc + QEMU） | `cross-artifacts` 该腿 + `platforms` / `riscv-image`（交叉产物 → stage → QEMU 两段冒烟，不推送） | `publish` / `build-riscv64`（同一脚本 `--push`） | ISA 单测（`assert: any`）+ 镜像文件面/运行面冒烟；合并清单三架构集合判等 |
| ESP32（classic，xtensa LX6） | `esp32` 工具链（espup + ESP-IDF 5.2.2） | `platforms` / `esp32-gates` 该腿（periph-base + 整片镜像装配）＋ `esp32-classic-aux` 腿（uart/std/哨兵/act-sense，批511 拆、批728 再平衡） | `publish` / `firmware`：classic `safe` ELF + 整片 + bootloader | **五门**（`{chip}-periph-base` 外设底座编译 / `esp-uart-echo` 板级回环夹具 / `espidf-std` 构建链冒烟 / `espidf-sentinel` 机制核真板消费者 / `{chip}-act-sense` 执行+感知编译）经 `guarded-run` 执行，任一 SKIP 在 CI 内即红（`skip.sh` 口径）+ 整片镜像装配的三点 magic 与尺寸 fail-closed；实板回执见证据 0014 |
| ESP32-S3（N16R8，xtensa LX7） | `esp32s3` 工具链（同上） | `esp32-gates` 该腿 | `publish` / `firmware`：S3 `full`（`esp32s3,autonomy,tts`）+ 同版 bootloader | S3 面两门（`esp32s3-periph-base` 含整片 16MB 装配 / `act-sense` 的 S3 check 对拍；classic 专属三门不在本腿）+ 上传 `esp32s3-solo-firmware`（release/debug 两档）；实板回执见证据 0018/0019/0021/0022 |

两条口径写明，免得矩阵被读成"六芯片"：**英特尔与 AMD 同属 `x86_64`**，一条腿覆盖两家，
不造两条同 target 的重复腿——但**如实记边界**：该腿跑在 GitHub 的 `ubuntu-latest`（x86_64 宿主），
AMD 没有独立的 runner 回执，"AMD 上能跑"今天的证据只到"instruction set 与内核 ABI 相同"这一档；
**Windows/macOS 腿是宿主等价面**（`host-windows` /
`host-macos`，批518 起住 `hosts.yml`），证明"同一份代码换个宿主仍成立"，不计入芯片覆盖。

**参考平台树莓派 4B 不占上表格**（批503 补记）：它不在五大目标芯片内，CI 里也没有
专属腿——其可编面只由 `cross-artifacts` 的 aarch64-musl 腿与 `arm64-deb` 的同架构
出包结构门间接覆盖，板上回执全在证据（0.0.6 真板 / 证据 0016）。六列缺口见
[平台接入成熟度](../design/平台接入成熟度.md)。

另有两腿不按芯片归属、但构成芯片证据：`ipct003`（x86_64 + QEMU arm64/riscv64 +
xtensa 四路 `--strict` 逐字节对拍，任一 SKIP 即不放行；2026-11-27 批94 起该脚本的 SKIP
汇总也认 `CI=true`，与 `tools/ci/lib/skip.sh` 同口径——调用方忘加 `--strict` 也不会绿）与 `autonomy-face`（在宿主机真跑
自治健康面判据，验证的是 S3 档共用的健康面机制，不是 S3 编译面）。
**brain 产物面（同日）**：有目标 C 工具链的腿（原生 x86_64、apt 交叉 riscv64）
带 `with-brain` 构建 `rr3-brain` 并单独上传；瑞芯微 musl 腿走 rust-lld 无目标 C
工具链，brain 的 ureq+rustls(ring) 归板上原生构建——覆盖差异由矩阵 `extra`
数据位表达，脚本机制只有一份。**riscv-image 腿（同日）**：在每次 push 上把
riscv64 发布镜像路径跑通（交叉产物 → `rr3-pack` stage → QEMU `docker build`
→ 文件面/运行面两段冒烟），不推送 ghcr；`publish.yml` 的 `build-riscv64` 腿
复用同一脚本，tag/main 时推送并把 riscv64 并入三架构清单（merge 判据同步）。
**发布面判据（2026-11-20 补）**：`build` 矩阵必须同时含 amd64/arm64 原生腿
（`ubuntu-24.04-arm`），且必须经 `stage-image.sh` 铺根与 `image-smoke.sh file|run`
两段冒烟；`build-riscv64` 必须复用 `build-riscv-image.sh --push` 并推送；`merge`
必须对合并清单再跑 `image-smoke.sh file`；`firmware` 的 S3 档须同时带目标三元组、
`MCU=esp32s3` 与 `esp32s3` feature——原生腿/发布路径/装机面验证/芯片档任一缩水即红。
**证明面（2026-11-24 补）**：三条镜像腿以 `docker buildx build --push` 构建并附
`--provenance=mode=max --sbom=true`，单架构清单各带 provenance + SBOM attestation
（`docker build` 直推不会产生）；窗口判据按 attestation manifest 内的 in-toto 谓词
（SLSA provenance + SPDX SBOM，`release-verify.sh` 内建），不数入口条数。
**签名（2026-11-25 接入）**：`merge` 对合并 index digest、`firmware` 对固件 OCI
digest 执行 cosign keyless 签名（`id-token: write`，cosign 固定 v2.6.5），并在同一步
做正/负身份验证（错误 identity 必须被拒）；签名只对 `refs/tags/v*` 执行。身份约束
与验证命令见 runbook B.1；设计接入不等于已验证，正式 tag 回执前 status 仍记敞口。
S3 门的 ⑨ release 与 `firmware` job 逐字同参（`esp32s3,autonomy,tts`），并在产出树
断言同版 bootloader：tag 不是该形态的首次 release 编译。
**固件制品（同日；2026-11-22 补同版 bootloader）**：tag 发布的 `firmware` job
同批构建 classic `safe`（默认档）与 ESP32-S3 `full`（`esp32s3,autonomy,tts`）
release ELF，并从同一 IDF 5.2.2 构建树取两份 `bootloader.bin`——**ELF 不内嵌
bootloader/分区表**，espflash 未显式给 `--bootloader` 时用它自带的镜像（版本
与 app 不保证一致）。资产集 = 双 ELF + 双整片镜像 + 双 bootloader + `rr3-partitions.csv` +
`FLASHING.md` + sha256 清单；release asset 无凭据可下载，同时以 oras 推
`ghcr.io/<owner>/rockrobot3-firmware:<tag>`（不可变标签），五类芯片的正式发布
制品从此全部落在 ghcr。**资产集缺一即红**（`workflows_audit` 的 firmware 断言
与 `fail_on_unmatched_files` 双重拦截）。**制品托管审计（同日补）**：
`buildroot.yml` 的 `release` 腿必须 tag 门（`refs/tags/v`）、登录 ghcr、带
`packages: write`，并以 oras 推 `rockrobot3-ota` 与 `rockrobot3-buildroot`；
正式制品只发 release asset 不进 ghcr 即红。

**distro bundle（2026-11-27 批174）**：tag 发布的 `distro-bundle` job 用与 platforms
aarch64 腿同一套步骤出 RK3566 快路轨的版本化 bundle（`cross-artifacts` → `pack-bundle`
→ `bundle-contract` 的 A10 断言），release 资产为
`rockrobot3-distro-<ver>-aarch64.tar.gz` 与 `distro-sha256.txt`，并以 oras 推
`ghcr.io/<owner>/rockrobot3-distro:<tag>`（不可变标签 + keyless 签名）。构建/断言两步
逐推已在 platforms 腿实跑，发布腿只多双载体与签名；`workflows_audit` 钉住"出包判据
同源 / 双载体托管 / sha256 / tag 门 / permissions"五面，缺一即红。
**齐套总账（2026-11-27 批179）**：`release-verify` 作业等 `merge`/`firmware`/`distro-bundle`
全部完成后，用 `tools/ci/lib/release-verify.sh --classes image,firmware,distro` 回读三类
（三架构、attestation≥2、成员清单、distro artifactType）；`buildroot.yml` 的 `release`
作业推完 OTA/buildroot 后以 `--classes ota,buildroot` 自核。两条流水线各记各的账，
小时级 buildroot 不再拖住 publish；操作者用默认五类口径做发版后总检。
**周程匿名回读（批196 拆出独立文件）**：`release-anon.yml` 每周一 03:00 UTC 与手动可跑，
只读、不登录：`--tag auto --with-signature --classes image,firmware`——校验已发布最新
正式版的三架构、证明面、固件九件与 keyless 签名；手动复跑不再需要拉五芯片全矩阵。

**distro 首次发布的前置（2026-12-06 批704 审计，只读）**：机制面已同源，无需改码——
`publish.yml` 的资产名取 `steps.meta.outputs.version`（`VERSION` 去 `v`，如 `0.0.9`），
`release-verify` 的 `need_titles` 取 `TAG#v`（同值）；OCI 标签两边都用 `v<VER>`
（`publish` 用 `github.ref_name`、总账用 `--tag`），`artifactType` 与签名 identity 正则
也逐字对齐。**真正的前置是包可见性**：ghcr 首次推送出来的包默认**私有**，改
visibility 只能人工在包设置里做（`GITHUB_TOKEN` 无权改），CI 永远不可能自愈。
故首次 `v*` 发布后按此序收口：① `distro-bundle` 绿且 release 资产两件在册；
② 包设置把 `rockrobot3-distro` 改 public；③ 才把 `release-anon.yml` 的 `--classes`
扩到含 distro（批345 的触发条件）。在 ② 之前扩面，匿名回读会以 403 报**未定**而不是
假绿——本轮已让 `release-verify` 在非 404 拒绝时补一行 `NOTE`（403 常见原因＝包私有），
把"私有"与"没发"分开说。

**整片烧录镜像（2026-11-26 补）**：classic safe 与 S3 full 各出单文件整片镜像
（4 MB / 16 MB，bootloader + 分区表 + app，`write_flash 0x0` 直烧），由
`tools/deploy/image-esp32.sh` 装配并自检三点 magic 与整片尺寸；espflash 固定
4.6.0 官方预编译件 + sha256（`cargo install` 慢且版本漂移不可见）。同一脚本在
`platforms` 双芯片腿逐推执行（制品 `esp32-classic-merged-image` /
`esp32s3-merged-image`），发布面只多"进资产集 + oras"两步——装配参数漂移在
推送时就红，不等 tag 才发现。
**缓存键治理（2026-11-22 v0.0.16 实锤）**：`actions/cache` 的 key **禁止逗号**；
esp-toolchain 的 `targets` 允许逗号（espup 语法），归一必须在 action 内做
（逗号→短横），不得让调用方各自清洗。组合档键**现行**为
`esp-ubuntu24-esp32-esp32s3-v0.17.1-idf5.2.2`（批573 起镜像谱系 `ImageOS` 进键，
见下段预算实测）；原文记的 `esp-Linux-…` 是批573 **之前**的字面，今天只有 legacy
缓存还带它，无生产者。单 target 键字面不变、既有缓存不失效。

**缓存预算（2026-12-06 批694 实测，`/actions/caches` 匿名可读）**：总量
**9.76 / 10 GB（98%）**，40 条全在 `dev/hubs-01`；分族 esp 8.64（88.5%）/
rust 0.79 / apt 0.31 / docker 0.03。唯一异常项是**批573 前的旧键**
`esp-Linux-esp32-v0.17.1-idf5.2.2`（2.70 GB，末次访问 12-02）——现行键带
`ImageOS`（`esp-ubuntu24-esp32…` 与 `…-esp32s3…`），旧键已无生产者；GitHub 按
"7 天未访问即驱逐"会在 12-09 前后自然释放，届时约 **7.06 GB（71%）**。删除需仓
写权限，本轮不做、也不冒充已清。`rust-cache` 的 `host-macos` 一对 69.6 MB 是
Swatinem 按 job 前缀分键的正常结果，不是重复泄漏。**机制面**：`ci-status.sh` 每拍
打印 `CACHE` 行（判据 `tools/ci/lib/ci_cache.py`，越 90% 追加告警）——预算打满后
`actions/cache` 写入失败**不报错**，构建退化为冷编而 run 仍是绿的，唯一症状是
"这拍突然慢了"；该行只诊断、不改退出码，把预算从"事后推断"变成"可读数字"。
**批707 分族与预计**：分族改前缀表（`esp-` 工具链 / `cargo-esp` 注册表 / `v0-rust` /
`apt` / `linux-` 内核源 / `docker.io`），同一份响应读作 esp 8.61 / rust 0.79 /
apt 0.31 / kernel 0.14 / docker 0.03 / cargo 0.03——`cargo-esp-…`（crates 注册表）
此前被"键里含 esp"误并入工具链族，掩盖真正的大头；越线行追加驱逐预计
（`最旧键 N 天未访问，预计 M 天后释放 X GB`，M = max(0, 7−N)），把"先清陈旧大键"
从口号变成带时间与体量的可执行建议。删除仍需仓写权限，本批不动键。
**批709 新族与超预算事实**：buildroot 第 14 拍（run `47589148993`，80.8 min，24 步
全 success，artifact 209,988,182 B）写出 `br-dl-2024.02.11-<defconfig 哈希>`
（1.05 GB）——`DL_DIR` 缓存，按 defconfig 哈希钉键、`restore-keys` 跨配置复用；
总量随之 9.90→**10.95/10 GB（110%）**。该族此前并入"其他"，现单列 `br-dl`，读数
esp 8.61 / br-dl 1.05 / rust 0.79 / apt 0.31 / kernel 0.14 / docker 0.03 / cargo 0.03。
键法不改：去掉哈希会让配置变更后的新包源无法落缓存（精确命中时 action 不保存），
是设计而非缺陷；超预算由 GitHub LRU 驱逐承接，旧 esp 键约 12-09 释放后 ≈8.25 GB（82%）。
**批727 出清机制（不靠等 7 天）**：本地无 GitHub 写凭据（无 `gh`、无
`hosts.yml`/`.netrc`/`GITHUB_TOKEN`；GitHub MCP 工具面也没有 actions/caches 管理），
所以治理动作放进流水线内、用仓库自带的 `github.token`（job 级 `actions: write`）：
政策是 `tools/ci/baseline/cache-prune.txt`（`<键前缀> | <理由>`，只列**已无生产者**
的键），机制是 `tools/ci/audit/cache_prune.py`（`--list`/`--dry-run`/`--self-test`，
纯 stdlib），工作流 `cache-prune.yml` 只在清单/机制/自身变更时跑（或手动 dispatch）。
设计上**不做按年龄的通用清扫**——低频但仍在用的 `br-dl`/工具链缓存被误删，代价是
下次全量重下；`actions/cache` 精确命中时不保存，清对了也会在下次使用后重新落键。
清单解析/前缀匹配是删除动作的唯一判据，自检接在 `check.sh` ⑲（删除是破坏性动作，
错一行就误删在用键）。

**时长基线（2026-11-27 立，只作评审基线、不成门）**：run 墙钟是"变慢"最早可见的信号；
job 日志匿名不可读（403），故只记 run 级时长，**不宣称缓存命中率**。取证快照
（2026-11-27，`dev/hubs-01`）：

| 工作流 | 档 | 墙钟 | 取证 head |
|---|---|---|---|
| gate | 全量 | 3.9–4.0 min | `f253cd7a` / `b5f85c6` |
| integration | 全量 | 4.4–4.5 min | `f3ca761d` / `6745648` |
| platforms | 11 条腿（8 个 job，矩阵展开） | 12.9–15.1 min | `f3ca761d` / `6745648` |
| buildroot | 日常 dtb 腿 | 0.6–1.1 min | `8ef6a518` 等五次 |
| buildroot | 全量镜像腿（tag/dispatch/`[buildroot-full]`） | 86.9 min | `a76eac4e`（`v0.0.8`） |
| publish | 发布 | 9.9 min | `v0.0.8` |

读法：越过区间上沿 50% 先在评审里问"腿数变了还是缓存失效了"，不先改判据；buildroot
日常 1 分钟级是**dtb 腿**的时长，全量镜像腿受 `if:` 门控，两者不可互相冒充。**2026-12-01
批486 起耗时不再往本文抄第二份**：`ci-status.sh` 每拍打印 `SLOW  最慢腿 <作业名> N.N min`
（与 `CHIPS` 同一份 platforms jobs 响应，零额外请求）——漂移看巡检输出；**批511 拆腿前**
已实测的最慢腿是 `esp32-gates / ESP32（classic）`（13.6–19.1 min，`cargo_cache=hit`、
`target=4.6G`，慢在编译量本身；逐门耗时：periph-base ≈6.1 min ＋ uart-echo ≈6.4 min
＋ 其余三门合计 ≈4.3 min）。**批511 起** uart-echo 独立成 classic 辅助腿
（批728 更名 `esp32-classic-aux`，见下段）与 classic 腿并行；拆腿后的最慢腿以
`SLOW` 行实测为准，不在此预写数字。

（匿名 REST，只读）：

```bash
python3 - <<'PY'
import json,urllib.request
from datetime import datetime
h={'Accept':'application/vnd.github+json'}
u="https://api.github.com/repos/rockrobot3/rockrobot3/actions/workflows"
for wf in ['gate.yml','integration.yml','platforms.yml','buildroot.yml','publish.yml']:
    r=json.load(urllib.request.urlopen(urllib.request.Request(f"{u}/{wf}/runs?branch=dev%2Fhubs-01&per_page=5",headers=h)))
    for w in r['workflow_runs']:
        c=datetime.fromisoformat(w['created_at'].replace('Z','+00:00'))
        e=datetime.fromisoformat(w['updated_at'].replace('Z','+00:00'))
        print(wf, w['head_sha'][:8], w['conclusion'], f"{(e-c).total_seconds()/60:.1f}min")
PY
```

**classic 腿再拆的评估（2026-12-06 批703，结论：不拆）**：批511 后 classic 腿仍是最
慢腿（`SLOW` 实测 12.5 min，S3 6.8 min），账面上还剩"periph-base ≈6.1 / 其余三门
≈4.3"两段可并行，理论上限省 ≈4 min。但每拆一个新作业要重付一次固定开销——checkout
＋ crates 注册表缓存 ＋ esp 工具链还原 ＋ espflash 安装 ≈1.5–2 min，**净收益 ≤2 min**；
代价是三件：① platforms 现有 9 个作业，CI 结构纪律的上限是 10，这一刀之后就没有
余量给后续平台腿；② 新作业的显示名要进五芯片覆盖判据（`ci_jobs.CHIP_LEGS` 按作业名
前缀配对）与 `workflow_catalog` 的判据入口锚，等于为了 2 分钟去动平台覆盖的执法面；
③ 缓存面上 esp 工具链已按 target 分键（esp32 / esp32s3 各一份），拆作业不减少还原量。
**重估触发条件**：platforms 最慢腿 >15 min，或作业上限放宽到 12。在那之前，
"慢在编译量本身"只能靠减编译面（feature 档合并、增量缓存命中）解决，不靠拆腿。
**批728 复核（结论改为"现有两腿配平"，仍不新增作业）**：run `47651969702`
（head `104b138`）逐 step 实测 classic 9:00 = 固定开销 1:11（setup 3s / checkout
4s / crates 缓存 4s / rust 9s / esp 工具链 51s）＋ periph-base 5:03 ＋ espidf-std
53s ＋ 哨兵 52s ＋ act-sense 48s ＋ 上传 7s；S3 6:45（periph-base 4:46 ＋
act-sense 53s）；uart 2:06（固定 74s ＋ uart 52s）。"新增作业"的否决理由不变，
但把 classic 三门平移到既有 uart 腿不付第二份固定开销：该腿更名
`esp32-classic-aux`，承接 uart-echo ＋ std ＋ 哨兵 ＋ act-sense(classic)；
classic 具名腿只剩 periph-base 与整片镜像。判据一条不删、产物不搬家、作业数不变。
**落地实测（run `47662760168`，head `c85fb50f`）**：aux 4.5 min（uart 45s ＋ std
77s ＋ 哨兵 54s ＋ act-sense 45s 四门全过）、classic 7.7 min（periph-base 6.65
——同门前拍 5.05，共享 runner 波动）、S3 7.4 min；platforms 墙钟 9.0→**7.8 min**。
结构性节省是 153s（三门不再串在 classic 路径：若不迁，本拍 classic 应 ~10.3 min）；
墙钟读数同时受 periph-base 编译在共享 runner 的波动影响，不把 7.8 全归因于配平。
代价：classic 三门不再挂在五芯片具名腿前缀下（与 511 拆出的 uart 同款；workflow
结论与 RED-JOB 行仍点名到腿/步骤，`CHIPS` 只判具名腿覆盖）。
**第二拍（注释订正头 `8d36f2a1`，run `47663807400`）**：classic 8.7 / aux 4.6 /
S3 7.0 / 墙钟 8.8——periph-base 在更慢宿主上约 7.5 min，证明配平省的是固定的
153s 串行门，而绝对墙钟的主项仍是 periph-base 编译量（实测 5.0–7.5 min 波动）。
**下一触发**：若 aux 或 S3 涨到 >8 min，或 periph-base 稳定 >7 min，再评估
target 缓存（4.6 GB 超预算，暂不可行）或减 periph-base 编译量。
**批729 逐档计时（只观测，不进判据）**：`esp-env.sh` 增 `rr3_esp_step` /
`rr3_esp_time_note`，两门每个构建档套计时，收尾以
`::notice title=esp-build-time::<门> total=… clippy=… …` 公开回传（job 日志
匿名 403，注解是唯一公开面）。首拍 run `47666457335`（head `ff7c8247`）：
classic total=453s = clippy 146 ＋ debug 97 ＋ release 138 ＋ 其余六档合计 72；
S3 total=409s = clippy 132 ＋ debug 88 ＋ release 128 ＋ 其余 61。**审计结论**：
三个大头都是必要面（all-targets clippy -D warnings、debug 产物、release 生产档），
便宜档合计仅 ~72s——删 feature 档换不来分钟级收益且会丢覆盖；target 树 4.6 GB
超缓存预算。要把 periph-base 再压到 5 min 内，只剩"拆分必要面到并行作业"或
"放宽缓存预算"两条路，两者都先动作业上限/预算，暂不做。此后每拍读
`esp-build-time` 注解即可发现哪一档漂移。
**第二拍（run `47669974890`，head `6c1ffc2`）**：classic total=300s（clippy 100 /
debug 59 / release 87 / 其余六档 54）、S3 total=297s（clippy 99 / debug 61 /
release 91 / 其余 46）——三头占比约 82%，与首拍一致；绝对墙钟 453→300s 的差
来自宿主快慢（门与档完全同一份）。结论不变：无可安全删除的档，target 缓存仍
超预算。（后续 run `a85b5d5` 又见 S3 9.2 min，进一步印证宿主波动是主项。）
**读口（批739）**：`python3 tools/ci/audit/esp_times.py --run <id>`（或
`--head <sha>`）按 run 取两条腿的逐档行；结果缓存 1 小时
（`$TMPDIR/rr3-ci-esp-times/<run>.txt`），重复巡检零额外请求；自检 2 例随
`check.sh` ⑲。

**运行时基线（2026-11-24 弃用面巡检）**：GitHub 已强制 Node 24 运行 action，
Node 20 档引用会在 annotations 里持续告警并将于后续移除。现行矩阵（真源 =
`tools/ci/audit/workflow_rules.py` 的 `ACTION_MATRIX`）：`actions/cache@v5`、
`docker/login-action@v4`、`docker/setup-buildx-action@v4`、
`softprops/action-gh-release@v3`（release 路径三件原本只在 tag 时执行，告警此前
未暴露）；`setup-buildx@v4` 移除的输入本仓未使用，升级无行为变化。升级动作
仍走"显式提交改矩阵 + 同批换引用"，与 rust-toolchain 钉版同一纪律。

**发布触发（需仓库凭据，本地不可代劳）**：正式发布 = 一次 tag 事件，两条前提：

1. 仓库 Secrets 配置 `RR3_OTA_SIGNING_KEY`（64 hex）——`buildroot` 发布腿缺它即
   fail-closed（设计如此，不降级为未签名）；
2. tag 必须与 `VERSION` 同源且指向 `release(vX.Y.Z)` 提交（`release-tag.sh` 执法）：

```bash
git commit --allow-empty -m 'release(v0.0.8)：<发布说明>'
git tag v0.0.8 && git push origin v0.0.8 && git push github v0.0.8
```

验证（匿名可读的部分）：`gh api repos/<owner>/rockrobot3/actions/runs` 看 publish /
buildroot 两条流水线；`oras manifest fetch ghcr.io/<owner>/rockrobot3-firmware:v0.0.8`
与 `rockrobot3-ota` / `rockrobot3-buildroot` 同标签 `v<VER>`（v0.0.8 首发时后两者
漏 `v` 前缀、以 `0.0.8` 名留存，此后统一）。不带凭据时可用 `workflow_dispatch`
输入 `edge` 只验运行镜像腿（不产 Release、不签名）。

**权限与失败显形（2026-11-18 续轮十六）**：

- 每个 workflow 必须有顶层 `permissions:`，至少 `contents: read`，不得
  `write-all`；publish 需要 `packages: write` 的按需声明，job 级额外授权
  （如 release 写）写在 job 上，不放大到整个 workflow。
- 任何 `continue-on-error` 非 `false` 即红：漂红巡检与门禁都读退出码，掩码
  等于把治理面掏空；需要"允许失败"的探针应显式落 `|| true` 并自行点名，不走
  `continue-on-error`。
- **失败摘要单点**：`guarded-run`（ESP/集成腿）与 gate/buildroot/apt-retry 的
  失败注解统一走 `tools/ci/lib/log-digest.sh`——信号词形与上下文行数由调用方给
  （`--sig`/`--ctx`），信号提取/噪音过滤/单行注解/900 字符上限只有一份
  （2026-12-01 批455 收敛；此前 guarded-run 内联一份 grep 模板）。

**失败取证（无凭据，2026-12-04 批660 定稿）**：job 日志匿名不可读
（`GET /repos/{owner}/{repo}/actions/jobs/{id}/logs` → 403 `Must have admin rights`），
**check-run annotations 是唯一公开文本面**。归因按四步走，不靠猜：

1. `GET /repos/{owner}/{repo}/actions/runs?head_sha=<sha>` —— 找红 workflow 的 run id；
2. `GET /repos/{owner}/{repo}/actions/runs/{run_id}/jobs` —— 拿 job 名、结论与失败
   step 名（`cancelled` 与 `failure` 在这里第一次分开）；
3. `GET /repos/{owner}/{repo}/commits/{sha}/check-runs` —— 按 job 名找 check-run id
   （如 `release`、`host-macos`、`platforms`）；
4. `GET /repos/{owner}/{repo}/check-runs/{check_run_id}/annotations` —— 读 `title` +
   `message`：标题前缀即腿名，消息是失败摘要（用例名 / panic 位置 / 末段日志）。

实测（批659）：gate 的 `release` 腿红，注解直接给出
`test transport::uart::tests::conn::write_timeout_cancel_blocks ... FAILED` 与
`conn.rs:214:10`——无需本地复现即可定位。**教训**：批650 的 hosts 红当时按"日志
403 不可读"走了本地复现，其实注解一直在（`host-macos` 标题）；取证第一步应先读
注解，再谈复现。

**一键路径（批661）**：`bash tools/ci/ci-status.sh --head <sha>` 已把上面四步与
作业级点名、注解原文收成一条命令——按 `head_sha` 直查历史头（不依赖分支最新
窗口；滑出 20 条后仍可审计），跳过周程/远端面，只回答该头结论；红头 rc=1、
未定 rc=2。实证 `bc5df39` 的 gate release 红，输出与手工四步逐字一致。手工四步
保留为交叉核对与脚本失效时的兜底。

**注解覆盖面（同批审计）**：阻断性 workflow 的每个可红 step 都自带注解；按册列
标题前缀（`title=`）：

| workflow | 标题前缀 | 形状 |
|---|---|---|
| gate | `check.sh` / `release-test` / `supply` / `alsa` / `alsa-test` / `ota-build` / `actionlint*` / `rrd-supervise-*` / `ota-*` | digest 压单行 + 末段回显 |
| hosts | `host-macos` / `host-macos-tail` / `host-macos-indep($m)` / `windows-test` / `windows-*` | 逐腿内联 grep（两宿主同款） |
| integration | `matrix` 等（`guarded-run` 传标题） | guarded-run → digest |
| platforms | `platform-build` / `platform-run` / `chip-contract` / `riscv-image` / `esp-*` / `install-guard` | guarded-run / digest |
| buildroot | `br-*` / `stage-build` / `dtb-*` / `ota-build` | digest |
| publish | `fw-*` / `build-*` / `distro-*` / `cosign-*` / `release-verify` | 内联 `::error` |
| release-anon | `release-anon` | notice / error |

`coverage.yml` 非阻断（趋势观测，不染红），无注解是有意为之。新 workflow 若引入
可红 step，必须给 `::error` 注解（标题点名腿）——否则匿名侧只能看到"exit code 1"，
失败取证退化成猜。

**供应链公告红的处置（2026-11-30 批372 实证）**：`supply` job 拉
rustsec/advisory-db 的最新公告，**上游发新公告即可让推送变红**（本轮
RUSTSEC-2026-0620：curve25519-dalek AVX-512 标量乘缺陷，`patched ≥ 5.1.0`）。
处置按序三步，不跳步：

1. **取公告原文判影响面**：读 `crates/<包>/<ID>.md` 的 `[versions] patched/unaffected`
   与触发条件（架构 / 特性 / 工具链），逐条写下"本项目构建是否满足触发面"，
   不凭印象。
2. **优先按根因升级**：找直接依赖里能拉到 patched 版本的路径（本轮
   `ed25519-dalek` 2.2 → 3.0 拉到 curve25519-dalek 5.1.0）；先核对 API 同形与
   features 差异，再改锁文件；判据 = gate 全量 + 相关正负例腿（OTA 签名/验签）。
3. **只有"升级不可行"才登记 ignore**：`.cargo/deny.toml` 的 `[advisories].ignore`
   须带理由（为何本构建不触发、升级阻塞点、复审条件）随评审入库；不得静默
   关闭整类公告。

反例口径：本轮曾考虑"stable 构建不触发 AVX-512，直接 ignore"——被否：签名实现
是发布面的安全依赖，清依赖比留豁免稳；与"不打补丁式修复"同一纪律。

**门禁的确定性执行入口始终是本地 `bash tools/ci/check.sh`**——合入前必须
本地跑绿，不依赖远端流水线。
