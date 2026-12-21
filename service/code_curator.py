"""Bounded code curator: official sources -> safe download -> parse -> SQLite.

No repository is executed, installed or audited.  GitHub/Zenodo are accessed
through their JSON/archive APIs, and the model (if enabled) only selects tools.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from chubbyfish.code_index import CodeIndex
from chubbyfish.code_sources import (
    RateLimitError, download, download_zenodo_file, github_archive, github_commit,
    github_search, parse_tree, safe_extract, zenodo_search,
)
from chubbyfish.tool_planner import OllamaPlanner, plan

DEFAULT_CONFIG = {
    "topics": [],
    "max_results": 3,
    "max_repo_mb": 20,
    "max_artifact_mb": 50,
    "db": "out/code_index.db",
    "work_dir": "out/code_work",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class CodeCurator:
    def __init__(self, config: Dict[str, Any], *, use_model: bool = False) -> None:
        self.config = {**DEFAULT_CONFIG, **config}
        self.index = CodeIndex(self.config.get("db") or "out/code_index.db")
        self.work_dir = Path(self.config.get("work_dir") or "out/code_work")
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self.max_artifact = int(self.config.get("max_artifact_mb", 50)) * 1024 * 1024
        self.max_repo_kb = int(self.config.get("max_repo_mb", 20)) * 1024
        token_file = self.config.get("github_token_file") or os.environ.get("GITHUB_TOKEN_FILE", "")
        token = os.environ.get(str(self.config.get("github_token_env") or "GITHUB_TOKEN"), "")
        if not token and token_file:
            try:
                token = Path(token_file).expanduser().read_text(encoding="utf-8").strip()
            except OSError:
                token = ""
        self.token = token
        self.planner = OllamaPlanner(timeout_s=60) if use_model else None

    def close(self) -> None:
        self.index.close()

    def _pause(self) -> None:
        delay = float(self.config.get("request_interval_seconds", 0.5))
        if delay > 0:
            time.sleep(delay)

    def _zenodo_search(self, query: str, limit: int) -> List[Dict[str, Any]]:
        try:
            return zenodo_search(query, limit)
        except Exception as exc:
            # Zenodo sometimes rejects complex/qualified queries with 406.
            if "406" in str(exc) and " " in query:
                time.sleep(1.0)
                return zenodo_search(query.split()[0], limit)
            raise

    def _github_repo(self, item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        identifier = str(item.get("identifier") or "")
        if not identifier:
            return None
        if int(item.get("size_kb") or 0) > self.max_repo_kb:
            self.index.record_failure("github", identifier, "", "repo exceeds size cap")
            return None
        branch = str(item.get("default_branch") or "main")
        commit = github_commit(identifier, branch, token=self.token)
        if not commit:
            self.index.record_failure("github", identifier, "", "commit lookup failed")
            return None
        work = Path(tempfile.mkdtemp(prefix="curator-gh-", dir=self.work_dir))
        try:
            archive = work / "repo.zip"
            download(
                github_archive(identifier, commit), archive, self.max_artifact,
                token=self.token, accept="application/vnd.github+json",
            )
            extracted = work / "src"
            safe_extract(archive, extracted, self.max_artifact)
            files = parse_tree(extracted)
            if not files:
                return None
            result = self.index.ingest_repository(
                source="github", identifier=identifier, commit_sha=commit,
                url=str(item.get("url") or ""), files=files,
            )
            return {"source": "github", "identifier": identifier,
                    "commit_sha": commit, **result}
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def _zenodo_record(self, item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        identifier = str(item.get("identifier") or "")
        if not identifier:
            return None
        work = Path(tempfile.mkdtemp(prefix="curator-zenodo-", dir=self.work_dir))
        try:
            artifact = download_zenodo_file(item, work, self.max_artifact)
            if artifact is None:
                return None
            commit = str(item.get("version") or identifier)
            files = []
            if artifact.suffix.lower() in {".zip", ".gz", ".tgz", ".tar"}:
                extracted = work / "src"
                safe_extract(artifact, extracted, self.max_artifact)
                files = parse_tree(extracted)
            elif artifact.suffix.lower() in {".py", ".r", ".sh", ".bash", ".zsh"}:
                from chubbyfish.code_structure import parse_structure
                from chubbyfish.code_versions import parse_file
                files = [{
                    "path": artifact.name,
                    "version": parse_file(artifact),
                    "structure": parse_structure(artifact),
                }]
            if not files:
                return None
            result = self.index.ingest_repository(
                source="zenodo", identifier=identifier, commit_sha=commit,
                url=str(item.get("url") or ""), files=files,
            )
            return {"source": "zenodo", "identifier": identifier,
                    "commit_sha": commit, **result}
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def curate_topic(self, topic: Dict[str, Any]) -> Dict[str, Any]:
        name = str(topic.get("name") or topic.get("query") or "").strip()
        query = str(topic.get("query") or name).strip()
        if not query:
            return {"topic": name, "calls": [], "ingested": 0, "errors": ["empty topic"]}
        planned = plan(query, planner=self.planner, language=str(topic.get("language") or ""))
        ingested = 0
        errors: List[str] = []
        topic_key = name or query
        github_cursor = self.index.cursor_get("github", topic_key)
        zenodo_cursor = self.index.cursor_get("zenodo", topic_key)
        github_max = github_cursor or ""
        zenodo_max = zenodo_cursor or ""
        for call in planned.get("calls") or []:
            tool = call.get("tool")
            args = call.get("args") or {}
            try:
                if tool == "github_search":
                    self._pause()
                    results = github_search(
                        str(args.get("query") or query),
                        limit=int(args.get("max_results", self.config.get("max_results", 3))),
                        token=self.token,
                    )
                    for item in results[:int(self.config.get("max_results", 3))]:
                        pushed = str(item.get("pushed_at") or "")
                        if github_cursor and pushed and pushed <= github_cursor:
                            continue
                        self._pause()
                        result = self._github_repo(item)
                        if result and not result.get("duplicate"):
                            ingested += 1
                        if pushed > github_max:
                            github_max = pushed
                elif tool == "zenodo_search":
                    # Zenodo's search syntax does not understand GitHub
                    # language qualifiers; strip them for this source.
                    zenodo_query = re.sub(
                        r"\blanguage:[A-Za-z0-9+#._-]+", "", str(args.get("query") or query)
                    ).strip()
                    self._pause()
                    results = self._zenodo_search(
                        zenodo_query or query,
                        int(args.get("max_results", self.config.get("max_results", 3))),
                    )
                    for item in results[:int(self.config.get("max_results", 3))]:
                        published = str(item.get("published") or "")
                        if zenodo_cursor and published and published <= zenodo_cursor:
                            continue
                        result = self._zenodo_record(item)
                        if result and not result.get("duplicate"):
                            ingested += 1
                        if published > zenodo_max:
                            zenodo_max = published
            except RateLimitError as exc:
                errors.append(f"{tool}: {str(exc)[:200]}")
                self.index.record_failure("github", str(topic.get("name") or query), "", str(exc))
                break
            except Exception as exc:
                errors.append(f"{tool}: {str(exc)[:200]}")
                self.index.record_failure(
                    str(tool or "unknown"), str(topic.get("name") or query),
                    "", str(exc),
                )
        if github_max:
            self.index.cursor_set("github", topic_key, github_max)
        if zenodo_max:
            self.index.cursor_set("zenodo", topic_key, zenodo_max)
        self.index.cursor_set("curator", topic_key, _now())
        return {
            "topic": name or query,
            "planner": planned.get("source"),
            "fallback": planned.get("fallback"),
            "calls": planned.get("calls") or [],
            "ingested": ingested,
            "errors": errors,
        }

    def run_once(self) -> Dict[str, Any]:
        topics = self.config.get("topics") or []
        results = [self.curate_topic(topic if isinstance(topic, dict) else {"name": topic})
                   for topic in topics]
        return {
            "ran_at": _now(),
            "topics": len(results),
            "ingested": sum(int(result.get("ingested", 0)) for result in results),
            "results": results,
        }


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(prog="code-curator")
    parser.add_argument("--config", required=True)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--use-model", action="store_true")
    parser.add_argument("--interval", type=float, default=259200.0)
    args = parser.parse_args(argv)
    config = json.loads(Path(args.config).read_text(encoding="utf-8-sig"))
    curator = CodeCurator(config, use_model=args.use_model)
    try:
        while True:
            print(json.dumps(curator.run_once(), ensure_ascii=False), flush=True)
            if args.once:
                return 0
            time.sleep(max(3600.0, float(args.interval)))
    except KeyboardInterrupt:
        return 0
    finally:
        curator.close()


if __name__ == "__main__":
    raise SystemExit(main())
