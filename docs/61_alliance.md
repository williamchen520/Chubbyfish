# 61. Alliance and attachment memory

Status: implemented.

## Goal

Represent the therapeutic relationship as an explicit, versioned state instead
of hiding it inside generic social warmth:

```text
bond
goals
tasks
attachment style
rupture events
repair events
```

## Rules

```text
user-owned and inferred fields are separate
ruptures are append-only
repair links to a rupture
no diagnosis from attachment style
the engine may read it later; it does not change behaviour yet
```

## API

```text
GET  /v1/alliance?personality=mao&session_id=...
POST /v1/alliance {"patch": {...}}
POST /v1/alliance/event {"action": "rupture|repair", ...}
```

## Acceptance

```text
version increments
unmodified fields are inherited
repair marks the target rupture
unknown fields reject
service round-trip works
```
