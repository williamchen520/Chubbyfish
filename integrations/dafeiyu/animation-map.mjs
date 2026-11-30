/**
 * Shadow animation plan for dafeiyu.
 *
 * The pet protocol only accepts seven base states plus SUCCESS/ERROR pulses.
 * There is no "soothe" or "banter" clip, so this prototype maps only where a
 * real clip exists and marks everything else as bubble-only. It does not
 * override the host state; `apply` says what an opt-in adapter may do later.
 */

const PLANS = {
  deliberate: {
    state: "THINKING",
    reason: "thinking clip",
  },
  probe: {
    state: "THINKING",
    reason: "thinking / listening",
  },
  tool_report: {
    state: "WORKING",
    activity: "using-tool",
    reason: "working clip",
  },
  terse: {
    state: "IDLE",
    reason: "short reply",
  },
  handoff: {
    state: "WAITING",
    reason: "handoff / waiting",
  },
  soothe: {
    state: null,
    reason: "no soothe clip; bubble only",
  },
  banter: {
    state: null,
    reason: "no banter clip; bubble only",
  },
  set_boundary: {
    state: null,
    reason: "avoid ERROR clip; bubble only",
  },
};

const BUSY_STATES = new Set(["THINKING", "WORKING", "SUCCESS", "ERROR", "WAITING"]);

export function planAnimation(persona, hostState = "IDLE") {
  const behavior = String(persona?.behavior ?? "");
  const base = PLANS[behavior] ?? {
    state: null,
    reason: "unknown behavior; bubble only",
  };
  const host = String(hostState || "IDLE").toUpperCase();
  const conflicts = Boolean(base.state && BUSY_STATES.has(host) && base.state !== host);
  return {
    behavior,
    hostState: host,
    state: base.state ?? null,
    activity: base.activity ?? null,
    pulse: null,
    apply: base.state && !conflicts ? "idle-only" : "never",
    bubble: true,
    reason: conflicts ? `${base.reason}; host is ${host}` : base.reason,
  };
}

export { PLANS, BUSY_STATES };
