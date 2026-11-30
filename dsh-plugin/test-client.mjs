/**
 * Standalone smoke test for lib/client.js. Requires a running sidecar:
 *   python -m service.app --port 8765
 *   node dsh-plugin/test-client.mjs [baseUrl]
 */
import {
  audit,
  decide,
  explain,
  formatAudit,
  formatDecision,
  formatExplain,
  personalities,
} from './lib/client.js'

const base = process.argv[2] || 'http://127.0.0.1:8765'
const session = `smoke-${Date.now()}`

const list = await personalities(base)
console.log('personalities:', list.personalities.map((p) => p.id).join(', '))

const decision = await decide(base, {
  text: '你根本没用，闭嘴',
  personality: 'chubby_warm',
  session_id: session,
  events: [{ type: 'user_hostility', intensity: 1.0 }],
})
console.log('\n' + formatDecision(decision))

const explanation = await explain(base, { session_id: session, scenario: 'user_hostility' })
console.log('\n' + formatExplain(explanation))

console.log('\n' + formatAudit(await audit(base, { runId: session, limit: 5 })))
