# 62. Session memory

Status: implemented.

## Goal

Keep the current session's frame separate from episodic memory:

```text
agenda        what we plan to cover
homework      what the user agreed to try
capsule       a short, sourced summary of this session
next_steps    what to pick up next time
topics        what was actually discussed
```

A capsule is not a diagnosis and not a replacement for the transcript.

## Rules

```text
append-only versions
session_id scoped
homework has open/done/dropped
capsule is written on close
closed sessions can still be read
unknown fields reject
```

## API

```text
GET  /v1/session?personality=mao&session_id=...
POST /v1/session {"patch": {...}}
POST /v1/session/close {"capsule": "...", "next_steps": [...]}
```

## Acceptance

```text
version increments
unmodified fields inherit
homework normalises status
close writes capsule and closed_at
closed session is readable
service round-trip works
```
