# 63. Schema and narrative memory

Status: implemented.

## Goal

Store the repeating patterns that make behaviour understandable without turning
them into diagnoses:

```text
trigger -> schema belief -> emotion -> coping -> consequence
life chapter / period
narrative identity summary
```

Everything is a hypothesis with provenance and version history.

## Rules

```text
append-only versions
schemas are named and optional
confidence is descriptive, not diagnostic
narrative is a summary, not a transcript
unknown fields reject
```

## API

```text
GET  /v1/schema?personality=mao&session_id=...
POST /v1/schema {"patch": {...}}
```

## Acceptance

```text
version increments
unmodified fields inherit
schema requires trigger and belief
chapter requires title
confidence clamped
service round-trip works
```
