# 64. Clinical structures simulation evaluation

Status: baseline passed 30/30.

## What was simulated

One intake/follow-up session with:

```text
ordinary memory write
provenance / confidence / autobio level
formulation versioning
session agenda / homework / capsule
schema / chapter
alliance rupture / repair
risk screening / safety plan
read-back of every structure
```

No LLM was called.

## Result

```text
total  30
passed 30
failed 0
```

## Important checks

```text
safety_none_on_ordinary
provenance_inferred
autobio_specific
tier_ltm
formulation_version
formulation_inherit
session_capsule
schema_belief
alliance_repair
risk_explicit
risk_requires_human
safety_plan_user_owned
```

## Harness

```text
harness/clinical_simulation_eval.py
```

## Limit

This validates structure and round-trips, not clinical outcome or answer
quality.  Risk detection remains conservative keyword screening with known
false positives and false negatives.
