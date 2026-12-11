# 77. Live GitHub/Zenodo validation with token

Status: live GitHub path validated; Zenodo large artifact rejected by cap.

## Run

```powershell
powershell -NoProfile -ExecutionPolicy Bypass `
  -File scripts\run_code_curator.ps1 `
  -Config D:\Chubbyfish\out\code_curator.local.json
```

## Result

```text
topics       2
ingested     2
```

Per topic:

```text
bioinformatics-python  GitHub ingest 1
bioconductor-r         GitHub ingest 1
```

Zenodo:

```text
bioinformatics-python: artifact exceeds max size 130838251
bioconductor-r:        no Zenodo artifact selected/ingested
```

The large Zenodo artifact was rejected by `max_artifact_mb`; this is the
intended safety behavior, not a parser failure.

## Index

```text
repositories      2
files             26
version facts     13
imports           71
symbols           131
parse errors      0
repos with facts  2
```

Languages:

```text
python 15 files
r      11 files
```

## What this validates

```text
token file is read by the scheduled wrapper
GitHub authenticated search works
size-filtered search works
safe download/extract/parse/ingest works for Python and R
Zenodo oversized files are stopped by the artifact cap
```

## What still needs work

```text
Zenodo small-code record selection
failure queue review
Task Scheduler registration
live shell sample
```
