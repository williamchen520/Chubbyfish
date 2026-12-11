# 70. Small-model tool planner

Status: implemented and validated with the local 7B model.

## Role

The small model never reads code and never audits repositories.  It only picks
a bounded tool call:

```text
topic -> allowed tool call JSON -> schema validation -> deterministic fallback
```

## Allowed tools

```text
github_search
zenodo_search
download_artifact
parse_python
parse_r
parse_shell
ingest_record
```

All arguments are allowlisted; extra arguments reject the whole plan.

## Fallback

If the model returns invalid JSON, an unknown tool, extra arguments or a bad
range, the planner falls back to:

```text
github_search(query=topic, max_results=20)
zenodo_search(query=topic, max_results=20)
```

## Validation

```text
JSON object with "calls" list
1–6 calls
known tool
required args present
no unexpected args
max_results clamped 1–50
max_mb clamped 1–500
language python / r / shell
```

## Local model test

```text
model: qwen2.5:7b-instruct
topic: HBV cccDNA bioinformatics
result: model
tool: github_search
```

The model returned valid JSON without reading code.

## Boundaries

```text
no autonomous browser
no tool invented by model
no code interpretation
no audit
no database write by model
```

Actual search/download execution is the next layer; this phase only plans.
