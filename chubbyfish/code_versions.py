"""Deterministic version extraction for Python, R and shell projects.

No code is executed.  The parser records what is declared or locked; it never
resolves dependencies, audits code, or guesses a version when no evidence exists.

Output contract (one dict per file):

    {
      "path", "kind", "language", "parser", "parser_version",
      "runtime": [version fact],
      "dependencies": [dependency fact],
      "package_version": {...} | null,
      "errors": []
    }

Version fact:

    {name, constraint, resolved, source, line, raw, confidence, evidence}
"""

from __future__ import annotations

import configparser
import json
import re
import tomllib
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

PARSER_VERSION = "manifest-v1"

PYTHON_MANIFESTS = {
    "pyproject.toml": "pyproject",
    "setup.cfg": "setup_cfg",
    "setup.py": "setup_py",
    "pipfile": "pipfile",
    "pipfile.lock": "pipfile_lock",
    "poetry.lock": "poetry_lock",
    "uv.lock": "poetry_lock",
    "environment.yml": "environment_yml",
    "environment.yaml": "environment_yml",
    ".python-version": "python_version",
    "runtime.txt": "python_version",
}
R_MANIFESTS = {
    "description": "r_description",
    "renv.lock": "renv_lock",
    "namespace": "r_namespace",
    ".rprofile": "r_script",
}
SHELL_SUFFIXES = {".sh", ".bash", ".zsh"}
PYTHON_SUFFIXES = {".py"}
R_SUFFIXES = {".r"}
REQUIREMENTS_RE = re.compile(r"^requirements.*\.txt$", re.IGNORECASE)
_REQ_LINE = re.compile(r"^\s*(?:-e\s+)?([A-Za-z0-9_.-]+)\s*(.*)$")


def classify(path: str | Path) -> Dict[str, str]:
    name = Path(path).name
    lower = name.lower()
    suffix = Path(path).suffix.lower()
    if lower in PYTHON_MANIFESTS:
        return {"kind": PYTHON_MANIFESTS[lower], "language": "python"}
    if lower in R_MANIFESTS:
        return {"kind": R_MANIFESTS[lower], "language": "r"}
    if REQUIREMENTS_RE.match(name):
        return {"kind": "requirements", "language": "python"}
    if lower.startswith("dockerfile"):
        return {"kind": "dockerfile", "language": "shell"}
    if lower == ".tool-versions":
        return {"kind": "tool_versions", "language": "shell"}
    if suffix in PYTHON_SUFFIXES:
        return {"kind": "python_script", "language": "python"}
    if suffix in R_SUFFIXES:
        return {"kind": "r_script", "language": "r"}
    if suffix in SHELL_SUFFIXES:
        return {"kind": "shell_script", "language": "shell"}
    return {"kind": "unknown", "language": "unknown"}


def _base(path: str, kind: str, language: str, parser: str) -> Dict[str, Any]:
    return {
        "path": str(path),
        "kind": kind,
        "language": language,
        "parser": parser,
        "parser_version": PARSER_VERSION,
        "runtime": [],
        "dependencies": [],
        "package_version": None,
        "errors": [],
    }


def _line_of(text: str, needle: str) -> int:
    for index, line in enumerate(text.splitlines(), 1):
        if needle in line:
            return index
    return 1


def _fact(name: str, constraint: str = "", resolved: Optional[str] = None,
          source: str = "", line: int = 1, raw: str = "",
          confidence: float = 0.8, ecosystem: str = "") -> Dict[str, Any]:
    return {
        "name": str(name),
        "constraint": str(constraint or ""),
        "resolved": str(resolved) if resolved else None,
        "source": str(source),
        "line": int(line),
        "raw": " ".join(str(raw or "").split())[:300],
        "confidence": round(float(confidence), 4),
        "ecosystem": ecosystem,
    }


def _split_requirement(value: str, source: str, line: int,
                       ecosystem: str = "pypi") -> Optional[Dict[str, Any]]:
    value = value.strip().rstrip(",").strip()
    if not value or value.startswith("#"):
        return None
    try:
        from packaging.requirements import Requirement
        requirement = Requirement(value)
        spec = str(requirement.specifier)
        resolved = None
        if spec.startswith("==") and "," not in spec and "*" not in spec:
            resolved = spec[2:]
        return _fact(
            requirement.name, spec, resolved, source, line, value,
            confidence=0.9 if resolved else 0.8, ecosystem=ecosystem,
        )
    except Exception:
        match = _REQ_LINE.match(value)
        if not match:
            return None
        return _fact(
            match.group(1), match.group(2).strip(), None, source, line, value,
            confidence=0.55, ecosystem=ecosystem,
        )


def _python_pyproject(text: str, path: str) -> Dict[str, Any]:
    result = _base(path, "pyproject", "python", "pyproject")
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        result["errors"].append(str(exc))
        return result
    project = data.get("project") if isinstance(data.get("project"), dict) else {}
    runtime = project.get("requires-python")
    if runtime:
        result["runtime"].append(_fact(
            "python", str(runtime), None, "pyproject.toml",
            _line_of(text, "requires-python"), str(runtime), 0.85,
        ))
    for dep in project.get("dependencies") or []:
        fact = _split_requirement(str(dep), "pyproject.toml",
                                  _line_of(text, str(dep)), "pypi")
        if fact:
            result["dependencies"].append(fact)
    poetry = ((data.get("tool") or {}).get("poetry") or {})
    if isinstance(poetry, dict):
        deps = poetry.get("dependencies") or {}
        if isinstance(deps, dict):
            for name, value in deps.items():
                if str(name).lower() == "python":
                    if not any(fact["name"].lower() == "python" for fact in result["runtime"]):
                        result["runtime"].append(_fact(
                            "python", str(value), None, "pyproject.toml",
                            _line_of(text, str(name)), f"{name} = {value}", 0.8,
                        ))
                    continue
                if isinstance(value, dict):
                    raw = value.get("version", "")
                else:
                    raw = value
                result["dependencies"].append(_fact(
                    str(name), str(raw), None, "pyproject.toml",
                    _line_of(text, str(name)), f"{name} = {raw}", 0.75, "pypi",
                ))
        for group in (poetry.get("group") or {}).values():
            if not isinstance(group, dict):
                continue
            deps = group.get("dependencies") or {}
            if not isinstance(deps, dict):
                continue
            for name, value in deps.items():
                raw = value.get("version", "") if isinstance(value, dict) else value
                result["dependencies"].append(_fact(
                    str(name), str(raw), None, "pyproject.toml",
                    _line_of(text, str(name)), f"{name} = {raw}", 0.7, "pypi",
                ))
    return result


def _python_requirements(text: str, path: str) -> Dict[str, Any]:
    result = _base(path, "requirements", "python", "requirements")
    for index, line in enumerate(text.splitlines(), 1):
        raw = line.strip()
        if not raw or raw.startswith("#"):
            continue
        if raw.startswith(("-r ", "--requirement", "-c ", "--constraint", "--index-url", "--extra-index-url")):
            continue
        raw = raw.split(" #", 1)[0].strip()
        fact = _split_requirement(raw, Path(path).name, index, "pypi")
        if fact:
            result["dependencies"].append(fact)
    return result


def _python_setup_cfg(text: str, path: str) -> Dict[str, Any]:
    result = _base(path, "setup_cfg", "python", "setup_cfg")
    config = configparser.ConfigParser()
    try:
        config.read_string(text)
    except configparser.Error as exc:
        result["errors"].append(str(exc))
        return result
    options = config["options"] if config.has_section("options") else {}
    runtime = options.get("python_requires")
    if runtime:
        result["runtime"].append(_fact(
            "python", runtime.strip(), None, "setup.cfg",
            _line_of(text, "python_requires"), runtime, 0.8,
        ))
    requires = options.get("install_requires", "")
    for index, line in enumerate(requires.splitlines(), 1):
        raw = line.strip()
        if not raw or raw.startswith("#"):
            continue
        fact = _split_requirement(raw, "setup.cfg", index, "pypi")
        if fact:
            result["dependencies"].append(fact)
    return result


def _python_setup_py(text: str, path: str) -> Dict[str, Any]:
    result = _base(path, "setup_py", "python", "setup_py_static")
    # Static only; never execute setup.py.
    match = re.search(r"python_requires\s*=\s*['\"]([^'\"]+)['\"]", text)
    if match:
        result["runtime"].append(_fact(
            "python", match.group(1), None, "setup.py",
            _line_of(text, "python_requires"), match.group(0), 0.75,
        ))
    match = re.search(r"install_requires\s*=\s*\[(.*?)\]", text, re.S)
    if match:
        for value in re.findall(r"['\"]([^'\"]+)['\"]", match.group(1)):
            fact = _split_requirement(value, "setup.py",
                                      _line_of(text, value), "pypi")
            if fact:
                result["dependencies"].append(fact)
    return result


def _python_pipfile_lock(text: str, path: str) -> Dict[str, Any]:
    result = _base(path, "pipfile_lock", "python", "pipfile_lock")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        result["errors"].append(str(exc))
        return result
    for section in ("default", "develop"):
        packages = data.get(section) or {}
        if not isinstance(packages, dict):
            continue
        for name, value in packages.items():
            version = value.get("version", "") if isinstance(value, dict) else ""
            resolved = version[2:] if version.startswith("==") else None
            result["dependencies"].append(_fact(
                str(name), version, resolved, "Pipfile.lock",
                _line_of(text, str(name)), f"{name} {version}", 0.95, "pypi",
            ))
    return result


def _python_poetry_lock(text: str, path: str) -> Dict[str, Any]:
    result = _base(path, "poetry_lock", "python", "poetry_lock")
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        result["errors"].append(str(exc))
        return result
    for item in data.get("package") or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "")
        if not name:
            continue
        version = str(item.get("version") or "")
        result["dependencies"].append(_fact(
            name, version, version or None, Path(path).name,
            _line_of(text, name), f"{name} {version}", 0.95, "pypi",
        ))
    return result


def _parse_conda_requirement(value: str, source: str, line: int,
                             ecosystem: str) -> Optional[Dict[str, Any]]:
    raw = value.strip()
    if not raw:
        return None
    match = re.match(r"^([A-Za-z0-9_.-]+)\s*([=<>!~].*)?$", raw)
    if not match:
        return None
    name = match.group(1)
    constraint = (match.group(2) or "").strip()
    resolved = None
    if constraint.startswith("==") and "," not in constraint and "*" not in constraint:
        resolved = constraint[2:]
    elif constraint.startswith("=") and not constraint.startswith("=="):
        value_part = constraint[1:]
        if value_part and not any(char in value_part for char in "<>!~,"):
            resolved = value_part
    return _fact(name, constraint, resolved, source, line, raw, 0.75, ecosystem)


def _python_environment_yml(text: str, path: str) -> Dict[str, Any]:
    result = _base(path, "environment_yml", "python", "environment_yml")
    in_deps = False
    in_pip = False
    for index, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("dependencies:"):
            in_deps, in_pip = True, False
            continue
        if not in_deps:
            continue
        if stripped == "- pip:":
            in_pip = True
            continue
        if stripped.startswith("-") and stripped[1:].strip():
            value = stripped[1:].strip()
            if value.endswith(":"):
                in_pip = value == "pip:"
                continue
            if in_pip:
                fact = _split_requirement(value, "environment.yml", index, "pypi")
                if fact:
                    result["dependencies"].append(fact)
            else:
                fact = _parse_conda_requirement(value, "environment.yml", index, "conda")
                if fact:
                    if fact["name"].lower() == "python":
                        result["runtime"].append(fact)
                    else:
                        result["dependencies"].append(fact)
    return result


def _r_description(text: str, path: str) -> Dict[str, Any]:
    result = _base(path, "r_description", "r", "r_description")
    fields: Dict[str, str] = {}
    current = ""
    for line in text.splitlines():
        if not line.strip():
            continue
        if line[0].isspace() and current:
            fields[current] = (fields[current] + " " + line.strip()).strip()
            continue
        if ":" in line:
            key, value = line.split(":", 1)
            current = key.strip()
            fields[current] = value.strip()
    package = fields.get("Package")
    version = fields.get("Version")
    if package and version:
        result["package_version"] = _fact(
            package, version, version, "DESCRIPTION",
            _line_of(text, "Version:"), f"{package} {version}", 0.95, "cran",
        )
    for field in ("Depends", "Imports", "Suggests", "LinkingTo"):
        value = fields.get(field, "")
        if not value:
            continue
        for item in _split_r_deps(value):
            name, constraint = item
            if name == "R":
                result["runtime"].append(_fact(
                    "R", constraint, None, "DESCRIPTION",
                    _line_of(text, field), f"R ({constraint})", 0.85,
                ))
            else:
                raw = name if not constraint else f"{name} ({constraint})"
                result["dependencies"].append(_fact(
                    name, constraint, None, "DESCRIPTION",
                    _line_of(text, field), raw,
                    0.85, "cran",
                ))
    return result


def _split_r_deps(value: str) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    depth = 0
    part = ""
    for char in value + ",":
        if char == "(":
            depth += 1
        elif char == ")":
            depth = max(0, depth - 1)
        if char == "," and depth == 0:
            text = part.strip()
            part = ""
            if not text:
                continue
            match = re.match(r"^([A-Za-z0-9._-]+)\s*(?:\(([^)]*)\))?$", text)
            if match:
                out.append((match.group(1), (match.group(2) or "").strip()))
        else:
            part += char
    return out


def _r_renv_lock(text: str, path: str) -> Dict[str, Any]:
    result = _base(path, "renv_lock", "r", "renv_lock")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        result["errors"].append(str(exc))
        return result
    r = data.get("R") or data.get("r") or {}
    version = r.get("Version") if isinstance(r, dict) else None
    if version:
        result["runtime"].append(_fact(
            "R", str(version), str(version), "renv.lock",
            _line_of(text, '"Version"'), f"R {version}", 0.95,
        ))
    packages = data.get("Packages") or data.get("packages") or {}
    if isinstance(packages, dict):
        for name, value in packages.items():
            if not isinstance(value, dict):
                continue
            version = value.get("Version") or value.get("version")
            if not version:
                continue
            result["dependencies"].append(_fact(
                str(name), str(version), str(version), "renv.lock",
                _line_of(text, str(name)), f"{name} {version}", 0.95, "cran",
            ))
    return result


def _python_version_file(text: str, path: str) -> Dict[str, Any]:
    result = _base(path, "python_version", "python", "python_version")
    for index, line in enumerate(text.splitlines(), 1):
        value = line.strip()
        if not value or value.startswith("#"):
            continue
        result["runtime"].append(_fact(
            "python", value, value, Path(path).name, index, value, 0.9,
        ))
        break
    return result


def _r_script(text: str, path: str) -> Dict[str, Any]:
    result = _base(path, "r_script", "r", "r_script")
    for index, line in enumerate(text.splitlines(), 1):
        if not line.startswith("#!"):
            continue
        shebang = line[2:].strip()
        if "Rscript" in shebang or "R " in shebang:
            result["runtime"].append(_fact(
                "R", shebang, None, Path(path).name, index, line, 0.7,
            ))
        break
    return result


def _shell_script(text: str, path: str) -> Dict[str, Any]:
    result = _base(path, "shell_script", "shell", "shell_script")
    for index, line in enumerate(text.splitlines(), 1):
        if not line.startswith("#!"):
            continue
        shebang = line[2:].strip()
        parts = shebang.split()
        if not parts:
            continue
        interpreter = Path(parts[0]).name
        if interpreter == "env" and len(parts) > 1:
            interpreter = parts[1]
        result["runtime"].append(_fact(
            "shell", interpreter, interpreter, Path(path).name,
            index, line, 0.8,
        ))
        break
    return result


def _dockerfile(text: str, path: str) -> Dict[str, Any]:
    result = _base(path, "dockerfile", "shell", "dockerfile")
    for index, line in enumerate(text.splitlines(), 1):
        match = re.match(r"^\s*FROM\s+([^\s]+)", line, re.I)
        if match:
            image = match.group(1)
            result["runtime"].append(_fact(
                "container", image, image, "Dockerfile", index, line.strip(),
                0.7,
            ))
    return result


def _tool_versions(text: str, path: str) -> Dict[str, Any]:
    result = _base(path, "tool_versions", "shell", "tool_versions")
    for index, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split()
        if len(parts) < 2:
            continue
        result["runtime"].append(_fact(
            parts[0], " ".join(parts[1:]), " ".join(parts[1:]),
            ".tool-versions", index, stripped, 0.8,
        ))
    return result


def parse_file(path: str | Path, text: Optional[str] = None) -> Dict[str, Any]:
    path = Path(path)
    classified = classify(path)
    kind = classified["kind"]
    language = classified["language"]
    if kind == "unknown":
        return _base(path, kind, language, "none")
    if text is None:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            result = _base(path, kind, language, "io")
            result["errors"].append(str(exc))
            return result
    parser = {
        "pyproject": _python_pyproject,
        "setup_cfg": _python_setup_cfg,
        "setup_py": _python_setup_py,
        "requirements": _python_requirements,
        "pipfile_lock": _python_pipfile_lock,
        "poetry_lock": _python_poetry_lock,
        "environment_yml": _python_environment_yml,
        "python_version": _python_version_file,
        "r_description": _r_description,
        "renv_lock": _r_renv_lock,
        "shell_script": _shell_script,
        "dockerfile": _dockerfile,
        "tool_versions": _tool_versions,
        "r_script": _r_script,
    }.get(kind)
    if parser is None:
        return _base(path, kind, language, "none")
    try:
        return parser(text, str(path))
    except Exception as exc:
        result = _base(path, kind, language, kind)
        result["errors"].append(str(exc)[:300])
        return result
