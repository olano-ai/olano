"""Quarantine audit-flagged skills from the main agent's prompt.

deepagents' ``SkillsMiddleware`` discovers every skill under the configured
source dirs and freezes them into ``skills_metadata`` (per thread) before
injecting that list into the system prompt. Because it works per-directory and
one level deep, a source dir can't simply drop a single flagged skill — so the
audit (``skills.loader.compute_skipped_skills``) can't exclude it upstream
without also removing its safe siblings.

This middleware closes that gap: it prunes the named skills out of
``skills_metadata`` before the first model call, so they never reach the prompt.
It does so in ``before_model``, never ``before_agent``: deepagents loads the list
in ``SkillsMiddleware.before_agent``, and since 0.7.23 that middleware sits at the
*tail* of the stack, after every middleware olano passes in. A ``before_agent``
prune therefore ran before the load on a thread's first turn, found nothing, and
let every blocked skill into that turn's prompt. All ``before_agent`` hooks run
before any ``before_model`` hook, so the prune now sees the loaded list whatever
the stack order is. The skill stays on
disk and is still listed by ``/skills`` — it is just not advertised to the
model. Flagging a skill therefore never aborts startup and never silently
disappears.

The same directory-granularity problem is why this middleware is also handed
the skills an operator (or the agent itself) turned off in ``agent.json5 →
disabled_skills``: the managed pack is one shared folder, so "off for this
agent" cannot be expressed by dropping a source dir. The builder merges the two
sets here and nowhere else — every human-facing surface keeps them apart, since
"the audit flagged this" and "you switched this off" are different answers. A
third set rides along: skills whose ``requires_tools`` frontmatter names tools
this agent does not have (``skills.loader.compute_gated_skills``) — "not written
for this agent", which is a third answer again.

All three are computed once, when the agent is built, but a skill installed or
replaced later reaches the agent's next new conversation without a restart
(deepagents re-reads the skill folders for every new thread). So the filter
also checks, at prompt time, every skill the build did not see: the builder
hands it the fingerprint of each SKILL.md it checked (taken before the checks
ran), and any entry whose SKILL.md is new or reads differently goes through
``skills.loader.late_skill_block_reason``, the same three rules applied to that
one file, memoized by fingerprint. An installed skill therefore never reaches a
prompt unchecked. A path the host cannot see (a remote sandbox's own files) is
left to the name list, as before: the build-time checks never saw it either.

``SkillQuarantineMiddleware`` (below) applies the same idea to DEGRADED learned
shadows flagged by the preservation gate (``compute_quarantined_shadows``):
instead of pruning, it swaps the shadow's entry back to the original skill it
shadows, so a lossy auto-learned copy can never hide a good original from the
prompt.
"""

from __future__ import annotations

import logging
import os
from typing import TYPE_CHECKING, Any

from langchain.agents.middleware import AgentMiddleware

if TYPE_CHECKING:
    from collections.abc import Mapping

    from olano.config.agent_config import AgentConfig

logger = logging.getLogger(__name__)

# Bound on the per-agent memo of skills checked after the build.
_LATE_MEMO_CAP = 2000


class SkillAuditFilterMiddleware(AgentMiddleware):
    """Remove audit-flagged and operator-disabled skills from ``skills_metadata``.

    With ``config`` it also checks every skill the build did not (see the module
    docstring); ``checked`` maps the normalized SKILL.md path of each skill the
    build checked to its fingerprint at that time.
    """

    def __init__(
        self,
        *,
        blocked_skills: Mapping[str, str],
        config: AgentConfig | None = None,
        checked: Mapping[str, tuple[int, ...]] | None = None,
    ) -> None:
        super().__init__()
        # name -> reason; only the names matter here.
        self._blocked = set(blocked_skills)
        self._config = config
        self._checked = dict(checked or {})
        # normalized SKILL.md path -> (fingerprint, reason or None), for skills
        # checked here because the build never saw them in this form.
        self._late: dict[str, tuple[tuple[int, ...], str | None]] = {}

    @property
    def name(self) -> str:
        return "SkillAuditFilterMiddleware"

    def _late_reason(self, entry: Any) -> str | None:
        """Why a skill the build did not check must stay out, or ``None``."""
        if self._config is None:
            return None
        try:
            raw = str(entry.get("path") or "")
        except Exception:
            return None
        if not raw:
            return None
        from olano.skills.loader import late_skill_block_reason, skill_md_fingerprint

        path = os.path.normpath(raw)
        fingerprint = skill_md_fingerprint(path)
        if fingerprint is None or self._checked.get(path) == fingerprint:
            return None
        memo = self._late.get(path)
        if memo is not None and memo[0] == fingerprint:
            return memo[1]
        reason = late_skill_block_reason(self._config, path)
        if len(self._late) >= _LATE_MEMO_CAP:
            self._late.clear()
        self._late[path] = (fingerprint, reason)
        if reason:
            logger.warning(
                "Skill %r appeared after agent %r was built and is kept out of its prompt: %s",
                str(entry.get("name")),
                self._config.name,
                reason,
            )
        return reason

    def _pruned(self, state: Any) -> dict[str, Any] | None:
        if not self._blocked and self._config is None:
            return None
        try:
            md = state.get("skills_metadata") if hasattr(state, "get") else None
        except Exception:
            return None
        if not md:
            return None
        kept = [
            s
            for s in md
            if str(s.get("name")) not in self._blocked and self._late_reason(s) is None
        ]
        if len(kept) == len(md):
            return None
        logger.debug("Pruned %d blocked skill(s) from the prompt", len(md) - len(kept))
        return {"skills_metadata": kept}

    # Signature mirrors ``AgentMiddleware.before_model`` (state, runtime); langgraph
    # injects ``runtime`` by name. We only need ``state`` to prune skills_metadata.
    # Runs before every model call, but returns an update only when the list
    # still holds a blocked skill: the first call of a thread, or after a reload.
    def before_model(self, state: Any, runtime: Any) -> dict[str, Any] | None:
        return self._pruned(state)

    async def abefore_model(self, state: Any, runtime: Any) -> dict[str, Any] | None:
        return self._pruned(state)


def build_skill_audit_filter_middleware(
    *,
    blocked_skills: Mapping[str, str],
    config: AgentConfig | None = None,
    checked: Mapping[str, tuple[int, ...]] | None = None,
) -> list[AgentMiddleware]:
    """Return the filter middleware.

    Always one when ``config`` is given, because a skill installed after the
    build has to be checked at prompt time even when nothing was blocked at
    build. Without ``config`` (name list only) it is ``[]`` when nothing is
    blocked.
    """
    if not blocked_skills and config is None:
        return []
    return [
        SkillAuditFilterMiddleware(blocked_skills=blocked_skills, config=config, checked=checked)
    ]


class SkillQuarantineMiddleware(AgentMiddleware):
    """Swap degraded learned shadows out of ``skills_metadata``.

    deepagents dedupes skills by name (last source wins) when it loads them,
    so by the time we see ``skills_metadata`` (in ``before_model``, for the
    ordering reason in the module docstring) a degraded
    learned shadow has already replaced its original — plain name-pruning would
    leave a hole, not resurface the original. This middleware therefore swaps
    the shadow's entry back to the original's ``path``/``description`` (keeping
    the rest of the deepagents-parsed entry intact), or drops the entry when the
    original no longer exists. Progressive disclosure then reads the original's
    SKILL.md again.
    """

    def __init__(self, *, quarantined: Mapping[str, dict]) -> None:
        super().__init__()
        # shadow SKILL.md path -> {"name", "original_location", "original_description"}
        self._by_path = {str(path): dict(info) for path, info in quarantined.items()}

    @property
    def name(self) -> str:
        return "SkillQuarantineMiddleware"

    def _fixed(self, state: Any) -> dict[str, Any] | None:
        if not self._by_path:
            return None
        try:
            md = state.get("skills_metadata") if hasattr(state, "get") else None
        except Exception:
            return None
        if not md:
            return None
        out: list[Any] = []
        changed = False
        for entry in md:
            info = self._by_path.get(str(entry.get("path", "")))
            if info is None:
                out.append(entry)
                continue
            changed = True
            original_path = info.get("original_location") or ""
            if original_path:
                out.append(
                    {
                        **entry,
                        "path": original_path,
                        "description": info.get("original_description")
                        or entry.get("description", ""),
                    }
                )
                logger.debug(
                    "Quarantined degraded learned shadow %r — serving original %s",
                    entry.get("name"),
                    original_path,
                )
            else:
                logger.debug(
                    "Quarantined degraded learned shadow %r (no original to restore)",
                    entry.get("name"),
                )
        if not changed:
            return None
        return {"skills_metadata": out}

    def before_model(self, state: Any, runtime: Any) -> dict[str, Any] | None:
        return self._fixed(state)

    async def abefore_model(self, state: Any, runtime: Any) -> dict[str, Any] | None:
        return self._fixed(state)


def build_skill_quarantine_middleware(*, quarantined: Mapping[str, dict]) -> list[AgentMiddleware]:
    """Return the quarantine middleware, or ``[]`` when nothing is degraded."""
    if not quarantined:
        return []
    return [SkillQuarantineMiddleware(quarantined=quarantined)]
