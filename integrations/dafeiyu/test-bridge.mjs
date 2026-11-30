import assert from 'node:assert'
import { createPersonaBridge, personaLine, userTextOf } from './persona-bridge.mjs'

const calls = []
const fakeFetch = async (url, options) => {
  calls.push({ url, body: JSON.parse(options.body) })
  return {
    ok: true,
    json: async () => ({
      behavior: 'set_boundary',
      behavior_label: '设边界/拒绝',
      mode: 'defensive',
      probs: { set_boundary: 0.35 },
    }),
  }
}

const bridge = createPersonaBridge({
  baseUrl: 'http://stub',
  personality: 'chubby_warm',
  fetchImpl: fakeFetch,
})

const persona = await bridge.observe('s1', '你根本没用，闭嘴')
assert.equal(persona.behavior, 'set_boundary')
assert.equal(calls.length, 1)
assert.equal(calls[0].url, 'http://stub/v1/decide')
assert.equal(calls[0].body.personality, 'chubby_warm')

const state = bridge.decorate('s1', { kind: 'state', detail: '分析阶段' })
assert.match(state.detail, /人格 设边界\/拒绝（set_boundary） 35% · defensive/)
assert.equal(state.persona.animation.state, null)
assert.equal(state.persona.animation.apply, 'never')

const untouched = bridge.decorate('s2', { kind: 'state', detail: '分析阶段' })
assert.equal(untouched.detail, '分析阶段')

assert.equal(userTextOf({ data: { message: { content: [{ type: 'text', text: 'hi' }] } } }), 'hi')
assert.equal(userTextOf({ data: { message: { content: ['hi', 'there'] } } }), 'hi there')
assert.equal(personaLine(null), '')

const failing = createPersonaBridge({ fetchImpl: async () => { throw new Error('down') } })
assert.equal(await failing.observe('s1', 'hello'), null)
assert.equal(failing.decorate('s1', { kind: 'state' }).detail, undefined)

console.log('persona-bridge tests ok')
