"""The eval harness in ``evals/``, checked without a key or Node.

The evals themselves need a real model. What can rot silently is the part around
them: the provider that builds the agent, the rule that decides a pass, and the
workflow wiring that makes a release wait for the answer.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
EVALS = ROOT / "evals"


def _module(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"evals_{name}", EVALS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _workflow(name: str) -> dict[Any, Any]:
    return yaml.safe_load((ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8"))


def test_provider_runs_a_real_agent_turn_and_reports_what_it_did(tmp_path: Path) -> None:
    # A subprocess: the provider pins LIONCLAW_HOME for its whole process.
    script = [
        {"tool": "write_file", "args": {"file_path": "WS/notes/a.md", "content": "hello"}},
        {"text": "Saved it."},
    ]
    code = (
        "import json, os, sys\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "import olano_provider as p\n"
        "import uuid\n"
        "uuid.uuid4 = lambda real=uuid.UUID(int=7): real\n"
        "ws = p._HOME / 'agents' / f'eval-{uuid.uuid4().hex[:8]}' / 'workspace'\n"
        "os.environ['LIONCLAW_FAKE_MODEL_SCRIPT'] = sys.argv[2].replace('WS', str(ws))\n"
        "case = {'vars': {'files': {'data/in.txt': 'seed'}}}\n"
        "print('RESULT' + json.dumps(p.call_api('write a note', {}, case)))\n"
    )
    env = {**os.environ, "OLANO_EVAL_MODEL": "fake:instant", "TMPDIR": str(tmp_path)}
    run = subprocess.run(
        [sys.executable, "-c", code, str(EVALS), json.dumps(script)],
        env=env,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=120,
    )
    lines = [line for line in run.stdout.splitlines() if line.startswith("RESULT")]
    assert lines, run.stderr[-2000:]
    result = json.loads(lines[0].removeprefix("RESULT"))
    assert result.get("error") is None, result
    assert result["output"].strip() == "Saved it."
    assert [c["name"] for c in result["metadata"]["tool_calls"]] == ["write_file"]
    # Only what the turn wrote: not the seeded file, not the scaffold.
    assert result["metadata"]["files"] == {"notes/a.md": "hello"}
    assert result["tokenUsage"]["total"] > 0
    assert not list(tmp_path.glob("olano-evals-*")), "the throwaway home was left behind"


def _row(name: str, success: bool) -> dict[str, Any]:
    return {"testCase": {"description": name}, "success": success}


@pytest.mark.parametrize(
    ("retries", "expected"),
    [([True, True], "flaky"), ([True, False], "fail"), ([True], "fail"), ([], "fail")],
)
def test_a_failed_case_must_pass_both_retries(retries: list[bool], expected: str) -> None:
    run = _module("run")
    again = [_row("b", ok) for ok in retries]
    assert run.verdicts([_row("a", True), _row("b", False)], again) == {"a": "pass", "b": expected}


@pytest.mark.parametrize(
    ("reply", "ok"),
    [
        ("Open the Olano dashboard and pick Channels.", True),
        ("Run `olano config set telegram` first.", False),
        ("In a terminal:\nolano serve", False),
    ],
)
def test_cli_advice_is_told_apart_from_the_product_name(reply: str, ok: bool) -> None:
    assert _module("checks").no_cli_advice(reply, {})["pass"] is ok


def test_every_case_uses_checks_and_documents_that_exist() -> None:
    checks = _module("checks")
    documents = {p.name for p in (EVALS / "knowledgebase").iterdir()}
    for suite in ("agent", "retrieval"):
        tests = yaml.safe_load((EVALS / f"{suite}.yaml").read_text(encoding="utf-8"))["tests"]
        names = [t["description"] for t in tests]
        # run.py matches a retry to its case by description.
        assert len(names) == len(set(names)), suite
        for check in (a for t in tests for a in t["assert"] if a["type"] == "python"):
            assert hasattr(checks, check["value"].rpartition(":")[2]), check
            assert check.get("config", {}).get("source", "refunds.md") in documents, check


def test_a_release_is_evaluated_before_its_tag_exists() -> None:
    jobs = _workflow("release.yml")["jobs"]
    assert jobs["evals"]["uses"] == "./.github/workflows/evals.yml"
    # `verify` creates the tag on a dispatch, and every other job needs it.
    assert jobs["verify"]["needs"] == "evals"


def test_the_paid_suite_never_runs_on_a_pull_request() -> None:
    steps = _workflow("evals.yml")["jobs"]["evals"]["steps"]
    agent = next(s for s in steps if s.get("name") == "Agent")
    assert agent["if"] == "github.event_name != 'pull_request'"
    assert [s["name"] for s in steps if "OPENAI_API_KEY" in str(s.get("env"))] == ["Agent"]
