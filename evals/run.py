"""Run an eval suite and turn it into a pass or a fail.

    uv run python evals/run.py retrieval        # no key, about 15 seconds
    uv run python evals/run.py agent            # needs OPENAI_API_KEY, a few cents
    uv run python evals/run.py agent --filter-pattern documents

promptfoo does the evaluating. This adds the one rule it lacks for a release
gate: a model is allowed one bad day. A case that fails is run twice more and
must pass both times; a case that is really broken cannot, and a single unlucky
answer does not block a release. Arguments after the suite go to promptfoo.

Exit code: 0 when every case passed, 1 when one did not (or could not run).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
PROMPTFOO = HERE / "node_modules" / ".bin" / "promptfoo"
FAILED = 100  # promptfoo's exit code for "ran fine, and a case failed"

ENV = {
    # No usage reports, no update check, no hosted grading, no share link.
    # Prompts and answers go to the model provider and nowhere else. (promptfoo
    # still sends its maker one "telemetry disabled" ping per run, with its
    # version and the platform, and offers no switch for that.)
    "PROMPTFOO_DISABLE_TELEMETRY": "1",
    "PROMPTFOO_DISABLE_UPDATE": "1",
    "PROMPTFOO_DISABLE_REMOTE_GENERATION": "1",
    "PROMPTFOO_DISABLE_SHARING": "1",
    "PROMPTFOO_CONFIG_DIR": str(HERE / ".promptfoo"),
    # The interpreter that has olano installed.
    "PROMPTFOO_PYTHON": sys.executable,
}


def _eval(suite: str, out: Path, extra: list[str]) -> list[dict[str, Any]]:
    out.unlink(missing_ok=True)
    command = [str(PROMPTFOO), "eval", "-c", str(HERE / f"{suite}.yaml"), "-o", str(out)]
    command += ["--no-cache", "--no-share", "--no-write", "--no-table", "--no-progress-bar"]
    code = subprocess.run([*command, *extra], env={**os.environ, **ENV}, cwd=HERE).returncode
    if code not in (0, FAILED) or not out.exists():
        sys.exit(f"promptfoo could not run the {suite} suite (exit code {code})")
    rows: list[dict[str, Any]] = json.loads(out.read_text(encoding="utf-8"))["results"]["results"]
    if not rows:
        sys.exit(f"the {suite} suite ran no cases")  # a filter typo must not read as a pass
    return rows


def _name(row: dict[str, Any]) -> str:
    return str(row["testCase"].get("description") or row["testIdx"])


def _why(row: dict[str, Any]) -> str:
    parts = (row.get("gradingResult") or {}).get("componentResults") or []
    reasons = [str(part.get("reason")) for part in parts if not part.get("pass")]
    return " / ".join(reasons) or str(row.get("error") or "no reason given")


def verdicts(first: list[dict[str, Any]], again: list[dict[str, Any]]) -> dict[str, str]:
    """Case name to ``pass``, ``flaky`` (failed once, then passed twice) or ``fail``."""
    out: dict[str, str] = {}
    for row in first:
        name = _name(row)
        if row["success"]:
            out[name] = "pass"
            continue
        retries = [r["success"] for r in again if _name(r) == name]
        out[name] = "flaky" if len(retries) >= 2 and all(retries) else "fail"
    return out


def _report(suite: str, rows: list[dict[str, Any]], result: dict[str, str]) -> str:
    cost = sum(float(row.get("cost") or 0) for row in rows)
    passed = sum(1 for verdict in result.values() if verdict != "fail")
    lines = [f"### Evals: {suite}", "", f"{passed} of {len(result)} cases passed, ${cost:.3f}."]
    lines += ["", "| Case | Result |", "|---|---|"]
    lines += [f"| {name} | {verdict} |" for name, verdict in result.items()]
    for row in rows:
        if not row["success"]:
            answer = str((row.get("response") or {}).get("output") or "").strip()
            lines += ["", f"**{_name(row)}**: {_why(row)[:600]}", "", f"> {answer[:600]!r}"]
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    if not argv or not (HERE / f"{argv[0]}.yaml").is_file():
        sys.exit("usage: run.py retrieval|agent [promptfoo eval arguments]")
    if not PROMPTFOO.exists():
        sys.exit("promptfoo is not installed: npm ci --ignore-scripts --prefix evals")
    suite, extra = argv[0], argv[1:]
    RESULTS.mkdir(exist_ok=True)
    first_path = RESULTS / f"{suite}.json"
    first = _eval(suite, first_path, extra)
    again: list[dict[str, Any]] = []
    if not all(row["success"] for row in first):
        retry = ["--filter-failing", str(first_path), "--repeat", "2"]
        again = _eval(suite, RESULTS / f"{suite}-retry.json", retry)
    result = verdicts(first, again)
    report = _report(suite, [*first, *again], result)
    print(report)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write(report)
    return 1 if "fail" in result.values() else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
