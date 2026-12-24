#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
// 面板前端交互与读面兜底单测（S36-6）：长动作轮询/防重、诊断包脱敏、日志读口、
// 审计/健康表畸形输入兜底与 busy 并发语义。

import assert from "node:assert/strict";
import test from "node:test";
import { loadApp, mkEl } from "./panel-frontend-harness.mjs";

test("自检长动作：202 operation_id → 轮询 /api/operations 终态渲染", async () => {
  let posted = null;
  const { ctx, cache } = loadApp(async (path, opt) => {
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
  await ctx.selftest();
  assert.equal(posted.async, true, "自检须走异步操作账");
  assert.equal(posted.confirm, true);
  const out = cache.get("selftest-out").textContent;
  assert.match(out, /判定：pass/);
  assert.match(out, /\[通过\] speaker/);
});

test("自检轮询超时：操作账久不终态须报错不空转", async () => {
  const { ctx, cache } = loadApp(
    async (path) => {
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
  await ctx.selftest();
  assert.match(cache.get("selftest-out").textContent, /自检超时/);
});

test("自检进行中重复点击不重复提交", async () => {
  let posts = 0;
  let release;
  const gate = new Promise((r) => { release = r; });
  const { ctx } = loadApp(async (path) => {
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
