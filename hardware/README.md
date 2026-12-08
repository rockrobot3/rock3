# hardware —— 硬件事实六域（ADR-0033）

本目录是物理世界的**纯数据**真值，按功能层组织、不按芯片建目录。固定六个域，每个域
只回答一个问题（`hardware/index.toml` 是唯一名册，没有索引条目的文件不生效）：

| 域 | 回答的问题 | 命名 |
|---|---|---|
| `soc/` | 这颗 SoC / 模组有哪些能力与约束 | `<vendor>-<soc>.toml` |
| `boards/` | 这块板有哪些板载件、连接器与电源树 | `<board>.toml` |
| `components/` | 这块板上装了哪些器件实例、如何选型与替代 | `<board>-<refdes>.toml` |
| `interconnects/` | 片间 / 板间链路如何连、地址与电平如何分配 | `<link-id>.toml` |
| `harnesses/` | 线束、连接器 pinout 与线序 | `<harness-id>.toml` |
| `machines/` | 一台整机由哪些 SoC / 板 / 器件 / 链路 / 线束组成 | `<machine>.toml` |

本批只落位 `machines/`；其余五域的事实表随后续批次迁入。装载期按装配单推导定位
（`<root>/hardware/machines/<machine>.toml`），与装配单同时校验，对不上即拒启动。
字段语义与九项判据见 [`machines/default.toml`](machines/default.toml) 头注——那份是
格式的唯一说明处。

## machines

`machines/` 扁平、不建机型子目录：每台机器一份 `<machine>.toml`，文件头两键
`kind`（`reference | product | rig | devkit`）与 `mode`（`host | rtos | bare`）。
接线 `[[wire]]` 记录就在该文件内，九字段语义不变（⑦ 判据仍由装载门读）。

| 文件 | kind | mode |
|---|---|---|
| `machines/default.toml` | `reference` | `host` |
| `machines/distro.toml` | `product` | `host` |
| `machines/pi4b-solo.toml` | `product` | `host` |
| `machines/esp32s3-mini.toml` | `product` | `rtos` |
| `machines/pi4b-host.toml` | `rig` | `host` |
| `machines/pi4b-board.toml` | `rig` | `rtos` |
| `machines/pi4b-host-esp32-classic.toml` | `rig` | `host` |
| `machines/pi4b-host-esp32s3.toml` | `rig` | `host` |
| `machines/esp32-mini.toml` | `devkit` | `rtos` |

### 轴档案（共享目录）

舵机行程档案独立分文件、放共享目录 `machines/axis/<machine>-<axis>.toml`（例如
`machines/axis/esp32-mini-pan.toml`）。它不是机型目录，不破坏 `machines/` 的扁平性；
行程与接线的变更原因不同，继续分文件。装载侧按文件名 `<machine>-` 前缀只取本机档案。

## 规则

- 新增机型 = 在 `machines/` 新建 `<machine>.toml`（含 `kind` / `mode`）并在
  `index.toml` 登记，**不改代码**；没有对应装配单的机型文件不生效。
- 电源与地一律显式登记（`[[wire]]`）；不可控电源线组（USB 枚举设备、SPI 模块）
  不立假线，在档头说明。
- 舵机行程是独立真值（`machines/axis/<machine>-<axis>.toml`），门 ⑨-e 保证"旧行程键名
  全仓零命中"，代码侧常量由 `rr3-codegen` 从该真值生成，重跑 diff 必须为空（门 ⑨-d）。
- 引脚级真值以装配单 `[pins]` 为准；`machines/` 只描述**线与供电**，不重复引脚分配。
