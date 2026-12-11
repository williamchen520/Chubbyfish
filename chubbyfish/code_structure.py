"""Deterministic imports/symbols for Python, R and shell.

This is a static structure pass, not code interpretation and not an audit:

    Python -> stdlib ast
    R      -> conservative line/regex parser
    Shell  -> line parser

No file is imported, executed or installed.  Tree-sitter can replace the R/shell
parsers later without changing this output contract.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

PARSER_VERSION = "structure-v1"

_R_LIBRARY = re.compile(r"\b(?:library|require)\s*\(\s*['\"]?([A-Za-z0-9._]+)")
_R_SOURCE = re.compile(r"\bsource\s*\(\s*['\"]([^'\"]+)['\"]")
_R_NAMESPACE = re.compile(r"\b([A-Za-z][A-Za-z0-9._]*)::([A-Za-z][A-Za-z0-9._]*)")
_R_FUNCTION = re.compile(r"^\s*([A-Za-z][A-Za-z0-9._]*)\s*(?:<-|=)\s*function\b")
_SHELL_FUNCTION = re.compile(r"^\s*(?:function\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*\(\s*\)\s*\{?")
_SHELL_SOURCE = re.compile(r"^\s*(?:source|\.)\s+([^\s;]+)")
_SHELL_COMMAND = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9._-]*)\b")


def _base(path: str, language: str, parser: str) -> Dict[str, Any]:
    return {
        "path": str(path),
        "language": language,
        "parser": parser,
        "parser_version": PARSER_VERSION,
        "imports": [],
        "symbols": {"functions": [], "classes": []},
        "sources": [],
        "commands": [],
        "has_main_guard": False,
        "errors": [],
    }


def _py(path: str, text: str) -> Dict[str, Any]:
    result = _base(path, "python", "python-ast")
    try:
        tree = ast.parse(text, filename=str(path))
    except SyntaxError as exc:
        result["errors"].append(f"{exc.msg} (line {exc.lineno})")
        return result
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                result["imports"].append({
                    "module": alias.name,
                    "alias": alias.asname,
                    "line": getattr(node, "lineno", 1),
                    "kind": "import",
                })
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            for alias in node.names:
                result["imports"].append({
                    "module": module,
                    "name": alias.name,
                    "alias": alias.asname,
                    "line": getattr(node, "lineno", 1),
                    "kind": "from",
                })
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            result["symbols"]["functions"].append({
                "name": node.name,
                "line": getattr(node, "lineno", 1),
                "async": isinstance(node, ast.AsyncFunctionDef),
            })
        elif isinstance(node, ast.ClassDef):
            result["symbols"]["classes"].append({
                "name": node.name,
                "line": getattr(node, "lineno", 1),
            })
        elif isinstance(node, ast.If):
            test = node.test
            if (
                isinstance(test, ast.Compare)
                and isinstance(test.left, ast.Name)
                and test.left.id == "__name__"
                and len(test.comparators) == 1
                and isinstance(test.comparators[0], ast.Constant)
                and test.comparators[0].value == "__main__"
            ):
                result["has_main_guard"] = True
    return result


def _r(path: str, text: str) -> Dict[str, Any]:
    result = _base(path, "r", "r-conservative")
    for index, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        for match in _R_LIBRARY.finditer(line):
            result["imports"].append({
                "module": match.group(1), "line": index, "kind": "library",
            })
        for match in _R_SOURCE.finditer(line):
            result["sources"].append({"path": match.group(1), "line": index})
        for match in _R_NAMESPACE.finditer(line):
            result["imports"].append({
                "module": match.group(1), "name": match.group(2),
                "line": index, "kind": "namespace",
            })
        match = _R_FUNCTION.match(line)
        if match:
            result["symbols"]["functions"].append({
                "name": match.group(1), "line": index,
            })
    return result


def _shell(path: str, text: str) -> Dict[str, Any]:
    result = _base(path, "shell", "shell-lines")
    for index, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = _SHELL_SOURCE.match(line)
        if match:
            result["sources"].append({"path": match.group(1), "line": index})
            continue
        match = _SHELL_FUNCTION.match(line)
        if match and "=" not in line and not stripped.startswith(("if ", "for ", "while ")):
            result["symbols"]["functions"].append({
                "name": match.group(1), "line": index,
            })
        match = _SHELL_COMMAND.match(line)
        if match and "=" not in stripped:
            command = match.group(1)
            if command not in {"set", "if", "then", "else", "fi", "for", "do", "done", "case", "esac"}:
                result["commands"].append({"name": command, "line": index})
    return result


def parse_structure(path: str | Path, text: Optional[str] = None) -> Dict[str, Any]:
    path = Path(path)
    if text is None:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            result = _base(path, "unknown", "io")
            result["errors"].append(str(exc))
            return result
    suffix = path.suffix.lower()
    if suffix == ".py":
        return _py(str(path), text)
    if suffix == ".r":
        return _r(str(path), text)
    if suffix in {".sh", ".bash", ".zsh"}:
        return _shell(str(path), text)
    result = _base(str(path), "unknown", "none")
    return result
