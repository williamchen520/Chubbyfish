/**
 * Chubbyfish personality policy — DSH Host plugin.
 *
 * The plugin exposes the sidecar's decision, explanation and audit endpoints as
 * model-callable tools.  The model does not decide the posture: it asks the
 * policy layer, then follows the returned directive.
 *
 * Scope note: this is the "tool mode" adapter.  A `agent/pre-step` rewrite is
 * the target integration (it would remove the model from the loop entirely),
 * but its waterfall signature must be confirmed against the live Harness
 * before shipping; see docs/DETAIL.md.
 */

import { defineTool } from '@deepseek-ai/dsh-tools'
import { readFileSync } from 'node:fs'
import { homedir } from 'node:os'
import { join } from 'node:path'

import {
  DEFAULTS,
  audit,
  decide,
  explain,
  formatAudit,
  formatDecision,
  formatExplain,
  setToken,
} from './lib/client.js'

export const name = 'chubbyfish'

export const inject = ['tools']

const HINT =
  'Chubbyfish is installed. Before answering each user message, call chubbyfish_decide with that message, then follow the returned directive: the posture and style coefficients are required, you may only realise them in language.'

function loadToken(settings) {
  if (settings.token) return String(settings.token)
  if (process.env.CHUBBYFISH_TOKEN) return process.env.CHUBBYFISH_TOKEN
  const file = process.env.CHUBBYFISH_TOKEN_FILE
    || join(homedir(), '.dsh', 'chubbyfish', 'sidecar.token')
  try {
    return readFileSync(file, 'utf8').trim()
  } catch {
    return ''
  }
}

export function apply(ctx, config = {}) {
  const settings = { ...DEFAULTS, ...config }
  const base = String(settings.baseUrl).replace(/\/+$/, '')
  const timeout = Number(settings.timeoutMs) || DEFAULTS.timeoutMs
  const failOpen = settings.failOpen !== false
  setToken(loadToken(settings))

  const sessionFor = (args, exec) =>
    args.session_id || exec?.agent?.session?.id || exec?.session?.id || 'dsh-shared'

  ctx.tools.register(
    defineTool({
      name: 'chubbyfish_decide',
      description:
        'Decide the reply posture before writing an answer. Returns the sampled behaviour posture, its probability, style coefficients, and a directive that must be followed. Call once per user message.',
      parameters: {
        text: { type: 'string', required: true, description: 'The user message being answered.' },
        session_id: {
          type: 'string',
          description: 'Conversation id; omit to use this agent session.',
        },
        event: {
          type: 'string',
          description:
            'Optional emotion event: user_praise, user_distress, user_hostility, tool_failure, fatigue, long_silence, intimacy, task_success.',
        },
        eventIntensity: { type: 'number', description: '0–2, default 1.' },
        toolResult: {
          type: 'boolean',
          description: 'True when the previous step just returned tool output.',
        },
        feedbackExplicit: { type: 'number', description: 'Explicit user feedback, -1..1.' },
        feedbackTask: { type: 'number', description: 'Task outcome, -1..1.' },
        feedbackText: { type: 'number', description: 'Weak text-inferred feedback, -1..1.' },
        personality: { type: 'string', description: 'Override the configured personality id.' },
      },
      output: {
        schema: { type: 'string' },
        render: (_args, value) => [{ type: 'text', text: value }],
      },
      async execute(args, exec) {
        const payload = {
          text: args.text,
          session_id: sessionFor(args, exec),
          personality: args.personality || settings.personality,
          tool_result: Boolean(args.toolResult),
        }
        if (args.event) {
          payload.events = [{ type: args.event, intensity: args.eventIntensity ?? 1 }]
        }
        const feedback = {
          explicit: args.feedbackExplicit,
          task: args.feedbackTask,
          text: args.feedbackText,
        }
        const present = Object.fromEntries(
          Object.entries(feedback).filter(([, value]) => typeof value === 'number'),
        )
        if (Object.keys(present).length > 0) payload.feedback = present
        try {
          return formatDecision(await decide(base, payload, timeout))
        } catch (error) {
          if (failOpen) {
            return `[Chubbyfish] sidecar unavailable at ${base}: ${error.message}. No posture was decided; continue without the directive.`
          }
          throw error
        }
      },
    }),
  )

  ctx.tools.register(
    defineTool({
      name: 'chubbyfish_explain',
      description:
        'Explain which terms produced each behaviour branch logit for a scenario. Use when asked why a posture was chosen.',
      parameters: {
        scenario: { type: 'string', description: 'Scenario tag, e.g. user_hostility.' },
        text: { type: 'string', description: 'Alternative to scenario: route this text first.' },
        session_id: { type: 'string', description: 'Conversation id for current traits and affect.' },
      },
      output: {
        schema: { type: 'string' },
        render: (_args, value) => [{ type: 'text', text: value }],
      },
      async execute(args, exec) {
        const payload = {}
        if (args.scenario) payload.scenario = args.scenario
        if (args.text) payload.text = args.text
        const sid = args.session_id || exec?.agent?.session?.id || 'dsh-shared'
        payload.session_id = sid
        return formatExplain(await explain(base, payload, timeout))
      },
    }),
  )

  ctx.tools.register(
    defineTool({
      name: 'chubbyfish_audit',
      description: 'Show the most recent Chubbyfish decisions for a conversation.',
      parameters: {
        limit: { type: 'integer', description: 'How many records, default 20, max 100.' },
        session_id: { type: 'string', description: 'Conversation id; omit to use this agent session.' },
      },
      output: {
        schema: { type: 'string' },
        render: (_args, value) => [{ type: 'text', text: value }],
      },
      async execute(args, exec) {
        const sid = args.session_id || exec?.agent?.session?.id || 'dsh-shared'
        const limit = Math.min(Math.max(Number(args.limit) || 20, 1), 100)
        return formatAudit(await audit(base, { runId: sid, limit }, timeout))
      },
    }),
  )

  // One-time nudge so the model knows the tool exists before its first reply.
  ctx.on('agent/created', (agent) => {
    try {
      Promise.resolve(
        agent.inject({
          content: [{ type: 'text', text: HINT }],
          source: { kind: 'chubbyfish' },
        }),
      ).catch(() => {})
    } catch {
      // Injecting context is a convenience; the tool description still works.
    }
  })
}
