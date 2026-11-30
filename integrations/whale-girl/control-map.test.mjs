import assert from "node:assert/strict";
import test from "node:test";
import { buildControlPlan, moodFor } from "./control-map.mjs";
import { createWhaleBridge } from "./bridge.mjs";

test("postures map to stable moods", () => {
  assert.equal(moodFor({ behavior: "deliberate" }), "thinking");
  assert.equal(moodFor({ behavior: "soothe" }), "shy");
  assert.equal(moodFor({ behavior: "tool_report" }), "reading");
  assert.equal(moodFor({ behavior: "set_boundary" }), "grumpy");
});

test("body state overrides posture where it matters", () => {
  assert.equal(moodFor({ behavior: "deliberate", states: { safety: 0.1 } }), "alert");
  assert.equal(moodFor({ behavior: "deliberate", states: { fatigue: 0.9 } }), "sleepy");
  assert.equal(moodFor({
    behavior: "banter",
    appraisal: { emotions: { sadness: 0.8 } },
  }), "sad");
});

test("two-act sequence becomes delayed control payloads", () => {
  const plan = buildControlPlan({
    behavior: "set_boundary",
    sequence: ["set_boundary", "soothe"],
  });
  assert.equal(plan.payloads.length, 2);
  assert.equal(plan.payloads[0].mood, "grumpy");
  assert.equal(plan.payloads[1].mood, "shy");
  assert.ok(plan.payloads[1].delayMs > 0);
});

test("bridge sends the desk token to the control endpoint", async () => {
  const calls = [];
  const bridge = createWhaleBridge({
    baseUrl: "http://stub",
    token: "secret",
    fetchImpl: async (url, options) => {
      calls.push({ url, options });
      return { ok: true };
    },
  });
  assert.equal(await bridge.send({ mood: "thinking" }), true);
  assert.equal(calls[0].url, "http://stub/dsh-pet/control");
  assert.equal(calls[0].options.headers["x-dsh-pet-desk"], "secret");
  assert.equal(JSON.parse(calls[0].options.body).mood, "thinking");
});

test("bridge fails open when the pet is down", async () => {
  const bridge = createWhaleBridge({
    baseUrl: "http://stub",
    fetchImpl: async () => {
      throw new Error("ECONNREFUSED");
    },
  });
  assert.equal(await bridge.send({ mood: "happy" }), false);
});
