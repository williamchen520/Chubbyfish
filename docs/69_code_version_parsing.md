# 69. Code version parsing: R / Python / Shell

Status: Phase 1–30 implemented (parsers, SQLite, curator, source budgets, search routing, memory retrieval hardening, probe/L1, backfill/flag, candidate inbox, auto-candidate consolidation, conflict pre-screen, candidate UI, candidate edit/bulk, conflict graph, interactive graph, export, peer conflicts, Markdown export, candidate safety edit).

## Scope

```text
R
Python
Shell
```

No execution, no installation, no code audit, no model interpretation of code.
The small model may only choose tools; extraction is deterministic.

## Output

One record per file:

```json
{
  "path": "...",
  "kind": "pyproject",
  "language": "python",
  "parser": "pyproject",
  "parser_version": "manifest-v1",
  "runtime": [],
  "dependencies": [],
  "package_version": null,
  "errors": []
}
```

Version fact:

```text
name
constraint
resolved
source
line
raw
confidence
ecosystem
```

## Formats

### Python

```text
pyproject.toml     project + poetry deps + requires-python
requirements*.txt
setup.cfg          static only
setup.py           static regex only
Pipfile.lock
poetry.lock
environment.yml    conda + pip subsection
.python-version
runtime.txt
```

### R

```text
DESCRIPTION        Depends / Imports / Suggests / LinkingTo / Version
renv.lock          R version + package versions
```

### Shell

```text
.sh / .bash / .zsh    shebang only
Dockerfile            FROM image
.tool-versions        runtime versions
```

## Confidence

```text
locked     0.95
declared   0.80–0.90
container  0.70
script     0.70–0.80
inferred   0.55
unknown    no fact created
```

No evidence means no fact, never a guessed version.

## Tests

`tests/test_code_versions.py` covers:

```text
classification
pyproject
requirements
DESCRIPTION
renv.lock
environment.yml
shell shebang
Dockerfile
.tool-versions
.python-version
unknown file
```

## Structure pass

`chubbyfish/code_structure.py`:

```text
Python -> stdlib ast
R      -> conservative library/source/function parser
Shell  -> source/commands/function parser
```

Output is deterministic and does not execute code.  Tree-sitter can replace the
R/shell parsers later without changing the contract.

## SQLite ingest

`chubbyfish/code_index.py` stores:

```text
code_repositories
code_parse_runs
code_files
code_version_facts
code_imports
code_symbols
code_sources
code_commands
code_cursors
code_ingest_failures
```

Dedupe key:

```text
source + identifier + commit_sha + parser_version
```

Same key returns `duplicate=true` and does not duplicate facts.

## Real-fixture pass

`harness/code_fixture_eval.py` parses and ingests:

```text
ggplot2 DESCRIPTION + R file
ohmyzsh install.sh
local Chubbyfish Python modules
```

Result:

```text
6 files
42 version facts
30 imports
51 symbols
143 shell commands
0 parse errors
```

## Tool planner

`chubbyfish/tool_planner.py` accepts only allowlisted tool calls and falls back
to deterministic discovery when the model output is invalid.  See
`70_tool_planner.md`.

## Next

```text
Phase 7  GitHub / Zenodo fetch and execution       完成（真实 GitHub 冒烟）
```
