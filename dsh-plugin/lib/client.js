/**
 * Thin HTTP client for the Chubbyfish sidecar.
 *
 * Kept free of DSH imports so it can be exercised with plain Node
 * (`node test-client.mjs`) before the plugin is installed.
 */

export const DEFAULTS = {
  baseUrl: 'http://127.0.0.1:8765',
  personality: 'chubby_calm',
  timeoutMs: 8000,
}

let authToken = ''

export function setToken(token) {
  authToken = String(token || '')
}

async function request(baseUrl, path, { method = 'GET', body, timeoutMs = 8000 } = {}) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  const headers = {}
  if (body) headers['content-type'] = 'application/json'
  if (authToken) headers.authorization = `Bearer ${authToken}`
  try {
    const response = await fetch(`${baseUrl}${path}`, {
      method,
      headers: Object.keys(headers).length ? headers : undefined,
      body: body ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    })
    const raw = await response.text()
    let data
    try {
      data = raw ? JSON.parse(raw) : {}
    } catch {
      throw new Error(`non-JSON response (${response.status}): ${raw.slice(0, 200)}`)
    }
    if (!response.ok) {
      throw new Error(data?.error || `HTTP ${response.status}`)
    }
    return data
  } finally {
    clearTimeout(timer)
  }
}

export function decide(baseUrl, payload, timeoutMs = 8000) {
  return request(baseUrl, '/v1/decide', { method: 'POST', body: payload, timeoutMs })
}

export function explain(baseUrl, payload, timeoutMs = 8000) {
  return request(baseUrl, '/v1/explain', { method: 'POST', body: payload, timeoutMs })
}

export function audit(baseUrl, { runId, limit = 20 } = {}, timeoutMs = 8000) {
  const query = new URLSearchParams()
  if (runId) query.set('run_id', runId)
  query.set('limit', String(limit))
  return request(baseUrl, `/v1/audit?${query.toString()}`, { timeoutMs })
}

export function personalities(baseUrl, timeoutMs = 8000) {
  return request(baseUrl, '/v1/personalities', { timeoutMs })
}

const pct = (value) => `${(value * 100).toFixed(1)}%`

export function formatDecision(result) {
  const top = Object.entries(result.probs || {})
    .sort((a, b) => b[1] - a[1])
    .slice(0, 3)
    .map(([name, value]) => `${name}=${pct(value)}`)
    .join('  ')
  const style = Object.entries(result.style || {})
    .map(([name, value]) => `${name}×${Number(value).toFixed(2)}`)
    .join(' ')
  const route = result.route || {}
  return [
    `[Chubbyfish] posture=${result.behavior}（${result.behavior_label}） p=${pct(result.probs?.[result.behavior] ?? 0)}  turn=${result.turn}`,
    `scenario=${result.scenario}  route=${route.matched ?? 'explicit'}/${Number(route.confidence ?? 1).toFixed(2)}  top: ${top}`,
    `style: ${style}`,
    '',
    result.directive,
    '',
    `session=${result.session_id}  audit=${result.audit_id}`,
  ].join('\n')
}

export function formatExplain(result) {
  const branches = Object.entries(result.branches || {})
    .sort((a, b) => b[1].logit - a[1].logit)
    .slice(0, 2)
  const lines = [`[Chubbyfish explain] scenario=${result.scenario}`]
  for (const [name, branch] of branches) {
    const terms = branch.terms
      .slice(0, 4)
      .map((term) => `${term.name}=${Number(term.value).toFixed(2)}`)
      .join('  ')
    lines.push(`  ${name}: logit=${Number(branch.logit).toFixed(2)}  ${terms}`)
  }
  return lines.join('\n')
}

export function formatAudit(result) {
  const rows = result.records || []
  if (rows.length === 0) return '[Chubbyfish audit] no records'
  return [
    `[Chubbyfish audit] ${rows.length} decision(s)`,
    ...rows.map(
      (row) =>
        `  ${row.audit_id}  turn=${row.turn}  ${row.scenario}->${row.sampled}  p=${pct(
          row.probs?.[row.sampled] ?? 0,
        )}`,
    ),
  ].join('\n')
}
