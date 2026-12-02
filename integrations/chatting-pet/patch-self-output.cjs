/**
 * Fourth-stage patch: mark TTS playback with a self-output flag so the
 * independent system-audio worker can skip Chubbyfish's own voice.
 *
 *   node patch-self-output.cjs --package <dir> [--apply]
 */

'use strict';

const { existsSync, readFileSync, writeFileSync } = require('node:fs');
const { join } = require('node:path');

const args = process.argv.slice(2);
const packageArg = args.indexOf('--package');
const pkg = packageArg >= 0 ? args[packageArg + 1] : null;
const apply = args.includes('--apply');

if (!pkg) {
  console.error('usage: node patch-self-output.cjs --package <dir> [--apply]');
  process.exit(2);
}

const voicePath = join(pkg, 'runtime', 'electron-helper', 'voice-module.js');
if (!existsSync(voicePath)) {
  console.error(`not found: ${voicePath}`);
  process.exit(2);
}

let text = readFileSync(voicePath, 'utf8');
if (text.includes('speaking.flag')) {
  console.log('already patched: self-output flag');
  process.exit(0);
}

const oldLog = "const logPath = path.join(voiceDir, 'speech.log');";
const newLog = "const logPath = path.join(voiceDir, 'speech.log');\n  const speakingFlagPath = path.join(voiceDir, 'speaking.flag');";
if (!text.includes(oldLog)) {
  console.error('anchor not found: logPath');
  process.exit(1);
}
text = text.replace(oldLog, newLog);

const oldState = `    speechPlaying = phase === 'start';
    log('speech playback ' + (speechPlaying ? 'start' : 'end'));`;
const newState = `    speechPlaying = phase === 'start';
    try {
      if (speechPlaying) fs.writeFileSync(speakingFlagPath, '1');
      else fs.unlinkSync(speakingFlagPath);
    } catch (_) { /* ignore */ }
    log('speech playback ' + (speechPlaying ? 'start' : 'end'));`;
if (!text.includes(oldState)) {
  console.error('anchor not found: speech state');
  process.exit(1);
}
text = text.replace(oldState, newState);

if (!apply) {
  console.log('dry-run: anchors matched; pass --apply to write');
  process.exit(0);
}
writeFileSync(`${voicePath}.pre-self-output.bak`, readFileSync(voicePath, 'utf8'));
writeFileSync(voicePath, text, 'utf8');
console.log(`patched ${voicePath}`);
