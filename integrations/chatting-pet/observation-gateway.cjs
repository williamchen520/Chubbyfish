'use strict';

/**
 * Observation gateway for dsh-chatting-pet → Chubbyfish Observation Host.
 *
 * External titles / chat lines are untrusted content. They are never merged
 * into a system prompt by this module; they become observation rows.
 */

const { randomUUID } = require('node:crypto');

const DEFAULT_HOST = 'http://127.0.0.1:8767';

function isoNow() {
  return new Date().toISOString();
}

function observationId(prefix) {
  return `${prefix}_${randomUUID().replace(/-/g, '').slice(0, 24)}`;
}

const recentTexts = new Map();

function noveltyFor(text) {
  const key = String(text || '').replace(/\s+/g, ' ').trim().toLowerCase();
  if (!key) return 0.5;
  const seen = recentTexts.has(key);
  recentTexts.set(key, Date.now());
  while (recentTexts.size > 200) {
    const oldest = recentTexts.keys().next().value;
    recentTexts.delete(oldest);
  }
  return seen ? 0.2 : 0.8;
}

function baseObservation({
  source, content, modality = 'text', salience_hint = 0.35,
  stimulus_class = 'unknown', speaker = 'unknown', addressed_to = 'unknown',
  requires_response = false, trust = 'untrusted_external',
  novelty = 0.5, urgency = 0.5,
}) {
  return {
    schema: 'chubbyfish.observation.v1',
    observation_id: observationId(source),
    source,
    modality,
    started_at: isoNow(),
    content,
    salience_hint,
    novelty,
    urgency,
    stimulus_class,
    speaker,
    addressed_to,
    requires_response,
    trust,
    consent: 'explicit',
    retention: 'ephemeral',
    untrusted: true,
  };
}

function biliObservation(pick) {
  const item = pick || {};
  return baseObservation({
    source: 'bilibili',
    urgency: 0.15,
    novelty: noveltyFor(item.title + ' ' + item.bvid),
    stimulus_class: 'third_party',
    speaker: 'third_party',
    addressed_to: 'user',
    trust: 'untrusted_external',
    content: {
      type: 'video',
      bvid: String(item.bvid || ''),
      title: String(item.title || '').slice(0, 120),
      up: String(item.up || '').slice(0, 80),
      desc: String(item.desc || '').slice(0, 240),
      views: Number(item.views || 0),
      duration: Number(item.duration || 0),
      url: String(item.url || ''),
    },
    salience_hint: 0.8,
  });
}

function qqObservation(lines, uid) {
  const rows = (Array.isArray(lines) ? lines : [])
    .map((line) => String(line || '').trim())
    .filter(Boolean)
    .slice(0, 8)
    .map((line) => line.slice(0, 240));
  return baseObservation({
    source: 'qq',
    urgency: 0.2,
    novelty: noveltyFor((rows || []).join(' ')),
    stimulus_class: 'third_party',
    speaker: 'third_party',
    addressed_to: 'user',
    trust: 'untrusted_external',
    content: {
      type: 'chat',
      uid: String(uid || ''),
      lines: rows,
    },
    salience_hint: 0.75,
  });
}

function taskObservation(kind, summary) {
  return baseObservation({
    source: 'pet_task',
    urgency: 0.5,
    novelty: noveltyFor(kind + ' ' + summary),
    stimulus_class: 'tool_result',
    speaker: 'agent',
    addressed_to: 'nobody',
    trust: 'untrusted_external',
    content: {
      type: 'task_result',
      kind: String(kind || '').slice(0, 40),
      summary: String(summary || '').slice(0, 500),
    },
    salience_hint: 0.75,
  });
}

function screenObservation(snapshot) {
  const item = snapshot || {};
  return baseObservation({
    source: 'screen',
    modality: 'screen',
    urgency: 0.65,
    novelty: noveltyFor(item.title + ' ' + item.text),
    stimulus_class: 'screen_content',
    speaker: 'unknown',
    addressed_to: 'user',
    trust: 'untrusted_external',
    content: {
      type: 'screen',
      title: String(item.title || '').slice(0, 120),
      process: String(item.processName || '').slice(0, 80),
      text: String(item.text || '').slice(0, 300),
    },
    salience_hint: 0.75,
  });
}

function selfPlayObservation(snapshot) {
  const item = snapshot || {};
  return baseObservation({
    source: 'self_play',
    urgency: 0.4,
    novelty: noveltyFor(item.title),
    modality: 'other',
    content: {
      type: 'desktop_action',
      title: String(item.title || '').slice(0, 120),
      process: String(item.processName || '').slice(0, 80),
      text: String(item.text || '').slice(0, 200),
    },
    salience_hint: 0.75,
  });
}

function voiceObservation(transcript) {
  return baseObservation({
    source: 'voice',
    modality: 'voice',
    urgency: 0.35,
    novelty: noveltyFor(transcript),
    stimulus_class: 'user_ambient',
    speaker: 'user',
    addressed_to: 'unknown',
    trust: 'trusted_user',
    content: { type: 'voice_transcript', text: String(transcript || '').slice(0, 500) },
    salience_hint: 0.8,
  });
}

async function emitObservation(observation, sessionId, options = {}) {
  const host = String(options.host || process.env.CHUBBYFISH_OBSERVATION_HOST || DEFAULT_HOST)
    .replace(/\/+$/, '');
  const token = options.token !== undefined
    ? String(options.token || '')
    : String(process.env.CHUBBYFISH_PLUGIN_TOKEN || '');
  const timeoutMs = Math.max(200, Math.min(5000, Number(options.timeoutMs) || 1500));
  const fetchImpl = options.fetchImpl || globalThis.fetch;
  if (typeof fetchImpl !== 'function') {
    return { ok: false, error: 'fetch unavailable' };
  }
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const headers = { 'content-type': 'application/json' };
    if (token) headers.authorization = `Bearer ${token}`;
    const response = await fetchImpl(`${host}/v1/observations`, {
      method: 'POST',
      headers,
      body: JSON.stringify({ session_id: sessionId, observation }),
      signal: controller.signal,
    });
    if (!response.ok) {
      return { ok: false, status: response.status };
    }
    return { ok: true, status: response.status };
  } catch (error) {
    return { ok: false, error: error && error.message ? error.message : String(error) };
  } finally {
    clearTimeout(timer);
  }
}

module.exports = {
  DEFAULT_HOST,
  biliObservation,
  qqObservation,
  taskObservation,
  screenObservation,
  selfPlayObservation,
  voiceObservation,
  emitObservation,
};
