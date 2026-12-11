"""Larkspur Roasters, a small coffee roaster: the team in the last30days video.

The video is about one community Agent Skill, ``last30days`` (mvanhorn/last30days-skill, MIT, a
third-party skill that is not part of Olano), used by an Olano agent: what you ask, what comes
back, and why that beats an answer from the model's memory or a plain list of links.

What is real in the take:

- **The install.** Before Wren's first step, the skill is installed into the take's home with
  the product's own installer (``olano.skills.community.install_repo_skills``, the function
  behind ``olano_install_skill_from_repo``): the repository is fetched from GitHub and the
  skill's 209 files land under ``<home>/skills/last30days`` with their source recorded. The
  ``read_file`` step returns the first lines of that installed SKILL.md.
- **The research.** ``assets/last30days/*.md`` are the unedited standard output of the skill's
  own engine (v4.9.0), run on 2026-12-09 with the two plans in ``PLANS`` below. One run takes
  about 85 seconds (84.1 s and 86.7 s on that day), which is why the take replays the saved
  output instead of making the viewer wait; the reply says how long the run took. The one
  change to the files: the folder in the "Raw results saved to" line is ``research/``.
  Sources on that day: YouTube (search, transcripts) and the web through the skill's Perplexity
  source. The machine that ran it could not reach Reddit, Hacker News or Polymarket, so none of
  those appear anywhere in the take, and the video does not say they were read.
- **The briefs.** Every figure, date, name and link in Wren's two answers is in those two
  files. Suggestions for the roaster are marked as Wren's own.
- **The schedule.** ``scheduler_create`` is the product's own tool, run for real; the task on
  the Scheduler tab is the one it saved.

Needs network access (GitHub) for the install.
"""

from __future__ import annotations

import contextlib
import json
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

REPO = "mvanhorn/last30days-skill"
SKILL = "last30days"
ASSETS = Path(__file__).resolve().parent.parent / "assets" / "last30days"

PLANS: dict[str, dict[str, Any]] = {
    "coffee-subscriptions": {
        "topic": "specialty coffee subscriptions",
        "search": "youtube,github,perplexity",
        "plan": {
            "intent": "product",
            "freshness_mode": "balanced_recent",
            "cluster_mode": "none",
            "subqueries": [
                {
                    "label": "primary",
                    "search_query": "specialty coffee subscription",
                    "ranking_query": "What are customers saying about specialty coffee "
                    "subscriptions in the last 30 days?",
                    "sources": ["youtube", "github", "perplexity"],
                    "weight": 1.0,
                }
            ],
        },
    },
    "coffee-bean-prices": {
        "topic": "coffee bean prices",
        "search": "youtube,perplexity",
        "plan": {
            "intent": "breaking_news",
            "freshness_mode": "strict_recent",
            "cluster_mode": "none",
            "subqueries": [
                {
                    "label": "primary",
                    "search_query": "coffee prices",
                    "ranking_query": "What is happening with coffee bean prices in the last "
                    "30 days?",
                    "sources": ["youtube", "perplexity"],
                    "weight": 1.0,
                }
            ],
        },
    },
}


def _home() -> Path:
    return Path(os.environ["LIONCLAW_HOME"])


@contextlib.contextmanager
def _as_agent(agent: str) -> Iterator[Path]:
    """The context a tool call of this agent runs in: its identity and its workspace."""
    from olano.security.request_context import push_request_context
    from olano.tools._credentials import agent_runtime_context

    workspace = _home() / "agents" / agent / "workspace"
    with (
        agent_runtime_context(agent, {}),
        push_request_context(metadata={"workspace_root": str(workspace)}),
    ):
        yield workspace


def _ensure_installed() -> Path:
    """Install the skill with the product's installer, once per take."""
    skill_md = _home() / "skills" / SKILL / "SKILL.md"
    if not skill_md.is_file():
        from olano.skills.community import install_repo_skills

        install_repo_skills(REPO, names=[SKILL])
    return skill_md


def _skill_path(ctx: dict[str, Any]) -> dict[str, Any]:
    return {"file_path": str(_ensure_installed())}


def _read_skill(ctx: dict[str, Any]) -> str:
    path = _ensure_installed()
    if not path.is_file():
        return f"Error: File '{path}' not found"
    lines = path.read_text(encoding="utf-8").splitlines()[:40]
    return "\n".join(f"{i + 1:>6}\t{line}" for i, line in enumerate(lines))


def _plan_args(key: str):
    def args(ctx: dict[str, Any]) -> dict[str, Any]:
        return {"file_path": f"research/{key}-plan.json"}

    return args


def _write_plan(key: str):
    def run(ctx: dict[str, Any]) -> str:
        path = _home() / "agents" / ctx["agent"] / "workspace" / "research" / f"{key}-plan.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(PLANS[key]["plan"], indent=2) + "\n", encoding="utf-8")
        return f"Updated file research/{key}-plan.json"

    return run


def _run_args(key: str):
    def args(ctx: dict[str, Any]) -> dict[str, Any]:
        spec = PLANS[key]
        script = _home() / "skills" / SKILL / "scripts" / "last30days.py"
        return {
            "command": f'python3 {script} "{spec["topic"]}" --plan research/{key}-plan.json '
            f"--search {spec['search']} --emit md --save-dir research"
        }

    return args


def _run_output(key: str):
    def run(ctx: dict[str, Any]) -> str:
        out = (ASSETS / f"{key}.md").read_text(encoding="utf-8")
        ctx[key] = out
        return out

    return run


def _subscriptions_reply(ctx: dict[str, Any]) -> str:
    if "Sources: 2 active" not in str(ctx.get("coffee-subscriptions") or ""):
        return "The research run did not finish, so I have nothing to report yet."
    return (
        "**Coffee subscriptions, 9 Nov to 9 Dec 2026.** I read 6 YouTube videos (3 with "
        "transcripts) and 12 web results. The run took 84 seconds.\n\n"
        "| Date | What was said | Source |\n|---|---|---|\n"
        "| 10 Nov | Worth it if you drink a cup a day at home and grind your own beans; "
        "beans taste best for about 3 weeks after roasting "
        "| [Sterling & Alice, YouTube](https://www.youtube.com/watch?v=ijcsXJmTQ5k) |\n"
        "| 13 Nov | Pressure & Flow launched with deliveries every 1, 2, 4 or 6 weeks "
        "| Web summary |\n"
        "| 17 Nov | Round-up of six espresso subscriptions for 2026 "
        "| [Subscriboxer, YouTube](https://www.youtube.com/watch?v=PBoXP4OxaYE) |\n"
        "| 30 Nov | Holiday gift guide that includes subscriptions "
        "| [Perfect Daily Grind](https://perfectdailygrind.com/2026/11/2026-holiday-coffee-gift-guide/) |\n\n"
        "**How much to trust this:** the evidence is thin. The videos are small (129 views in "
        "total) and only 8 of the 18 dated items are from the last 7 days. Most of it is "
        "roasters and reviewers talking, not customers.\n\n"
        "**My suggestion for Larkspur:** lead with freshness and a delivery rhythm the "
        "customer picks, and put a gift subscription on the site before the holidays."
    )


def _prices_reply(ctx: dict[str, Any]) -> str:
    if "Sources: 2 active" not in str(ctx.get("coffee-bean-prices") or ""):
        return "The research run did not finish, so I have nothing to report yet."
    return (
        "**Coffee bean prices, 9 Nov to 9 Dec 2026.** I read 8 YouTube videos (5 with "
        "transcripts) and 12 web results. The run took 87 seconds.\n\n"
        "- **Prices fell over the month, robusta most.** The web summary puts it down to "
        "new-crop supply from Vietnam, with robusta near a three-year low by early December.\n"
        "- **8 Dec:** arabica March contracts closed the week at US$2.6795 per lb, down 1.42% "
        "on the day. [Cal's Coffee weekly report]"
        "(https://www.calscoffee.com/coffee-reports/weekly-coffee-report-8-december-2026/)\n"
        "- **3 Dec:** one video follows a main bean price that fell 18.2% from its record "
        "while US supermarket coffee rose 1.6%. "
        "[Price Receipt, YouTube](https://www.youtube.com/watch?v=6i_2gBpF7Ao)\n\n"
        "The skill also noted my earlier run on subscriptions, so the two briefs sit together "
        "in its library.\n\n"
        "**My suggestion:** green coffee is getting cheaper, so this is not the month to "
        "raise prices. Ask your importer what the fall means for your next contract."
    )


SCHEDULE_ARGS: dict[str, Any] = {
    "name": "Monday coffee brief",
    "prompt": "Use the last30days skill to research specialty coffee subscriptions and coffee "
    "bean prices over the last 30 days. Send me the five points that matter for Larkspur "
    "Roasters, each with its date and its link, and say how thin the evidence is.",
    "schedule": "0 8 * * 1",
    "timezone": "Asia/Singapore",
}


def _schedule(ctx: dict[str, Any]) -> str:
    from olano.tools.scheduler_tools import scheduler_create

    with _as_agent(ctx["agent"]):
        ctx["scheduled"] = str(scheduler_create.invoke(dict(SCHEDULE_ARGS)))
    return ctx["scheduled"]


def _scheduled_reply(ctx: dict[str, Any]) -> str:
    out = str(ctx.get("scheduled") or "")
    if "Task created" not in out:
        return f"I could not save the task: {out.strip()[:200]}"
    return (
        "Done. **Monday coffee brief** runs every Monday at 8:00, Singapore time. I will run "
        "both questions again and send you the five points that matter, each with its date "
        "and link. It is in the Scheduler, where you can change or pause it."
    )


def _research_steps(key: str, reply: Any, *, read_skill: bool) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = [{"wait": 0.4}]
    if read_skill:
        steps.append({"tool": "read_file", "args": _skill_path, "result": _read_skill, "took": 0.6})
    steps += [
        {"tool": "write_file", "args": _plan_args(key), "result": _write_plan(key), "took": 0.5},
        {"tool": "execute", "args": _run_args(key), "result": _run_output(key), "took": 2.4},
        {"text": reply, "wps": 26},
    ]
    return steps


TEAM = {
    "default_agent": "wren",
    "agents": [
        {
            "name": "wren",
            "emoji": "☕",
            "description": "Customers, offers and the newsletter for the roastery.",
            "title": "Marketing",
            "manager": None,
        },
    ],
    "files": {
        "wren": {
            "AGENTS.md": "# wren\n\nMarketing at Larkspur Roasters, a small coffee roaster.\n"
        },
    },
    "turns": {
        "wren": [
            {
                "match": "every Monday",
                "steps": [
                    {"wait": 0.6},
                    {
                        "tool": "scheduler_create",
                        "args": SCHEDULE_ARGS,
                        "result": _schedule,
                        "took": 0.4,
                    },
                    {"text": _scheduled_reply, "wps": 18},
                ],
            },
            {
                "match": "bean prices",
                "steps": _research_steps("coffee-bean-prices", _prices_reply, read_skill=False),
            },
            {
                "steps": _research_steps(
                    "coffee-subscriptions", _subscriptions_reply, read_skill=True
                ),
            },
        ],
    },
}
