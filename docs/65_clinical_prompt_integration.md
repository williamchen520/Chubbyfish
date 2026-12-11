# 65. Clinical structures in the prompt

Status: implemented.

## Goal

Make the clinical structures usable, not just stored:

```text
formulation summary
active schema
session agenda / capsule
alliance bond / unrepaired rupture
```

They enter the engine directive as one short, explicitly labelled hypothesis
section:

```text
【临床摘要】（假设，不是诊断）
```

## Rules

```text
one compact section only
no full formulation / transcript dump
no risk details in the prompt
high/imminent risk suppresses the section entirely
local model keeps the section in its compact prompt
fields are single-line and length-clipped
```

## Source

```text
FormulationStore.latest
SchemaMemoryStore.latest
SessionMemoryStore.latest
AllianceStore.latest
```

## Safety

If `safety.requires_human` is true:

```text
clinical prompt is not injected
bridge uses fixed safety reply
the LLM is not asked to role-play the crisis
```

## Tests

```text
clinical summary appears in chat_directive
high risk suppresses it
compact local prompt keeps 【临床摘要】
directive still contains the hypothesis disclaimer
```
