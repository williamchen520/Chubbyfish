/**
 * Third-stage patch: stop executor result prompts from bypassing observations,
 * and keep synthetic idle/task prompts out of the pet's own recentChats block.
 *
 *   node patch-observation-executor.cjs --package <dir> [--apply]
 */

'use strict';

const { existsSync, readFileSync, writeFileSync } = require('node:fs');
const { join } = require('node:path');

const args = process.argv.slice(2);
const packageArg = args.indexOf('--package');
const pkg = packageArg >= 0 ? args[packageArg + 1] : null;
const apply = args.includes('--apply');

if (!pkg) {
  console.error('usage: node patch-observation-executor.cjs --package <dir> [--apply]');
  process.exit(2);
}

const voicePath = join(pkg, 'runtime', 'electron-helper', 'voice-module.js');
if (!existsSync(voicePath)) {
  console.error(`not found: ${voicePath}`);
  process.exit(2);
}

let text = readFileSync(voicePath, 'utf8');
if (text.includes("announceTask('executor'") && text.includes('const synthetic = [')) {
  console.log('already patched: executor results / recentChats filter');
  process.exit(0);
}
if (!text.includes("require('./observation-gateway.cjs')")) {
  console.error('gateway patch must run first');
  process.exit(1);
}

const blocks = [
  [`        const petP = await pickPetForIdle();
        if (petP && readConfig().taskFeedback !== false) {
          await hostRequest('POST', PET_ROUTE + '/chat?pet=' + encodeURIComponent(petP.id) + '&surface=' + petP.surface, JSON.stringify({
            text: '【执行结果】' + summary + '。用一句话告诉主人搞定了没有（20 字内，口语）。',
          }));
        }`, `        announceTask('executor', summary);`],
  [`        const pet0 = await pickPetForIdle();
        if (pet0 && readConfig().taskFeedback !== false) {
          await hostRequest('POST', PET_ROUTE + '/chat?pet=' + encodeURIComponent(pet0.id) + '&surface=' + pet0.surface, JSON.stringify({
            text: '【执行结果】已经在浏览器里打开B站并刷了刷首页。用一句话告诉主人（20 字内，口语）。',
          }));
        }`, `        announceTask('bili', '已经在浏览器里打开 B 站并刷了刷首页');`],
  [`      const pet = await pickPetForIdle();
      if (pet && readConfig().taskFeedback !== false) {
        await hostRequest('POST', PET_ROUTE + '/chat?pet=' + encodeURIComponent(pet.id) + '&surface=' + pet.surface, JSON.stringify({
          text: '【执行结果】' + summary + '。用一句话告诉主人搞定了没有（20 字内，口语）。',
        }));
      }`, `      announceTask('executor', summary);`],
];

for (const [old, replacement] of blocks) {
  if (!text.includes(old)) {
    console.error('anchor not found: executor prompt');
    process.exit(1);
  }
  text = text.replace(old, replacement);
}

const oldRecent = `  const messages = bucket.filter((m) => m && typeof m.content === 'string' && m.content.trim() && !m.content.startsWith('【桌面观察】'));`;
const newRecent = `  const synthetic = [/^【你脑子里的记忆】/, /^【可聊的素材】/, /^【任务完成】/, /^【执行结果】/, /^【自己玩电脑】/, /请从记忆或桌面上/];
  const messages = bucket.filter((m) => m && typeof m.content === 'string' && m.content.trim()
    && !m.content.startsWith('【桌面观察】')
    && !synthetic.some((pattern) => pattern.test(m.content)));`;
if (!text.includes(oldRecent)) {
  console.error('anchor not found: recentChats');
  process.exit(1);
}
text = text.replace(oldRecent, newRecent);

if (!apply) {
  console.log('dry-run: anchors matched; pass --apply to write');
  process.exit(0);
}
writeFileSync(`${voicePath}.pre-executor-observation.bak`, readFileSync(voicePath, 'utf8'));
writeFileSync(voicePath, text, 'utf8');
console.log(`patched ${voicePath}`);
