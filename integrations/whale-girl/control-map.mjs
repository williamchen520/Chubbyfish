/**
 * Chubbyfish posture -> whale-girl control payload.
 *
 * We deliberately use `mood`, not raw `expression`: the pet owns 44 expressions
 * and its own automatic rig. Mood is the stable, semantic layer; expressions
 * and motions stay opt-in.
 */

const BASE = {
  deliberate: { mood: "thinking", say: "人家想想" },
  terse: { mood: "neutral", say: "好" },
  probe: { mood: "listening", say: "然后呢？" },
  soothe: { mood: "shy", say: "我在" },
  banter: { mood: "playful", say: "嘿嘿" },
  tool_report: { mood: "reading", say: "人家查一下" },
  set_boundary: { mood: "grumpy", say: "这个不行" },
  handoff: { mood: "neutral", say: "交给你啦" },
};

export function moodFor(persona = {}) {
  const behavior = String(persona.behavior ?? "");
  const states = persona.states ?? {};
  const emotions = persona.appraisal?.emotions ?? {};
  const affect = persona.affect ?? {};
  const safety = Number(states.safety ?? 0.7);
  const fatigue = Number(states.fatigue ?? 0.2);
  const anger = Number(emotions.anger ?? 0);
  const sadness = Number(emotions.sadness ?? 0);
  const anxiety = Number(emotions.anxiety ?? 0);
  const joy = Number(emotions.joy ?? 0);
  const arousal = Number(affect.arousal ?? 0);

  if (behavior === "set_boundary") return "grumpy";
  if (safety < 0.3) return "alert";
  if (fatigue > 0.7) return "sleepy";
  if (anger > 0.55) return "grumpy";
  if (sadness > 0.5) return "sad";
  if (anxiety > 0.5) return "sweat";
  if (joy > 0.5) return arousal > 0.5 ? "excited" : "happy";
  return BASE[behavior]?.mood ?? "neutral";
}

export function buildControlPlan(persona = {}) {
  const sequence = Array.isArray(persona.sequence) && persona.sequence.length
    ? persona.sequence
    : [persona.behavior].filter(Boolean);
  const payloads = [];
  let delayMs = 0;
  for (const behavior of sequence) {
    const item = BASE[behavior] ?? BASE.terse;
    payloads.push({
      delayMs,
      mood: behavior === persona.behavior ? moodFor(persona) : item.mood,
      say: item.say,
      bubbleMs: behavior === persona.behavior ? 3200 : 2400,
      motion: behavior === "banter" ? "selfieQuick" : null,
      behavior,
    });
    delayMs += 1800;
  }
  return {
    mood: payloads[0]?.mood ?? "neutral",
    payloads,
    source: {
      behavior: persona.behavior ?? null,
      mode: persona.mode ?? null,
      sequence,
    },
  };
}
