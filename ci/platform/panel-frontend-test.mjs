#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
// 面板前端纯函数单测（S36-6）：错误码文案、脱敏、配置/槽/模型/回执缺字段占位
// 与 BusCall 信封断言；交互与读面兜底用例见 panel-frontend-test-ui.mjs。

import assert from "node:assert/strict";
import test from "node:test";
import { loadApp } from "./panel-frontend-harness.mjs";

test("apiErrText 错误码文案分流", () => {
  const { ctx } = loadApp();
  assert.equal(ctx.apiErrText(401, {}), "会话已失效，请重新登录");
  assert.equal(ctx.apiErrText(403, { error: "跨站" }), "被安全门拒绝：跨站");
  assert.match(ctx.apiErrText(409, { error: "版本旧" }), /^CAS 冲突，请刷新后重试：版本旧$/);
  assert.equal(ctx.apiErrText(428, { error: "缺令牌" }), "须先完成确认（缺令牌）");
  assert.equal(ctx.apiErrText(428, {}), "须先完成确认（缺确认令牌或期望旧值）");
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
  assert.equal(
    ctx.redactLine('{"token":"abc","ok":true}'),
    '{"token":***,"ok":true}',
  );
  assert.equal(ctx.redactLine('"secret":"v1"'), '"secret":***');
  assert.equal(ctx.redactLine("token=a&password=b"), "token=***&password=***");
  assert.equal(ctx.redactLine('{"token":"***"}'), '{"token":***}');
  assert.equal(
    ctx.redactLine("Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.sig"),
    "Authorization: ***",
  );
  assert.equal(ctx.redactLine("Cookie: sid=abcdef123456"), "Cookie: ***");
  assert.equal(ctx.redactLine("bearer tok123"), "Bearer ***");
  assert.equal(ctx.redactLine("use Bearer eyJabc.def now"), "use Bearer *** now");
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
  const b = ctx.brainOpsBody("asr", "timeout_s", "5", 3);
  assert.equal(b.value, 5);
  assert.equal(b.expected, 3);
  assert.equal("confirm" in b, false, "确认由两步令牌承载");
  const s = ctx.brainOpsBody("asr", "asr_model", "m2", "m1");
  assert.equal(s.value, "m2");
  assert.equal(s.expected, "m1");
  const none = ctx.brainOpsBody("asr", "asr_model", "m2", undefined);
  assert.equal("expected" in none, false);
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
  assert.equal("confirm" in b, false);
  const b2 = ctx.modelSaveBody({
    name: "m2", base_url: "u", model_id: "id", active: false,
    key_ref: "", expected_active: "",
  });
  assert.equal(b2.api_key_ref, "", "空 key_ref 显式空串以清除旧引用");
  assert.equal(b2.expected_active, null, "空 active 用 null 表达期望无 active");
  assert.match(ctx.modelVerifyText({ verify: { ok: true, active: "m1" } }), /回读=一致\(active=m1\)/);
  assert.equal(ctx.modelVerifyText({}), "");
});

test("keySaveBody 与 keyReplyText 对齐密钥闭环", () => {
  const { ctx } = loadApp();
  const b = ctx.keySaveBody("k1", "sk-x", true);
  assert.equal(b.expected, true);
  assert.equal("confirm" in b, false);
  const d = ctx.keySaveBody("k1", "", false);
  assert.equal(d.expected, false);
  const n = ctx.keySaveBody("k1", "sk-x", undefined);
  assert.equal(n.expected, false, "expected 恒在（N-03 必填）");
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

test("对话流状态/失败原因/转录行缺字段占位", () => {
  const { ctx } = loadApp();
  assert.equal(ctx.dialogStateText(null), "待机");
  assert.equal(ctx.dialogStateText({ active: false }), "待机");
  assert.equal(ctx.dialogStateText({ active: true, stage: "capture" }), "正在听…");
  assert.equal(ctx.dialogStateText({ active: true, stage: "intent" }), "正在想…");
  assert.equal(ctx.dialogStateText({ active: true, stage: "tts" }), "正在说…");
  assert.equal(ctx.dialogStateText({ active: true, stage: "bogus" }), "正在处理…");
  assert.equal(ctx.turnResultText({ ok: true }), "已完成");
  assert.equal(ctx.turnResultText({ ok: false, stage: "asr" }), "语音识别未完成");
  assert.equal(ctx.turnResultText({ ok: false, stage: "llm" }), "模型回复失败");
  assert.equal(ctx.turnResultText({ ok: false, stage: "mech", code: "network_timeout" }), "网络超时");
  assert.equal(ctx.turnResultText({ ok: false, stage: "mech", code: "no_speech" }), "没有听到说话");
  assert.equal(ctx.turnResultText({ ok: false, stage: "mech", code: "user" }), "已手动取消");
  assert.equal(ctx.turnResultText({ ok: false, stage: "mech", code: "deadline" }), "处理超时");
  assert.equal(ctx.turnResultText({ ok: false, stage: "mech", code: "unknown" }), "未完成");
  assert.equal(ctx.turnResultText(null), "—");
  const lines = [...ctx.convoLines([
    { ok: true, user: "你好", reply: "你好呀" },
    { ok: false, stage: "tts" },
  ])];
  assert.equal(lines.length, 2);
  assert.match(lines[1], /我：你好 ｜ 机器人：你好呀 ｜ 已完成/);
  assert.match(lines[0], /我：（无文本） ｜ 机器人：（未回复） ｜ 语音合成失败/);
  assert.deepEqual([...ctx.convoLines(null)], []);
  assert.equal(ctx.turnTimeline({}), "");
  const tl = ctx.turnTimeline({ mech: { marks: [100, null, 130, 280, null, 500, 700, null, null, null, null] } });
  assert.equal(tl, "唤醒+0ms → 收音完成+30ms → 识别完成+180ms → 语音合成完成+400ms → 播报完成+600ms");
  const rowsWithTl = [...ctx.convoLines([{ ok: true, user: "你好", reply: "在", mech: { marks: [10, 30, null, null, null, null, null, null, null, null, null] } }])];
  assert.match(rowsWithTl[0], /时间线：唤醒\+0ms → 开始收音\+20ms/);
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

test("系统页计数非对象按空表", () => {
  const { ctx } = loadApp();
  const json = (v) => JSON.stringify(v);
  assert.equal(json(ctx.sysCounters({ counters: "oops" })), "{}");
  assert.equal(json(ctx.sysCounters({ counters: [1, 2] })), "{}");
  assert.equal(json(ctx.sysCounters(null)), "{}");
  assert.equal(json(ctx.sysCounters({ counters: { a: 1, b: "x" } })), '{"a":1,"b":"x"}');
});

test("selftestRenderText 与 selftestHistText/Summary 缺字段占位", () => {
  const { ctx } = loadApp();
  const lines = [...ctx.selftestRenderText({})];
  assert.equal(lines.length, 1);
  assert.equal(lines[0], "判定：— · 时间：—");
  const full = [...ctx.selftestRenderText({
    verdict: "pass",
    legs: [
      { leg: "gpio", pass: "pass", leg_class: "declared" },
      { leg: "spi", pass: "n-a", leg_class: "declared", reason: "无器件" },
      {},
    ],
  })];
  assert.equal(full[0], "判定：pass · 时间：—");
  assert.deepEqual(full.slice(1), ["[申报通过] gpio", "[不适用] spi：无器件", "[—] —"]);
  assert.equal(
    ctx.selftestLegText({ leg: "relay", pass: "pass", leg_class: "actuated" }),
    "[动作通过] relay",
  );
  assert.equal(
    ctx.selftestLegText({ leg: "servo", pass: "fail", leg_class: "actuated", reason: "回读未变化" }),
    "[动作失败] servo：回读未变化",
  );
  assert.equal(ctx.selftestLegText({ leg: "x", pass: "fail", reason: "短路" }), "[失败] x：短路");
  assert.equal(ctx.selftestLegText({ leg: "x", pass: "pass" }), "[通过] x");
  assert.equal(
    ctx.selftestHistText({ legs: [{ pass: "fail" }, { pass: "n-a" }, { pass: "pass" }] }),
    "—  判定：—  腿 3（失败 1 / 不适用 1）"
  );
  assert.equal(ctx.selftestHistSummary({ entries: [{}, {}] }), "共 2 条（有界保留最近 20 次）");
  assert.equal(ctx.selftestHistSummary({ count: 5, entries: [] }), "共 5 条（有界保留最近 20 次）");
  assert.equal(ctx.selftestRenderText({ legs: "oops", recorded_unix: "bad" })[0], "判定：— · 时间：—");
  assert.equal(JSON.stringify(ctx.selftestLegs({ legs: "oops" })), "[]");
  assert.equal(JSON.stringify(ctx.selftestOps({ operations: "oops" })), "[]");
  assert.equal(
    ctx.selftestHistText({ legs: "oops", recorded_unix: "bad" }),
    "—  判定：—  腿 0（失败 0 / 不适用 0）"
  );
  assert.equal(ctx.selftestHistSummary({ entries: "oops" }), "共 0 条（有界保留最近 20 次）");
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

test("模型页密钥清单与保存回执缺字段兜底", () => {
  const { ctx } = loadApp();
  const json = (v) => JSON.stringify(v);
  assert.equal(json(ctx.modelKeyList(undefined)), "[]");
  assert.equal(json(ctx.modelKeyList({ keys: "oops" })), "[]");
  assert.equal(json(ctx.modelKeyCells({ ref: "k1" })), '["k1","已设置"]');
  assert.equal(json(ctx.modelKeyCells(null)), '["—","已设置"]');
  assert.equal(ctx.modelKeySummary(2), "清单已刷新（共 2 条，值不回显）。");
  assert.equal(
    json(ctx.modelRowCells({ name: "m1" })),
    '["m1","—","—","— / —","（无） · 缺密钥","—"]'
  );
  assert.equal(
    ctx.modelSaveText({ result: {} }),
    "已保存「—」（persisted=—，applies=—；当前生效：无）"
  );
  assert.equal(
    ctx.modelSaveText({
      result: { name: "m2", persisted: true, applies: "live", active: "m2" },
      verify: { ok: true, active: "m2" },
    }),
    "已保存「m2」（persisted=true，applies=live；当前生效：m2） 回读=一致(active=m2)"
  );
});

test("模块 ops 读面非对象按空表与值占位", () => {
  const { ctx } = loadApp();
  const json = (v) => JSON.stringify(v);
  assert.equal(json(ctx.opsGroups(undefined)), "{}");
  assert.equal(json(ctx.opsGroups({ result: { ops: "oops" } })), "{}");
  assert.equal(json(ctx.opsGroups({ result: { ops: [1] } })), "{}");
  assert.equal(json(ctx.opsSlots(null)), "{}");
  assert.equal(json(ctx.opsSlots("oops")), "{}");
  assert.equal(ctx.opsText(null), "—");
  assert.equal(ctx.opsText([1, 2]), "1 / 2");
  assert.equal(ctx.opsText({ a: 1 }), '{"a":1}');
  assert.equal(ctx.opsText("x"), "x");
});

test("五模块 ops 读面按统一 {ops:{…}} 信封消费", async () => {
  const { ctx, cache } = loadApp(async (path) => {
    if (path === "/api/connect/ops") {
      return {
        ok: true,
        status: 200,
        json: async () => ({
          ok: true,
          result: { ops: { bt: { up: true }, wifi: { min_pass_len: 8 } } },
        }),
      };
    }
    return { ok: true, status: 200, json: async () => ({ ok: true, result: {} }) };
  });
  await ctx.moduleOpsLoad("connect");
  assert.match(cache.get("module-ops-msg").textContent, /connect 已读取 2 槽/);
});

test("接线图读面缺字段与非数组不崩", () => {
  const { ctx } = loadApp();
  const json = (v) => JSON.stringify(v);
  assert.equal(json(ctx.wiringList(null, "checks")), "[]");
  assert.equal(json(ctx.wiringList({ pins: "oops" }, "pins")), "[]");
  assert.equal(ctx.wiringHeadingText({}, 0), "形态：— · 全交叉判果 0 条（三态，判据真值在 rrd）");
  assert.equal(
    json(ctx.wiringCheckCells({ item: "x", pass: "not-applicable" })),
    '["x","不适用",null]'
  );
  assert.equal(json(ctx.wiringCheckCells(null)), '[null,"—",null]');
  assert.equal(
    json(ctx.wiringWireCells({ connector: "J1", hdr_pin: [1, 2], signal: "S", keyed: true })),
    '["J1","1/2","S",null,"",null,"有键",null,null]'
  );
  assert.equal(
    json(ctx.wiringAxisCells({ pin: "s1" })),
    '["s1",null,null,null,null,null,null,null,null,null,null,null,"—"]'
  );
  assert.equal(json(ctx.wiringRows([null, { a: 1 }], ["a", "b"])), "[[null,null],[1,null]]");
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
  assert.equal(ctx.catalogSummary({ entries: "oops" }).entries.length, 0);
  assert.equal(
    JSON.stringify(ctx.catalogCells({ id: "a", danger: "high" })),
    '["a","—","—","—","—","—","—","—","high","—","—","—","—"]'
  );
  assert.equal(JSON.stringify(ctx.catalogCells(null)), '["—","—","—","—","—","—","—","—","—","—","—","—","—"]');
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

test("WiFi 扫描表与清除回执缺字段不渲染 undefined", () => {
  const { ctx } = loadApp();
  assert.equal(JSON.stringify(ctx.wifiScanItems(undefined)), "[]");
  assert.equal(JSON.stringify(ctx.wifiScanItems({ result: { items: "oops" } })), "[]");
  assert.equal(
    JSON.stringify(ctx.wifiScanCells({ ssid: "rk" })),
    '["rk","—","—"]',
    "缺 rssi/auth 占位 —，不冒称开放"
  );
  assert.equal(
    JSON.stringify(ctx.wifiScanCells({ ssid: "x", rssi: -50, auth: false })),
    '["x","-50 dBm","开放"]'
  );
  assert.equal(ctx.wifiScanSummary({ result: { items: [] } }, 0), "0 个网络（backend=—）");
  assert.equal(ctx.wifiScanSummary({ result: { backend: "nmcli" } }, 3), "3 个网络（backend=nmcli）");
  const f = ctx.wifiForgetText({ result: { ok: true, mode: "ap" } });
  assert.equal(f.ok, true);
  assert.equal(f.text, "已清除凭据，mode=ap");
  const g = ctx.wifiForgetText({});
  assert.equal(g.ok, false, "缺 mode 不得按成功展示");
  assert.equal(g.text, "已清除凭据，mode=—");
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

test("auditSummary 不可得点名原因", () => {
  const { ctx } = loadApp();
  assert.equal(ctx.auditSummary({ available: true }, 3), "最近 3 条（最多 200）");
  assert.equal(
    ctx.auditSummary({ available: false, reason: "审计文件不存在" }, 0),
    "审计尾不可得：审计文件不存在",
  );
  assert.equal(
    ctx.auditSummary({ available: false }, 0),
    "暂无审计记录（尚未发生写操作或拒绝）",
  );
});

test("relayReplyText 回读一致与不符", () => {
  const { ctx } = loadApp();
  assert.equal(ctx.relayReplyText(true, { result: { on: true } }), "已吸合（回读 on=true）");
  assert.equal(ctx.relayReplyText(false, { result: { on: false } }), "已断开（回读 on=false）");
  assert.match(
    ctx.relayReplyText(false, { result: { on: true } }),
    /回读不符：请求 断开，实际 on=true/,
  );
  assert.equal(ctx.relayReplyText(true, {}), "回读不符：请求 吸合，实际 on=—");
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
    if (path === "/api/brain/ops") {
      return { ok: true, status: 200, json: async () => ({ ok: true, result: { ops: { asr: { asr_model: "m1", timeout_s: 30 } } } }) };
    }
    if (path === "/api/confirm") {
      return { ok: true, status: 200, json: async () => ({ ok: true, confirm_token: "tok-b" }) };
    }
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
  ctx.askConfirm = async () => true;
  await ctx.brainOpsLoad();
  ctx.document.getElementById("brain-set-group").value = "asr";
  ctx.document.getElementById("brain-set-slot").value = "asr_model";
  ctx.document.getElementById("brain-set-value").value = "m2";
  await ctx.brainOpsSave();
  assert.equal(sent.path, "/api/write/host.mod.brain_ops_set");
  assert.equal(sent.body.expected, "m1", "expected 从读面缓存自动填充");
  assert.equal(sent.body.confirm_token, "tok-b");
  assert.equal("confirm" in sent.body, false);
  assert.match(cache.get("brain-set-msg").textContent, /asr\.asr_model："m1" → "m2"/);
});

test("SSE 重连退避：失败次数指数退避并封顶 30s", () => {
  const { ctx } = loadApp(async () => ({ ok: false, status: 401, json: async () => ({}) }));
  assert.equal(ctx.sseBackoffMs(1), 2000);
  assert.equal(ctx.sseBackoffMs(2), 4000);
  assert.equal(ctx.sseBackoffMs(3), 8000);
  assert.equal(ctx.sseBackoffMs(5), 30000, "封顶 30s");
  assert.equal(ctx.sseBackoffMs(99), 30000, "超大失败次数仍封顶");
});

test("SSE v2 信封拆装与旧格式兼容", () => {
  const { ctx } = loadApp();
  const env = ctx.sseUnwrap(JSON.stringify({
    v: 2, seq: 3, ts: 1, kind: "state", data: { health: { modules: [] } },
  }));
  assert.equal(env.kind, "state");
  assert.equal(env.seq, 3);
  assert.equal(env.data.health.modules.length, 0);
  const old = ctx.sseUnwrap(JSON.stringify({ health: { modules: [] } }));
  assert.equal(old.kind, "state");
  assert.equal(old.data.health.modules.length, 0);
});

test("写状态机 409 冲突给出明确提示且不自动重试", async () => {
  let writes = 0;
  const { ctx, cache } = loadApp(async (path) => {
    if (path === "/api/auth/status") {
      return { ok: true, status: 200, json: async () => ({ authenticated: false }) };
    }
    if (path === "/api/confirm") {
      return { ok: true, status: 200, json: async () => ({ ok: true, confirm_token: "t", danger: "low" }) };
    }
    writes += 1;
    return { ok: false, status: 409, json: async () => ({ ok: false, error: "版本旧" }) };
  });
  const p = ctx.confirmWrite("/api/write/host.cfg.x", { expected: false });
  await new Promise((r) => setImmediate(r));
  ctx.confirmDone(true);
  await assert.rejects(p, /已被其他会话修改/);
  assert.equal(writes, 1, "409 不得自动重试");
  assert.equal(ctx.writePhase(), "conflict");
  assert.ok(cache.get("confirm").style.display === "none");
});

test("tabLoaders 覆盖全部七页且网络页自动扫描", async () => {
  const paths = [];
  const { ctx } = loadApp(async (path) => {
    paths.push(path);
    if (path === "/api/wifi/scan") {
      return { ok: true, status: 200, json: async () => ({ ok: true, result: { items: [], backend: "fake" } }) };
    }
    return { ok: true, status: 200, json: async () => ({ authenticated: false }) };
  });
  assert.deepEqual(
    [...ctx.rr3TabKeys()].sort(),
    ["debug", "device", "dialog", "maintenance", "model", "network", "overview"],
    "七页全部有加载器",
  );
  assert.equal(ctx.rr3TabLoad("unknown"), false);
  assert.equal(ctx.rr3TabLoad("network"), true);
  await new Promise((r) => setImmediate(r));
  assert.ok(paths.includes("/api/wifi/scan"), `网络页应触发扫描: ${paths}`);
});

test("danger 缺省/未知一律 fail-closed 须确认词", async () => {
  const { ctx } = loadApp(async (path) => {
    if (path === "/api/confirm") {
      return { ok: true, status: 200, json: async () => ({ ok: true, confirm_token: "t" }) };
    }
    return { ok: true, status: 200, json: async () => ({}) };
  });
  assert.equal(ctx.dangerWord(undefined), "确认");
  assert.equal(ctx.dangerWord(null), "确认");
  assert.equal(ctx.dangerWord("fatal"), "确认");
  assert.equal(ctx.dangerWord("HIGH"), "确认");
  assert.equal(ctx.dangerWord("high"), "确认");
  assert.equal(ctx.dangerWord("medium"), "");
  assert.equal(ctx.dangerWord("low"), "");
  let seen = "";
  ctx.askConfirm = async (_text, opts) => { seen = opts && opts.word; return false; };
  assert.equal(await ctx.confirmWrite("/api/write/host.mod.key_set", {}), null);
  assert.equal(seen, "确认", "应答缺 danger 须按 high 要求确认词");
});

test("写失败 409 不陈旧重试：按钮改为刷新读面", async () => {
  const { ctx, cache } = loadApp();
  let retries = 0;
  let refreshes = 0;
  ctx.setWriteFail("wf-msg", "已被其他会话修改", { status: 409 }, () => { retries += 1; }, () => { refreshes += 1; });
  const el = cache.get("wf-msg");
  const btn = el.children.at(-1);
  assert.equal(btn.textContent, "刷新");
  await btn.onclick();
  assert.equal(retries, 0, "409 不得重跑旧写请求");
  assert.equal(refreshes, 1);
  ctx.setWriteFail("wf-msg2", "网络失败", { status: 500 }, () => { retries += 1; });
  const btn2 = cache.get("wf-msg2").children.at(-1);
  assert.equal(btn2.textContent, "重试");
  await btn2.onclick();
  assert.equal(retries, 1);
});

test("cfg absent/null 不发陈旧 CAS，不可得清空缓存", async () => {
  let available = true;
  let saved = false;
  let confirmCalls = 0;
  const { ctx, cache } = loadApp(async (path) => {
    if (path === "/api/cfg") {
      return {
        ok: true, status: 200,
        json: async () => (available
          ? { available: true, entries: [{ target: "domain", name: "rail5v", key: "armed", saved }] }
          : { available: false, reason: "配置读面不可得" }),
      };
    }
    if (path === "/api/confirm") { confirmCalls += 1; }
    return { ok: true, status: 200, json: async () => ({}) };
  });
  ctx.document.getElementById("cfg-target").value = "domain";
  ctx.document.getElementById("cfg-name").value = "rail5v";
  ctx.document.getElementById("cfg-key").value = "armed";
  ctx.document.getElementById("cfg-value").value = "true";
  ctx.document.getElementById("cfg-evidence").value = "实测/1";
  await ctx.cfgStateLoad();
  assert.equal(cache.get("cfg-expected").value, "false");
  available = false;
  await ctx.cfgStateLoad();
  assert.equal(cache.get("cfg-expected").value, "", "不可得须清空期望值");
  await ctx.cfgWrite();
  assert.equal(confirmCalls, 0, "不可得缓存不得发起写确认");
  assert.match(cache.get("cfg-msg").textContent, /三态读面缓存无/);
  available = true;
  saved = null;
  await ctx.cfgStateLoad();
  await ctx.cfgWrite();
  assert.equal(confirmCalls, 0, "saved=null 不得以 null 作 CAS 期望");
  assert.match(cache.get("cfg-msg").textContent, /三态读面缓存无/);
});

test("cfgWrite 409 冲突后刷新读面而非重放旧写", async () => {
  let cfgReads = 0;
  let writes = 0;
  const { ctx, cache } = loadApp(async (path) => {
    if (path === "/api/auth/status") {
      return { ok: true, status: 200, json: async () => ({ authenticated: false }) };
    }
    if (path === "/api/cfg") {
      cfgReads += 1;
      return {
        ok: true, status: 200,
        json: async () => ({
          available: true,
          entries: [{ target: "domain", name: "rail5v", key: "armed", saved: false }],
        }),
      };
    }
    if (path === "/api/confirm") {
      return { ok: true, status: 200, json: async () => ({ ok: true, confirm_token: "t", danger: "high" }) };
    }
    writes += 1;
    return { ok: false, status: 409, json: async () => ({ ok: false, error: "版本旧" }) };
  });
  ctx.askConfirm = async () => true;
  ctx.document.getElementById("cfg-target").value = "domain";
  ctx.document.getElementById("cfg-name").value = "rail5v";
  ctx.document.getElementById("cfg-key").value = "armed";
  ctx.document.getElementById("cfg-value").value = "true";
  ctx.document.getElementById("cfg-evidence").value = "实测/1";
  await ctx.cfgStateLoad();
  await ctx.cfgWrite();
  assert.equal(writes, 1);
  const msg = cache.get("cfg-msg");
  assert.match(msg.textContent, /已被其他会话修改/);
  const btn = msg.children.at(-1);
  assert.equal(btn.textContent, "刷新");
  await btn.onclick();
  assert.equal(cfgReads, 2, "冲突后按钮应刷新三态读面");
  assert.equal(writes, 1, "冲突后不得重放旧写");
});

test("flowSummary/flowRowCells 流程账本读面", () => {
  const { ctx } = loadApp();
  assert.equal(ctx.flowSummary(null, 0), "流程账本不可得");
  assert.equal(ctx.flowSummary({ corrupt: 0 }, 0), "流程账本不可得");
  assert.equal(ctx.flowSummary({ flows: [], corrupt: 0 }, 0), "流程实例 0 条");
  assert.equal(
    ctx.flowSummary({ flows: [{ operation_id: "op-1" }], corrupt: 2 }, 1),
    "流程实例 1 条（损坏文件 2 份）"
  );
  assert.deepEqual(
    [...ctx.flowRowCells({
      operation_id: "op-1a2b-1",
      flow_id: "ota",
      phase: "running",
      step: "write_slot",
      attempt: 2,
      updated_ms: 1700000000000,
    })],
    ["op-1a2b-1", "ota", "running", "write_slot", "2", "1700000000000"]
  );
  assert.deepEqual([...ctx.flowRowCells(null)], ["—", "—", "—", "—", "—", "—"]);
});
