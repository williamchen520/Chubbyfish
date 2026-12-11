import unittest

from chubbyfish.code_versions import classify, parse_file


class CodeVersionsTest(unittest.TestCase):
    def test_classify_languages(self):
        self.assertEqual(classify("a/requirements-dev.txt")["language"], "python")
        self.assertEqual(classify("a/DESCRIPTION")["language"], "r")
        self.assertEqual(classify("a/run.sh")["language"], "shell")
        self.assertEqual(classify("a/unknown.xyz")["kind"], "unknown")

    def test_pyproject_runtime_and_dependencies(self):
        text = '''
[project]
requires-python = ">=3.10"
dependencies = ["numpy>=1.20", "pandas==2.2.1"]

[tool.poetry.dependencies]
python = "^3.11"
requests = "^2.31"
'''
        result = parse_file("pkg/pyproject.toml", text=text)
        runtime = {fact["name"]: fact for fact in result["runtime"]}
        deps = {fact["name"]: fact for fact in result["dependencies"]}
        self.assertEqual(runtime["python"]["constraint"], ">=3.10")
        self.assertEqual(deps["pandas"]["resolved"], "2.2.1")
        self.assertEqual(deps["numpy"]["ecosystem"], "pypi")

    def test_requirements_skips_options_and_comments(self):
        text = '''
# comment
-r base.txt
numpy>=1.20
pandas==2.2.1  # pinned
'''
        result = parse_file("pkg/requirements.txt", text=text)
        deps = {fact["name"]: fact for fact in result["dependencies"]}
        self.assertEqual(set(deps), {"numpy", "pandas"})
        self.assertEqual(deps["pandas"]["resolved"], "2.2.1")
        self.assertIsNone(deps["numpy"]["resolved"])

    def test_r_description(self):
        text = '''Package: demo
Version: 1.2.3
Depends: R (>= 4.1), methods
Imports: ggplot2 (>= 3.4.0), dplyr
Suggests: testthat
'''
        result = parse_file("pkg/DESCRIPTION", text=text)
        runtime = {fact["name"]: fact for fact in result["runtime"]}
        deps = {fact["name"]: fact for fact in result["dependencies"]}
        self.assertEqual(runtime["R"]["constraint"], ">= 4.1")
        self.assertEqual(deps["ggplot2"]["constraint"], ">= 3.4.0")
        self.assertEqual(result["package_version"]["resolved"], "1.2.3")

    def test_renv_lock(self):
        text = '''
{"R": {"Version": "4.3.1"},
 "Packages": {"dplyr": {"Package": "dplyr", "Version": "1.1.4"}}}
'''
        result = parse_file("pkg/renv.lock", text=text)
        runtime = {fact["name"]: fact for fact in result["runtime"]}
        deps = {fact["name"]: fact for fact in result["dependencies"]}
        self.assertEqual(runtime["R"]["resolved"], "4.3.1")
        self.assertEqual(deps["dplyr"]["resolved"], "1.1.4")

    def test_environment_yml_conda_and_pip(self):
        text = '''
name: demo
dependencies:
  - python=3.11
  - numpy>=1.20
  - pip:
    - pandas==2.2.1
'''
        result = parse_file("pkg/environment.yml", text=text)
        runtime = {fact["name"]: fact for fact in result["runtime"]}
        deps = {fact["name"]: fact for fact in result["dependencies"]}
        self.assertEqual(runtime["python"]["resolved"], "3.11")
        self.assertEqual(deps["numpy"]["constraint"], ">=1.20")
        self.assertEqual(deps["pandas"]["ecosystem"], "pypi")

    def test_shell_docker_tool_versions(self):
        shell = parse_file("run.sh", text="#!/usr/bin/env bash\nset -euo pipefail\n")
        self.assertEqual(shell["runtime"][0]["resolved"], "bash")
        docker = parse_file("Dockerfile", text="FROM python:3.11-slim\n")
        self.assertEqual(docker["runtime"][0]["resolved"], "python:3.11-slim")
        tools = parse_file(".tool-versions", text="python 3.11.4\nr 4.3.1\n")
        self.assertEqual([fact["name"] for fact in tools["runtime"]], ["python", "r"])

    def test_python_version_file(self):
        result = parse_file(".python-version", text="3.11.4\n")
        self.assertEqual(result["runtime"][0]["resolved"], "3.11.4")

    def test_unknown_does_not_invent(self):
        result = parse_file("README.md", text="# hello\n")
        self.assertEqual(result["dependencies"], [])
        self.assertEqual(result["runtime"], [])


if __name__ == "__main__":
    unittest.main()
