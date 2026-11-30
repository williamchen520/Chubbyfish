/**
 * Chubbyfish chat anchor for dsh-chatting-pet.
 *
 * Extracted from the patched `lib/index.js` so a pet upgrade only needs this
 * file replayed plus a two-line import, instead of re-editing the bundle.
 */

import { readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

const DEFAULT_ENDPOINT = "http://127.0.0.1:8765";
const DEFAULT_PERSONALITY = "chubby_ab";

export function defaultToken() {
  if (process.env.CHUBBYFISH_TOKEN) return process.env.CHUBBYFISH_TOKEN;
  const file = process.env.CHUBBYFISH_TOKEN_FILE
    || join(homedir(), ".dsh", "chubbyfish", "sidecar.token");
  try {
    return readFileSync(file, "utf8").trim();
  } catch {
    return "";
  }
}

export const POSITIVE_WORDS = [
  "谢谢", "喜欢你", "好喜欢", "厉害", "棒", "可爱", "辛苦", "乖", "爱你",
  "么么", "好棒", "开心", "聪明", "人才", "温柔", "好听", "谢啦",
];

export const NEGATIVE_WORDS = [
  "不喜欢", "笨", "蠢", "滚", "烦", "讨厌", "闭嘴", "没用", "生气", "凶", "坏",
  "垃圾", "难听",
];

/**
 * Weak text sentiment for the relational state machine.
 * Long prompts and synthetic memory blocks are not user utterances: return 0.
 */
export function textFeedback(text) {
  if (!text || text.length > 160 || text.trimStart().startsWith("【")) return 0;
  let positive = 0;
  let negative = 0;
  for (const word of POSITIVE_WORDS) if (text.includes(word)) positive += 1;
  for (const word of NEGATIVE_WORDS) if (text.includes(word)) negative += 1;
  if (positive === 0 && negative === 0) return 0;
  return Math.max(-1, Math.min(1, (positive - negative) / 2));
}

/**
 * Build the async `chubbyAnchor(petId, text)` function used by the patched
 * `chatWithPet`. Failure is always fail-open: the pet keeps chatting without
 * the anchor.
 */
export function createChubbyAnchor({
  endpoint = DEFAULT_ENDPOINT,
  personality = DEFAULT_PERSONALITY,
  token = defaultToken(),
  timeoutMs = 1500,
  fetchImpl = globalThis.fetch,
} = {}) {
  return async function chubbyAnchor(petId, text) {
    if (typeof fetchImpl !== "function") return "";
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const payload = {
        session_id: "pet:" + petId,
        personality,
        text,
        context_summary: text,
        auto_feedback: true,
      };
      const score = textFeedback(text);
      if (score !== 0) payload.feedback = { text: score };
      const headers = { "content-type": "application/json" };
      if (token) headers.authorization = `Bearer ${token}`;
      const response = await fetchImpl(endpoint.replace(/\/+$/, "") + "/v1/decide", {
        method: "POST",
        headers,
        body: JSON.stringify(payload),
        signal: controller.signal,
      });
      if (!response.ok) return "";
      const data = await response.json();
      return typeof data.chat_directive === "string"
        ? data.chat_directive
        : (typeof data.directive === "string" ? data.directive : "");
    } catch {
      return "";
    } finally {
      clearTimeout(timer);
    }
  };
}
