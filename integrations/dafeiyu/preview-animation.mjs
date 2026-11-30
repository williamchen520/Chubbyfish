/**
 * Print the shadow animation plan for sample personas.
 *
 *   node preview-animation.mjs
 *   node preview-animation.mjs --json
 *
 * This does not touch the installed pet; it is a dry-run for the mapping.
 */

import { planAnimation } from "./animation-map.mjs";

const samples = [
  { behavior: "deliberate", label: "认真想", p: 0.42 },
  { behavior: "probe", label: "追问", p: 0.35 },
  { behavior: "tool_report", label: "查资料", p: 0.61 },
  { behavior: "soothe", label: "安抚", p: 0.55 },
  { behavior: "banter", label: "打趣", p: 0.48 },
  { behavior: "set_boundary", label: "设边界", p: 0.35 },
  { behavior: "handoff", label: "交接", p: 0.3 },
];

const hostStates = ["IDLE", "WORKING"];
const rows = [];
for (const persona of samples) {
  for (const host of hostStates) {
    rows.push({ persona: persona.behavior, host, ...planAnimation(persona, host) });
  }
}

if (process.argv.includes("--json")) {
  console.log(JSON.stringify(rows, null, 2));
} else {
  for (const row of rows) {
    console.log(
      `${row.persona.padEnd(13)} host=${row.host.padEnd(8)} ` +
      `state=${String(row.state).padEnd(8)} activity=${String(row.activity).padEnd(10)} ` +
      `apply=${row.apply.padEnd(9)} ${row.reason}`
    );
  }
}
