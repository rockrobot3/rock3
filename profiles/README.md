# profiles —— 装配单（能力格绑定真值）

本目录是"这台机器启用哪些能力、绑定到哪些件"的**纯数据**真值：零逻辑、零代码路径。
装载期由 rrd `--profile` 读取并逐格校验（缺格点名拒启动，fail-closed）；形状与
在册性由 `base/runtime/services/rr-registry/tests/contract/profile_*.rs` 钉死——新增/删除
一份装配单必须同批改那条 pin，否则契约测试红。

## 名册

`index.toml`（`schema = 1`）是装配单目录索引：每份装配单一条 `[[profile]]`，字段
`name` / `kind` / `mode` / `machine` / `file`，`file` 为仓根相对路径。四类落位：

| 目录 | kind | 说明 |
|---|---|---|
| `reference/` | `reference` | 参考机基线 |
| `products/` | `product` | 整机产品档（单板全链 / 末梢自治） |
| `rigs/` | `rig` | 台架编排档（宿主 + 板端点 + 双板） |
| `variants/` | `variant` | 发行版快路与裁剪变体 |

| 文件 | 形态 | mode | 说明 |
|---|---|---|---|
| `reference/default.toml` | RK3566 参考机 | host | 16 条绑定（body 12 + cognition 4）+ faces 6 模块，全绑定基线 |
| `variants/distro.toml` | 发行版快路 | host | 只绑 body 12；cognition 4 格缺位恰等于 brain provides 全集 |
| `rigs/pi4b-host.toml` | Pi 宿主 | host | 本机回放 + 显示 + WiFi + 认知；无 capture/vad/servo |
| `products/pi4b-solo.toml` | **Pi 4B 单板全链** | host | 本机麦、本机声卡、本机 pan 舵机、本机 OLED；独立整机 |
| `rigs/pi4b-board.toml` | Pi 当板端点 | rtos | rtos 双轴档，经桥与宿主配合（双板台架形态） |
| `rigs/pi4b-host-esp32-classic.toml` | 双板台架 | host | Pi 宿主 + classic 末梢，测试台架，不是目标形态 |
| `rigs/pi4b-host-esp32s3.toml` | 双板台架 | host | 同上，S3 末梢 |
| `variants/esp32-mini.toml` | 桥接微型 | rtos | 三格（capture/vad/servo），链路与认知都在宿主 |
| `products/esp32s3-mini.toml` | S3 末梢/自治档 | rtos | 板载双麦与双轴舵机；单板全链档的基座 |

## 规则

- 每份装配单顶层带 `machine = "<机型名>"`：rrd 据此定位
  `hardware/machines/<机型名>.toml` 与 `hardware/machines/axis/`，缺键即拒；命令行
  `--machine <名>` 可覆盖（物理机器 ≠ 装配档名时用）。

- `schema_version = 5`，`[runtime]` 段必填（缺即红）；字段字典唯一真源是
  [`../base/runtime/services/rr-registry/src/module.schema.toml`](../base/runtime/services/rr-registry/src/module.schema.toml)。
- **段形状**（2026-11-27 批85 十份逐份对表）：`[runtime]`（必填）→ `[platform]` →
  `[supplies]`（含 `[[supplies.domain]]` / `[supplies.budget]`）→ `[bindings]` →
  `[hardware]`（含 `[[pin]]`）→ `[enabled_slots]` → `[slots]`；**唯一可缺的段是 `[os]`**：
  它的 route 轴是 Linux 底座镜像路线，rtos 档不适用、rrd 装载也只收不读，缺省须在文件里
  写明理由（两份 MCU 装配单都这么写）。除 `[os]` 外任何一段缺失都算形状不合，fail-closed。
- 能力格坐标唯一真源是 [`../contracts/capability/slots.toml`](../contracts/capability/slots.toml)；装配单只能
  引用在册格位，不能自造名字。
- 每个芯片平台是**独立开发板**，没有主/副板：单板形态各自一份装配单，双板档只作台架。
- 部署档选择（哪份装配单装到哪台机器）见
  [`../docs/design/模块设计索引.md`](../docs/docs-rock/design/模块设计索引.md) 与 `docs/process/dev` 对应批次。
