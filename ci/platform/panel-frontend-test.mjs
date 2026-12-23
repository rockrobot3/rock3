#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
// 面板前端纯函数/交互单测（S36-6）：在 node:vm 沙箱以最小 DOM 桩加载
// www/app.js，钉住错误码文案、脱敏、配置值推断、重试入口与 busy 语义。

import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const APP = path.join(
  ROOT,
  "rock3-modules",
  "rr3-interact",
  "src",
  "adapters",
  "panel",
  "www",
  "app.js",
);

function mkEl(id) {
  return {
    id,
    textContent: "",
    className: "",
    hidden: false,
    style: {},
    value: "",
    checked: false,
    disabled: false,
    children: [],
    appendChild(c) {
      this.children.push(c);
      return c;
    },
    insertCell() {
      const c = mkEl("");
      this.children.push(c);
      return c;
    },
    focus() {},
    querySelector() {
      return mkEl("");
    },
    querySelectorAll() {
      return [];
    },
    tBodies: [
      {
        insertRow() {
          return {
            insertCell() {
              return { textContent: "" };
            },
          };
        },
      },
    ],
    classList: { contains: () => false, add() {}, remove() {} },
  };
}

function loadApp(fetchImpl, overrides = {}) {
  const cache = new Map();
  const document = {
    getElementById(id) {
      if (!cache.has(id)) cache.set(id, mkEl(id));
      return cache.get(id);
    },
    createElement() {
      return mkEl("");
    },
    addEventListener() {},
    querySelectorAll() {
      return [];
    },
  };
  const ctx = vm.createContext({
    document,
    console,
    AbortController,
    setTimeout: () => 0,
    clearTimeout: () => {},
    setInterval: () => 0,
    clearInterval: () => {},
    fetch:
      fetchImpl ||
      (async () => ({ ok: false, status: 401, json: async () => ({}) })),
    ...overrides,
  });
  vm.runInContext(fs.readFileSync(APP, "utf8"), ctx, { filename: "app.js" });
  return { ctx, document, cache };
}

test("apiErrText 错误码文案分流", () => {
  const { ctx } = loadApp();
  assert.equal(ctx.apiErrText(401, {}), "会话已失效，请重新登录");
  assert.equal(ctx.apiErrText(403, { error: "跨站" }), "被安全门拒绝：跨站");
  assert.match(ctx.apiErrText(409, { error: "版本旧" }), /^CAS 冲突，请刷新后重试：版本旧$/);
  assert.equal(ctx.apiErrText(429, {}), "操作过于频繁，请稍后重试");
  assert.equal(ctx.apiErrText(502, { error: "下游" }), "服务端异常（HTTP 502）：下游");
  assert.equal(ctx.apiErrText(404, { error: "无此项" }), "无此项");
  assert.equal(ctx.apiErrText(404, {}), "HTTP 404");
});

test("redactLine 遮蔽密钥样式串", () => {
  const { ctx } = loadApp();
  assert.equal(ctx.redactLine("key sk-abcdef123456 end"), "key sk-*** end");
  assert.equal(ctx.redactLine("token=abc123 next"), "token=*** next");
  assert.equal(ctx.redactLine("password: hunter2"), "password: ***");
  assert.equal(ctx.redactLine("api_key = zzz"), "api_key = ***");
});

test("cfgParseValue 值型推断", () => {
  const { ctx } = loadApp();
  assert.equal(ctx.cfgParseValue("true"), true);
  assert.equal(ctx.cfgParseValue("false"), false);
  assert.equal(ctx.cfgParseValue("42"), 42);
  assert.equal(ctx.cfgParseValue("1.5"), "1.5");
  assert.equal(ctx.cfgParseValue("abc"), "abc");
});

test("cfgReplyText 域写回执含旧新值与回读核验", () => {
  const { ctx } = loadApp();
  const s = ctx.cfgReplyText("domain", "rail5v", "armed", {
    result: { old: false, new: true, saved: true, applies: "boot" },
    verify: { ok: true, actual: true },
  });
  assert.match(s, /old=false new=true saved=true 回读=一致\(true\)/);
  const flat = ctx.cfgReplyText("domain", "rail5v", "armed", { old: 1, new: 2, saved: 2 });
  assert.match(flat, /old=1 new=2 saved=2 回读=未核验/);
});

test("cfgReplyText 与 cfgSummary/cfgCell 缺字段占位", () => {
  const { ctx } = loadApp();
  assert.equal(
    ctx.cfgReplyText("domain", "rail5v", "armed", {}),
    "已写入：domain rail5v armed → old=— new=— saved=— 回读=未核验"
  );
  assert.match(
    ctx.cfgReplyText("domain", "rail5v", "armed", { result: {}, verify: { ok: false } }),
    /回读=不符\(实际 —\)/
  );
  assert.equal(ctx.cfgCell(undefined), "—");
  assert.equal(ctx.cfgCell(null), "—");
  assert.equal(ctx.cfgCell(false), "false");
  assert.equal(ctx.cfgSyncText(undefined), "—");
  assert.equal(ctx.cfgSyncText(true), "同步");
  const sm = ctx.cfgSummary({ entries: [1, 2] });
  assert.equal(sm.text, "profile=— 条目=2 漂移=—");
  assert.equal(sm.drift, "—");
  assert.equal(ctx.cfgSummary({ profile: "r3", count: 5, drift: 0 }).text, "profile=r3 条目=5 漂移=0");
});

test("brainOpsBody 槽写含 CAS 期望值", () => {
  const { ctx } = loadApp();
  const b = ctx.brainOpsBody("asr", "timeout_s", "5", "3");
  assert.equal(b.value, 5);
  assert.equal(b.expected, 3);
  assert.equal(b.confirm, true);
  const s = ctx.brainOpsBody("asr", "asr_model", "m2", "");
  assert.equal(s.value, "m2");
  assert.equal("expected" in s, false);
});

test("modelSaveBody 与 modelVerifyText 对齐闭环", () => {
  const { ctx } = loadApp();
  const b = ctx.modelSaveBody({
    name: "m1", base_url: "u", model_id: "id", active: true,
    key_ref: "k1", expected_active: "m1",
  });
  assert.equal(b.op, "upsert");
  assert.equal(b.api_key_ref, "k1");
  assert.equal(b.expected_active, "m1");
  assert.equal(b.confirm, true);
  const b2 = ctx.modelSaveBody({
    name: "m2", base_url: "u", model_id: "id", active: false,
    key_ref: "", expected_active: "",
  });
  assert.equal("api_key_ref" in b2, false);
  assert.equal("expected_active" in b2, false);
  assert.match(ctx.modelVerifyText({ verify: { ok: true, active: "m1" } }), /回读=一致\(active=m1\)/);
  assert.equal(ctx.modelVerifyText({}), "");
});

test("keySaveBody 与 keyReplyText 对齐密钥闭环", () => {
  const { ctx } = loadApp();
  const b = ctx.keySaveBody("k1", "sk-x", "true");
  assert.equal(b.expected, true);
  assert.equal(b.confirm, true);
  const d = ctx.keySaveBody("k1", "", "false");
  assert.equal(d.expected, false);
  const n = ctx.keySaveBody("k1", "sk-x", "");
  assert.equal("expected" in n, false);
  assert.match(ctx.keyReplyText("k1", "sk-x", { verify: { ok: true, present: true } }), /回读=一致\(present=true\)/);
  assert.match(ctx.keyReplyText("k1", "", { verify: { ok: true, present: false } }), /已删除。 回读=一致\(present=false\)/);
});

test("brainSaveText 与 turnCells/turnsSummary 缺字段占位", () => {
  const { ctx } = loadApp();
  const txt = ctx.brainSaveText({ group: "g", slot: "s" }, {
    result: { group: "g", slot: "s", old: 1, new: 2, persisted: true },
    verify: { ok: true, actual: 2 },
  });
  assert.equal(txt, "已写入 g.s：1 → 2（live 内存生效，persisted=true——重启回 config.toml 真值） 回读=一致(2)");
  assert.match(ctx.brainSaveText({ group: "g", slot: "s" }, {}), /g\.s：— → —（.*persisted=—/);
  const ok = [...ctx.turnCells({ ok: true, trace: "t1" })];
  assert.deepEqual(ok, ["t1", "ok", "—", "—", "—", "—/—", "—"]);
  const bad = [...ctx.turnCells({ ok: false, trace: "t2", ms: 5 })];
  assert.deepEqual(bad, ["t2", "—:—", "5ms", "—", "—", "—", "—"]);
  assert.equal(ctx.turnsSummary({}, 0), "共 0 / — 轮（累计 —）。");
  assert.equal(ctx.turnsSummary({ capacity: 64, total: 3 }, 3), "共 3 / 64 轮（累计 3）。");
});

test("versionRows 与 diagLines 缺字段占位与脱敏", () => {
  const { ctx } = loadApp();
  const rows = [...ctx.versionRows({}, {})].map((r) => [...r]);
  assert.deepEqual(rows, [["模块", "—"], ["版本", "—"], ["端点数", "—"], ["存活", "—"]]);
  const full = [...ctx.versionRows({ module: "rr3-interact", version: "0.0.8", routes: 46 }, { ok: true })];
  assert.equal(full[0][1], "rr3-interact");
  assert.equal(full[2][1], "46");
  assert.equal(full[3][1], "是");
  assert.equal([...ctx.versionRows({}, { ok: false })][3][1], "否");
  assert.deepEqual([...ctx.diagLines({ lines: ["token=abc sk-1234567890"] })], ["token=*** sk-***"]);
  assert.deepEqual([...ctx.diagLines(null)], []);
  assert.deepEqual([...ctx.diagLines({})], []);
});

test("selftestRenderText 与 selftestHistText/Summary 缺字段占位", () => {
  const { ctx } = loadApp();
  const lines = [...ctx.selftestRenderText({})];
  assert.equal(lines.length, 1);
  assert.equal(lines[0], "判定：— · 时间：—");
  const full = [...ctx.selftestRenderText({
    verdict: "pass",
    legs: [{ leg: "gpio", pass: "pass" }, { leg: "spi", pass: "n-a", reason: "无器件" }, {}],
  })];
  assert.equal(full[0], "判定：pass · 时间：—");
  assert.deepEqual(full.slice(1), ["[通过] gpio", "[不适用] spi：无器件", "[—] —"]);
  assert.equal(ctx.selftestLegText({ leg: "x", pass: "fail", reason: "短路" }), "[失败] x：短路");
  assert.equal(
    ctx.selftestHistText({ legs: [{ pass: "fail" }, { pass: "n-a" }, { pass: "pass" }] }),
    "—  判定：—  腿 3（失败 1 / 不适用 1）"
  );
  assert.equal(ctx.selftestHistSummary({ entries: [{}, {}] }), "共 2 条（有界保留最近 20 次）");
  assert.equal(ctx.selftestHistSummary({ count: 5, entries: [] }), "共 5 条（有界保留最近 20 次）");
});

test("modelProtoText 与 modelTestText 缺字段占位", () => {
  const { ctx } = loadApp();
  assert.equal(ctx.modelProtoText({ api_format: "openai", mode: "cloud" }), "openai / cloud");
  assert.equal(ctx.modelProtoText({}), "— / —");
  assert.match(ctx.modelTestText("m", { ok: true, mock: true }), /mock 档探测通过/);
  assert.equal(ctx.modelTestText("m", { ok: true, latency_ms: 42, status: 200 }), "「m」连通：42ms（HTTP 200）");
  assert.equal(ctx.modelTestText("m", { ok: true }), "「m」连通：—（HTTP —）");
  assert.equal(ctx.modelTestText("m", { ok: false }), "「m」不通：未给原因");
  assert.equal(ctx.modelTestText("m", { ok: false, error: "超时" }), "「m」不通：超时");
});

test("catalogSummary 缺字段不渲染 undefined", () => {
  const { ctx } = loadApp();
  const a = ctx.catalogSummary({
    carrier: "rrd",
    count: 2,
    schema_version: 1,
    entries: [{ id: "a" }, { id: "b" }],
  });
  assert.equal(a.entries.length, 2);
  assert.equal(a.text, "载体 rrd 共 2 项能力（schema v1）。");
  const b = ctx.catalogSummary({ entries: [{ id: "a" }] });
  assert.match(b.text, /载体 — 共 1 项能力（schema v—）/);
  assert.equal(ctx.catalogSummary(undefined).entries.length, 0);
});

test("beepReplyText 与 faceReplyText 缺字段不渲染 undefined", () => {
  const { ctx } = loadApp();
  assert.equal(ctx.beepReplyText({ played_ms: 80 }), "播放 80ms");
  assert.match(ctx.beepReplyText({}), /回执异常：缺 played_ms/);
  assert.equal(ctx.faceReplyText("happy", { previous: "idle" }), "happy（前一态：idle）");
  assert.equal(ctx.faceReplyText("happy", {}), "happy（前一态：—）");
});

test("wifiConnText 与 rssiText 对齐读数", () => {
  const { ctx } = loadApp();
  const ok = ctx.wifiConnText({ ssid: "rk", connected: true });
  assert.equal(ok.ok, true);
  assert.match(ok.text, /ssid=rk，链路读数 connected=true/);
  const bad = ctx.wifiConnText({ ssid: "rk", connected: false });
  assert.equal(bad.ok, false);
  assert.match(bad.text, /connected=false/);
  assert.equal(ctx.wifiConnText(undefined).ok, false);
  assert.equal(ctx.rssiText(-60), "-60 dBm");
  assert.equal(ctx.rssiText(undefined), "—");
});

test("sseStateNote 降级帧点名错误源", () => {
  const { ctx } = loadApp();
  assert.equal(ctx.sseStateNote({ health: { modules: [] } }), "");
  assert.match(
    ctx.sseStateNote({ health: null, errors: ["rr3.ctl.health: down", "rr3.ctl.cfg: down"] }),
    /SSE 状态不可得：rr3\.ctl\.health: down；rr3\.ctl\.cfg: down/,
  );
  assert.match(ctx.sseStateNote({ health: null }), /SSE 状态不可得）/);
});

test("stateNote 聚合状态不可得时点名原因与退回路径", () => {
  const { ctx } = loadApp();
  assert.equal(ctx.stateNote({ available: true }), "");
  assert.match(
    ctx.stateNote({ available: false, reason: "rrd 未连接" }),
    /聚合状态不可得：rrd 未连接，已退回 \/api\/status/,
  );
  assert.match(ctx.stateNote({ available: false }), /聚合状态不可得，已退回 \/api\/status/);
});

test("msText 缺心跳字段不渲染 undefinedms", () => {
  const { ctx } = loadApp();
  assert.equal(ctx.msText(120), "120ms");
  assert.equal(ctx.msText(0), "0ms");
  assert.equal(ctx.msText(undefined), "—");
  assert.equal(ctx.msText(NaN), "—");
});

test("rebootReplyText 核对 reboot 布尔", () => {
  const { ctx } = loadApp();
  assert.equal(ctx.rebootReplyText({ result: { reboot: true } }), "系统重启已发起（回执 reboot=true）");
  assert.match(ctx.rebootReplyText({ result: {} }), /回执异常：\{\}/);
  assert.match(ctx.rebootReplyText({ result: { reboot: "yes" } }), /回执异常/);
});

test("auditVerdict 缺 ok 布尔不冒称拒绝", () => {
  const { ctx } = loadApp();
  assert.equal(ctx.auditVerdict({ ok: true }), "ok");
  assert.equal(ctx.auditVerdict({ ok: false, code: 403 }), "拒(403)");
  assert.equal(ctx.auditVerdict({ ok: false }), "拒(?)");
  assert.equal(ctx.auditVerdict({ detail: "raw" }), "—");
});

test("relayReplyText 回读一致与不符", () => {
  const { ctx } = loadApp();
  assert.equal(ctx.relayReplyText(true, { result: { on: true } }), "已吸合（回读 on=true）");
  assert.equal(ctx.relayReplyText(false, { result: { on: false } }), "已断开（回读 on=false）");
  assert.match(
    ctx.relayReplyText(false, { result: { on: true } }),
    /回读不符：请求 断开，实际 on=true/,
  );
});

test("setRetry 渲染重试按钮并重跑动作", async () => {
  const { ctx, cache } = loadApp();
  const el = cache.get("demo-msg") || ctx.document.getElementById("demo-msg");
  let runs = 0;
  ctx.setRetry("demo-msg", "拉取失败：超时", async () => {
    runs += 1;
  });
  assert.equal(el.textContent, "拉取失败：超时 ");
  assert.equal(el.className, "msg bad");
  const btn = el.children.at(-1);
  assert.equal(btn.textContent, "重试");
  await btn.onclick();
  assert.equal(runs, 1);
  assert.equal(btn.disabled, false);
  assert.equal(btn.textContent, "重试");
  assert.equal(cache.get("busybar").hidden, true);
});

test("BusCall 应答信封：脑面读口取 result 内字段", async () => {
  const { ctx, cache } = loadApp(async () => ({
    ok: true,
    status: 200,
    json: async () => ({
      ok: true,
      result: {
        ops: { asr: { asr_model: "m1" } },
        models: [{ name: "a", base_url: "u", model_id: "i", api_format: "openai", mode: "x", active: true }],
        active: "a",
        turns: [],
        capacity: 64,
        total: 0,
      },
    }),
  }));
  await ctx.brainOpsLoad();
  assert.match(cache.get("brain-ops-msg").textContent, /已读取 1 槽/);
  await ctx.modelRowsLoad();
  assert.match(cache.get("model-rows-msg").textContent, /模型行 1 条；当前生效：a/);
  await ctx.turnsLoad();
  assert.match(cache.get("brain-turns-msg").textContent, /共 0 \/ 64 轮（累计 0）/);
});

test("BusCall 写口应答信封：脑参数写回执取 result", async () => {
  let sent = null;
  const { ctx, cache } = loadApp(async (path, opt) => {
    sent = { path, body: JSON.parse(opt.body) };
    return {
      ok: true,
      status: 200,
      json: async () => ({
        ok: true,
        result: { group: "asr", slot: "asr_model", old: "m1", new: "m2", persisted: false },
      }),
    };
  });
  ctx.document.getElementById("brain-set-group").value = "asr";
  ctx.document.getElementById("brain-set-slot").value = "asr_model";
  ctx.document.getElementById("brain-set-value").value = "m2";
  await ctx.brainOpsSave();
  assert.equal(sent.path, "/api/write/host.mod.brain_ops_set");
  assert.equal(sent.body.confirm, true);
  assert.match(cache.get("brain-set-msg").textContent, /asr\.asr_model："m1" → "m2"/);
});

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
