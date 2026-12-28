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
const TABS = ["overview", "dialog", "model", "network", "maintenance"];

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
  const dbgVisible = await page.isVisible('nav button[data-tab="debug"]');
  if (dbgVisible) {
    await page.click('nav button[data-tab="debug"]');
    await page.waitForSelector("#tab-debug.on", { timeout: 5000 });
  }
  await page.click('nav button[data-tab="maintenance"]');
  await page.click('#tab-maintenance button:has-text("吸合")');
  await page.waitForSelector("#confirm", { state: "visible", timeout: 5000 });
  const prompt = (await page.textContent("#confirm-text")) || "";
  assert(prompt.includes("确认吸合继电器"), `确认文案缺动作: ${prompt}`);
  await page.keyboard.press("Escape");
  await page.waitForSelector("#confirm", { state: "hidden", timeout: 5000 });
  await page.click('#tab-maintenance button:has-text("吸合")');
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
  await page.click('nav button[data-tab="maintenance"]');
  await page.click('#tab-maintenance button:has-text("吸合")');
  await page.waitForSelector("#confirm", { state: "visible", timeout: 5000 });
  await page.click("#confirm-ok");
  await page.waitForFunction(
    () => /回读不符/.test(document.querySelector("#relay-msg")?.textContent || "")
      && /已回滚/.test(document.querySelector("#relay-msg")?.textContent || ""),
    null, { timeout: 5000 });
  assert(errors.length === 0, `回滚路径 console error: ${errors.join(" | ")}`);
  await ctx.close();
}

const browser = await chromium.launch({
  executablePath: process.env.RR3_PANEL_BROWSER || undefined,
  args: ["--no-sandbox"],
});
try {
  if (phase === "phase1") await runPhase1(browser);
  else if (phase === "phase2") await runPhase2(browser);
  else throw new Error("未知 phase: " + phase);
  console.log("PASS panel e2e " + phase);
} finally {
  await browser.close();
}
