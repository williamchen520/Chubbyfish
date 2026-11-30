/**
 * Thin HTTP adapter for dsh-whale-girl-live2d's local control endpoint.
 *
 * The host requires either a DSH session cookie or the desktop token from
 * ~/.dsh/dsh-live2d-pet-desktop.json. We read it here and never log it.
 */

import { readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { buildControlPlan } from "./control-map.mjs";

const DEFAULT_PORT = 3080;

export function readDeskConfig(home = homedir()) {
  try {
    const raw = JSON.parse(readFileSync(join(home, ".dsh", "dsh-live2d-pet-desktop.json"), "utf8"));
    return {
      token: typeof raw.token === "string" ? raw.token : "",
      port: Number(raw.port) || null,
    };
  } catch {
    return { token: "", port: null };
  }
}

export function resolveBaseUrl({ baseUrl, desk = readDeskConfig() } = {}) {
  if (baseUrl) return baseUrl.replace(/\/+$/, "");
  const env = process.env.DSH_PET_URL || process.env.DSH_PET_BASE;
  if (env) return env.replace(/\/+$/, "");
  return `http://127.0.0.1:${desk.port || DEFAULT_PORT}`;
}

export function createWhaleBridge({
  baseUrl,
  token,
  fetchImpl = globalThis.fetch,
  timeoutMs = 1200,
} = {}) {
  const desk = readDeskConfig();
  const base = resolveBaseUrl({ baseUrl, desk });
  const headers = { "content-type": "application/json" };
  const deskToken = token ?? desk.token;
  if (deskToken) headers["x-dsh-pet-desk"] = deskToken;

  async function send(payload) {
    if (typeof fetchImpl !== "function") return false;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const response = await fetchImpl(`${base}/dsh-pet/control`, {
        method: "POST",
        headers,
        body: JSON.stringify(payload),
        signal: controller.signal,
      });
      return response.ok === true;
    } catch {
      return false;
    } finally {
      clearTimeout(timer);
    }
  }

  async function apply(persona) {
    const plan = buildControlPlan(persona);
    const results = [];
    for (const item of plan.payloads) {
      if (item.delayMs > 0) {
        await new Promise((resolve) => setTimeout(resolve, item.delayMs));
      }
      results.push(await send({
        mood: item.mood,
        say: item.say,
        bubbleMs: item.bubbleMs,
        ...(item.motion ? { motion: item.motion } : {}),
      }));
    }
    return { plan, results };
  }

  return { base, hasToken: Boolean(deskToken), send, apply };
}
