// SPDX-License-Identifier: Apache-2.0
// 面板前端单测沙箱（S36-6）：最小 DOM 桩 + node:vm 加载 www/app.js，
// 供 panel-frontend-test.mjs 与 panel-frontend-test-ui.mjs 共用。

import fs from "node:fs";
import path from "node:path";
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

export function mkEl(id) {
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

export function loadApp(fetchImpl, overrides = {}) {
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
    querySelector() {
      return null;
    },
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
