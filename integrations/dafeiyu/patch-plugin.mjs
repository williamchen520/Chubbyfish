/**
 * Patch an installed dsh-dafeiyu package with the Chubbyfish persona line.
 *
 *   node patch-plugin.mjs --package <dir> --dry-run
 *   node patch-plugin.mjs --package <dir> --apply
 *
 * The patch is version-pinned: it refuses to touch a `src/plugin.js` whose
 * anchors do not match exactly once. A `.bak` copy is written before applying.
 */

import { copyFileSync, existsSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))

const args = process.argv.slice(2)
const packageArg = args.indexOf('--package')
const pkg = packageArg >= 0 ? args[packageArg + 1] : null
const apply = args.includes('--apply')
if (!pkg) {
  console.error('usage: node patch-plugin.mjs --package <dsh-dafeiyu dir> [--apply]')
  process.exit(2)
}

const pluginPath = join(pkg, 'src', 'plugin.js')
if (!existsSync(pluginPath)) {
  console.error(`not found: ${pluginPath}`)
  process.exit(2)
}

const raw = readFileSync(pluginPath, 'utf8')
const crlf = raw.includes('\r\n')
const original = crlf ? raw.replace(/\r\n/g, '\n') : raw
const edits = [
  {
    name: 'import bridge',
    from: "} from './protocol.js'",
    to: "} from './protocol.js'\nimport { createPersonaBridge, sessionIdOf, userTextOf } from './persona-bridge.mjs'",
  },
  {
    name: 'config schema',
    from: "  balanceSource: Schema.union(['auto', 'api-key', 'account']).default('auto').description('余额来源：自动优先 API Key，也可选择已登录账户'),",
    to: "  balanceSource: Schema.union(['auto', 'api-key', 'account']).default('auto').description('余额来源：自动优先 API Key，也可选择已登录账户'),\n  personaEnabled: Schema.boolean().default(false).description('在气泡中显示 Chubbyfish 人格姿态'),\n  personaBaseUrl: Schema.string().default('http://127.0.0.1:8765').description('Chubbyfish sidecar 地址'),\n  personaPersonality: Schema.string().default('chubby_calm').description('人格 id'),",
  },
  {
    name: 'defaults',
    from: "  balanceSource: 'auto',\n})",
    to: "  balanceSource: 'auto',\n  personaEnabled: false,\n  personaBaseUrl: 'http://127.0.0.1:8765',\n  personaPersonality: 'chubby_calm',\n})",
  },
  {
    name: 'public config',
    from: "    balanceSource: config.balanceSource ?? defaults.balanceSource,\n  }",
    to: "    balanceSource: config.balanceSource ?? defaults.balanceSource,\n    personaEnabled: config.personaEnabled === true,\n    personaBaseUrl: config.personaBaseUrl ?? defaults.personaBaseUrl,\n    personaPersonality: config.personaPersonality ?? defaults.personaPersonality,\n  }",
  },
  {
    name: 'bridge instance',
    from: '  startRuntime(settings.get())',
    to: "  const personaBridge = createPersonaBridge({\n    baseUrl: settings.get().personaBaseUrl,\n    personality: settings.get().personaPersonality,\n    enabled: settings.get().personaEnabled === true,\n  })\n\n  startRuntime(settings.get())",
  },
  {
    name: 'event handler',
    from: '      for (const message of reducer.handle(session, event)) bridge.send(message)',
    to: "      const personaSession = sessionIdOf(session)\n      if (event?.type === 'user/message') {\n        void personaBridge.observe(personaSession, userTextOf(event))\n      }\n      for (const message of reducer.handle(session, event)) {\n        bridge.send(personaBridge.decorate(personaSession, message))\n      }",
  },
]

let patched = original
for (const edit of edits) {
  const count = patched.split(edit.from).length - 1
  if (count !== 1) {
    console.error(`anchor "${edit.name}" matched ${count} times; refusing to patch`)
    process.exit(1)
  }
  patched = patched.replace(edit.from, edit.to)
}

console.log(`anchors ok: ${edits.length}`)
console.log(patched.length === original.length ? 'unchanged' : `+${patched.length - original.length} bytes`)

if (!apply) {
  console.log('dry-run: pass --apply to write plugin.js and copy persona-bridge.mjs')
  process.exit(0)
}

copyFileSync(join(here, 'persona-bridge.mjs'), join(pkg, 'src', 'persona-bridge.mjs'))
writeFileSync(`${pluginPath}.bak`, raw, 'utf8')
writeFileSync(pluginPath, crlf ? patched.replace(/\n/g, '\r\n') : patched, 'utf8')
console.log(`patched ${pluginPath}`)
console.log('restart DSH (or toggle the plugin) to load the new code')
