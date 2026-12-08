---
visibility: public
owner: rock3
review: 2026-12-08
---

# UART 写预算定档表

本表是"哪些 `Rr3UartConn` 所有者定档写预算、哪些有意不定档"的唯一权威落点
（批658 收口）。机制面在 `base/runtime/protocols/rr-ipc/src/transport/uart.rs`：
`rr3_wr_timeout_ms(ms)` 置 per-conn 预算（`0` 取消；缺省 `None` = 纯阻塞语义）。
置档后每次落笔临时切 `O_NONBLOCK`，以 write 自身 `EAGAIN` 为唯一"队列满"判据、
按 1ms 步进等到预算耗尽 → `TimedOut`（文案点名"对端不消费"），完毕恢复阻塞档。
**为什么不用 `poll(POLLOUT)` 预判**：macOS pty 实测会谎报可写（队列已满仍置位），
阻塞写随即挂死（批652 现场，`rr3_write_nb` 注记同源）。

## 1 定档表

| 所有者 | 开口/定档单点（符号锚定） | 预算 | 理由 | 判据 |
|---|---|---|---|---|
| `rr-hal` ESP32 外设桥请求面 | `esp32_uart.rs` 的 `rr3_conn_ready`（`RR3_WRITE_WAIT_MS`） | 1000ms | 请求/应答同步往返；读侧已有 5s 应答窗，写失败报废连接重开 | rr-ipc `write_timeout_*`；接线由编译/门禁覆盖 |
| `rr-hal` ESP32 音频源 | `esp32audio/core.rs` 的 `rr3_esp32_audio_open`（`RR3_AUDIO_WRITE_WAIT_MS`） | 1000ms | 握手行/心跳/命令/收尾 OFF；读线程据此转重连 | 同上 |
| `rr3-bridge` 下行 | `link/conn.rs` 的 `open_uart_pair`（tx 半边，`UART_WRITE_WAIT_MS`） | 5000ms | 与 UDS 写窗口 `UDS_WRITE_TIMEOUT` 同值；停读显形 UartDead，收旧读手后重开 | 桥 `uart_write_stall_detected` |
| `rr3-audio-rec` | `conn.rs` 的 `rr3_open_budgeted`（`RR3_REC_WRITE_WAIT_MS`） | 1000ms | 首连/重连握手与收兵 OFF；收兵 join 有界 | 编译/门禁 + 既有套件 |
| `pi-periph-base` | `ports.rs` 的 `rr3_open_budgeted`（`board::UART_WRITE_WAIT_MS`） | 1000ms | 板侧回包；单线程控制面且无全程看门狗 | `uart_write_budget`（pty） |

## 2 有意不定档（例外）

| 所有者 | 位置 | 理由 |
|---|---|---|
| `rr3-sentinel-harness` | `run.rs` 的 `rr3_open`（凭 `Rr3Watchdog` 令牌调用） | 一次性对拍器的策略是全程看门狗：阻塞到点显形为环境性失败 exit 2，不是判据 FAIL=1；启动顺序由令牌在类型面钉死（批656） |
| `rr3-bridge` 上行 `rx` | `open_uart_pair` 的 rx 半边 | 只读不写；读侧由零读拍驱动（`rr3_read_timeout`） |
| 测试面 | rr-ipc / pi-periph-base 的 pty 用例 | 按用例显式定档或取消，钉机制行为 |

## 3 新所有者纪律

新开 `Rr3UartConn` 且存在写面的所有者，必须同批在本表登记：定档并给出预算
与理由，或列为例外并写明兜底机制（看门狗/只读/测试）。无预算 = 缺省阻塞，
不得以"与别处一致"为由默认加上或默认省略——预算是策略，机制面只提供单点。

## 4 变更纪律

本表与代码同批变更；所有权、预算值或例外理由变化，必须在同一提交内同时
改表与改代码（文档门 ⑤ 的"引用与代码逐字一致"同款约束）。
