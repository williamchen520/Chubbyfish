import assert from "node:assert/strict";
import test from "node:test";
import { planAnimation } from "./animation-map.mjs";

test("deliberate maps to THINKING only when the host is idle", () => {
  const idle = planAnimation({ behavior: "deliberate" }, "IDLE");
  assert.equal(idle.state, "THINKING");
  assert.equal(idle.apply, "idle-only");
  const busy = planAnimation({ behavior: "deliberate" }, "WORKING");
  assert.equal(busy.apply, "never");
  assert.match(busy.reason, /host is WORKING/);
});

test("tool_report maps to WORKING with a real activity", () => {
  const plan = planAnimation({ behavior: "tool_report" }, "IDLE");
  assert.equal(plan.state, "WORKING");
  assert.equal(plan.activity, "using-tool");
});

test("expressive postures stay bubble-only", () => {
  for (const behavior of ["soothe", "banter", "set_boundary"]) {
    const plan = planAnimation({ behavior }, "IDLE");
    assert.equal(plan.state, null);
    assert.equal(plan.apply, "never");
    assert.equal(plan.bubble, true);
  }
});

test("unknown behavior never changes animation", () => {
  const plan = planAnimation({ behavior: "mystery" }, "IDLE");
  assert.equal(plan.state, null);
  assert.equal(plan.apply, "never");
});
