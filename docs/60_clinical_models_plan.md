# 60. Clinical memory and personality models: implementation plan

Status: plan; Phase 1–8 baseline, Phase 9 prompt integration and Phase 10 relevance gating complete.

## Goal

Add clinically informed structure without turning the companion into a
diagnostician or an autonomous therapist:

```text
memory provenance
case formulation
autobiographical levels
risk boundaries
relationship / alliance
session structure
```

The decision engine and tiered memory remain the source of behaviour. Clinical
structures are explicit, versioned and auditable.

## Principles

```text
No diagnosis.
No automatic trauma exposure.
No claim to be a therapist.
Provenance and confidence are stored, not guessed at retrieval time.
Formulation is a hypothesis, not a fact.
Risk handling escalates to humans; it does not counsel alone.
```

## Phase table

| Phase | Task | Acceptance | Status |
|---|---|---|---|
| 1 | Add `source_kind`, `confidence`, `validated`, `autobio_level` | old rows valid; new rows carry provenance; MAC covers them | done |
| 2 | Add `Formulation` store + API | 5Ps/core beliefs/maintaining cycles, versioned, audited | done |
| 3 | Map tiers to Conway autobiographical levels | working / lifetime / general / specific queryable | done |
| 4 | Risk screening + safety-plan boundary | conservative cues, supportive escalation, no diagnosis | done |
| 5 | Attachment / alliance memory | bond, goals, tasks, rupture and repair events | done |
| 6 | Session memory | agenda, homework, capsule summary | done |
| 7 | Schema / narrative layer | triggers, modes, life-story summaries | done |
| 8 | Clinical simulation evaluation | 30/30 structure round-trip checks | baseline done |
| 9 | Inject clinical hypotheses into prompt | one compact section; high risk suppresses it | done |
| 10 | Clinical context budget / relevance / freshness | old or irrelevant structures dropped | done |

## Phase 1: provenance

Fields:

```text
source_kind    user / inferred / summary / imported
confidence     0.0–1.0
validated      user-confirmed?
autobio_level  working / lifetime / general / specific / unknown
```

Rules:

```text
direct user statement        source=user, confidence=1.0
StructMem extraction         source=inferred, confidence=0.65
summary                      source=summary, confidence=0.6
unknown legacy rows          source=unknown, confidence=0.5
```

Provenance is part of the HMAC preimage for new rows.

## Phase 2: formulation

A formulation is a versioned hypothesis:

```text
presenting
predisposing
precipitating
perpetuating
protective
core_beliefs
maintaining_cycles
strengths
risk
source_memory_ids
```

It is not a diagnosis. Every update creates a new version; history is kept.

## Phase 3: autobiographical levels

Map the existing tiers to Conway's hierarchy:

```text
working     current goals / self-state
lifetime    long periods ("在上海读书那几年")
general     repeated events ("每周五开会")
specific    one event ("2026-12-11 的会议")
```

`autobio_level` is metadata; tier still controls expiry and promotion.

## Phase 4: risk

Allowed:

```text
recognise explicit risk language
offer grounding and "do you want to contact someone"
surface emergency resources
record a safety plan if the user provides one
```

Not allowed:

```text
diagnose
negotiate safety alone
promise confidentiality beyond the system boundary
run exposure or trauma processing
```

## Tests

```text
provenance fields round-trip and verify
legacy rows still verify
formulation version increments
formulation history is immutable
invalid formulation is rejected
autobiographical level is retained through recall
```

## Rollback

```text
provenance fields are optional; old rows remain readable
formulation store is append-only and separate from memory
```

## Out of scope

```text
clinical diagnosis
EMDR automation
hypnotic suggestion
unsupervised trauma exposure
medication advice
```
