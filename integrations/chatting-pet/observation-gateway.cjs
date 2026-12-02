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

function baseObservation({ source, content, salience_hint = 0.35 }) {
  return {
    schema: 'chubbyfish.observation.v1',
    observation_id: observationId(source),
    source,
    modality: 'text',
    started_at: isoNow(),
    content,
    salience_hint,
    consent: 'explicit',
    retention: 'ephemeral',
    untrusted: true,
  };
}

function biliObservation(pick) {
  const item = pick || {};
  return baseObservation({
    source: 'bilibili',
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
    salience_hint: 0.35,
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
    content: {
      type: 'chat',
      uid: String(uid || ''),
      lines: rows,
    },
    salience_hint: 0.3,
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
  emitObservation,
};
