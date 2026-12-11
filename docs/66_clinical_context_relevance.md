# 66. Clinical context: budget, relevance and freshness

Status: implemented.

## Goal

Stop injecting the latest clinical structures unconditionally.  The prompt
should only receive a small section that is:

```text
fresh
relevant to this turn
within a character budget
```

## Rules

```text
formulation older than N days       dropped
session older than N hours          dropped
schema older than N days            dropped
inactive / low-confidence schema    dropped
schema with no lexical relevance    dropped
final section capped at max_chars
```

Formulation, session and alliance are still included when fresh; schema is the
most aggressively gated because it is the most likely to be stale or irrelevant.

## Defaults

```json
{
  "enabled": true,
  "max_chars": 700,
  "formulation_max_age_days": 90,
  "schema_max_age_days": 30,
  "session_max_age_hours": 168,
  "alliance_max_age_days": 30,
  "min_schema_confidence": 0.4,
  "schema_relevance_min": 0.12
}
```

## API

No new endpoint.  `/v1/decide` now returns:

```json
"clinical": {
  "summary": "...",
  "injected": true,
  "sources": ["formulation", "schema", "session", "alliance"],
  "assumption_not_diagnosis": true
}
```

## Tests

```text
relevant schema included
irrelevant schema dropped
old session dropped
old formulation dropped
budget truncates safely
disabled returns empty
```

## Limit

Relevance is lexical, not semantic.  A paraphrase may be missed; this is
intentional until a calibrated semantic filter exists.
