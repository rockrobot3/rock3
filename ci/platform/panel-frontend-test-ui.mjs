#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
// 面板前端交互与读面兜底单测（S36-6）：长动作轮询/防重、诊断包脱敏、日志读口、
// 审计/健康表畸形输入兜底与 busy 并发语义。

import assert from "node:assert/strict";
import test from "node:test";
import { loadApp, mkEl } from "./panel-frontend-harness.mjs";

test("自检长动作：202 operation_id → 轮询 /api/operations 终态渲染", async () => {
  let posted = null;
  let grant = null;
  const { ctx, cache } = loadApp(async (path, opt) => {
    if (path === "/api/confirm") {
      grant = JSON.parse(opt.body);
      return { ok: true, status: 200, json: async () => ({ ok: true, confirm_token: "tok-1" }) };
    }
    if (path === "/api/action/host.act.selftest") {
      posted = JSON.parse(opt.body);
      return { ok: true, status: 202, json: async () => ({ ok: true, operation_id: "op-1", state: "running" }) };
    }
    if (path === "/api/operations") {
      return {
        ok: true,
        status: 200,
        json: async () => ({
          operations: [{
            operation_id: "op-1", state: "done", done: 11, total: 11,
            result: { legs: [{ leg: "speaker", pass: "pass" }], verdict: "pass", recorded_unix: 1700000000 },
          }],
        }),
      };
    }
    return { ok: true, status: 200, json: async () => ({ available: false, entries: [], count: 0 }) };
  });
  ctx.askConfirm = async () => true;
  await ctx.selftest();
  assert.equal(posted.async, true, "自检须走异步操作账");
  assert.equal(posted.confirm_token, "tok-1", "写体携一次性确认令牌");
  assert.equal("confirm" in posted, false, "禁止裸 confirm 字段");
  assert.equal(grant.path, "/api/action/host.act.selftest");
  assert.deepEqual(grant.params, { async: true });
  const out = cache.get("selftest-out").textContent;
  assert.match(out, /判定：pass/);
  assert.match(out, /\[通过\] speaker/);
});

test("自检轮询超时：操作账久不终态须报错不空转", async () => {
  const { ctx, cache } = loadApp(
    async (path) => {
      if (path === "/api/confirm") {
        return { ok: true, status: 200, json: async () => ({ ok: true, confirm_token: "tok-9" }) };
      }
      if (path === "/api/action/host.act.selftest") {
        return { ok: true, status: 202, json: async () => ({ ok: true, operation_id: "op-9", state: "running" }) };
      }
      if (path === "/api/operations") {
        return {
          ok: true,
          status: 200,
          json: async () => ({ operations: [{ operation_id: "op-9", state: "running", done: 1, total: 11 }] }),
        };
      }
      return { ok: true, status: 200, json: async () => ({}) };
    },
    { setTimeout: (cb) => setImmediate(cb) }
  );
  ctx.askConfirm = async () => true;
  await ctx.selftest();
  assert.match(cache.get("selftest-out").textContent, /自检超时/);
});

test("自检进行中重复点击不重复提交", async () => {
  let posts = 0;
  let release;
  const gate = new Promise((r) => { release = r; });
  const { ctx } = loadApp(async (path) => {
    if (path === "/api/confirm") {
      return { ok: true, status: 200, json: async () => ({ ok: true, confirm_token: "tok-2" }) };
    }
    if (path === "/api/action/host.act.selftest") {
      posts += 1;
      await gate;
      return { ok: true, status: 202, json: async () => ({ ok: true, operation_id: "op-2", state: "running" }) };
    }
    if (path === "/api/operations") {
      return {
        ok: true,
        status: 200,
        json: async () => ({
          operations: [{ operation_id: "op-2", state: "done", result: { legs: [], verdict: "pass" } }],
        }),
      };
    }
    return { ok: true, status: 200, json: async () => ({}) };
  });
  ctx.askConfirm = async () => true;
  const first = ctx.selftest();
  const second = ctx.selftest();
  release();
  await Promise.all([first, second]);
  assert.equal(posts, 1, "进行中重复点击不得重复提交");
});

test("诊断包聚合与脱敏", () => {
  const { ctx } = loadApp();
  const b = ctx.diagBundle({
    status: { s: "ok" },
    data: { c: 1 },
    wiring: { w: [] },
    logs: { lines: ["token=abc123"] },
    audit: { lines: ["sk-abcdef123456"] },
    hist: { entries: [] },
    operations: { operations: [] },
    cfg: { cfg: "ok" },
  });
  assert.equal(b.status.s, "ok");
  assert.equal(b.counters.c, 1);
  assert.deepEqual(b.operations.operations, []);
  assert.equal(b.cfg.cfg, "ok");
  assert.ok(b.logs[0].includes("***"));
  assert.ok(!JSON.stringify(b).includes("abcdef123456"));
  assert.ok(!JSON.stringify(b).includes("abc123"));
});

test("日志读口路径：unit/tail 拼查询串", () => {
  const { ctx } = loadApp();
  assert.equal(ctx.logPath("", "200"), "/api/logs?tail=200");
  assert.equal(ctx.logPath("rr3-brain", "500"), "/api/logs?tail=500&unit=rr3-brain");
  assert.equal(ctx.logPath("a b", undefined), "/api/logs?tail=200&unit=a%20b");
});

test("审计读面缺字段/畸形行不崩不冒称", async () => {
  const { ctx } = loadApp();
  assert.equal(ctx.auditTsText("bad"), "—");
  assert.equal(ctx.auditField(undefined), "—");
  assert.equal(ctx.auditDetailText({ k: 1 }), '{"k":1}');
  assert.equal(ctx.auditDetailText(null), "");
  const cells = ctx.auditRowCells({ ts: "x", method: { a: 1 }, uid: 0, detail: { token: "t" } });
  assert.equal(cells[0], "—", "非法时间戳不渲染 Invalid Date");
  assert.equal(cells[2], "0/—");
  assert.equal(cells[3], "—", "缺 ok 布尔不冒称拒绝");
  assert.match(cells[4], /\{"token"/);
  assert.equal(ctx.auditParse("null").detail, "null", "JSON null 行按非法行兜底");
  assert.equal(ctx.auditParse("[1]").detail, "[1]", "数组行按非法行兜底");
  assert.equal(ctx.auditSummary({ available: false }, 0), "暂无审计记录（尚未发生写操作或拒绝）");
  assert.equal(ctx.auditSummary({ available: true }, 3), "最近 3 条（最多 200）");
});

test("审计读面 lines 非数组按空表不崩", async () => {
  const { ctx, cache } = loadApp(async (path) => {
    if (path === "/api/audit") {
      return { ok: true, status: 200, json: async () => ({ available: true, lines: "oops" }) };
    }
    return { ok: true, status: 200, json: async () => ({}) };
  });
  await ctx.auditLoad();
  assert.match(cache.get("audit-msg").textContent, /最近 0 条/);
});

test("健康表缺字段与非数组模块不崩", async () => {
  const { ctx, cache } = loadApp();
  const json = (v) => JSON.stringify(v);
  assert.equal(json(ctx.healthModules({ modules: "oops" })), "[]");
  assert.equal(json(ctx.healthModules(null)), "[]");
  assert.equal(json(ctx.healthRowCells({ name: "rr3-act" })), '["rr3-act","—","—","—","—"]');
  assert.equal(json(ctx.healthRowCells(null)), '["—","—","—","—","—"]');
  ctx.renderHealth({ modules: [{ name: "rr3-act" }] }, null);
  assert.equal(cache.get("health-msg").textContent, "");
  ctx.renderHealth({ modules: "oops" }, { up: true }, "（降级）");
  assert.equal(cache.get("health-msg").textContent, "总线上暂无在册模块（降级）");
});

test("confirmWrite 高危动作须输入确认词并两步领令牌", async () => {
  const seen = [];
  const { ctx, cache } = loadApp(async (path, opt) => {
    if (path === "/api/catalog") {
      return {
        ok: true,
        status: 200,
        json: async () => ({
          entries: [{
            id: "host.act.reboot", group: "act", label: "重启", carrier: "host",
            method: "POST", path: "/api/action/host.act.reboot", kind: "action",
            schema: "panel.act.reboot.v1", widget: "action", danger: "high",
            confirm: "required", cas: "none", verify: "/api/status", audit: "panel.act.reboot",
            covers: ["reboot"],
          }],
        }),
      };
    }
    seen.push(path);
    if (path === "/api/action/host.act.reboot") {
      return { ok: true, status: 200, json: async () => ({ ok: true, result: { ack: true } }) };
    }
    if (path === "/api/confirm") {
      const b = JSON.parse(opt.body);
      assert.equal(b.path, "/api/action/host.act.reboot");
      assert.deepEqual(b.params, {});
      return { ok: true, status: 200, json: async () => ({ ok: true, confirm_token: "tok-r", danger: "high" }) };
    }
    return { ok: true, status: 200, json: async () => ({ ok: true }) };
  });
  await ctx.catalogLoad();
  const p = ctx.confirmWrite("/api/action/host.act.reboot", {});
  await new Promise((r) => setImmediate(r));
  assert.equal(cache.get("confirm").style.display, "flex");
  assert.equal(cache.get("confirm-word").hidden, false, "高危须显确认词输入");
  cache.get("confirm-word").value = "错";
  ctx.confirmDone(true);
  assert.equal(cache.get("confirm").style.display, "flex", "确认词不符不得放行");
  assert.match(cache.get("confirm-err").textContent, /请输入确认词「确认」/);
  cache.get("confirm-word").value = "确认";
  ctx.confirmDone(true);
  const v = await p;
  assert.equal(v.ok, true);
  assert.deepEqual(seen.filter((p) => p !== "/api/auth/status"), ["/api/confirm", "/api/action/host.act.reboot"]);
});

test("confirmWrite 危险级以 /api/confirm 回执为准，缺回执按 high", async () => {
  const { ctx, cache } = loadApp(async (path) => {
    if (path === "/api/catalog") {
      return {
        ok: true,
        status: 200,
        json: async () => ({
          entries: [{
            id: "host.cfg.x", group: "cfg", label: "低危条目", carrier: "host",
            method: "POST", path: "/api/write/host.cfg.x", kind: "write",
            schema: "panel.cfg.x.v1", widget: "form", danger: "low",
            confirm: "required", cas: "none", verify: "", audit: "panel.cfg.x",
            covers: ["cfg"],
          }],
        }),
      };
    }
    if (path === "/api/confirm") {
      return { ok: true, status: 200, json: async () => ({ ok: true, confirm_token: "t1", danger: "high" }) };
    }
    return { ok: true, status: 200, json: async () => ({ ok: true }) };
  });
  await ctx.catalogLoad();
  const p = ctx.confirmWrite("/api/write/host.cfg.x", {});
  await new Promise((r) => setImmediate(r));
  assert.equal(cache.get("confirm-word").hidden, false, "清单标 low 但回执 high 须输确认词");
  cache.get("confirm-word").value = "确认";
  ctx.confirmDone(true);
  await p;
  const second = loadApp(async (path) => {
    if (path === "/api/confirm") {
      return { ok: true, status: 200, json: async () => ({ ok: true, confirm_token: "t2" }) };
    }
    return { ok: true, status: 200, json: async () => ({ ok: true }) };
  });
  const p2 = second.ctx.confirmWrite("/api/write/host.cfg.y", {});
  await new Promise((r) => setImmediate(r));
  assert.equal(second.cache.get("confirm-word").hidden, false, "回执缺 danger 按 high 处理");
  second.cache.get("confirm-word").value = "确认";
  second.ctx.confirmDone(true);
  await p2;
});

test("withBusy 并发计数与按钮恢复", async () => {
  const { ctx, cache } = loadApp();
  const btn = mkEl("b");
  btn.textContent = "保存";
  let release;
  const pending = new Promise((r) => {
    release = r;
  });
  const first = ctx.withBusy(btn, () => pending);
  assert.equal(btn.disabled, true);
  assert.equal(btn.textContent, "处理中…");
  assert.equal(cache.get("busybar").textContent, "请求处理中（1）…");
  const second = ctx.withBusy(null, async () => "ok");
  assert.equal(cache.get("busybar").textContent, "请求处理中（2）…");
  assert.equal(await second, "ok");
  release();
  await first;
  assert.equal(btn.disabled, false);
  assert.equal(btn.textContent, "保存");
  assert.equal(cache.get("busybar").hidden, true);
});

test("SSE 构造失败降级状态轮询并恢复升回", async () => {
  const calls = [];
  const timers = [];
  let throwSse = true;
  class FakeES {
    constructor(url) {
      this.url = url;
      this.handlers = {};
      this.closed = false;
      FakeES.last = this;
      if (throwSse) throw new Error("sse blocked");
    }
    addEventListener(k, fn) { this.handlers[k] = fn; }
    close() { this.closed = true; }
  }
  const { ctx, cache } = loadApp(async (path) => {
    calls.push(path);
    return {
      ok: true,
      status: 200,
      json: async () => ({ health: { modules: [] }, link: null }),
    };
  }, {
    EventSource: FakeES,
    setTimeout: (fn, ms) => { timers.push({ fn, ms }); return timers.length; },
    clearTimeout: () => {},
  });
  ctx.startEvents();
  await new Promise((r) => setImmediate(r));
  assert.ok(calls.includes("/api/state"), "构造失败须降级轮询 /api/state");
  assert.ok(timers.some((t) => t.ms === 5000), "轮询定时器须按 5s 启动");
  assert.match(cache.get("health-msg").textContent, /暂无在册模块/, "轮询须刷新状态");
  throwSse = false;
  ctx.startEvents();
  assert.ok(FakeES.last && FakeES.last.url === "/api/events", "须重建 SSE");
  FakeES.last.onopen();
  const before = calls.length;
  const pollFn = timers.find((t) => t.ms === 5000).fn;
  pollFn();
  await new Promise((r) => setImmediate(r));
  assert.equal(calls.length, before, "SSE 恢复后轮询须停（升回）");
  FakeES.last.onerror();
  FakeES.last.onerror();
  await new Promise((r) => setImmediate(r));
  assert.ok(calls.filter((p) => p === "/api/state").length >= 2, "连续失败超阈值须再降级");
});

test("askConfirm 并发替换旧槽 superseded 且均 settle", async () => {
  const { ctx } = loadApp();
  const p1 = ctx.askConfirm("第一个", { word: "" });
  const p2 = ctx.askConfirm("第二个", { word: "" });
  let r1 = "pending";
  let r2 = "pending";
  const t1 = p1.then(() => { r1 = "ok"; }, (e) => { r1 = e.message; });
  const t2 = p2.then(() => { r2 = "ok"; }, (e) => { r2 = e.message; });
  await t1;
  assert.equal(r1, "superseded", "旧槽须以 superseded reject");
  assert.equal(r2, "pending", "新槽仍等待确认");
  ctx.confirmDone(false);
  await t2;
  assert.equal(r2, "ok", "新槽须 settle（false 取消）");
});

test("并发确认替换后 busyCount 归零", async () => {
  const calls = [];
  const { ctx, cache } = loadApp(async (path) => {
    calls.push(path);
    if (path === "/api/confirm") {
      return { ok: true, status: 200, json: async () => ({ ok: true, confirm_token: "t", danger: "low" }) };
    }
    return { ok: true, status: 200, json: async () => ({ ok: true }) };
  });
  const b1 = mkEl("b1");
  b1.textContent = "A";
  const b2 = mkEl("b2");
  b2.textContent = "B";
  const w1 = ctx.withBusy(b1, () =>
    ctx.confirmWrite("/api/write/host.cfg.domain", { name: "a" }, "A?"));
  const w2 = ctx.withBusy(b2, () =>
    ctx.confirmWrite("/api/write/host.cfg.domain", { name: "b" }, "B?"));
  await new Promise((r) => setImmediate(r));
  ctx.confirmDone(true);
  await Promise.all([w1, w2]);
  assert.equal(b1.disabled, false, "旧动作按钮须恢复");
  assert.equal(b2.disabled, false, "新动作按钮须恢复");
  assert.equal(cache.get("busybar").hidden, true, "busyCount 归零");
  assert.ok(calls.includes("/api/confirm"), "新槽确认后须走两步确认");
});

test("日志视图：底部跟随不抢滚动、暂停/隐藏停轮询、关键字过滤", async () => {
  let logCalls = 0;
  const { ctx, document, cache } = loadApp(async (path) => {
    if (path === "/api/data") {
      return { ok: true, status: 200, json: async () => ({ counters: {} }) };
    }
    if (path.startsWith("/api/logs")) {
      logCalls += 1;
      return { ok: true, status: 200, json: async () => ({ lines: ["INFO a", "ERROR boom", "WARN c"] }) };
    }
    return { ok: true, status: 200, json: async () => ({}) };
  });
  document.getElementById("tab-maintenance").classList = { contains: () => true };
  const el = document.getElementById("logs");
  el.scrollHeight = 1000;
  el.clientHeight = 100;
  el.scrollTop = 900;
  await ctx.refreshSys();
  assert.equal(el.scrollTop, 1000, "位于底部时自动跟随最新日志");
  el.scrollTop = 100;
  el.scrollHeight = 1200;
  await ctx.refreshSys();
  assert.equal(el.scrollTop, 100, "用户滚离底部后刷新不抢滚动");
  document.getElementById("log-filter").value = "error";
  ctx.logRender(true);
  assert.equal(el.textContent, "ERROR boom", "关键字过滤不区分大小写");
  document.getElementById("log-filter").value = "";
  ctx.logRender(true);
  ctx.logTogglePause();
  assert.equal(document.getElementById("log-pause").textContent, "继续");
  const before = logCalls;
  await ctx.refreshSys();
  assert.equal(logCalls, before, "暂停后不再拉取 /api/logs");
  ctx.logTogglePause();
  await ctx.refreshSys();
  assert.ok(logCalls > before, "继续后恢复拉取");
  document.hidden = true;
  const b2 = logCalls;
  await ctx.refreshSys();
  assert.equal(logCalls, b2, "标签页隐藏时停止轮询");
  document.hidden = false;
});

test("SSE 驱动状态：正常停 2s 定时器，隐藏释放 SSE 槽位，连续断开 5s 轮询接管", async () => {
  const timers = { intervals: new Map(), timeouts: new Map(), seq: 1 };
  const sseInst = [];
  class FakeES {
    constructor(url) { this.url = url; this.closed = false; sseInst.push(this); }
    addEventListener(k, fn) { this["on_" + k] = fn; }
    close() { this.closed = true; }
  }
  const overrides = {
    EventSource: FakeES,
    setInterval: (fn, ms) => { const id = timers.seq++; timers.intervals.set(id, { fn, ms }); return id; },
    clearInterval: (id) => { timers.intervals.delete(id); },
    setTimeout: (fn, ms) => { const id = timers.seq++; timers.timeouts.set(id, { fn, ms }); return id; },
    clearTimeout: (id) => { timers.timeouts.delete(id); },
  };
  const { ctx, document } = loadApp(async (path) => {
    if (path === "/api/state") {
      return { ok: true, status: 200, json: async () => ({ available: true, health: { modules: [] }, link: null }) };
    }
    return { ok: true, status: 200, json: async () => ({}) };
  }, overrides);
  document.getElementById("login").style.display = "none";
  const base = timers.intervals.size;
  ctx.statusTimerStart();
  assert.equal(timers.intervals.size, base + 1, "SSE 未连时 2s 状态定时器兜底");
  ctx.startEvents();
  assert.equal(sseInst.length, 1, "建立 SSE");
  sseInst[0].onopen();
  assert.equal(timers.intervals.size, base, "SSE 打开后停 2s 状态定时器（无重复轮询）");
  document.hidden = true;
  ctx.onVisibilityChange();
  assert.equal(sseInst[0].closed, true, "隐藏页关闭 SSE 释放服务端槽位");
  assert.equal(timers.intervals.size, base, "隐藏页不跑状态定时器");
  document.hidden = false;
  ctx.onVisibilityChange();
  assert.equal(sseInst.length, 2, "可见后重建 SSE");
  sseInst[1].onerror();
  assert.equal(timers.intervals.size, base + 1, "首断启 2s 状态定时器兜底");
  assert.ok(timers.timeouts.size >= 1, "安排退避重连");
  sseInst[1].onerror();
  assert.equal(timers.intervals.size, base, "连续断开停 2s 定时器");
  await new Promise((r) => setImmediate(r));
  assert.ok([...timers.timeouts.values()].some((t) => t.ms === 5000), "5s 轮询接管");
});

test("对话页 SSE turn 事件：实时状态与转录行刷新", async () => {
  const sseInst = [];
  class FakeES {
    constructor(url) { this.url = url; this.closed = false; sseInst.push(this); }
    addEventListener(k, fn) { this["on_" + k] = fn; }
    close() { this.closed = true; }
  }
  const turns = {
    capacity: 64,
    total: 2,
    turns: [
      { trace: 7, ok: true, user: "开灯", reply: "好的" },
      { trace: 8, ok: false, stage: "asr" },
    ],
    live: { active: true, trace: 8, stage: "tts" },
  };
  const { ctx, cache, document } = loadApp(async (path) => {
    if (path === "/api/brain/turns") {
      return { ok: true, status: 200, json: async () => ({ result: turns }) };
    }
    return { ok: true, status: 200, json: async () => ({}) };
  }, { EventSource: FakeES });
  document.getElementById("login").style.display = "none";
  ctx.startEvents();
  sseInst[0].onopen();
  sseInst[0].on_turn({
    data: JSON.stringify({ v: 2, seq: 1, ts: 0, kind: "turn", data: turns }),
  });
  assert.equal(cache.get("dialog-live-state").textContent, "正在说…");
  assert.match(cache.get("dialog-live-detail").textContent, /第 8 轮/);
  const rows = cache.get("dialog-thread").children.map((c) => c.textContent);
  assert.equal(rows.length, 2);
  assert.match(rows[0], /我：（无文本） ｜ 机器人：（未回复） ｜ 语音识别未完成/);
  assert.match(rows[1], /我：开灯 ｜ 机器人：好的 ｜ 已完成/);
  turns.live = { active: false, trace: 8, stage: "idle" };
  await ctx.turnsLoad();
  assert.equal(cache.get("dialog-live-state").textContent, "待机");
  assert.equal(cache.get("dialog-live-detail").textContent, "等待下一次对话…");
});

test("恢复导入：备份文件非 JSON 对象须明确拒绝且不发写请求", async () => {
  let writes = 0;
  const { ctx, cache, document } = loadApp(async (path, opt) => {
    if (opt && opt.method === "POST") writes += 1;
    return { ok: false, status: 401, json: async () => ({}) };
  });
  document.getElementById("restore-evidence").value = "实测/0035";
  for (const [raw, want] of [["null", "null"], ["[1,2]", "数组"], ["42", "number"], ["\"x\"", "string"]]) {
    document.getElementById("restore-file").files = [{ text: async () => raw }];
    await ctx.restoreImport();
    const text = cache.get("restore-msg").textContent;
    assert.match(text, /备份文件须为 JSON 对象/);
    assert.ok(text.includes("实得 " + want), raw + " → " + text);
  }
  document.getElementById("restore-file").files = [{ text: async () => "{" }];
  await ctx.restoreImport();
  assert.match(cache.get("restore-msg").textContent, /不是合法 JSON/);
  assert.equal(writes, 0, "形制拒路不得发写请求");
});

test("宿主 401 会话失效：停轮询与状态定时器并弹登录，不继续空打", async () => {
  const timers = { intervals: new Map(), timeouts: new Map(), seq: 1 };
  const overrides = {
    setInterval: (fn, ms) => { const id = timers.seq++; timers.intervals.set(id, { fn, ms }); return id; },
    clearInterval: (id) => { timers.intervals.delete(id); },
    setTimeout: (fn, ms) => { const id = timers.seq++; timers.timeouts.set(id, { fn, ms }); return id; },
    clearTimeout: (id) => { timers.timeouts.delete(id); },
  };
  const { ctx, document } = loadApp(async (path) => {
    if (path === "/api/state") {
      return { ok: false, status: 401, json: async () => ({ error: "unauthorized" }) };
    }
    return { ok: true, status: 200, json: async () => ({}) };
  }, overrides);
  document.getElementById("login").style.display = "none";
  ctx.statusTimerStart();
  assert.equal(timers.intervals.size, 1, "先有 2s 状态定时器");
  await ctx.refreshStatus();
  assert.equal(timers.intervals.size, 0, "401 后停 2s 状态定时器");
  assert.equal(document.getElementById("login").style.display, "flex", "401 须弹登录");
  document.getElementById("login").style.display = "none";
  ctx.startPolling();
  await new Promise((r) => setImmediate(r));
  await new Promise((r) => setImmediate(r));
  assert.equal(timers.timeouts.size, 0, "轮询遇 401 不再排下一拍（停止空打）");
  assert.equal(document.getElementById("login").style.display, "flex", "轮询 401 同样弹登录");
});
