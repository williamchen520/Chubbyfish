/**
 * Dry-run the whale-girl mapping. No network, no pet required.
 *
 *   node integrations/whale-girl/preview.mjs
 */

import { buildControlPlan } from "./control-map.mjs";

const samples = [
  { behavior: "deliberate", sequence: ["deliberate"] },
  { behavior: "probe", sequence: ["probe"] },
  { behavior: "tool_report", sequence: ["tool_report"] },
  { behavior: "soothe", sequence: ["soothe", "closing"] },
  { behavior: "banter", sequence: ["banter"] },
  { behavior: "set_boundary", sequence: ["set_boundary"] },
  { behavior: "handoff", sequence: ["handoff"] },
];

for (const sample of samples) {
  const plan = buildControlPlan(sample);
  console.log(`${String(plan.source.behavior).padEnd(13)} mood=${plan.mood}`);
  for (const item of plan.payloads) {
    console.log(
      `  +${String(item.delayMs).padStart(4)}ms ` +
      `mood=${item.mood.padEnd(10)} say=${item.say}` +
      `${item.motion ? ` motion=${item.motion}` : ""}`
    );
  }
}
