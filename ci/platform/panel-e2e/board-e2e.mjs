// SPDX-License-Identifier: Apache-2.0
// 板侧面板夹具 e2e（分页控制台）：本地 HTTP 夹具提供板侧 web 产物与模拟会话/CSRF/
// 状态/审计/动作 API，真 Chromium 覆盖：令牌登录（无逐字符请求）、单请求状态与
// 退避、分页与 a11y、云能力裁剪如实点名、舵机/OLED/表情/云端配置写闭环、确认+
// CSRF+回读+审计、raw JSON 仅开发者解锁、320px 无横向溢出、登出清会话、零 console error。

import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, "..", "..", "..");
const WEB = path.join(ROOT, "rock3-tools", "firmware", "esp32-periph-base", "web");
const TOKEN = "board-test-token";
const CSRF = "csrf-test-12345678";
const SID = "0123456789abcdef0123456789abcdef";
const assert = (cond, msg) => { if (!cond) throw new Error(msg); };

function stateJson(fx) {
  return {
    pan_deg: fx.pan, tilt_deg: fx.tilt, pan_pwm_us: fx.pan ? 1500 : 0, tilt_pwm_us: 1500, frame_mode: false, expr_mode: true,
    status_mode: fx.status, expression: fx.expr, pan_min: 60, pan_max: 120,
    pan_center: 90, tilt_min: -25, tilt_max: 25, tilt_center: 0, wander_on: false,
    rail_mv: 5120, rail_raw: 2048, rail_valid: true, rail_tier: "Ok",
    rail_low_events: 0, move_fail_events: 0, selfheal_skipped: 0, binding_mismatch: 0,
    audio_on: false, audio_seq: 0, audio_sent: 0, audio_dropped: 0,
    tts_gate: false, tts_played: 1, tts_fail: 0, say_done: fx.sayDone, say_ok: fx.sayOk,
  };
}

function makeFixture() {
  const fx = {
    loginReqs: 0, stateReqs: 0, healthReqs: 0, bindingsReqs: 0,
    auditReqs: 0, oledReqs: 0, rebootReqs: 0, csrfRejects: 0,
    servoReqs: 0, faceReqs: 0, cloudGetReqs: 0, cloudSaveReqs: 0, wifiReqs: 0,
    gwReqs: 0, gwSaveReqs: 0, gwBody: null,
    gw: { host: "192.168.1.50", port: 8765, mode: "gateway", token: true, connected: true, state: "ready" },
    sayReqs: 0, sayDone: 0, sayOk: 0, sayActive: false,
    failState: 0, session: null, audit: [], cloud: false, cloudBody: null, faceBody: null,
    cloudCfg: {
      base: "https://api.example.com/v1", model: "tts-1", voice: "alloy",
      asr_model: "whisper-1", llm_model: "deepseek-chat", llmBase: "",
      llmSrc: "inherit", ttsKey: "sk-demo", llmKey: "",
    },
    pan: 90, tilt: 0, expr: "idle", status: false, rejectServo: false,
    pushAudit(event, ok) {
      this.audit.push({ seq: this.audit.length + 1, ts: 1700000000 + this.audit.length, event, ok });
      if (this.audit.length > 12) this.audit.shift();
    },
  };
  const server = http.createServer((req, res) => {
    const url = req.url || "/";
    const send = (code, body, type, headers) => {
      res.writeHead(code, Object.assign({ "Content-Type": type || "application/json; charset=utf-8" }, headers || {}));
      res.end(body);
    };
    const cookieOk = () => (req.headers.cookie || "").includes(`rr3_board_sid=${SID}`) && fx.session === SID;
    const readBody = () => new Promise((resolve) => {
      const chunks = [];
      req.on("data", (c) => chunks.push(c));
      req.on("end", () => resolve(Buffer.concat(chunks).toString("utf8")));
    });
    if (req.method === "GET" && (url === "/" || url === "/app.js" || url === "/app.css")) {
      const name = url === "/" ? "index.html" : url.slice(1);
      const type = name.endsWith(".js") ? "application/javascript; charset=utf-8"
        : name.endsWith(".css") ? "text/css; charset=utf-8" : "text/html; charset=utf-8";
      return send(200, fs.readFileSync(path.join(WEB, name), "utf8"), type);
    }
    if (req.method === "GET" && url === "/api/board/auth/status") {
      const ok = cookieOk();
      return send(200, JSON.stringify({
        authenticated: ok, csrf: ok ? CSRF : "", role: "operator", cloud: fx.cloud,
      }));
    }
    if (req.method === "POST" && url === "/api/board/auth/login") {
      fx.loginReqs += 1;
      return readBody().then((raw) => {
        const v = JSON.parse(raw || "{}");
        if (v.token !== TOKEN) {
          fx.pushAudit("board.auth.login", false);
          return send(401, JSON.stringify({ ok: false, error: "admin token missing or invalid" }));
        }
        fx.session = SID;
        fx.pushAudit("board.auth.login", true);
        return send(200, JSON.stringify({ ok: true, csrf: CSRF, role: "operator", cloud: fx.cloud }), null, {
          "Set-Cookie": `rr3_board_sid=${SID}; HttpOnly; SameSite=Strict; Path=/`,
        });
      });
    }
    if (req.method === "POST" && url === "/api/board/auth/logout") {
      if (!cookieOk()) return send(401, JSON.stringify({ ok: false, error: "session expired" }));
      if (req.headers["x-rr3-csrf"] !== CSRF) {
        fx.csrfRejects += 1;
        return send(403, JSON.stringify({ ok: false, error: "csrf token missing or invalid" }));
      }
      fx.session = null;
      fx.pushAudit("board.auth.logout", true);
      return send(200, JSON.stringify({ ok: true }), null, {
        "Set-Cookie": "rr3_board_sid=; Max-Age=0; HttpOnly; SameSite=Strict; Path=/",
      });
    }
    if (req.method === "GET" && url === "/api/board/state") {
      if (!cookieOk()) return send(401, JSON.stringify({ ok: false, error: "session expired" }));
      fx.stateReqs += 1;
      if (fx.failState > 0) {
        fx.failState -= 1;
        return send(503, JSON.stringify({ ok: false, error: "busy" }));
      }
      return send(200, JSON.stringify(stateJson(fx)));
    }
    if (req.method === "GET" && url === "/api/board/health") {
      if (!cookieOk()) return send(401, JSON.stringify({ ok: false, error: "session expired" }));
      fx.healthReqs += 1;
      return send(200, JSON.stringify({ alive: true, heap_free: 12345, tasks: 3 }));
    }
    if (req.method === "GET" && url === "/api/board/bindings") {
      if (!cookieOk()) return send(401, JSON.stringify({ ok: false, error: "session expired" }));
      fx.bindingsReqs += 1;
      return send(200, JSON.stringify({ i2c_sda: 21, cred_store: "nvs:rr3" }));
    }
    if (req.method === "GET" && url === "/api/board/audit") {
      if (!cookieOk()) return send(401, JSON.stringify({ ok: false, error: "session expired" }));
      fx.auditReqs += 1;
      return send(200, JSON.stringify({ items: fx.audit }));
    }
    if (req.method === "GET" && url === "/api/board/cloud") {
      if (!cookieOk()) return send(401, JSON.stringify({ ok: false, error: "session expired" }));
      fx.cloudGetReqs += 1;
      const c = fx.cloudCfg;
      const own = c.llmSrc === "override" && !!c.llmBase;
      const eff = own ? c.llmBase : c.base;
      const ttsKey = !!c.ttsKey, llmOwn = !!c.llmKey;
      return send(200, JSON.stringify({
        ok: true, base: c.base, model: c.model, voice: c.voice,
        asr_model: c.asr_model, llm_model: c.llm_model,
        llm_base: own ? c.llmBase : "", llm_base_effective: eff,
        llm_base_source: own ? "override" : "inherit",
        key_set: ttsKey, tts_key_set: ttsKey,
        llm_key_own: llmOwn, llm_key_effective: !!(llmOwn || ttsKey),
        llm_key_set: !!(llmOwn || ttsKey),
      }));
    }
    if (req.method === "GET" && url === "/api/board/wifi") {
      if (!cookieOk()) return send(401, JSON.stringify({ ok: false, error: "session expired" }));
      fx.wifiReqs += 1;
      return send(200, JSON.stringify({
        ok: true, current: "HomeWiFi", history: ["HomeWiFi", "Lab-Guest"],
        sta_connected: true, sta_ip: "192.168.1.88", ap_ssid: "RR3-BOARD", ap_ip: "192.168.4.1",
      }));
    }
    if (req.method === "GET" && url === "/api/board/gateway") {
      if (!cookieOk()) return send(401, JSON.stringify({ ok: false, error: "session expired" }));
      fx.gwReqs += 1;
      return send(200, JSON.stringify({
        ok: true, configured: !!fx.gw.host, host: fx.gw.host, port: fx.gw.port,
        mode: fx.gw.mode, token_set: fx.gw.token, connected: fx.gw.connected,
        state: fx.gw.state, tx_frames: 4, rx_frames: 3, drop_frames: 0, turns: 1,
      }));
    }
    if (req.method === "POST" && url === "/api/board/gateway") {
      if (!cookieOk()) return send(401, JSON.stringify({ ok: false, error: "session expired" }));
      if (req.headers["x-rr3-csrf"] !== CSRF) {
        fx.csrfRejects += 1;
        return send(403, JSON.stringify({ ok: false, error: "csrf token missing or invalid" }));
      }
      return readBody().then((raw) => {
        const v = JSON.parse(raw || "{}");
        if (typeof v.host !== "string" || !Number.isInteger(v.port) || v.port < 1 || v.port > 65535) {
          return send(200, JSON.stringify({ ok: false, err: "字段非法" }));
        }
        fx.gwSaveReqs += 1;
        fx.gwBody = v;
        fx.gw.host = v.host;
        fx.gw.port = v.port;
        fx.gw.mode = v.mode || fx.gw.mode;
        if (v.gw_token === "") fx.gw.token = false;
        else if (typeof v.gw_token === "string") fx.gw.token = true;
        fx.pushAudit("board.gateway", true);
        return send(200, JSON.stringify({
          ok: true, host: fx.gw.host, port: fx.gw.port, mode: fx.gw.mode, token_set: fx.gw.token,
        }));
      });
    }
    if (req.method === "POST" && url === "/api/board/say") {
      if (!cookieOk()) return send(401, JSON.stringify({ ok: false, error: "session expired" }));
      if (req.headers["x-rr3-csrf"] !== CSRF) {
        fx.csrfRejects += 1;
        return send(403, JSON.stringify({ ok: false, error: "csrf token missing or invalid" }));
      }
      return readBody().then(() => {
        if (fx.sayActive) return send(200, JSON.stringify({ ok: false, err: "上一条朗读尚未结束，请稍候再试" }));
        fx.sayReqs += 1;
        fx.sayActive = true;
        fx.pushAudit("board.say", true);
        setTimeout(() => { fx.sayDone += 1; fx.sayOk += 1; fx.sayActive = false; }, 450);
        return send(200, JSON.stringify({ ok: true }));
      });
    }
    if (req.method === "POST" && url === "/api/board/stop") {
      if (!cookieOk()) return send(401, JSON.stringify({ ok: false, error: "session expired" }));
      if (req.headers["x-rr3-csrf"] !== CSRF) {
        fx.csrfRejects += 1;
        return send(403, JSON.stringify({ ok: false, error: "csrf token missing or invalid" }));
      }
      fx.sayActive = false;
      return send(200, JSON.stringify({ ok: true }));
    }
    if (req.method === "POST" && (url === "/api/board/oled" || url === "/api/board/reboot"
      || url === "/api/board/servo" || url === "/api/board/face" || url === "/api/board/cloud")) {
      if (!cookieOk()) return send(401, JSON.stringify({ ok: false, error: "session expired" }));
      if (req.headers["x-rr3-csrf"] !== CSRF) {
        fx.csrfRejects += 1;
        return send(403, JSON.stringify({ ok: false, error: "csrf token missing or invalid" }));
      }
      return readBody().then((raw) => {
        if (url.endsWith("/oled")) {
          fx.oledReqs += 1;
          const v = JSON.parse(raw || "{}");
          if (v.mode === "status") {
            fx.status = true; fx.expr = "idle";
          } else if (v.mode === "cancel") {
            fx.status = false; fx.expr = "idle";
          } else {
            if (!v.text) return send(200, JSON.stringify({ ok: false, err: "text missing" }));
            fx.status = false;
          }
          fx.pushAudit("board.oled", true);
          return send(200, JSON.stringify({ ok: true, mode: v.mode || "text" }));
        }
        if (url.endsWith("/servo")) {
          fx.servoReqs += 1;
          const v = JSON.parse(raw || "{}");
          fx.servoBody = v;
          if (fx.rejectServo) {
            fx.pushAudit("board.servo", false);
            return send(200, JSON.stringify({ ok: false, err: "servo rejected (fixture)" }));
          }
          if (v.pan !== undefined) fx.pan = v.pan;
          if (v.tilt !== undefined) fx.tilt = v.tilt;
          fx.pushAudit("board.servo", true);
          return send(200, JSON.stringify({ ok: true, pan: v.pan, tilt: v.tilt, accepted: true }));
        }
        if (url.endsWith("/face")) {
          fx.faceReqs += 1;
          const v = JSON.parse(raw || "{}");
          fx.faceBody = v;
          fx.expr = v.expression || "idle"; fx.status = false;
          fx.pushAudit("board.face", true);
          return send(200, JSON.stringify({ ok: true, expression: fx.expr, hold_ms: v.hold_ms || 0 }));
        }
        if (url.endsWith("/cloud")) {
          fx.cloudSaveReqs += 1;
          const v = JSON.parse(raw || "{}");
          fx.cloudBody = v;
          const c = fx.cloudCfg;
          for (const k of ["base", "model", "voice", "asr_model", "llm_model"]) {
            if (v[k] !== undefined) c[k] = v[k];
          }
          if (v.key) c.ttsKey = v.key;
          if (v.clear_tts_key) c.ttsKey = "";
          if (v.llm_key) c.llmKey = v.llm_key;
          if (v.clear_llm_key) c.llmKey = "";
          if (v.llm_base_mode === "inherit") c.llmSrc = "inherit";
          if (v.llm_base_mode === "override" && v.llm_base) {
            c.llmBase = v.llm_base;
            c.llmSrc = "override";
          }
          fx.pushAudit("board.cloud", true);
          return send(200, JSON.stringify({ ok: true }));
        }
        fx.rebootReqs += 1;
        fx.pushAudit("board.reboot", true);
        return send(200, JSON.stringify({ ok: true }));
      });
    }
    return send(404, JSON.stringify({ ok: false, error: "not found" }));
  });
  return new Promise((resolve) => {
    server.listen(0, "127.0.0.1", () => {
      const addr = server.address();
      resolve({ fx, server, base: `http://127.0.0.1:${addr.port}` });
    });
  });
}

async function login(page) {
  await page.waitForSelector("#login", { state: "visible", timeout: 5000 });
  await page.fill("#login-token", TOKEN);
  await page.click("#login-form button[type=submit]");
  await page.waitForSelector("#app", { state: "visible", timeout: 5000 });
  await page.waitForFunction(
    () => /水平角/.test(document.querySelector("#state-rows")?.textContent || ""),
    null, { timeout: 5000 });
}

async function overflow(page) {
  const bad = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  assert(bad <= 1, `页面横向溢出 ${bad}px`);
}
async function a11y(page, tag) {
  const bad = await page.evaluate(() => {
    const out = [];
    if (!document.documentElement.lang) out.push("html 缺 lang");
    const vp = document.querySelector('meta[name="viewport"]')?.getAttribute("content") || "";
    if (!/width=device-width/.test(vp) || !/user-scalable=no/.test(vp)) out.push("viewport 缺移动端锁定");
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

async function run() {
  const { fx, server, base } = await makeFixture();
  const browser = await chromium.launch({
    executablePath: process.env.RR3_PANEL_BROWSER || undefined,
    args: ["--no-sandbox"],
  });
  try {
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    const page = await ctx.newPage();
    const errors = [];
    page.on("console", (m) => {
      if (m.type() === "error" && !/Failed to load resource: the server responded with a status of (401|503)/.test(m.text())) {
        errors.push(m.text());
      }
    });
    page.on("pageerror", (e) => errors.push(String(e)));
    await page.goto(base + "/", { waitUntil: "domcontentloaded" });
    await page.waitForSelector("#login", { state: "visible", timeout: 5000 });
    const first = await page.evaluate(() => document.body.innerText);
    assert(!/pan_deg|rail_mv|"audit"/.test(first), "首屏不得出现 raw JSON 字段");
    assert(await page.isHidden("#app"), "未登录主面板须隐藏");
    await page.fill("#login-token", "wrong-token");
    assert(fx.loginReqs === 0, "输入令牌过程不得发请求（无逐字符 oninput）");
    await page.click("#login-form button[type=submit]");
    await page.waitForFunction(
      () => /登录失败|令牌/.test(document.querySelector("#login-msg")?.textContent || ""),
      null, { timeout: 5000 });
    assert(await page.isVisible("#login"), "错令牌仍须停在登录框");
    await login(page);
    await a11y(page, "board-login");
    assert(await page.getAttribute("html", "data-theme") === "light", "默认须浅色白底主题");
    await page.click("#theme-btn");
    assert(await page.getAttribute("html", "data-theme") === "dark", "主题切换须支持深色");
    await page.click("#theme-btn");
    await page.click("#theme-btn");
    assert(await page.getAttribute("html", "data-theme") === "light", "主题循环须回到浅色");
    assert(await page.isVisible('.tab-btn[data-tab="diag"]'), "用户模式也须展示诊断入口");
    assert(await page.isVisible('.tab-btn[data-tab="dev"]'), "用户模式也须展示开发者入口");
    assert(await page.isHidden("#ov-rail"), "用户模式隐藏技术 KPI（密度开关）");
    await page.click("#mode-dev");
    assert(await page.isVisible("#ov-rail"), "开发者模式显示技术 KPI");
    assert(fx.stateReqs === 1, `登录后状态应单请求（实得 ${fx.stateReqs}）`);
    assert(fx.healthReqs === 0 && fx.bindingsReqs === 0, "健康/绑定不得自动三路轮询");
    const delays = await page.evaluate(() => [
      boardBackoffNext(1), boardBackoffNext(2), boardBackoffNext(9),
    ]);
    assert(JSON.stringify(delays) === JSON.stringify([2000, 4000, 30000]), `退避序列不符: ${delays}`);
    await page.click('.tab-btn[data-tab="cloud"]');
    await page.waitForSelector("#cloud-unsupported", { state: "visible", timeout: 5000 });
    assert(/未启用云能力/.test((await page.textContent("#cloud-unsupported")) || ""), "classic 裁剪能力须如实点名");
    assert(await page.isDisabled("#cloud-tts-save"), "不支持能力不得可提交 TTS");
    assert(await page.isDisabled("#cloud-llm-save"), "不支持能力不得可提交 LLM");
    await a11y(page, "board-cloud-classic");
    await page.click('.tab-btn[data-tab="display"]');
    await page.fill("#oled-text", "你好洛克");
    assert(/你好洛克/.test((await page.textContent("#oled-preview")) || ""), "OLED 输入须同步预览");
    await page.click("#oled-send");
    await page.waitForFunction(
      () => /文字已整屏上屏/.test(document.querySelector("#oled-msg")?.textContent || "")
        && /回读/.test(document.querySelector("#oled-msg")?.textContent || ""),
      null, { timeout: 5000 });
    assert(fx.oledReqs === 1 && fx.csrfRejects === 0, "OLED 写须带 CSRF 且只提交一次");
    await page.click("#oled-status");
    await page.waitForFunction(
      () => /已切换到姿态状态屏/.test(document.querySelector("#oled-msg")?.textContent || ""),
      null, { timeout: 5000 });
    assert(fx.oledReqs === 2 && fx.status === true, "状态屏模式须提交 mode=status");
    await page.click("#oled-cancel");
    await page.waitForFunction(
      () => /已取消文字屏/.test(document.querySelector("#oled-msg")?.textContent || ""),
      null, { timeout: 5000 });
    assert(fx.oledReqs === 3 && fx.status === false && fx.expr === "idle", "取消文字屏须恢复待机表情");
    assert(await page.inputValue("#face-hold") === "2500", "表情默认时长须为 2.5 秒自动回落");
    await page.click('.face-grid button[data-face="happy"]');
    await page.waitForFunction(
      () => /已触发表情：开心/.test(document.querySelector("#face-msg")?.textContent || "")
        && /表情：开心/.test(document.querySelector("#face-msg")?.textContent || ""),
      null, { timeout: 5000 });
    assert(fx.faceReqs === 1 && fx.faceBody.expression === "happy" && fx.faceBody.hold_ms === 2500, "表情写口形状不符");
    await page.click('.tab-btn[data-tab="servo"]');
    assert((await page.textContent("#ov-pan-sub")) === "居中 90°", "Pan KPI 说明须随状态行程渲染");
    assert((await page.textContent("#ov-tilt-sub")) === "抬头25°~低头25°", "Tilt KPI 说明须随状态行程渲染");
    assert((await page.textContent("#pan-center")) === "90", "滑块标签居中值须来自状态而非静态模板");
    assert((await page.getAttribute("#pan-slider", "min")) === "60", "滑块下限须来自状态");
    assert((await page.getAttribute("#tilt-slider", "max")) === "25", "滑块上限须来自状态");
    await page.evaluate(() => {
      const p = document.getElementById("pan-num"), t = document.getElementById("tilt-num");
      p.value = "100"; p.dispatchEvent(new Event("change", { bubbles: true }));
      t.value = "20"; t.dispatchEvent(new Event("change", { bubbles: true }));
    });
    assert((await page.inputValue("#pan-slider")) === "100", "精确输入须同步滑块");
    assert((await page.inputValue("#tilt-slider")) === "20", "精确输入须同步滑块");
    await page.click("#servo-apply");
    await page.waitForFunction(
      () => /已受理目标角度：水平 100° \/ 俯仰 20°/.test(document.querySelector("#servo-msg")?.textContent || "")
        && /已回读 P100° T20°/.test(document.querySelector("#servo-msg")?.textContent || ""),
      null, { timeout: 5000 });
    assert(fx.servoReqs === 1 && fx.csrfRejects === 0, "舵机写须带 CSRF 且只提交一次");
    assert(fx.servoBody.pan === 100 && fx.servoBody.tilt === 20, "双轴都改时须双轴下发");
    assert(/水平 100° \/ 俯仰 20°/.test((await page.textContent("#servo-cur")) || ""), "舵机回读须更新当前角度");
    await page.click("#servo-center");
    await page.waitForFunction(
      () => /水平 90° \/ 俯仰 0°/.test(document.querySelector("#servo-msg")?.textContent || "")
        && /已回读 P90° T0°/.test(document.querySelector("#servo-msg")?.textContent || ""),
      null, { timeout: 5000 });
    assert(fx.servoReqs === 2 && fx.pan === 90 && fx.tilt === 0, "垂直须按 90°/0° 生效");
    await page.click('[data-axis="tilt"][data-role="lo"]');
    assert(fx.servoReqs === 2, "预设只改目标，不得立即下发（防误触）");
    assert((await page.inputValue("#tilt-num")) === "-25", "预设须同步精确输入框");
    assert(/点「应用目标角度」下发/.test((await page.textContent("#servo-msg")) || ""), "预设须提示需确认下发");
    await page.click("#servo-apply");
    await page.waitForFunction(
      () => /已受理目标角度：俯仰 -25°/.test(document.querySelector("#servo-msg")?.textContent || "")
        && /已回读 P90° T-25°/.test(document.querySelector("#servo-msg")?.textContent || ""),
      null, { timeout: 5000 });
    assert(fx.servoReqs === 3 && fx.tilt === -25 && fx.servoBody.pan === undefined,
      "抬头预设只下发 tilt，不重发未改的 pan");
    await page.click('[data-axis="tilt"][data-role="hi"]');
    assert(fx.servoReqs === 3, "低头预设同样只改目标");
    await page.click("#servo-apply");
    await page.waitForFunction(
      () => /已受理目标角度：俯仰 25°/.test(document.querySelector("#servo-msg")?.textContent || "")
        && /已回读 P90° T25°/.test(document.querySelector("#servo-msg")?.textContent || ""),
      null, { timeout: 5000 });
    assert(fx.servoReqs === 4 && fx.tilt === 25 && fx.servoBody.pan === undefined,
      "低头预设只下发 tilt，不重发未改的 pan");
    fx.rejectServo = true;
    await page.evaluate(() => {
      const p = document.getElementById("pan-num");
      p.value = "105"; p.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await page.click("#servo-apply");
    await page.waitForFunction(
      () => /操作失败：servo rejected/.test(document.querySelector("#servo-msg")?.textContent || ""),
      null, { timeout: 5000 });
    await page.waitForTimeout(2300);
    assert(await page.inputValue("#pan-slider") === "105" && await page.inputValue("#pan-num") === "105",
      "下发失败须保留待下发目标（轮询回读不得覆盖）");
    assert(fx.pan === 90, "失败请求不得改变设备角度");
    fx.rejectServo = false;
    await page.click("#servo-apply");
    await page.waitForFunction(
      () => /已受理目标角度：水平 105°/.test(document.querySelector("#servo-msg")?.textContent || "")
        && /已回读 P105° T25°/.test(document.querySelector("#servo-msg")?.textContent || ""),
      null, { timeout: 5000 });
    assert(fx.servoReqs === 6 && fx.pan === 105 && fx.servoBody.tilt === undefined,
      "重试只下发未确认的 pan，成功后清待下发标记");
    await page.click('.tab-btn[data-tab="wifi"]');
    await page.waitForFunction(
      () => /HomeWiFi/.test(document.querySelector("#wifi-current")?.textContent || "")
        && /192\.168\.1\.88/.test(document.querySelector("#wifi-current")?.textContent || "")
        && /RR3-BOARD/.test(document.querySelector("#wifi-current")?.textContent || "")
        && /Lab-Guest/.test(document.querySelector("#wifi-history")?.textContent || ""),
      null, { timeout: 5000 });
    await page.click('#wifi-history .net-item');
    assert(await page.inputValue("#wifi-ssid") === "HomeWiFi", "WiFi 历史点击须填入 SSID");
    assert(fx.wifiReqs >= 1, "WiFi 记录读回应发出请求");
    await page.waitForFunction(
      () => /已连接/.test(document.querySelector("#gw-state")?.textContent || "")
        && /192\.168\.1\.50:8765/.test(document.querySelector("#gw-state")?.textContent || ""),
      null, { timeout: 5000 });
    assert(await page.inputValue("#gw-host") === "192.168.1.50"
      && await page.inputValue("#gw-port") === "8765"
      && await page.inputValue("#gw-mode") === "gateway", "网关配置须回填表单");
    assert(/已设置/.test((await page.textContent("#gw-token-set")) || ""), "已存令牌须只读提示");
    await page.fill("#gw-host", "192.168.1.60");
    await page.fill("#gw-port", "9000");
    await page.selectOption("#gw-mode", "local");
    await page.fill("#gw-token", "tok-demo");
    await page.click('#gw-form button[type="submit"]');
    await page.waitForSelector("#confirm", { state: "visible", timeout: 5000 });
    await page.click("#confirm-ok");
    await page.waitForFunction(
      () => /已保存/.test(document.querySelector("#gw-msg")?.textContent || ""),
      null, { timeout: 5000 });
    assert(fx.gwSaveReqs === 1 && fx.gwBody.host === "192.168.1.60" && fx.gwBody.port === 9000
      && fx.gwBody.mode === "local" && fx.gwBody.gw_token === "tok-demo", "网关配置须提交主机端口模式与令牌");
    await page.fill("#gw-host", "192.168.1.61");
    await page.check("#gw-token-clear");
    await page.click('#gw-form button[type="submit"]');
    await page.waitForSelector("#confirm", { state: "visible", timeout: 5000 });
    await page.click("#confirm-ok");
    await page.waitForFunction(
      () => /已保存/.test(document.querySelector("#gw-msg")?.textContent || ""),
      null, { timeout: 5000 });
    assert(fx.gwSaveReqs === 2 && fx.gwBody.gw_token === "" && fx.gwBody.host === "192.168.1.61",
      "清除令牌须显式提交空串且主机更新");
    await page.click('.tab-btn[data-tab="diag"]');
    await page.click("#btn-health");
    await page.click("#btn-bindings");
    await page.waitForFunction(
      () => /heap_free/.test(document.querySelector("#health-rows")?.textContent || "")
        && /i2c_sda/.test(document.querySelector("#bindings-rows")?.textContent || ""),
      null, { timeout: 5000 });
    assert(fx.healthReqs === 1 && fx.bindingsReqs === 1, "健康/绑定按需各请求一次");
    await page.waitForFunction(
      () => /board\.oled/.test(document.querySelector("#audit-rows")?.textContent || "")
        && /board\.face/.test(document.querySelector("#audit-rows")?.textContent || "")
        && /board\.servo/.test(document.querySelector("#audit-rows")?.textContent || ""),
      null, { timeout: 5000 });
    await page.click('.tab-btn[data-tab="dev"]');
    assert(await page.isHidden("#debug-box"), "raw JSON 调试区默认隐藏");
    await page.click("#debug-unlock");
    await page.waitForSelector("#confirm", { state: "visible", timeout: 5000 });
    await page.fill("#confirm-word", "错");
    await page.click("#confirm-ok");
    assert(/确认词/.test((await page.textContent("#confirm-err")) || ""), "错误确认词须拒绝");
    await page.fill("#confirm-word", "确认");
    await page.click("#confirm-ok");
    await page.waitForSelector("#debug-box", { state: "visible", timeout: 5000 });
    assert(/pan_deg/.test((await page.textContent("#debug-json")) || ""), "解锁后调试区显示 raw JSON");
    await page.click("#btn-reboot");
    await page.waitForSelector("#confirm", { state: "visible", timeout: 5000 });
    await page.fill("#confirm-word", "错");
    await page.click("#confirm-ok");
    assert(fx.rebootReqs === 0, "high 危险级确认词不符不得提交");
    await page.fill("#confirm-word", "确认");
    await page.click("#confirm-ok");
    await page.waitForFunction(
      () => /已发送重启指令/.test(document.querySelector("#dev-msg")?.textContent || ""),
      null, { timeout: 5000 });
    assert(fx.rebootReqs === 1, "重启动作须提交一次");
    await page.waitForFunction(
      () => /board\.reboot/.test(document.querySelector("#audit-rows")?.textContent || ""),
      null, { timeout: 5000 });
    const text = await page.evaluate(() => document.body.innerText);
    assert(!/undefined|NaN/.test(text), "页面不得出现 undefined/NaN 占位");
    fx.failState = 1;
    await page.waitForFunction(
      () => /状态拉取失败/.test(document.querySelector("#state-msg")?.textContent || ""),
      null, { timeout: 6000 });
    await page.waitForFunction(
      () => /状态已刷新/.test(document.querySelector("#state-msg")?.textContent || ""),
      null, { timeout: 7000 });
    const mobile = await browser.newContext({ viewport: { width: 320, height: 640 } });
    const mp = await mobile.newPage();
    const mErr = [];
    mp.on("console", (m) => { if (m.type() === "error") mErr.push(m.text()); });
    mp.on("pageerror", (e) => mErr.push(String(e)));
    await mp.goto(base + "/", { waitUntil: "domcontentloaded" });
    await login(mp);
    await overflow(mp);
    await mp.click("#mode-dev");
    for (const tab of ["overview", "servo", "display", "wifi", "cloud", "audio", "diag", "dev"]) {
      await mp.click(`.tab-btn[data-tab="${tab}"]`);
      try { await overflow(mp); } catch (e) { throw new Error(`移动端 ${tab} 页：${e.message}`); }
    }
    assert(mErr.length === 0, `移动端 console error: ${mErr.join(" | ")}`);
    await mobile.close();
    await page.click("#logout");
    await page.waitForSelector("#login", { state: "visible", timeout: 5000 });
    assert(await page.isHidden("#app"), "登出后主面板须隐藏");
    assert(fx.session === null, "登出须注销服务端会话");
    fx.cloud = true;
    await login(page);
    await page.click('.tab-btn[data-tab="cloud"]');
    await page.waitForFunction(
      () => /api\.example\.com/.test(document.querySelector("#cloud-base")?.value || ""),
      null, { timeout: 5000 });
    assert(fx.cloudGetReqs === 1, `云配置读回应单请求（实得 ${fx.cloudGetReqs}）`);
    assert(/已配置/.test((await page.textContent("#cloud-key-state")) || ""), "Key 状态须提示已配置");
    assert(await page.isChecked("#cloud-llm-inherit"), "缺省 LLM Base 须为继承");
    assert(await page.isDisabled("#cloud-llm-base"), "继承模式下自定义 Base 输入须禁用");
    assert(/继承（https:\/\/api\.example\.com\/v1）/.test((await page.textContent("#cloud-llm-source")) || ""),
      "来源标签须显示继承生效值");
    assert(/回退音频 Key/.test((await page.textContent("#cloud-llm-key-state")) || ""), "LLM Key 须显示回退状态");
    assert(!(await page.isDisabled("#cloud-key-clear")), "已设音频 Key 时清除按钮可用");
    assert(await page.isDisabled("#cloud-llm-key-clear"), "未设专属 Key 时清除按钮禁用");
    await page.fill("#cloud-base", "api.new.com/v1");
    await page.fill("#cloud-model", "tts-1");
    await page.fill("#cloud-voice", "alloy");
    await page.fill("#cloud-key", "sk-demo-key");
    await page.click("#cloud-tts-save");
    await page.waitForSelector("#confirm", { state: "visible", timeout: 5000 });
    await page.click("#confirm-ok");
    await page.waitForFunction(
      () => /已保存 TTS\/ASR 配置/.test(document.querySelector("#cloud-tts-msg")?.textContent || ""),
      null, { timeout: 5000 });
    assert(fx.cloudSaveReqs === 1 && fx.cloudBody.base === "https://api.new.com/v1", "音频 Base 须自动补 https 并写入");
    assert(fx.cloudBody.model === "tts-1" && fx.cloudBody.voice === "alloy", "TTS 必填字段须提交");
    assert(fx.cloudBody.key === "sk-demo-key" && fx.csrfRejects === 0, "音频 Key 须带 CSRF 提交且不泄露");
    assert(/继承（https:\/\/api\.new\.com\/v1）/.test((await page.textContent("#cloud-llm-source")) || ""),
      "改 TTS base 后继承的 LLM Base 须跟随生效");
    await page.click("#cloud-llm-override");
    assert(!(await page.isDisabled("#cloud-llm-base")), "自定义模式须启用输入");
    await page.fill("#cloud-llm-base", "api.llm.com/v1");
    await page.fill("#cloud-llm", "chat-demo");
    await page.fill("#cloud-llm-key", "sk-llm-key");
    await page.click("#cloud-llm-save");
    await page.waitForSelector("#confirm", { state: "visible", timeout: 5000 });
    await page.click("#confirm-ok");
    await page.waitForFunction(
      () => /已保存 LLM 配置/.test(document.querySelector("#cloud-llm-msg")?.textContent || ""),
      null, { timeout: 5000 });
    assert(fx.cloudSaveReqs === 2 && fx.cloudBody.llm_base === "https://api.llm.com/v1", "LLM Base 须独立归一化保存");
    assert(fx.cloudBody.llm_base_mode === "override", "自定义 LLM Base 须显式 override");
    assert(fx.cloudBody.llm_model === "chat-demo" && fx.cloudBody.llm_key === "sk-llm-key", "LLM 模型与独立 Key 须提交");
    assert(await page.isChecked("#cloud-llm-override"), "保存后须保持自定义模式");
    assert(/自定义/.test((await page.textContent("#cloud-llm-source")) || ""), "来源标签须显示自定义");
    assert(!(await page.isDisabled("#cloud-llm-key-clear")), "设专属 Key 后清除按钮可用");
    await page.fill("#cloud-base", "api.second.com/v1");
    await page.click("#cloud-tts-save");
    await page.waitForSelector("#confirm", { state: "visible", timeout: 5000 });
    await page.click("#confirm-ok");
    await page.waitForFunction(
      () => /已保存 TTS\/ASR 配置/.test(document.querySelector("#cloud-tts-msg")?.textContent || ""),
      null, { timeout: 5000 });
    assert(fx.cloudSaveReqs === 3 && fx.cloudBody.base === "https://api.second.com/v1", "再次更新 TTS base");
    assert(await page.isChecked("#cloud-llm-override"), "改 TTS base 后 LLM 须保持自定义");
    assert(/自定义/.test((await page.textContent("#cloud-llm-source")) || ""), "LLM 来源须保持自定义");
    assert((await page.inputValue("#cloud-llm-base")) === "https://api.llm.com/v1", "LLM 自定义 Base 不得被 TTS 更新覆盖");
    await page.click("#cloud-llm-inherit");
    await page.click("#cloud-llm-save");
    await page.waitForSelector("#confirm", { state: "visible", timeout: 5000 });
    await page.click("#confirm-ok");
    await page.waitForFunction(
      () => /已保存（继承）/.test(document.querySelector("#cloud-llm-msg")?.textContent || ""),
      null, { timeout: 5000 });
    assert(fx.cloudSaveReqs === 4 && fx.cloudBody.llm_base_mode === "inherit" && fx.cloudBody.llm_base === undefined,
      "切回继承须显式 inherit 且不带 llm_base");
    assert(await page.isChecked("#cloud-llm-inherit"), "保存后须为继承模式");
    assert(/继承（https:\/\/api\.second\.com\/v1）/.test((await page.textContent("#cloud-llm-source")) || ""),
      "切回继承后 LLM Base 须跟随当前音频 Base");
    assert(await page.isDisabled("#cloud-llm-base"), "继承模式自定义输入须禁用");
    await page.click("#cloud-llm-key-clear");
    await page.waitForSelector("#confirm", { state: "visible", timeout: 5000 });
    await page.click("#confirm-ok");
    await page.waitForFunction(
      () => /已清除 LLM Key/.test(document.querySelector("#cloud-llm-msg")?.textContent || ""),
      null, { timeout: 5000 });
    assert(fx.cloudSaveReqs === 5 && fx.cloudBody.clear_llm_key === true && fx.cloudBody.llm_key === undefined,
      "清除 LLM Key 须显式标志且不回传密文");
    assert(/回退音频 Key/.test((await page.textContent("#cloud-llm-key-state")) || ""), "清除专属 Key 后须回退音频 Key");
    assert(await page.isDisabled("#cloud-llm-key-clear"), "清除后专属 Key 按钮须禁用");
    await page.click("#cloud-key-clear");
    await page.waitForSelector("#confirm", { state: "visible", timeout: 5000 });
    await page.click("#confirm-ok");
    await page.waitForFunction(
      () => /已清除音频 Key/.test(document.querySelector("#cloud-tts-msg")?.textContent || ""),
      null, { timeout: 5000 });
    assert(fx.cloudSaveReqs === 6 && fx.cloudBody.clear_tts_key === true && fx.cloudBody.key === undefined,
      "清除音频 Key 须显式标志且不回传密文");
    assert((await page.textContent("#cloud-key-state")) === "未配置", "清除音频 Key 后须显示未配置");
    assert((await page.textContent("#cloud-llm-key-state")) === "未配置", "音频 Key 清除后 LLM Key 须为未配置");
    await page.click('.tab-btn[data-tab="audio"]');
    await page.fill("#say-text", "测试朗读");
    await page.click("#say-btn");
    assert(await page.isDisabled("#say-btn"), "云朗读提交后须锁忙，防重复点击");
    await page.waitForFunction(
      () => /朗读完成/.test(document.querySelector("#audio-msg")?.textContent || ""),
      null, { timeout: 6000 });
    assert(fx.sayReqs === 1, `云朗读须只提交一次（实得 ${fx.sayReqs}）`);
    assert(!(await page.isDisabled("#say-btn")), "朗读完成后须解锁按钮");
    await page.click("#logout");
    await page.waitForSelector("#login", { state: "visible", timeout: 5000 });
    await page.reload({ waitUntil: "domcontentloaded" });
    await page.waitForSelector("#login", { state: "visible", timeout: 5000 });
    assert(await page.isHidden("#app"), "重载后无会话须回登录框");
    assert(errors.length === 0, `桌面 console error: ${errors.join(" | ")}`);
    await ctx.close();
    console.log(`PASS board e2e（login/tabs/backoff/servo/oled/face/cloud/audit/debug/mobile；stateReqs=${fx.stateReqs}）`);
  } finally {
    await browser.close();
    server.close();
  }
}

await run();
