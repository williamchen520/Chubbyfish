/**
 * Patch installed dsh-chatting-pet so Bilibili / QQ task context goes through
 * the Chubbyfish observation gateway instead of raw prompt text.
 *
 *   node patch-observation-gateway.cjs --package <dir> [--apply]
 *
 * This edits the user's installed copy (MIT); it does not vendor upstream.
 */

'use strict';

const { copyFileSync, existsSync, readFileSync, writeFileSync } = require('node:fs');
const { dirname, join } = require('node:path');

const here = __dirname;
const args = process.argv.slice(2);
const packageArg = args.indexOf('--package');
const pkg = packageArg >= 0 ? args[packageArg + 1] : null;
const apply = args.includes('--apply');

if (!pkg) {
  console.error('usage: node patch-observation-gateway.cjs --package <dir> [--apply]');
  process.exit(2);
}

const helperDir = join(pkg, 'runtime', 'electron-helper');
const voicePath = join(helperDir, 'voice-module.js');
const gatewaySrc = join(here, 'observation-gateway.cjs');
const gatewayDst = join(helperDir, 'observation-gateway.cjs');

if (!existsSync(voicePath)) {
  console.error(`not found: ${voicePath}`);
  process.exit(2);
}

let text = readFileSync(voicePath, 'utf8');
if (text.includes('observation-gateway.cjs')) {
  console.log('already patched: observation-gateway.cjs');
  process.exit(0);
}

const requireLine = "const path = require('node:path');\n";
if (!text.includes(requireLine)) {
  console.error('anchor not found: path require');
  process.exit(1);
}
text = text.replace(
  requireLine,
  requireLine + "const observationGateway = require('./observation-gateway.cjs');\n",
);

const oldAnnounce = `async function announceTask(kind, summary) {
    try {
      if (readConfig().taskFeedback === false) return;
      const pet = await pickPetForIdle();
      if (!pet) return;
      const label = kind === 'bili' ? 'B站' : 'QQ群';
      const prompt =
        '【任务完成】' + label + '的结果：' + String(summary || '').slice(0, 300) +
        '。请用一句话向主人汇报（不超过 30 字），口语、符合人设，不要念清单，也不要提「任务」这个词。';
      await hostRequest(
        'POST',
        PET_ROUTE + '/chat?pet=' + encodeURIComponent(pet.id) + '&surface=' + pet.surface,
        JSON.stringify({ text: prompt }),
      );
    } catch (e) {
      log('announce task failed: ' + (e && e.message ? e.message : String(e)));
    }
  }`;

const newAnnounce = `async function announceTask(kind, summary, observations) {
    try {
      const pet = await pickPetForIdle();
      if (!pet) return;
      const label = ({ bili: 'B站', fun: 'B站', qq: 'QQ群', wechat: '微信' })[kind] || '桌宠任务';
      const rows = Array.isArray(observations) && observations.length
        ? observations
        : (summary ? [observationGateway.taskObservation(kind, summary)] : []);
      for (const row of rows) {
        await observationGateway.emitObservation(row, 'pet:' + pet.id);
      }
      if (readConfig().taskFeedback === false) return;
      const prompt = rows.length
        ? '【任务完成】' + label + '的结果已作为观察上下文提供。请用一句话向主人汇报（不超过 30 字），口语、符合人设，不要念清单，也不要提「任务」这个词。'
        : '【任务完成】' + label + '的结果：' + String(summary || '').slice(0, 300) +
          '。请用一句话向主人汇报（不超过 30 字），口语、符合人设，不要念清单，也不要提「任务」这个词。';
      await hostRequest(
        'POST',
        PET_ROUTE + '/chat?pet=' + encodeURIComponent(pet.id) + '&surface=' + pet.surface,
        JSON.stringify({ text: prompt }),
      );
    } catch (e) {
      log('announce task failed: ' + (e && e.message ? e.message : String(e)));
    }
  }`;

if (!text.includes(oldAnnounce)) {
  console.error('anchor not found: announceTask');
  process.exit(1);
}
text = text.replace(oldAnnounce, newAnnounce);

const oldBili = `const picks = await biliRefresh(4);
        const summary = picks.length ? picks.map((p) => '《' + p.title + '》').join('、') : '今天没拉到新视频';
        announceTask('bili', summary);`;
const newBili = `const picks = await biliRefresh(4);
        const summary = picks.length ? picks.map((p) => '《' + p.title + '》').join('、') : '今天没拉到新视频';
        const observations = picks.map((p) => observationGateway.biliObservation(p));
        announceTask('bili', summary, observations);`;

if (!text.includes(oldBili)) {
  console.error('anchor not found: bili task');
  process.exit(1);
}
text = text.replace(oldBili, newBili);

const oldFun = `announceTask('fun', '《' + pick.title + '》');`;
const newFun = `announceTask('fun', '《' + pick.title + '》', [observationGateway.biliObservation(pick)]);`;
if (!text.includes(oldFun)) {
  console.error('anchor not found: fun task');
  process.exit(1);
}
text = text.replace(oldFun, newFun);

const oldQq = `const summary = lines.length ? lines.join('；') : '群里最近没新消息';
        announceTask('qq', summary);`;
const newQq = `const summary = lines.length ? lines.join('；') : '群里最近没新消息';
        const observations = [observationGateway.qqObservation(lines, cfg.qqUid)];
        announceTask('qq', summary, observations);`;
if (!text.includes(oldQq)) {
  console.error('anchor not found: qq task');
  process.exit(1);
}
text = text.replace(oldQq, newQq);

if (!apply) {
  console.log('dry-run: anchors matched; pass --apply to write');
  process.exit(0);
}

copyFileSync(gatewaySrc, gatewayDst);
writeFileSync(`${voicePath}.pre-observation.bak`, readFileSync(voicePath, 'utf8'));
writeFileSync(voicePath, text, 'utf8');
console.log(`patched ${voicePath}`);
console.log(`copied ${gatewayDst}`);
console.log('restart DSH desktop / pet helper to load the patch');
