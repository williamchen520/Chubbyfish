# 69. Code version parsing: R / Python / Shell

Status: Phase 1–3 implemented (file recognition + version facts + imports/symbols).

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

## Next

```text
Phase 4  version_facts DB ingest
Phase 5  fixtures across real repositories
Phase 6  small-model tool selection + deterministic fallback
```
