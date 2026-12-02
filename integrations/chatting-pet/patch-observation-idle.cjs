/**
 * Second-stage patch: screen observations and self-play observations.
 *
 * Keeps idle-chat prompt from carrying raw desktop text, and makes
 * self-play emit an observation instead of embedding a window title.
 *
 *   node patch-observation-idle.cjs --package <dir> [--apply]
 */

'use strict';

const { existsSync, readFileSync, writeFileSync } = require('node:fs');
const { join } = require('node:path');

const args = process.argv.slice(2);
const packageArg = args.indexOf('--package');
const pkg = packageArg >= 0 ? args[packageArg + 1] : null;
const apply = args.includes('--apply');

if (!pkg) {
  console.error('usage: node patch-observation-idle.cjs --package <dir> [--apply]');
  process.exit(2);
}

const voicePath = join(pkg, 'runtime', 'electron-helper', 'voice-module.js');
if (!existsSync(voicePath)) {
  console.error(`not found: ${voicePath}`);
  process.exit(2);
}

let text = readFileSync(voicePath, 'utf8');
if (text.includes('externalRows.push(observationGateway.screenObservation')) {
  console.log('already patched: screen/self-play observations');
  process.exit(0);
}
if (!text.includes("require('./observation-gateway.cjs')")) {
  console.error('gateway patch must run first');
  process.exit(1);
}

const oldSelf = `      const title = String(target.name || '').slice(0, 40);
      const prompt =
        '【自己玩电脑】你刚把鼠标挪到《' + title + '》上，还滚了一下。' +
        '用一句话说说你在干嘛、或者发现了什么（20 字内，口语，不要解释、不要念窗口标题的原词）。';
      const pet = await pickPetForIdle();
      if (pet) {
        await hostRequest('POST', PET_ROUTE + '/chat?pet=' + encodeURIComponent(pet.id) + '&surface=' + pet.surface, JSON.stringify({ text: prompt }));
      }`;

const newSelf = `      const title = String(target.name || '').slice(0, 40);
      const pet = await pickPetForIdle();
      if (pet) {
        await observationGateway.emitObservation(
          observationGateway.selfPlayObservation({ title }),
          'pet:' + pet.id,
        );
        const prompt =
          '【自己玩电脑】你刚把鼠标挪到一个窗口上，还滚了一下。' +
          '用一句话说说你在干嘛、或者发现了什么（20 字内，口语，不要解释、不要念窗口标题的原词）。';
        await hostRequest('POST', PET_ROUTE + '/chat?pet=' + encodeURIComponent(pet.id) + '&surface=' + pet.surface, JSON.stringify({ text: prompt }));
      }`;

if (!text.includes(oldSelf)) {
  console.error('anchor not found: self-play');
  process.exit(1);
}
text = text.replace(oldSelf, newSelf);

const oldIdle = `      let memoryBlock = '';
      if (observations.length) {
        memoryBlock += '\\n【今天你注意到的事】\\n' + observations.map(formatObservation).join('\\n');
      }
      if (chats.length) {
        memoryBlock += '\\n【刚才和主人聊过】\\n' + chats.join('\\n');
      }
      if (ownBili.length) {
        memoryBlock += '\\n【今天在B站刷到的好玩东西】\\n' + ownBili.join('\\n');
      } else if (bili.length) {
        memoryBlock += '\\n【今天在B站刷到的好玩东西】\\n' + bili.map((p) => '- ' + biliPickLine(p)).join('\\n');
      }
      memoryBlock += qqBlock;

      if (!memoryBlock && !snapshot.title && !snapshot.text) {
        log('idle chat skip: no memory and no screen');
        return;
      }

      const pet = await pickPetForIdle();
      if (!pet) return;

      const screenLine = snapshot.title
        ? '\\n【当前桌面（仅供参考）】' + snapshot.title + (snapshot.text ? '：' + String(snapshot.text).slice(0, 160) : '')
        : '';
      const prompt =
        (memoryBlock ? '【你脑子里的记忆】' + memoryBlock : '【可聊的素材】') + screenLine +`;

const newIdle = `      let memoryBlock = '';
      if (chats.length) {
        memoryBlock += '\\n【刚才和主人聊过】\\n' + chats.join('\\n');
      }

      if (!memoryBlock && !snapshot.title && !snapshot.text) {
        log('idle chat skip: no memory and no screen');
        return;
      }

      const pet = await pickPetForIdle();
      if (!pet) return;

      const externalRows = [];
      if (snapshot.title || snapshot.text) {
        externalRows.push(observationGateway.screenObservation(snapshot));
      }
      if (qqBlock) {
        externalRows.push(observationGateway.qqObservation(qqBlock.split('\\n').slice(1), cfgNow.qqUid));
      }
      for (const pick of readBiliPicks().slice(0, 3)) {
        externalRows.push(observationGateway.biliObservation(pick));
      }
      for (const row of externalRows) {
        await observationGateway.emitObservation(row, 'pet:' + pet.id);
      }

      const prompt =
        (memoryBlock ? '【你脑子里的记忆】' + memoryBlock : '【可聊的素材】') +`;

if (!text.includes(oldIdle)) {
  console.error('anchor not found: idle chat');
  process.exit(1);
}
text = text.replace(oldIdle, newIdle);

if (!apply) {
  console.log('dry-run: anchors matched; pass --apply to write');
  process.exit(0);
}
writeFileSync(`${voicePath}.pre-idle-observation.bak`, readFileSync(voicePath, 'utf8'));
writeFileSync(voicePath, text, 'utf8');
console.log(`patched ${voicePath}`);
