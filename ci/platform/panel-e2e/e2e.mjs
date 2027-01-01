// SPDX-License-Identifier: Apache-2.0
// 面板浏览器 e2e（P-07）：真 Chromium 驱动真面板服务，零跳过；phase1 覆盖登录/负例/
// 九视图/写确认→回读→审计/SSE 重连/移动视口/零 console error，phase2 覆盖回读不符回滚。

import { chromium } from "playwright";

const phase = process.argv[2] || "phase1";
const base = process.env.RR3_PANEL_URL;
const token = process.env.RR3_PANEL_TOKEN;
if (!base || !token) {
  console.error("缺 RR3_PANEL_URL / RR3_PANEL_TOKEN（须由 Rust e2e 夹具注入）");
  process.exit(2);
}
const assert = (cond, msg) => { if (!cond) throw new Error(msg); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const TABS = ["overview", "dialog", "device", "model", "network", "maintenance"];

async function login(page, bad) {
  await page.waitForSelector("#login", { state: "visible", timeout: 5000 });
  await page.fill("#login-token", bad ? "wrong-token" : token);
  await page.click("#login .btn");
  if (bad) {
    await page.waitForFunction(
      () => /登录失败|令牌/.test(document.querySelector("#login-msg")?.textContent || ""),
      null, { timeout: 5000 });
    assert(await page.isVisible("#login"), "错令牌仍须停在登录框");
    return;
  }
  await page.waitForSelector("#login", { state: "hidden", timeout: 5000 });
}

async function gotoLogin(page) {
  await page.goto(base + "/", { waitUntil: "domcontentloaded" });
}

async function views(page) {
  for (const tab of TABS) {
    await page.click(`nav button[data-tab="${tab}"]`);
    await page.waitForSelector(`#tab-${tab}.on`, { timeout: 5000 });
    const text = (await page.textContent(`#tab-${tab}`)) || "";
    assert(text.trim().length > 0, `视图 ${tab} 无内容`);
  }
}

async function overflow(page) {
  const bad = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  assert(bad <= 1, `页面横向溢出 ${bad}px`);
}
async function a11y(page, tag) {
  const bad = await page.evaluate(() => {
    const out = [];
    if (!document.documentElement.lang) out.push("html 缺 lang");
    if (!document.querySelector("main")) out.push("缺 main");
    if (!document.querySelector("header")) out.push("缺 header");
    if (!document.querySelector("section")) out.push("缺 section");
    const seen = new Map();
    document.querySelectorAll("[id]").forEach((el) => {
      if (seen.has(el.id)) out.push("重复 id " + el.id);
      seen.set(el.id, 1);
    });
    document.querySelectorAll("input, select, textarea").forEach((el) => {
      const vis = !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length);
      if (!vis) return;
      const name = el.getAttribute("aria-label") || el.getAttribute("placeholder")
        || el.getAttribute("title") || (el.id && document.querySelector(`label[for="${el.id}"]`))
        || (el.closest && el.closest("label"));
      if (!name) out.push("控件缺可访问名: " + (el.id || el.tagName));
    });
    document.querySelectorAll("button").forEach((el) => {
      const vis = !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length);
      if (vis && !((el.innerText || "").trim() || el.getAttribute("aria-label") || el.getAttribute("title"))) {
        out.push("按钮缺可访问名");
      }
    });
    document.querySelectorAll('[role="dialog"]').forEach((d) => {
      if (!d.getAttribute("aria-modal")) out.push("dialog 缺 aria-modal");
    });
    if (!document.querySelector('[aria-live="polite"], [role="status"]')) out.push("缺 aria-live 消息区");
    return out;
  });
  assert(bad.length === 0, `a11y 基线失败(${tag}): ${bad.join("; ")}`);
}

async function confirmModal(page, word) {
  await page.waitForSelector("#confirm", { state: "visible", timeout: 5000 });
  if (word) {
    await page.waitForSelector("#confirm-word", { state: "visible", timeout: 3000 });
    await page.fill("#confirm-word", word);
  }
  await page.click("#confirm-ok");
  await page.waitForSelector("#confirm", { state: "hidden", timeout: 5000 });
}

async function runPhase1(browser) {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  const errors = [];
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  page.on("pageerror", (e) => errors.push(String(e)));
  const unauth = await ctx.request.get(base + "/api/state");
  assert(unauth.status() === 401, `未登录 /api/state 应 401，实得 ${unauth.status()}`);
  await gotoLogin(page);
  await login(page, true);
  errors.length = 0;
  await login(page, false);
  await a11y(page, "phase1-login");
  const csrfDeny = await page.evaluate(async () => {
    const r = await fetch("/api/action/host.act.relay", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ on: true, expected: false }),
    });
    return r.status;
  });
  assert(csrfDeny === 401, `缺 CSRF 头应被拒（401），实得 ${csrfDeny}`);
  errors.length = 0;
  await page.waitForSelector("#health tbody tr", { timeout: 5000 });
  let sseCount = 0;
  page.on("request", (r) => { if (r.url().includes("/api/events")) sseCount += 1; });
  await page.evaluate(() => { if (typeof startEvents === "function") startEvents(); });
  for (let i = 0; i < 80 && sseCount < 2; i += 1) await sleep(100);
  assert(sseCount >= 2, `SSE 断线后须自动重连，实得请求 ${sseCount}`);
  await views(page);
  await a11y(page, "phase1-views");
  await page.click('nav button[data-tab="device"]');
  await page.waitForFunction(
    () => {
      const t = document.querySelector("#device-hw-msg")?.textContent || "";
      return t.length > 0 && !t.includes("从接线图装配单读取");
    },
    null, { timeout: 5000 });
  assert(await page.isVisible("#face-sel") && await page.isVisible("#beep-msg"), "设备页须含表情与喇叭");
  assert(await page.isVisible("#battery") === false, "不得出现未定义控件");
  assert(await page.isVisible("#device-sensors") && await page.isVisible("#device-battery"), "设备页须含传感器与电池表");
  assert(await page.isVisible("#board-state-msg"), "设备页须含舵机与板侧摘要卡");
  const dbgVisible = await page.isVisible('nav button[data-tab="debug"]');
  if (dbgVisible) {
    await page.click('nav button[data-tab="debug"]');
    await page.waitForSelector("#tab-debug.on", { timeout: 5000 });
  }
  await page.click('nav button[data-tab="device"]');
  await page.click('#tab-device button:has-text("吸合")');
  await page.waitForSelector("#confirm", { state: "visible", timeout: 5000 });
  const prompt = (await page.textContent("#confirm-text")) || "";
  assert(prompt.includes("确认吸合继电器"), `确认文案缺动作: ${prompt}`);
  await page.keyboard.press("Escape");
  await page.waitForSelector("#confirm", { state: "hidden", timeout: 5000 });
  await page.click('#tab-device button:has-text("吸合")');
  await page.waitForSelector("#confirm", { state: "visible", timeout: 5000 });
  await page.keyboard.press("Enter");
  await page.waitForFunction(
    () => /已吸合/.test(document.querySelector("#relay-msg")?.textContent || ""),
    null, { timeout: 5000 });
  await page.waitForFunction(
    () => /panel\.act\.relay/.test(document.querySelector("#audit")?.textContent || ""),
    null, { timeout: 5000 });
  const undef = await page.evaluate(() => /undefined|NaN/.test(document.body.innerText));
  assert(!undef, "页面不得出现 undefined/NaN 占位");
  const mobile = await browser.newContext({ viewport: { width: 375, height: 812 } });
  const mp = await mobile.newPage();
  const mErr = [];
  mp.on("console", (m) => { if (m.type() === "error") mErr.push(m.text()); });
  mp.on("pageerror", (e) => mErr.push(e.stack || String(e)));
  mp.on("response", (r) => { if (r.status() >= 400) mErr.push(`HTTP ${r.status()} ${r.url()}`); });
  await gotoLogin(mp);
  await login(mp, false);
  await mp.waitForSelector("#health tbody tr", { timeout: 5000 });
  await views(mp);
  await overflow(mp);
  const small = await browser.newContext({ viewport: { width: 320, height: 640 } });
  const sp = await small.newPage();
  await gotoLogin(sp);
  await login(sp, false);
  await sp.waitForSelector("#health tbody tr", { timeout: 5000 });
  await overflow(sp);
  await small.close();
  await mp.click('header button[data-act="doLogout"]');
  await mp.waitForSelector("#login", { state: "visible", timeout: 5000 });
  const afterLogout = await mobile.request.get(base + "/api/state");
  assert(afterLogout.status() === 401, `登出后 /api/state 应 401，实得 ${afterLogout.status()}`);
  assert(mErr.length === 0, `移动端 console error: ${mErr.join(" | ")}`);
  assert(errors.length === 0, `桌面 console error: ${errors.join(" | ")}`);
  await ctx.close();
  await mobile.close();
}

async function runPhase2(browser) {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  const errors = [];
  page.on("console", (m) => {
    if (m.type() === "error" && !/502/.test(m.text())) errors.push(m.text());
  });
  page.on("pageerror", (e) => errors.push(String(e)));
  await gotoLogin(page);
  await login(page, false);
  await page.waitForSelector("#health tbody tr", { timeout: 5000 });
  await page.click('nav button[data-tab="device"]');
  await page.click('#tab-device button:has-text("吸合")');
  await page.waitForSelector("#confirm", { state: "visible", timeout: 5000 });
  await page.click("#confirm-ok");
  await page.waitForFunction(
    () => /回读不符/.test(document.querySelector("#relay-msg")?.textContent || "")
      && /已回滚/.test(document.querySelector("#relay-msg")?.textContent || ""),
    null, { timeout: 5000 });
  assert(errors.length === 0, `回滚路径 console error: ${errors.join(" | ")}`);
  await ctx.close();
}

async function runPhase3(browser) {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  const errors = [];
  page.on("console", (m) => {
    if (m.type() === "error" && !/Failed to load resource: the server responded with a status of (401|409|428|503)/.test(m.text())) {
      errors.push(m.text());
    }
  });
  page.on("pageerror", (e) => errors.push(String(e)));
  await gotoLogin(page);
  await login(page, false);
  await a11y(page, "phase3-login");
  await page.click('nav button[data-tab="overview"]');
  await page.waitForFunction(
    () => /运行正常|需要处理/.test(document.querySelector("#overview-msg")?.textContent || ""),
    null, { timeout: 5000 });
  assert(await page.isVisible('#overview-actions button:has-text("开始对话")'), "概览须有运行入口");
  await page.click('#overview-actions button:has-text("开始对话")');
  await page.waitForSelector("#tab-dialog.on", { timeout: 5000 });
  await page.click('nav button[data-tab="dialog"]');
  await page.fill("#dialog-text-input", "你好");
  await page.click('button[data-act="dialogText"]');
  await confirmModal(page);
  await page.waitForFunction(
    () => /已起文本轮/.test(document.querySelector("#dialog-text-msg")?.textContent || ""),
    null, { timeout: 5000 });
  await page.click('button[data-act="dialogStop"]');
  await page.waitForFunction(
    () => /已停止|无在跑/.test(document.querySelector("#dialog-stop-msg")?.textContent || ""),
    null, { timeout: 5000 });
  await page.click('nav button[data-tab="model"]');
  await page.waitForFunction(
    () => document.querySelectorAll("#model-rows tbody tr").length >= 2,
    null, { timeout: 5000 });
  const m1Row = page.locator("#model-rows tbody tr", { hasText: "m1" }).first();
  await m1Row.locator('button:has-text("测试")').click();
  await confirmModal(page);
  await page.waitForFunction(
    () => /探测通过|连通/.test(document.querySelector("#model-rows-msg")?.textContent || ""),
    null, { timeout: 5000 });
  const ctx2 = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const p2 = await ctx2.newPage();
  await gotoLogin(p2);
  await login(p2, false);
  await p2.click('nav button[data-tab="model"]');
  await p2.waitForFunction(
    () => document.querySelectorAll("#model-rows tbody tr").length >= 2,
    null, { timeout: 5000 });
  await p2.locator("#model-rows tbody tr", { hasText: "m2" }).first()
    .locator('button:has-text("激活")').click();
  await confirmModal(p2);
  await p2.waitForFunction(
    () => /当前生效：m2/.test(document.querySelector("#model-rows-msg")?.textContent || ""),
    null, { timeout: 5000 });
  await ctx2.close();
  const m2Row = page.locator("#model-rows tbody tr", { hasText: "m2" }).first();
  await m2Row.locator('button:has-text("激活")').click();
  await confirmModal(page);
  await page.waitForFunction(
    () => /已被其他会话修改/.test(document.querySelector("#model-rows-msg")?.textContent || ""),
    null, { timeout: 5000 });
  const refreshBtn = page.locator("#model-rows-msg button", { hasText: "刷新" });
  assert(await refreshBtn.isVisible(), "409 冲突须提供刷新按钮而非陈旧重试");
  await refreshBtn.click();
  await page.waitForFunction(
    () => /当前生效：m2/.test(document.querySelector("#model-rows-msg")?.textContent || ""),
    null, { timeout: 5000 });
  await page.locator("#model-rows tbody tr", { hasText: "m1" }).first()
    .locator('button:has-text("激活")').click();
  await confirmModal(page);
  await page.waitForFunction(
    () => /当前生效：m1/.test(document.querySelector("#model-rows-msg")?.textContent || ""),
    null, { timeout: 5000 });
  await page.click('nav button[data-tab="network"]');
  await page.fill("#wifi-ssid", "TestNet");
  await page.fill("#wifi-pass", "secret123");
  await page.click('button[data-act="wifiConnect"]');
  await confirmModal(page);
  await page.waitForFunction(
    () => /connected=true/.test(document.querySelector("#wifi-connect-msg")?.textContent || ""),
    null, { timeout: 5000 });
  await page.click('nav button[data-tab="maintenance"]');
  await page.click('button[data-act="backupExport"]');
  await page.waitForFunction(
    () => /备份已导出/.test(document.querySelector("#backup-msg")?.textContent || ""),
    null, { timeout: 5000 });
  await page.fill("#ota-url", "https://ota.example/fw.img");
  await page.fill("#ota-platform", "rk3566");
  await page.fill("#ota-board", "radxa-zero3");
  await page.fill("#ota-version", "0.0.9");
  await page.fill("#ota-slot", "rr_b");
  await page.fill("#ota-slot-dev", "/dev/disk/by-label/rr_b");
  await page.fill("#ota-limit", "3");
  await page.click('button[data-act="otaUpgrade"]');
  await confirmModal(page, "确认");
  await page.waitForFunction(
    () => /升级已启动/.test(document.querySelector("#ota-upgrade-msg")?.textContent || ""),
    null, { timeout: 5000 });
  await page.click('nav button[data-tab="dialog"]');
  let stops = 0;
  page.on("request", (r) => { if (r.url().includes("/api/action/host.act.dialog_stop")) stops += 1; });
  await page.click('button[data-act="dialogStop"]', { clickCount: 2 });
  await page.waitForTimeout(400);
  assert(stops === 1, `双击提交只发一次（实得 ${stops}）`);
  const text = await page.evaluate(() => document.body.innerText);
  assert(!/undefined|NaN/.test(text), "phase3 页面不得出现 undefined/NaN");
  await a11y(page, "phase3-flow");
  assert(errors.length === 0, `operator 流程 console error: ${errors.join(" | ")}`);
  await page.click('header button[data-act="doLogout"]');
  await page.waitForSelector("#login", { state: "visible", timeout: 5000 });
  await ctx.close();
}

async function runPhase4(browser) {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  const errors = [];
  page.on("console", (m) => {
    if (m.type() === "error" && !/Failed to load resource: the server responded with a status of (401|403|428)/.test(m.text())) {
      errors.push(m.text());
    }
  });
  page.on("pageerror", (e) => errors.push(String(e)));
  await gotoLogin(page);
  await login(page, false);
  assert(!(await page.isVisible('nav button[data-tab="debug"]')), "operator 不得见调试台导航");
  const devStatus = await page.evaluate(async () => {
    const r = await fetch("/api/action/host.mod.module_restart", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-RR3-CSRF": csrf },
      body: JSON.stringify({ module: "rr3-act" }),
    });
    return r.status;
  });
  assert(devStatus === 403, `operator 调 dev 口应 403，实得 ${devStatus}`);
  await page.evaluate(async () => { await api("/api/auth/logout", {}); });
  await page.waitForSelector("#login", { state: "visible", timeout: 5000 });
  await login(page, false);
  page.once("dialog", (d) => d.accept(token));
  await page.click('header button[data-act="unlockDev"]');
  await page.waitForSelector('nav button[data-tab="debug"]', { state: "visible", timeout: 5000 });
  await page.click('nav button[data-tab="debug"]');
  await page.waitForFunction(
    () => document.querySelectorAll("#catalog tbody tr").length >= 56,
    null, { timeout: 5000 });
  await page.waitForFunction(
    () => document.querySelectorAll("#counters tbody tr").length >= 1,
    null, { timeout: 5000 });
  await page.click('nav button[data-tab="debug"]');
  await page.fill("#module-restart-name", "rr3-act");
  await page.click('button[data-act="moduleRestart"]');
  await confirmModal(page);
  await page.waitForFunction(
    () => /已投递手动重启/.test(document.querySelector("#module-restart-msg")?.textContent || ""),
    null, { timeout: 5000 });
  await page.click('nav button[data-tab="maintenance"]');
  await page.click('button[data-act="audit"]');
  await page.waitForFunction(
    () => /module_restart|panel\.mod\.module_restart/.test(document.querySelector("#audit")?.textContent || ""),
    null, { timeout: 5000 });
  const auditText = (await page.textContent("#audit")) || "";
  assert(/panel\.act\.relay|relay/.test(auditText), "审计须含 operator 动作留痕");
  assert(/module_restart|panel\.mod\.module_restart/.test(auditText), "审计须含 dev 模块重启留痕");
  await a11y(page, "phase4-dev");
  assert(errors.length === 0, `developer 流程 console error: ${errors.join(" | ")}`);
  await ctx.close();
}

const browser = await chromium.launch({
  executablePath: process.env.RR3_PANEL_BROWSER || undefined,
  args: ["--no-sandbox"],
});
try {
  if (phase === "phase1") await runPhase1(browser);
  else if (phase === "phase2") await runPhase2(browser);
  else if (phase === "phase3") await runPhase3(browser);
  else if (phase === "phase4") await runPhase4(browser);
  else throw new Error("未知 phase: " + phase);
  console.log("PASS panel e2e " + phase);
} finally {
  await browser.close();
}
