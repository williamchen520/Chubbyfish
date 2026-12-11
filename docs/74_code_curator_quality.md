# 74. Curator quality pass

Status: Phase 10 fixture pass; live smoke reveals rate limits.

## Fixture quality

[harness/code_curator_eval.py](../harness/code_curator_eval.py)

```text
repositories       3
files              54
version facts      42
imports            559
symbols            505
commands           143
parse errors       0
repos with facts   2
```

Fixtures:

```text
ggplot2 DESCRIPTION + R source
ohmyzsh install.sh
click pyproject.toml + local Chubbyfish Python
```

## Live smoke

```text
GitHub: 403 rate limit exceeded
Zenodo metadata: OK
```

The curator records the GitHub failure and does not claim ingestion.

## Interpretation

```text
fixture pipeline works
live GitHub needs a token and lower request rate
Zenodo search metadata works
Zenodo curator 406 remains under investigation
```

## Next

```text
GitHub token in environment
separate low-rate budget per source
Zenodo 406 reproduction and fallback
failure queue review
```
