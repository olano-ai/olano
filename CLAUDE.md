# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Output style

**Never use the em dash character (`—`, U+2014) in any generated output.** Not in chat
replies, code comments, commit messages, PR bodies, documents, artifacts, or any
other text. Use a comma, a colon, parentheses, a semicolon, or restructure the
sentence instead.

This applies to everything generated, without exception. Existing em dashes
already in this repository's files are not in scope; do not go and rewrite them.

## Commands

```bash
# Install dependencies (with dev tools + pre-commit hooks)
make dev

# Run all code quality checks (lint + format check + typecheck)
make check

# Auto-fix lint and formatting
make fix

# Run all tests
make test
uv run pytest tests/ -q

# Live sandbox tests against a real Docker container (auto-skip without one)
make test-sandbox

# Score a real agent on a real model with promptfoo (evals/README.md): answers,
# tool use, retrieval. Needs OPENAI_API_KEY; release.yml runs it before a release
make evals

# Run a single test file
uv run pytest tests/test_builder.py -q

# Run a single test by name
uv run pytest tests/test_runner.py -k "test_astream" -q

# Run tests with coverage
make test-cov

# Lint
uv run ruff check olano/ tests/

# Format
uv run ruff format olano/ tests/

# Type check
uv run mypy olano/ --ignore-missing-imports

# Run the CLI (one-shot; chat with agents in the dashboard: `olano dashboard`)
olano --agent merli --message "Hello" --stream
olano --agent merli -n "Summarize README.md" --quiet
```

All tests use `asyncio_mode = "auto"` (no `@pytest.mark.asyncio` needed).

## Architecture

Olano wraps `deepagents` (`create_deep_agent`) into a batteries-included CLI. The data flow is:

```
agent.json5 → AgentConfig → build_agent() → AgentRunner → runtime / one-shot CLI / ACP
```

### Critical: deepagents backend

The default deepagents backend is `StateBackend` (in-memory virtual filesystem). **Always pass a real backend** or the agent cannot read workspace files:

- `backend: filesystem` → `FilesystemBackend(root_dir=workspace_root, virtual_mode=False)`
- `backend: filesystem+shell` → `LocalShellBackend(root_dir=workspace_root, virtual_mode=False)`

`virtual_mode=False` is required for absolute paths to resolve correctly. This is wired in `olano/core/builder.py:_build_deepagents_backend()`.

### Streaming

`agent.astream(stream_mode="messages")` yields ALL LangGraph message types (AI, tool calls, tool results, human). Use `AgentRunner.astream_events()` for typed `("text", str)` / `("tool_call", dict)` / `("tool_result", dict)` events — this is what the runtime and the one-shot CLI consume.

### Thread / memory continuity

LangGraph thread state is persisted by a **`CheckpointerFactory`** (`olano/core/checkpoints.py`). The backend is **pluggable**, resolved per call from the home config / env via `resolve_checkpoint_backend()`:

- **`postgres` (default, production scale)** — set `LIONCLAW_CHECKPOINT_DB_URL` (the packages ship in the base install now; `olano[postgres]` is a no-op alias). Uses a shared `AsyncPostgresSaver`/`PostgresSaver` over a `psycopg_pool` connection pool (true concurrent writes — no single-writer ceiling). The pool is built **lazily per event loop** (keyed by `(url, loop-id)`) because the saver/pool bind to the loop they open on. Selecting `postgres` (including by default) **without a URL raises an actionable error** — there is no silent fallback. `olano/core/stores.py` mirrors this for the deepagents Store.
- **`sqlite` (opt-out, zero-config)** — set `LIONCLAW_CHECKPOINT_BACKEND=sqlite`. On-disk `SqliteSaver` / `AsyncSqliteSaver` at `~/.olano/sessions/threads.db`, a single shared DB partitioned by `thread_id`. Every connection is opened with a 30s `busy_timeout`; ephemeral workers release their connection on finish (`aclose_agent_checkpointer`). Async savers are cached per **`(agent, db, event loop)`** — `AsyncSqliteSaver` holds an `asyncio.Lock` bound to the loop that first uses it, so handing a cached saver to another loop raises "is bound to a different event loop".

`builder.py` fetches the saver via `get_checkpointer(name)` / `get_async_checkpointer(name)` and passes it into `create_deep_agent` — both return a `BaseCheckpointSaver`, so `builder.py` is backend-agnostic. Thread state survives `/model` switches **and process restarts**. This is the source of truth for resuming the model's context; the per-thread JSONL transcripts under `~/.olano/sessions/<agent>/` are a separate append-only record (dashboard rendering, self-learning, cold-start fallback), not the resume mechanism for the dashboard/runtime. Deleting a thread must purge **both** stores (see `checkpoints.adelete_thread` + the `DELETE …/threads/{id}` handler). The only code that reads `threads.db` with raw SQL is `analytics/threadcost/reader.py` (a dual-dialect `ThreadDBHandle`). `install.sh` best-effort auto-migrates a legacy `threads.db` when it provisions Postgres; a bare env switch has **no auto-migration** — run `olano migrate-checkpoints` (best-effort) or keep the legacy `threads.db` readable by setting `LIONCLAW_CHECKPOINT_BACKEND=sqlite`.

`LANGGRAPH_AES_KEY` encrypts every checkpoint blob (`checkpoints.checkpoint_serde()`), and `LIONCLAW_CHECKPOINT_REQUIRE_ENCRYPTED=1` makes that serializer **refuse** a plaintext row (`PlaintextCheckpointRefused`) instead of decoding it, raising at the first saver construction when the flag is set without a key; the migrator's source saver is the one deliberate exception (`checkpoint_serde_kwargs(strict=False)`, so legacy plaintext rows can be moved and land encrypted).

### Provider availability

Use `importlib.util.find_spec()` not `__import__()` for provider checks — `langchain-fireworks` has a proto conflict at import time. See `olano/models.py:is_provider_available()`. **deepagents 0.7** reintroduced this hazard: its base middleware stack tries `langchain_fireworks` (for `FireworksPromptCachingMiddleware`) on **every** `create_deep_agent`, and that import used to register a vendored `google/api/field_behavior.proto` that collided with `langchain-google-*` and crashed the build with a `TypeError` (not the `ImportError` deepagents guards). The `fireworks-ai` 1.2.5 in the lock no longer vendors that proto, but the attempt still costs ~250 modules and ~0.5s on an agent that never uses Fireworks, so `builder._ensure_deepagents_provider_imports_deferred()` gates the factory on `langchain_fireworks` already being loaded (as it does Bedrock's on `langchain_aws`). `langchain-fireworks` 1.7 ships that middleware, so a Fireworks agent gets prompt caching and every other agent skips the import. It replaced `_ensure_fireworks_prompt_caching_disabled()`, which disabled the factory outright, in the deepagents 0.7.23 bump.

### Managed tiers retry their extra hop — but never after output

A managed call goes box → gateway → whichever backend serves the group, and a
refusal on that last leg is a supply problem nothing on the box can fix. It used
to cost the user the whole turn on the first try: `runner.astream_events` ends its
stream loop with a bare `raise`, and the openai SDK retries only 408/409/429/5xx
and connection errors — never a relayed 4xx, which is exactly the shape a
provider account momentarily out of balance arrives in.
`olano_gateway._olano_chat_class()` retries it: 3 attempts, ~1s then ~4s jittered
(`LIONCLAW_OLANO_GATEWAY_RETRIES` / `LIONCLAW_OLANO_GATEWAY_BACKOFF`), on all four
langchain entry points because a managed call arrives on all of them
(`image_describe` invokes, the agent turn streams).

Two rules are load-bearing. **A stream that already yielded is never retried** —
otherwise the user gets half an answer twice, which is the same garble the file
above exists to prevent. And **only two codes retry**: not a
spent credit balance (retrying delays an honest message), not an unrouted group
(no retry invents a routing-table entry), and not a refused key as such (the
same key gets the same answer; see the next paragraph for the one case that is
sent again). It lives at the client and not in the graph deliberately: re-running
a turn would re-execute tools and re-write checkpoints.

**A refused gateway key is repaired for every running agent, and the refused
call is sent again once.** A gateway 401 means the key this box presented is no
longer accepted. The watcher on the model's HTTP clients starts one repair
thread (`_spawn_self_heal`, one at a time), `_refresh_and_swap` hands every live
model a key the box already holds, or re-enrolls when the key it holds is the
one that was refused, and the chat class waits for that repair
(`_key_repaired`, at most 12 s, ending the moment the key changes) and sends the
call again only when its key is now a different one, once per call and never
after output. Before this the repair ran and the turn failed anyway, and on the
public demo (2026-12-24) one key change cost three agents six failed first
messages in three minutes. Five things were wrong or missing, and each is easy
to put back:

- **The registry of live models was empty on every box.** It was a `WeakSet`, a
  set hashes its members, and the gateway model is a pydantic object, which is
  unhashable: `add` raised `TypeError` and the `except` written for "not
  weak-referenceable" swallowed it. `swap_live_models` therefore reached nothing,
  for a delivered key, a pasted one and a re-enrolled one alike, while every test
  passed on a plain stand-in object, which hashes. It is a
  `WeakValueDictionary` keyed by `id(model)` now, and
  `tests/test_olano_gateway_key_repair.py` builds real models.
- **The repair reached one model.** It swapped the key into the model whose call
  was refused, and each agent and subagent has its own. `_apply_key` goes through
  the registry, and `gateway_key.enroll_gateway_key` pushes a minted key into
  live models too (`_apply_to_live_models`, looked up in `sys.modules` so storing
  a key never imports the model stack), which also covers agents that booted on
  the placeholder before the background enrollment finished.
- **The one-minute window held back the cheap repair.** It exists because
  minting rotates the key; handing over a key the box already holds rotates
  nothing and is never spaced out. Only `refresh_gateway_key` sits behind
  `_self_heal_due`.
- **The repair judged by the key the model holds now.** After a repair, a late
  401 for the old key then read as "the new key is dead" and rotated a key that
  worked. The watcher reads the refused key off the request
  (`_presented_key`) and the repair compares against that.
- **A key issued a moment ago has no budget yet.** The control plane mints
  every key with a zero budget (fail-closed) and sets the budget once its reply
  has been flushed, so for a moment the gateway answers the new key with
  `Budget has been exceeded! ... Current cost: 0.0, Max budget: 0.0` (HTTP 422),
  which classifies as a spent balance. Sending the refused call again at once
  therefore swapped "send it again" for a false "out of credits", for the call
  itself and for the next agent's first call. A spent-balance refusal within
  `_FRESH_KEY_WINDOW_SECONDS` (60) of `gateway_key.seconds_since_key_issued()`
  is waited out on `_FRESH_KEY_DELAYS` (15.5 s in all); outside that window it
  is never retried, as before. Only a run against the real proxy showed this:
  the first stand-in gateway simply accepted the new key.

The watchers are two module-level functions that name no model, attached once
per HTTP client. They were a closure per model, and langchain-openai hands every
model with the same base URL and timeout one cached synchronous client: its hook
list grew by a closure per build, each closure held its model, and no gateway
model built in a process was ever freed. The four entry points share one
decision (`_Attempts`: transient refusal, replaced key, unarmed key, each with
its own budget, all three off under `LIONCLAW_OLANO_GATEWAY_RETRIES=1`) and
differ only in how they wait.

Two tests are honest about this, in different ways. The stand-in gateway in that
test file (a local HTTP server that accepts one key and answers with refusal
bodies copied from a real proxy) runs in the unit suite: real `ChatOpenAI`
subclass, real openai SDK, real httpx hooks, real repair thread, with only the
control plane's enrollment endpoint faked. And `tests/sandbox/run_box.py
--posture key-loss` runs the real runtime with three agents against the cloud
repo's local sandbox (the real LiteLLM proxy and the real enrollment route),
deletes the box's key at the proxy and messages every agent: five of six
messages failed before the fix, none after, the first one answering in under a
second. Run it after any change to this path; a stand-in can only replay what
somebody already knew the gateway does.

`olano_service_unavailable` is the relayed-4xx case above. `network_transient` is
the other gap: the SDK's connection-error retry covers the request it *makes*,
never a socket that dies while the response **body** is read — and a streamed turn
spends nearly all its wall-clock there, so a dropped connection mid-stream escaped
every retry in the stack and reached a messenger user as `API error
(ReadError):`, an exception with no message, in a chat, ending on a colon. The
`yielded` guard is what makes replaying it safe. BYOK providers get no equivalent;
the seam is this subclass. The classification half is provider-agnostic and lives
in `actionable_errors._transient_transport_code`: a transport exception is the one
failure class whose **type name is the whole payload** (`str(httpx.ReadError())`
is `""`), so that rule matches names, not just text, and the adapters' generic
fallback (`platforms/base.py`) prints no class name at all. `channel_text()` wears
the `⚠️` only for errors that are **not** `retryable` — an alarm over a "say that
again?" is noise on a customer-facing channel.

Every failure leaves the wire group on the exception (`GROUP_ATTR`, read by
`actionable_errors._GROUP_ATTR`, pinned in sync by a test) so the user-facing
message names the service exactly instead of degrading to "this service" when the
group cannot be regexed out of the gateway's error text.

### The default install is torch-free — keep it that way

**Do not add `torch` (or anything that pulls it) to the base deps, and do not install it "to make embeddings work" — embeddings already work without it.** The default embedding backend is **fastembed** (ONNX runtime, no torch, no `HF_TOKEN`) with `BAAI/bge-small-en-v1.5`; see `olano/memory/embeddings.py`. The legacy `sentence-transformers` backend is opt-in via `LIONCLAW_EMBEDDING_MODEL=hf`.

The opt-in-ness is load-bearing and easy to break by accident:

- `torch` + `sentence-transformers` are **not in `pyproject.toml` or `uv.lock` at all**. They live in `requirements-hf-embeddings.txt`. They used to be a `[dependency-groups]` entry, which kept them out of every install but not out of the lock: uv resolves every group into `uv.lock`, so each lock update had to read PyTorch's package index, and Dependabot proposed bumps for packages that nothing installs. Declaring them anywhere in `pyproject.toml` (base deps, an extra, a group) puts them back in the lock, and `uv add sentence-transformers` does exactly that. `tests/test_torch_stays_out_of_the_lock.py` fails when it happens. None of the extras, `all-providers` and `huggingface` included, pulls torch (`langchain-huggingface` is torch-free without its own `[full]` extra): the lock covers every extra, so the same test checks that too.
- `install.sh` defaults `WANT_HF_EMBEDDINGS=0`; only the explicit `--hf-embeddings` flag installs that file, on top of the synced environment (`uv pip install --torch-backend cpu`, with the lock's versions as constraints). `uv sync` removes it again, so the flag is needed on every install that syncs. CI and the Docker image never install it, and nothing in CI resolves or tests it. Do not add a job that does.
- `--torch-backend cpu` matters a lot: the default PyPI Linux wheel is the **CUDA** build, which drags ~2 GB of `nvidia-*` runtime wheels plus triton onto a box with no GPU. CPU torch is ~180 MB. `uv.lock` holds **zero** `torch` and `nvidia-*` packages; the test above is the canary.
- **Never install or test the legacy backend while working here** (`./install.sh --hf-embeddings`, or the `uv pip install` above) unless the task is about that backend. A lock update (`uv lock`, `uv lock --upgrade-package ...`) needs PyPI only.

So: a missing `torch` is **not** a bug to fix. If the hf backend is selected without it installed, `embeddings.py` already raises an actionable error naming `./install.sh --hf-embeddings`.

### Model format

`provider:model` strings (e.g. `anthropic:claude-sonnet-4-6`) parsed with `str.partition(":")`. Passed to `langchain_core.language_models.init_chat_model()`. `fake:instant|fast|realistic` is a deterministic offline model (`olano/models/fake.py`) for agent-loop profiling and keyless end-to-end tests — resolved before the provider registry, never listed in `PROVIDERS`.

**`ollama:*` builds a subclass, never bare `ChatOllama`** (`models/ollama_compat.py`). Its message converter accepts four list-content block kinds (`text`, `tool_use`, `image_url`, a v1 data block) and raises `ValueError: Unsupported message content type…` on the rest — and a thread deliberately survives a `/model` switch, so the checkpoint replays the previous provider's `thinking`/`reasoning`/`tool_result` blocks on **every** turn: the thread is bricked, not merely failing once. Olano's own attachment composer (`runtime/api.py:_compose_message_with_attachments`) emits Anthropic-shaped `{"type": "image", "source": {…}}`, which is in the same rejected set. The subclass sanitizes at `_convert_messages_to_ollama_messages` — the single choke point `_chat_params` calls, so one override covers all four entry points — dropping reasoning (ollama takes none back on the wire), translating Anthropic images to `base64`/`mime_type`, degrading the rest to text, and passing supported blocks through **by identity** so a normal turn allocates nothing. Don't "simplify" it back to `ChatOllama(...)`.

### Tool resolution is lazy — keep it that way

`resolve_tools(names)` resolves each name through the **generated static index** (`olano/tools/_name_index.py`) and imports only the owning toolkit module. The fallback full scan (`registry._ensure_index`: import all ~75 toolkits, build ~650 langchain tools, ~2.5s) must stay off the agent-build path — it's for `list_tool_names()` (dashboard/catalog, warmed off-path by `server`). After adding/renaming a tool or toolkit, regenerate the index with `uv run python scripts/gen_tool_name_index.py`; `tests/test_tool_name_index.py` fails when it's stale. Same discipline for per-turn contextvars: `AGENT_CTX` lives in `tools/_agent_ctx.py` precisely so binding it per turn doesn't import `google_tools` (~0.35s).

### Profiling response performance

`uv run python scripts/bench_agent_turn.py --agent test-agent-fake --turns 5` measures import/build (with the boot_profile tree) and per-turn time-to-first-token + totals; `--agent test-agent-openai` for real end-to-end numbers, `--cprofile out.pstats` for the turn loop. Reference (this container, warm): fake build ~1.8s, warm turn overhead ~80ms.

### Profiling memory — the fixed floor, not the agents

`uv run python scripts/bench_agent_memory.py --agents 3 --turns 3 --concurrent` reports RSS at every boundary (imports → per-agent build → idle → turn peak → retained), in a throwaway home, on the `fake:` model so the numbers are olano's own allocation. `--attribute-imports` charges RSS growth to the package that triggered the import (this is how you find a provider SDK being imported eagerly); `--archetype agentfather` profiles a real heavyweight; `--mcp-local N` attaches the keyless stdio server in `scripts/bench_mcp_server.py`; `--seed-docs N` gives RAG something real to ingest.

**The number to watch is the baseline, not the per-agent cost.** Measured (this container): 112 MB imports, **+62 MB on the first agent build**, **+1.3 MB on every agent after it**. That first-build cost is lazy process-wide infrastructure, and it used to be +141 MB: deepagents imports `langchain_openai` at module level purely to keep its chat classes in two constants (`middleware/unsupported_content._OPENAI_FILE_MODEL_TYPES`, `middleware/_skill_tools._CHAT_OPENAI_TYPE`; through 0.7.11 it was `langchain_google_genai` too, for one `isinstance` tuple in `filesystem.py`), and tries `langchain_aws` / `langchain_fireworks` on every `create_deep_agent` for middleware that no-ops on every other provider, so every build paid ~60 MB for SDKs its model never used. `builder._ensure_deepagents_provider_imports_deferred` masks `langchain_openai` in `sys.modules` for the one deepagents import (the guarded imports take their `ImportError` branch, the entry is removed at once, a later genuine import proceeds), wraps the two functions that read the emptied constants so they fill them from `sys.modules` first (`_fill_deferred_openai_types`; deepagents' own predicates then decide, `isinstance` in one and exact type in the other), and gates the Bedrock and Fireworks factories on their package being loaded. It must run before anything else imports deepagents on a cold process, which is why `_build_prelude` calls it first. **A missing patch target logs a warning and fails `test_every_patch_target_still_exists`**: assigning to a module attribute that no longer exists succeeds, which is how the 0.7.11 predicate swap kept "applying" on 0.7.23 while OpenAI Responses models silently lost `.docx` pass-through and inline skill-tool disclosure. `web_search` (tavily → cohere + tokenizers) imports inside the function for the same reason; `web_search.TavilyClient` stays a module attribute because tests patch it. `tests/test_provider_import_deferral.py` pins all of it in a subprocess — the only honest test of a first-import-wins mechanism. `anthropic` (17 MB) stays: unguarded upstream. A turn peaks +7 MB on its first run per agent and +0.2 MB thereafter, and three agents answering at once peak +0.2 MB *total* — so density is a floor problem, never an agent-count problem.

**The other floor is the embedding arena, and it is set by batch size, not by how much you ingest.** onnxruntime keeps its high-water mark for the life of the process, and that mark scales ~linearly with `LIONCLAW_EMBEDDING_BATCH_SIZE` (~32 MB per unit at 1500-char chunks): the real `USER_GUIDE.md` every workspace carries (234 chunks) through the real path (`RAGMemory.ingest_file → Chroma → encoder`) cost **+577 MB at batch 16 and +95 MB at batch 1** — and the smaller batch is *faster* (137 s → 80 s), because the default single encoder thread has no parallelism for a wider batch to amortize. The default is **1** now; a 3-agent RAG fleet went 968 → 447 MB. The previous sweep measured 16/32/64, saw the curve and stopped at 16 as "conservative" without looking below. Two harness lessons from finding this: the ingest reads `config.workspace`, **not** `backend.root_dir`, so a synthetic config that sets only the latter ingests an empty default and shows a null result for any batch size — and a null result from a memory harness deserves the same suspicion as a positive one. Full before/after tables, the remote-vs-stdio MCP measurements and the caveats: `agent_memory_profile.md` in the internal engineering notes (private `olano-ai/cloud` repo, `docs/olano-dev/knowledge/`).

Two traps that make a naive measurement wrong. **`malloc_trim` before every reading** — glibc holds freed arenas, so RSS after a turn overstates what is live, and the distinction decides whether a fix belongs in olano or in allocator tuning (`settle()` does both). And **a stdio MCP server's cost is not in this process**: olano closes the session after tool discovery, so an idle agent holds zero either way, but a *call* on a stdio server spawns a fresh interpreter — measured **+58.5 MB in a child** against **+5.2 MB and no child** for the same call on a remote HTTP server (live `search.parallel.ai`), so `--mcp-local` is 11× `--mcp` on the one axis a constrained box cares about, and only `child_rss_total()`'s `/proc` walk can see it. Attaching either leaves the per-agent marginal flat (1.7 MB with Parallel on every agent).

`uv run python scripts/bench_home_config.py` sweeps a dashboard page load against a throwaway home and reports **how many times `config.yaml` was parsed per request**, attributed to the calling function. The number to watch is that parse count, not the milliseconds: every `load_*_settings()` goes through the cached `home.read_home_config_doc()`, so a healthy tree reads **0.0 parses per request** and a new uncached reader shows up as a jump long before anyone notices latency — the report then names it. `--compare` re-runs with the cache defeated (isolates the caching half only; the loader is libyaml either way). This exists because one `GET /api/agents/{name}` used to parse that file 22×.

## Key modules

| Module | Role |
|--------|------|
| `olano/core/builder.py` | `build_agent()` — wires model + backend + tools + skills + checkpointer into a `create_deep_agent` call. Per-agent `config.env` is **not** flattened into global `os.environ` (that would collide across agents); it's applied transiently around the model build (`_transient_env`) and bound per-turn as a credential overlay instead. **`build_agent_async` runs its blocking phases off the event loop** (`_build_prelude` → `_prepare_agent_build_rest` → `_create_agent_graph`, each via `asyncio.to_thread`) so uvicorn keeps answering `/api/status` while agents boot — cold-build loop stall ~3.2s → ~0.15s. The one exception is the `_transient_env` model build: those provider keys are process-global, so the window is only safe with nothing else running (true on the loop, false in a thread) and it stays inline — ~1ms, since `_build_prelude` warms the provider import first. Agents with no overlay skip the window entirely. `_BUILD_LOCK` (reentrant) serializes the sync phases now that two builds can genuinely overlap, and guards the one-shot deepagents patches. |
| `olano/core/runner.py` | `AgentRunner` — streaming, `astream_events()`, JSONL session persistence. Automatic context bounding is delegated to deepagents' `SummarizationMiddleware` (there is **no** olano-side `maybe_summarize` anymore — removed in `d170763`); `astream_events()` drops that middleware's own summary output (chunks whose stream metadata carries `lc_source="summarization"`, via `_is_internal_chunk`, which also drops anything tagged `nostream`) so neither the compaction template nor an in-graph tool's model call ever leaks into a reply. Both `astream_events()` and `ainvoke()` bind the agent's identity + credential overlay for the turn (`agent_runtime_context`). **`ainvoke()` is a thin wrapper over `astream_events()`**, exactly as `astream()` is: it collects the `text` events and returns `""` on a `message_policy` decline. It used to drive the graph itself and persisted only a `user` and an `assistant` row, so every non-streaming caller (the scheduler and its heartbeat, issue and Gmail polls, webhooks, REST `/api/chat`, inbound MCP/A2A, `talk_to_agent` peers, the onboarding greeting) left a thread that showed the prompt and the final answer and nothing in between, while the identical turn typed into chat recorded every tool call, tool result and `write_todos` step. The peer-specific rows (`peer_inbound` / `via_peer`, read off `RequestContext.source == "peer"`) and the transient `a2a_preamble` system message now live inside the stream path, so a fake graph in a test must provide `astream`; a bare `ainvoke` mock is never called except by the stream's own no-text fallback. `ainvoke(override_model=, override_reasoning_effort=)` forwards the chat chips' two per-turn overrides, which is how a scheduled job's `model` / `reasoning_effort` (a `tasks` row column pair or `ScheduleConfig` fields, validated at every write by `admin.scheduler.validate_task_model` (provider connected) and `validate_task_effort` (over `scheduler/overrides.py`, against the ladder of the model the job runs on: its own, else the agent's, checked as the pair will be after the edit)) reach the turn. **Effort ladders come from `models/reasoning._probe`, package profile first, synced catalog second**: the installed integration package's model profile is authoritative when it lists levels, and the catalog entry's `reasoningEfforts` / `reasoningDefault` answer only when the package is silent (langchain-openai 1.7.0 ships a `gpt-6.1-sol` profile with no levels, which hid the chip and dropped every effort for that model). The package half is memoized, the catalog half is a dict hit so a sync is visible without a restart, and the chat chip, agent-level resolution and the kwarg gate all read that one probe, so no surface can offer a level another drops. **Text resuming after a tool boundary gets a `"\n\n"` chunk first** (`_take_text` / `_needs_paragraph_break`) — every consumer concatenates chunks verbatim, so without it "…are drawn." and "Found it —" read as one sentence — and the turn is recorded as ordered `segments` `[{text, after: <tool_call_id>}]`, persisted on the assistant JSONL row only when the turn actually interleaved (single-segment rows stay byte-identical) so the dashboard can put tool cards between the paragraphs they belong to. |
| `olano/core/mcp_result_cap_middleware.py` + `config/system_settings.py:ContextWindowSettings` | **The conversation is bounded by policy, never by deepagents' fallbacks.** deepagents sizes compaction from `model.profile["max_input_tokens"]`, a static table in each provider's pip package, so a model the package predates (`openai-codex:gpt-6-luna`) got its no-profile fallback: **keep the last 6 messages**, and an agent forgot the start of a five-message session. `models.attach_context_profile` (every `build_model`) hands the catalog window to a client with none; `effective_context_window()` resolves `config.yaml → context_window` + `agent.json5 → context_window` (agent wins, same clamps, keep strictly below trigger) into fractions when the window is known and absolute tokens otherwise, never a message count; `builder._make_summarization_middleware` builds every `SummarizationMiddleware` under it, via the `create_summarization_middleware` wrapper reading `_ACTIVE_CONTEXT_POLICY`, a contextvar `_create_agent_graph` binds around `create_deep_agent` (subagents' middlewares are built inside that call). The `compact_conversation` tool takes the same engine: it shares `_summarization_event` with the automatic one. Two offloads were silently dead on filesystem backends because deepagents' `artifacts_root` is `/`: `_ensure_filesystem_offload_patch` moves `large_tool_results`/`conversation_history` under `<workspace>/.olano/` (never for `StateBackend`/`CompositeBackend`/virtual mode). MCP results had no cap at all; `McpResultCapMiddleware` (wired from the live connect summary's tool names) offloads any over `mcp_result_token_limit` (5k, 0 = off) with plain host I/O + `handoff_to_sandbox`, keeps `[trusted=false]` as the replacement's first line, and keeps the original on a failed write. `/context` charged MCP tools 0 as "on-demand" (they are bound into every request), so their schemas showed up as *Messages*; summary rows now carry `tool_details`/`tool_tokens`/`disabled`, read by `context_report`, `self_list_mcp_tools` and the prompt's MCP block. `/compact` looked like a no-op because the header bar is the last *streamed* turn's `usage.context`; the endpoint now returns the post-compaction estimate (`estimate_thread_context_tokens`, event applied) and the client seeds the bar with it. Every offload lands under `Workspace.state_dir`; the folder name is spelled once, `config/workspace.WORKSPACE_STATE_DIRNAME`, never as a literal, and `adopt_legacy_state_dir` (run by every `Workspace` construction and at scaffold time) moves a pre-rename `.lionclaw/` to `.olano/` once, leaving a relative symlink at the old name so paths recorded in checkpoints and notes keep resolving (`cartography/walker.SKIP_DIR_NAMES` lists both names for the same reason). The agent's own MCP repair loop: `self_list_mcp_servers` merges config with the live connect summary and the stored OAuth token state plus a per-row `fix`, and `self_reload_mcp_servers` reconnects through `RuntimeServer.reload_agent_mcp` via `talk_to.get_bound_runtime()`; a reload never invents consent, an `auth_required` row still points at `self_authorize_mcp_server`. |
| `olano/runtime/media_refs.py` | **Files named in chat become inline media or cards.** `detect_media_refs(text, root, agent)` resolves every path-like token (absolute, workspace-relative, backticked, `file://`, `/workspace/…`) to an existing regular file inside the agent's workspace and returns `{kind, name, path, mime, url, size, files_url, download_url, mentions}`; image/audio/video render inline, `document`/`file` render as a card (Download = `/api/files-raw/…&download=1`, Open in Files = `/files?path=…&agent=…`). **Only the finished message hands a file over** (`SCAN_TOOL_RESULTS = False`): it runs on the **assistant's own reply** (accumulated by `/api/chat/stream`, one `{"type": "media"}` frame before `done`) and on `assistant`/`user`/`peer_inbound` rows in `api._transcript_message` on reload — never on `tool_result`. It used to scan every tool result, and the client folds a tool result's media into the *assistant message*, so any path an intermediate tool's output merely mentioned became a card under the answer: a `read_file` returns the file's contents, so a document citing `system/knowledge/USER_GUIDE.md` attached the 257 KB user guide to an answer about something else. A text scan cannot tell "this tool wrote this file" from "this tool's output names this path". The cost is a file named **only** in a tool result (a screenshot, a QR); the prompt's hand-off rule covers it from the other side by telling every agent to name each file it produced, with its full path, in its final message. The flag is kept, not deleted, and both `api.py` and `groups_routes.py` read it so the two surfaces cannot disagree. **One card per file**: dedupe keys on the *resolved* workspace-relative path, so every spelling in one reply (bare, backticked, absolute, `file://`, `/workspace/…`, symlinked, `..`) folds into one descriptor whose `mentions` collects the tokens; `turnText.mergeMedia` dedupes again by `url`. A non-media file needs a directory component (a bare `MEMORY.md` in prose is not a hand-off); hidden, credential-shaped and bootstrap files never surface. The prompt's hand-off rule — `Saved: <path>` on its own line, no backticks — is the one convention that works on every channel (`platforms/media_paths.py` attaches workspace-relative paths on messengers too). Members read raw bytes for their granted agents; `read_file_raw` serves `nosniff` + a CSP `sandbox` on html/svg/xml. |
| `olano/tools/render_tools.py` | `render_html_image` / `render_html_pdf` / `render_html_svg` — HTML/CSS → PNG/PDF/SVG on the bundled Chromium. **Universal defaults** (`ops_defaults.UNIVERSAL_AGENT_TOOL_NAMES`): local, offline, no credential, which is why an agent never has to install a plotting library to make a chart. `wait_for` (a CSS selector, awaited `attached` so a hidden marker counts) is the contract for pages that draw with JavaScript; the `charts` skill's frame appends `.render-done`. `render_html_svg` runs one fixed extraction (the agent's `selector` is data, never code). **The chart engine is the `charts` skill**, not runtime code: `olano/skills/built_in/charts/` (kept byte-identical to the `olano-ai/skills` catalog copy by hand — `diff -r` them) holds stdlib-only `scripts/chart.py`, vendored Vega/Vega-Lite/Vega-Embed, the themes and the recipes; refreshing the skill refreshes the engine and the agent can read and fork it. |
| `olano/dashboard_2.0/src/views/chat/TurnBlocks.tsx` + `turnText.ts` + `views/groups/liveTurn.ts` | **A turn is drawn in the order it happened, in one copy, for three shells.** `buildTurnBlocks` folds a reply's `segments` `[{text, after}]` against its tool list into render blocks; `TurnBlocks` draws them and each shell passes its own `renderTools` (the dashboard chat's `.tool-activity`, the simple and group shells' `ToolTrail`) — the *ordering* is shared, the markup is not, because unifying it would be a visual change at two breakpoints riding along with a behavioural fix. **Three producers of segments now exist** — `runner._take_text` (Python), `groups/segments.py:SegmentAccumulator` (Python; the group route consumes the runner's *output*, so it rebuilds them the way the client does), and `turnText.appendText` — and they agree on one invariant: **the spans join back to the body**. `segmentsCover` makes `buildTurnBlocks` fall back to the old stacked layout when they do not, silently, so a normalization applied to one side and not the other turns interleaving off product-wide rather than failing; the route's `.strip()` is safe only because that comparison is whitespace-insensitive. `turnText.ts` and `liveTurn.ts` are pure modules (no store, no React) so node's `--test` can import them; `sessionStore` re-exports what it used to own. Group rows persist `segments` in `groups.db` — the client refetches the transcript the moment a turn settles and discards anything unpersisted, so live-only spans would vanish a second after being drawn. |
| `olano/browser/` | **Browser control, off by default** (`config.yaml → browser`: `mode off/headless/live`, `max_sessions`, `idle_timeout`, `provider local/remote`). Never read `mode` to decide binding: `policy.browser_availability()` applies the `browser`/`browser_live` deployment features, the hardware gate (a 1 GB box gets no local browser; live wants 2 CPUs, ~4 GB, docker) and free memory. Tools are filtered at resolution (`registry.resolve_tools`, `resolve_effective_tool_names`, whoami, the prompt inventory, the catalog), never by editing the config, because a validator edit is persisted by the next save. One isolated `BrowserContext` per agent (`sessions.py`), sign-ins saved outside the workspace (`<home>/browser/state/`, 0600). Every request, not just the navigated URL, passes `guard.py` (allowlist + private-network block; metadata always). A click/Enter that submits a non-GET form or hits a commit-word label raises a LangGraph `interrupt` from the tool (`consequence.py`), and `runner._always_asks_human` keeps every auto path (chat auto mode, remembered rules, scheduled/cognition runs, the messenger trusted-sender shortcut, the dashboard's Accept all) from approving it. Live mode is one `olano-browser` container per agent (`docker/olano-browser/`, pulled on enable, never installed into the runtime), reached only through a token-gated `docker exec` DevTools pipe (`sidecar.ExecPipeRelay`), streamed and taken over through `WS /api/agents/{name}/browser/live`. Test against a real container: `tests/integration/test_browser_sidecar_live.py` after `docker build -t olano-browser:latest docker/olano-browser`. |
| `olano/core/runs.py` | **A turn outlives the socket that started it.** `POST /api/chat/stream` used to run the agent turn *inside* its SSE response generator, so the turn's lifetime WAS the socket's: a phone locking or a 5G→4G handover closed the generator, `aclose()`d `astream_events` and cancelled the graph mid-tool-call — and Starlette cancels a `StreamingResponse`'s task group on `http.disconnect` anyway, so deleting the `is_disconnected()` break alone would not have helped. A turn is now a detached `asyncio.Task` holding an `AgentRun`, and the HTTP response is a **view** of it (`sse_run_view`); a viewer arriving or leaving changes nothing. Shaped on `groups/cascade.py:CascadeRegistry` — in-process, lock-guarded, task-holding, `begin()` refusing a second run per key, `stop()` = flag **and** `task.cancel()` — and in-process for the same reason: a run *is* coroutines on this loop. **Every frame carries `seq`**, so `GET /api/chat/attach?cursor=N` replays exactly what a returning browser missed (tool calls, results, usage, approvals) and then tails; the throttled `thread_activity` preview is text-only and is **not** a recovery mechanism. `attach()` snapshots the ring and registers the viewer queue **under one lock** — a frame emitted in that gap would otherwise reach neither. Bounded by frame count *and* bytes (a few large tool results outweigh 2000 text chunks); on overflow the oldest drop, `dropped_before` advances, and a cursor below it gets a `resync` frame — never a hole the client cannot see. A slow viewer is **dropped, never waited on**: the agent must not stall on a dead browser, and that client replays from its cursor. `finish()` deliberately **keeps** the thread key (only the sweep removes it, after `RETENTION_S`): dropping it would 404 a page that read `run` from the thread payload and attached a beat later — hence `for_thread` (live only: the busy predicate and `begin`'s rule) vs `latest_for_thread` (finished included: what attaching asks). Because closing the socket no longer stops anything, **`POST /api/chat/stop` is load-bearing** — without it Stop silently stops meaning stop. All three streaming surfaces run on it (`chat`, `group`, `cortex`); the contextvar rebinding inside the turn body moved verbatim, since it was already written for a caller outside the request context. |
| `olano/push/` + `runtime/routes/push.py` + `mobile/` | **The mobile app is its own UI; the box decides what to push, the cloud delivers it.** The app (`mobile/`, Ionic React on Capacitor) bundles its screens (Chats, Cortex, Inbox, Settings) and talks to a deployment's existing API through the `OlanoHttp` native plugin (`OlanoHttpPlugin.swift` / `.java`). It cannot use fetch(): the screens run on the app's own origin, the runtime sends no CORS headers for credentialed calls, and CapacitorHttp buffers whole responses, which breaks the chat's server-sent events. The plugin streams, keeps the session cookie in the platform's persistent store, calls no origin but the one `OlanoShell` saved (three exceptions: `GET /api/status` for the connect screen's probe, the fixed `GET https://cloud.olano.ai/api/v1/mobile/config` read at launch, `mobile/src/appConfig.ts`, and the fixed `POST https://cloud.olano.ai/api/v1/mobile/reports` that sends Olano a copy of a reported reply, `mobile/src/chat/olanoReport.ts`) and never follows a redirect. **Nothing reaches the tabs until the person has agreed, per deployment, to the App Terms and to their content going to the deployment's AI providers** (`mobile/src/consent.ts`, `screens/start/ConsentScreen.tsx`; Apple 5.1.2(i) and Play's UGC terms rule); bump `TERMS_VERSION` to ask everyone again, and the e2e suite seeds the agreement from that constant. **The store-review demo is a permanent "Try the demo" entry on the connect screen**: that remote config can only hide it or point it at another Olano-run origin (olano.run / olano.ai), never change what the binary does (App Review 2.3.1), and the demo box mints a per-visitor member account through `POST /api/auth/demo` (`runtime/demo_access.py`), live only where `OLANO_DEMO_ACCOUNT` is set or the control plane's signed settings carry `extensions.demo_account` (a managed box's environment is fixed at provisioning), and bounded per visitor, per day and per network address by `extensions.demo_*` numbers (`demo_access.DEMO_LIMITS`, read from the usage ledger's `u:<id>:` thread ids) because the route is public to any HTTP client, not only the app; on that box an agent without its own setting runs no heartbeat and no Cortex (`system_settings.demo_box`), since that work would spend the demo's credits outside every visitor limit; `mobile/store/` holds the submission kit and `scripts/check-store-readiness.mjs` checks it. In a browser (`npm run dev`, `tests/e2e/test_mobile_app.py`) the same screens use fetch() against Vite's `/api` proxy (`mobile/src/net/transport.ts`). Needing only the existing API is the point: the app works against a runtime that predates it, push aside. The dashboard modules it shares (`renderProse`, `turnText`, the frame types) are imported through `mobile/src/shared/dashboard.ts`, never copied. **Photos ride the dashboard's own `attachments` contract** (`{kind: "image", name, mime, data}` on `/api/chat/stream`, saved by `chat_attachments.ingest_chat_media` for admins), prepared on the phone first (`mobile/src/native/photos.ts`: upright, at most 2048 px, re-encoded as JPEG, which drops location metadata; one at a time, since ten decoded originals outgrow an old phone's web view); a reloaded user row comes back as the runtime's `[Image attached: ...]` notes plus `media`, and `stripAttachmentNotes` (`mobile/src/chat/photos.ts`) must keep matching that note text or the notes show up in the bubble. **Voice notes ride the same contract as `{kind: "audio"}`, as 16 kHz mono WAV** (`voice-<time>.wav`), recorded through Web Audio (`mobile/src/native/recorder.ts`; Capacitor grants the page the microphone, no plugin), never MediaRecorder: an iPhone's records fragmented MP4, which speech-to-text services refuse. Five minutes of WAV is 9.6 MB, inside the 10 MB attachment cap. **Route params come through `mobile/src/routeParams.ts`**: Ionic's router hands a page its path segments still encoded, and a thread id with `:` or `@` (`acp::a::b`, `scheduled_x@stamp`, `email:addr`) read raw was encoded twice on the way to the API and opened as an empty chat. The thread rows' source badges import the dashboard's `channelMeta.ts` through `mobile/src/shared/dashboard.ts`, like the other shared modules. **A conversation is read a page at a time and without tool output** (`GET …/threads/{id}?limit=50&before=N&tool_results=status`, `runtime/thread_pages.py`; `mobile/src/chat/pages.ts`): pages are positions among the visible rows, start on a turn (never a steered row), and the page above loads two screens before the top; a read without those parameters is the whole transcript, which is what the dashboard and an old app get. `keeps_tool_output` must keep matching the two result shapes `connectLinks.ts` builds sign-in cards from, or those cards vanish on the phone. **The thread list is paged too** (`GET …/threads?limit=20&before=<cursor>`, `kind=conversation` for the one row the agents screen opens; `mobile/src/chat/threadPages.ts`): a page stats every transcript but reads only its own, newest by mtime, the cursor being the last mtime looked at; without parameters the whole list is served as before (the dashboard), from per-transcript summaries keyed on the file's stat (`runtime/thread_summaries.py`), because reading every transcript per request made the most-used agent (thousands of threads) the slowest to open. **Those summaries live in two tiers**: the in-process LRU and `<home>/analytics/thread_summaries.db` (derived, safe to delete), and `server._warm_thread_summaries` fills them at boot; the on-disk tier is what makes a restart free, since the first list after every restart used to read the whole history again and on the busiest agent that one read outlasted the phone's request timeout. A transcript that changed while the runtime was down is still re-read (the stat moved), a store that cannot be opened costs only the disk tier, and `LIONCLAW_THREAD_SUMMARY_DB=0` keeps it in memory only. `thread_pages.is_conversation` mirrors the dashboard's `isHumanConversation` + the app's `isConversation`; keep the three in step (except that the dashboard counts a Cortex hand-off as a person's conversation, which is why its arrival reads the newest page *unfiltered*: `threadListStore.arrivalThread` + `threadPick.pickFromNewestPage` open the agent from `?limit=20` and fall back to the full list only when no person's conversation is on that page; the first open used to wait for every transcript). **A refresh asked for during a fetch runs once more after it, never joins it** (`threadListStore.reload`'s `again`, the app's `resources.refresh`, where the overtaken answer is also not shown): the request in flight started before whatever prompted the ask, and joining it is how a thread a phone had just started stayed missing from both lists until the turn ended. The app's conversation also writes itself into its agent's `threads:<agent>:latest` row the moment the `start` frame names its thread (`threadPages.withStartedThread`), and `invalidate` marks unwatched keys stale instead of skipping them. `GET …/threads/search?q=` reads at most `SEARCH_MAX_SCAN` transcripts per request (raw-text prefilter only for an ASCII needle, since `json.dumps` escapes the rest) and hands back a cursor to continue. The agent and thread lists, and stamped avatars (`mobile/src/ui/avatarCache.ts`), are kept on the phone between launches (`mobile/src/state/persisted.ts`, per deployment and person, dropped on a deliberate sign-out). Admins' recordings are saved and transcribed by `ingest_chat_media`; a member's are transcribed from a temp file and never saved (`chat_attachments.transcribe_chat_audio`, called next to `inline_chat_documents` on both chat routes; the inline path drops audio, so without it a member's voice note reached the agent as an empty message). `splitVoiceNotes` (`mobile/src/chat/voice.ts`) must keep matching `[Voice message transcript] ` and the `[A voice message was received but ` STT notes, and `isVoiceMedia` takes a `voice-*.webm` that `media_refs` lists as *video*. **Theme** is the class form of Ionic's dark palette (`ion-palette-dark` on `<html>`, `mobile/src/native/theme.ts`, applied before the first render), so dark rules in the app's CSS are `.ion-palette-dark` selectors, never `prefers-color-scheme`. Push: the app registers the phone's token per human (`POST /api/push/devices`, `<home>/run/push_devices.json`, 0600, keyed on the token so a phone that signs in as someone else moves rather than duplicates), and the dispatcher thread posts batches to the control plane's `POST /api/v1/push` with the deployment token, which relays to APNs/FCM: Apple and Google credentials never touch a box, so a self-hosted box has no push and `GET /api/push/status` says `not_managed`. Producers in `push/events.py` are no-ops unless the SERVER started the dispatcher (`get_push_dispatcher(start=True)` at boot), so the CLI and tests never send. **A reply or mid-turn approval pushes only when no viewer is attached to the run** (`run.viewer_count`, a property): the approval wait polls every 3 s so a phone that backgrounds with the card on screen still gets it, and the app closes every stream it holds when it goes to the background (`mobile/src/native/lifecycle.ts`, `Conversation.park`) so a phone in a pocket is not a zombie viewer; resume rejoins from the cursor. A stopped or `message_policy`-declined turn never pushes. Inbox approvals and Pulse cards go to admins + members granted the agent (the `/api/hitl/resolve` rule); bell notifications and scheduled runs (`cron._push_run_result`: a finished run with text, at most one per task per 30 min; a failed or skipped one through the bell, under the `scheduled` switch) go to admins, new rows only, the bell throttled 6 h per dedupe key; an assigned issue goes to its assignee (`issues/delivery.py`); `notification_send_push` goes to the person of the chat turn (`PUSH_USER_KEY` in the request metadata), else admins, 12 an hour per agent. **The kinds are the box's own list** (`push.EVENT_KINDS`), never the wire's: the relay refuses a whole batch over an unknown `channel` or `category`, so a new kind maps onto one of the four channels. An app sends the kinds it knows (`known_events`), and one it does not know stays on. **Title is the agent, subtitle the reason, body the text, and message text is the phone's choice**: `push.previews` is three-state (unset: each phone's Show message text, off by default; `true`: on unless the phone said no; `false`: never), and `PushMessage.entries()` splits one message's phones by that answer, so approvals name the tool and never its args. `data.sender` + `data.avatar` (a path, never the picture) make the phone draw the agent: the relay then sets `mutable-content` (iOS, `mobile/ios/App/OlanoNotifications`, a communication notification) or sends data only (Android, `AgentPicture.java`), and the phone fetches the picture with its own session. |
| `olano/security/approval_requests.py` + `runtime/approval_followups.py` + `ask_user` in `tools/pulse_tools.py` | **`ask_user` files a yes/no question and ends; the answer starts a new turn.** Separate from HITL, which pauses a *call*: nothing waits on a future, so the question survives a restart and has no timeout (`<home>/approval_requests.db`). It is listed and resolved through the existing `/api/hitl/pending` and `/api/hitl/resolve` (ids start `req-`), which is why installed phone apps needed no update. The follow-up runs in the asking conversation with the asking run's authority and root origin, never more: approving a question does not approve a gated tool call made later. `approvals_approve` refuses `req-` ids, because an unattended run counts as the owner and would answer itself. **Scheduled runs are never made to ask**: the blanket approval in `runner._resolve_autonomous_decisions` stays, and the directive in `scheduler/clock.py` only allows asking when the task's own text says so. |
| `olano/core/stream_isolation.py` | **A model called inside the graph is never part of the answer, so it must never reach the stream.** `ensure_config()` merges the ambient `var_child_runnable_config` into every nested call, and mid-turn that config carries LangGraph's `StreamMessagesHandler` — so a model invoked from a tool pushes its tokens into the turn's live stream, `astream_events` appends them to `full_text`, and `render_events` joins them into the reply. Two such calls at once (one photo burst → two concurrent `image_describe` calls) interleave two answers into one unreadable message; the same bug shipped earlier through `talk_to_agent`. `detached_runnable_config()` resets the contextvar so the handler is never inherited (no-op for a top-level caller); `nostream_config()` tags the run with LangGraph's `TAG_NOSTREAM` — value **`"nostream"`**, not `langsmith:nostream` — which `StreamMessagesHandler.on_chat_model_start` checks and, when set, never registers the run at all. Take **both** belts at every in-graph call site: `runner.ainvoke`, `tools/vision._invoke_vision`, `cognition/worker.run_worker`. Adding a new one? Same treatment. The tag literal is pinned to langgraph's constant by `tests/test_stream_isolation.py` — an upstream rename would otherwise silently bring the garble back. |
| `olano/config/system_settings.py` | Home-wide `config.yaml` blocks. **Olano-managed defaults live here too**: `load_speech_settings` resolves an unconfigured speech provider to `olano`, and `load_system_settings` resolves an unconfigured cognition `fast_model`/`deep_model` to `olano:turbo`/`olano:pro` (`turbo` IS the fast tier — `flash` is its legacy alias). Both ask one predicate, `managed_olano_default()`, so "does this box run on credits out of the box" has a single definition. An explicit value always wins per key (an explicit `deep_model: null` included); clearing a field in the dashboard resets via `default_cognition_models()` to the box's own default, never to the BYOK literal. **Reads never touch the disk twice**: every `load_*_settings()` goes through `home.read_home_config_doc()`, which parses `config.yaml` once per `(mtime_ns, size, inode)` and hands out a deep copy — one `GET /api/agents/{name}` used to parse this file 22 times (~110ms), and `runtime/auth` alone asks 4× per request. It is a *parse* cache, not a value cache: every read still stats the file, so a separate-process `olano config` write or a hand-edit is visible on the next call, and an unparseable file still **raises** where it did before (swallowing it would silently reset every home-level field). |
| `olano/config/system_settings.py` (cognition gates) | **One resolution rule, both directions** (`_resolve`): *the agent wins when it has an opinion; the global applies when it doesn't.* Every override field is `bool \| None` — `None` ⇒ inherit — **including the per-agent master `cognition.enabled`**, which was a plain `bool = True` and so could only ever turn Cortex off. Now "off for the fleet, on for one agent" works, which is the whole point of an override. The four gates compose from that rule; the deployment entitlement is the one short-circuit above it (a licensing gate, not a preference). **Never read `cognition.enabled` directly** — `getattr(cfg.cognition, "enabled", True)` reads `None` as falsy, i.e. treats every unconfigured agent as off; `scheduler/cron.py` did that in two places (would have stripped cognition jobs fleet-wide) and `cognition/router.py` in one (every inheriting agent down the FAST path). Go through `cortex_enabled()`. **The background-run budget follows the same rule**: `worker_max_iterations`/`worker_timeout_seconds` are `int \| None` at both tiers and resolve through `effective_worker_budget()` (defaults 100 steps / 1200 s, clamped). They were plain ints defaulting to the shared constants — which reads as "every agent has an opinion, and it is 40" — so the home-wide tier could never reach a single agent; same shape as `cognition.enabled`, different field. Reading either directly now raises (`int(None)`) for every unconfigured agent. The two numbers move **together**: the timeout is the wall a step budget runs into, so raising one without the other just converts step exhaustion into timeouts. **`cognition.approval_required` is the one list `auto_approve` never overrides** — resolved by `approval_required_categories()` (malformed ⇒ the default, never "hold nothing"), classified by `cognition/approval_guard.py`, and enforced at *both* places Fully Autonomous approves things: the Pulse sweep (`orchestrator.auto_approve_cognition_items`) and the cognition branch of `runner._resolve_autonomous_decisions`. It was declared and read nowhere, so a default box swept SOUL.md rewrites and blanket-approved `wallet_send`/`gmail_send` on background turns while the user guide promised the opposite. A new autonomous-approval site takes the same guard; `[]` is the owner's opt-out. |
| `olano/cognition/cortex_items.py` + `cognition/triage.py` + `tools/cortex_tools.py` | **The Cortex index is one JSON file per agent, and it is written under a lock, atomically, and never read as empty when it holds data.** LangGraph runs parallel tool calls concurrently, so five `cortex_edit` calls in one model turn used to interleave plain `write_text` saves: the shorter document landed over the longer one, its tail survived, and `_load` swallowed the parse error and returned `{"items": []}`. Every tool and the dashboard then reported zero items while `items.json` visibly held them, and the next `add_item` would have saved a fresh index over the recoverable one (reproduced: 2 torn files and 3 lost-update runs in 30 trials of five threads). Now `_index_lock` (one `RLock` per index path, process-wide) wraps every read-modify-write, `_save` goes through `atomic_write_text`, and `_load` recovers the torn shape (the first complete document, behind an `items.json.corrupt-<stamp>` copy) or raises `CortexIndexError`, which the tools turn into a `[tool-error]` and the routes into a 500; nothing writes over an index that failed to load. Its sibling: `cortex_tools._workspace_root()` fell back to `get_workspace(None)`, which every compose file pins to the HOME workspace via `LIONCLAW_WORKSPACE`, so a worker with no `workspace_root` in its request context read the wrong agent's index; `run_worker` now carries it and the tools fall back to the bound agent's config first. **The funnel is `cortex_items.FUNNEL`** (brainstorm → idea → prototype → project): `ideation.run_promote` is the one promotion seam (the tool, the dashboard route and the triage phase all call it; the route defaults to `project` because that is what **Create project** means, the tool to the next stage). `triage.run_triage` (phase `triage`, before `advance`) has one worker rate every active item (`set_rating`, the only writer of the `rating` block) and decides **in code**: under Fully Autonomous it promotes `recommendation == "promote"` at or above `effective_promote_threshold`, `effective_max_promotions_per_run` per run and each through `deep_gate` + `record_deep_run` (a promotion is a deep run), discards `"discard"` at or below `DISCARD_SCORE_MAX` when `auto_discard_enabled`; with it off each candidate is one APPROVAL-lane card whose `cortex_promote` action `pulse_agent.run_pulse_worker_action` executes (sync approve enqueues it like `run_worker`). `run_advance_items` widens the worker only under Fully Autonomous (`execute_tool_names`: `cortex_schedule`, `pages_*`, `talk_to_agent`, the notification tools, plus the agent's OWN `write_external` tools, which `approval_required` still holds) and appends `EXECUTE_ITEMS_ADDENDUM`. `cortex_schedule` is the only self-scheduling route a worker has (`scheduler_create` stays in `_WORKER_HARD_DENY`): bounded by `effective_max_self_scheduled_tasks`, two per item, hourly at most, and it stamps `created_by = "cortex:<agent>"`, which `cron._execute_db_task` reads back to run the step under the **cognition** origin, so a self-booked step cannot be a one-hop route around `approval_required`. The knobs live on both tiers (`config/cortex_funnel.py` holds the bounds) and resolve like every other cognition override. **The team is one roster**: `talk_to.peer_roster(config)` (visibility mode, org chart, `can_message`, the tool itself) feeds both the chat roster block and `cognition/fleet.team_digest`, which the execution, triage and scaffold workers get in their context, and `list_peers_info` rows carry `toolkits` + `mcp` so both describe a teammate by what it holds (`capability_summary`). `talk_to_agent` sends as the credential scope (`_sender_name`), never as a worker's throwaway name. **Nothing is generated twice**: every generating worker gets `cortex_items.portfolio_digest` (all kinds, all statuses) and `ideation.dedup_verdict` gates what comes back through `find_similar_any` (content overlap on stems with evidence guards, title alone only at 0.90, fastembed in the grey band, off under `LIONCLAW_CORTEX_SEMANTIC_DEDUP=0` as conftest pins): same kind + active improves the existing item, anything else is skipped with a reason in the run summary; `merge_duplicates` stays exact-title because it runs unattended. **The honest test of all of this is `tests/test_cortex_autonomy_e2e.py`**: real `run_phase` calls, real worker graphs from `build_agent_async`, real tools writing real files, the real scheduler database and `OlanoScheduler._execute_db_task`, the real Pulse engine; only the model is `fake:instant` with a keyed `LIONCLAW_FAKE_MODEL_SCRIPT` (a JSON object whose keys are playbook sentences, one script per worker, see `models/fake.py`). It is what found that `add_item` registered a worker-scaffolded prototype as `<slug>-2` against an empty folder (`adopt_folder=True` now). A test that mocks `run_worker` proves the decision logic; this one proves the runtime does something with the decisions. |
| `olano/config/multimodal_defaults.py` | Credential-gated default tools — `image_describe`, `image_generate`, `image_edit`, `text_to_speech`, `audio_to_text`. **Olano-managed by default**: on a managed deployment everything except TTS runs on the gateway (billed in credits, no provider key), so agents get vision, image generation/editing and transcription with zero configuration — and they stay on credits even when the box also holds provider keys, because a key set for something else is not consent to bill the customer's account. `text_to_speech` is the deliberate exception: `speech.tts` defaults to `disabled` on every install (voice replies change outward behaviour and bill per reply), so the tool binds only after an operator picks a TTS provider in Config → Speech — `olano` there keeps it on credits. Switching to BYOK is a deliberate standing choice, one knob each (`LIONCLAW_IMAGE_MODEL`, `LIONCLAW_VISION_MODEL`, Config → Speech), each resolved per-agent like any credential; unmanaged installs have no gateway, so there BYOK is the only route. Only an unmanaged, keyless box gets nothing — a tool the model can plan around and then never call (`[missing-credentials]`) is worse than no tool. The probes are the code that would run the tool (`vision.vision_available`, `image_tools.image_generation_available`, `speech.stt_available`/`tts_available`) — never a hardcoded key list — and run inside `agent_runtime_context(config.name, config.env)`, so per-agent keys count. Binding lives in `builder._build_extra_tools` (boot phase `multimodal_defaults`), NOT in the `AgentConfig` merge, because the answer depends on live credentials; `internal_tools` (category **Multimodal**), `resolve_effective_tool_names(..., config)` and `whoami` all route through the same predicate so no surface disagrees. `default_internal_tools: false` / `disabled_tools` turn it off; an explicit `tools:` entry binds unconditionally. `image_edit` routes through the same gateway (`/images/edits` is served alongside `/images/generations`), so a managed box edits on credits too; its gate differs from generation's only in excluding Gemini, which does not serve that endpoint shape. The avatar/character generator resolves through the same seam (`image_tools.openai_images_backend`), so the dashboard and the agent tools can never disagree about a box's image backend. `tests/conftest.py` pins the probes off so the suite can't read the developer's own API keys. |
| `olano/tools/olano_admin.py` | **AgentFather's fleet-scoped toolkit — nothing else gets it, and holding it is not enough.** Its log / session / diagnostics block is cross-agent by construction (`olano.log` is one file for the whole deployment; `olano_read_session` returns any agent's transcript) and carried **no `@tool_metadata` at all**, so `ToolMetadata`'s permissive defaults (`read_only`, `owner_only=False`) let a non-admin member, a `talk_to_agent` peer or an inbound MCP/A2A caller read the fleet's logs through any agent holding it. All eleven are `owner_only` now — `is_owner` is `user.is_admin` on the dashboard, `True` single-user, and `RequestContext` defaults it `True`, so an operator and an unattributed scheduled/cognition turn keep them; capability stays `read_only` on purpose (an admin must not approve each `tail_log`). The **grant** side has two rules and had one hole: `integrations.TOOLKIT_DENYLIST` refuses `olano_admin` in `expand_toolkit` (the path `self_add_toolkit` and `olano_add_toolkit` share), but `tools:` holds individual *tool names*, so `olano_update_agent(name, {"tools": ["olano_tail_log"]})` went around the rule rather than through it — `_privileged_tools_denial` now demands an admin human (`_human_gate.admin_human_denial`) for any **newly added** member of a *privileged* toolkit — walking every route a name can enter a config (`tools`, create's `extra`, `subagents[*].tools`; a subagent runs inside the parent's graph, so its tools are the agent's), on `olano_create_agent` / `olano_update_agent` / `olano_add_subagent` / `self_add_subagent`. *Newly added* is load-bearing: AgentFather's own config lists them and every dashboard save resends the whole list. **The privileged set is `integrations.PRIVILEGED_TOOLKITS` (`{olano_admin}`), a strict subset of `TOOLKIT_DENYLIST`, not the deny-list itself**: the deny-list answers "may an agent grant itself this toolkit" and also refuses `cortex`/`talk_to`/`magic_link`/`self_config` because the builder binds them by capability — `cortex_*` and `talk_to_agent` are on *every* agent's default list, so building the badge or the gate on the deny-list marks every agent fleet-wide and refuses edits that merely re-list a default (pinned by `test_privileged_tool_names_is_the_admin_toolkit_and_nothing_default`). Same set ships as `privileged: true` on `GET /api/catalog/tools` (rows and toolkits) so the Tools tab badges it *fleet-wide*, and `admin.system.fleet_scoped_tool_holders()` (in `doctor()`) names the agents that already hold one. |
| `olano/security/fleet_access.py` | **The one sanctioned hole in the workspace boundary, and it is AgentFather's.** `agent.json5 → fleet_access: true` (the template ships it; migration `0027` turns it on for existing AgentFathers unless the key says `false`) mounts `<home>/agents` and `<home>/skills` **read-write** and `<home>/logs` **read-only** into the agent's sandbox at their host paths. **The whole `agents/` directory, not one mount per workspace**: a running container cannot gain a mount, so per-workspace mounts would hide every agent created after AgentFather booted; the cost is that each agent's `agent.json5` and connector token files are in reach too, which is the owner's explicit decision (the grant is the administrator's). The vault, `sessions/` (checkpoint DBs), `config.yaml` and the rest of the home stay out. `fleet_roots(config)` is the single definition, read by the mount plan (`builder._resolve_sandbox_shared_mounts`, added **before** the skill roots so `<home>/skills` keeps rw instead of the ro mount every other agent gets), the security middleware's read/write boundary (`_fleet_root_outside_workspace`: a path inside the agent's **own** workspace is never judged by the grant, so `shared/` rules still apply there; paths are judged by where they resolve) and `_build_permissions` for a plain `filesystem` backend. **Granting it is admin-only**: `olano_admin._fleet_access_denial` refuses a newly-true value without an admin human (same gate as `_privileged_tools_denial`); the dashboard's agent editors are admin-only already and the `self_*` tools write named fields only; `doctor()` lists `fleet_access_holders`. **Never derive it from holding `olano_admin`**: a cognition worker inherits the field through `model_copy` but not always the tools (`tools_allow`), and it runs in its parent's container (`sandbox_owner`), so a different mount set would recreate that container on every background run. **Ownership is the other half**: the sandbox is uid 1000 and the runtime writes these trees as root (each config save and token refresh is a new root-owned inode), so `handoff_fleet_trees` re-owns them (never descending into `workspace/`, which its own lifecycle hands over) at build when a container exists and, throttled to 15 s, before each file or shell tool; it is a no-op unless the runtime is root and is never run for a host shell, where re-owning the home would hand it to whatever host account has uid 1000. The mount list is in `_container_signature`, so toggling the grant recreates the container with no schema bump. |
| `olano/tools/_connector_auth.py` | **A connected service that refuses its token gets repaired or explained, never relayed.** The Connections card is computed from the token file, and a file cannot know that Salesforce revoked the session or that the org's session policy is shorter than the assumed `expires_default`, so a dead connection read *Connected* while every `sf_*` call returned `401` and the agent could only say it "needs to be reauthorized". Toolkits report the refusal instead: `recover_connector_credential(name)` asks the broker for a refresh regardless of expiry (`connectors.base.refresh_record_now`, 60 s cooldown per record, a token-endpoint 4xx marks the record on its own) and the toolkit retries once; `connector_auth_failure(...)` marks the record (`mark_auth_failed`, so the card reads **Needs reconnecting** with the service's words and the finder stops answering "already connected") and returns a `[connector-auth]` result that tells the model to *offer* the fix in the same message: `magic_link_connect_service("<id>")`, which overwrites the record and clears the mark, or the card's Disconnect then Connect. A hand-set vault token gets the same shape with `magic_link_request_secret` as the quick route. `salesforce_tools._request` uses the seam directly; **every other tool gets it through the central error boundary** (`guard_tool` → `repair_refusal_sync/async`): the service behind a tool is resolved by `connected_service_for_tool` (name index → toolkit → the connector exposing the credentials it reads, or `TOOLKIT_PROVIDER`; the Google toolkit; an MCP tool's `mcp_server_url`/`mcp_auth` tags, which the builder sets at connect time because the adapter records nothing), the refusal is recognised by wording (`_REFUSAL_MARKERS`: never `403`, never a missing credential, never a result already carrying the marker), that service's own recovery runs (forced connector refresh / `google_tools.refresh_credentials_now` / `mcp_setup.refresh_oauth_token`), the call is retried **once**, and otherwise the connection is marked (`google_tools.mark_google_auth_failed` rides in google-auth's token JSON; `builder.mark_mcp_auth_required` flips the summary row so the MCP tab reads *Needs authorization* and the sweep rings the bell) and the `[connector-auth]` result lists the routes `connect_methods` says this box has (link, `method="device"`, a pasted token, the card's Disconnect then Connect, or the MCP sign-in link / `self_authorize_mcp_server` / the tab's Authorize) plus `self_find_integration` as the alternative. The runner's loop breaker counts the marker as a failed call. The `olano-agent` skill carries the procedure. Never make a mark delete the record: a spurious 401 must not strand a working token, and the next honoured refresh clears it. |
| `olano/vault/reserved.py` | **Vault rows the runtime writes for itself are invisible to people and agents.** `deployment/gateway_key.py` persists the model-gateway key, its URL and the revoked-key digest (category `system`) when a box re-enrolls, `core/mcp_relay_enroll.py` the relay signing key, and nothing at the storage layer told those apart from a user's `OPENAI_API_KEY`: the Vault page listed the gateway key with Reveal, Edit, Delete and Override, the Variables picker offered it, and `get_credential` / `${vault:NAME}` / the whole-vault hand-off to a stdio MCP server resolved it for any agent (a gateway key outside the runtime spends the deployment's credits with no metering; `shell_guard` strips it from agent shells for exactly that reason, and the vault undid it from the other side). `is_runtime_secret(name)` is the one definition, over a fixed **name** set (never the category: an operator's own `system` entry stays theirs), both prefix spellings via `env_aliases.spellings`. Every exit from the vault asks it: `routes/vault.py` (listing filtered, reveal/set/delete/override `403` with `RUNTIME_SECRET_REFUSAL`, the agent Variables tab too), `tools/_credentials.get_credential` (returns `default` from **every** layer, env included), `vault/resolver.lookup_credential`, `mcp_setup._resolve_agent_ref`, `vault/runtime.resolve_agent_credentials` + `hydrate_env_from_vault`, `secret_get` / `secret_list`. The runtime's own `VaultStore.get` reads are untouched; the `olano vault` CLI is left alone (the operator's shell, which a managed box does not have). `tests/test_vault_reserved.py` pins every surface and that only the two known writers file `category="system"` rows. **Names**: the gateway trio is `OLANO_GATEWAY_KEY` / `OLANO_GATEWAY_URL` / `OLANO_GATEWAY_KEY_REVOKED_DIGEST`; the pre-rename `LIONCLAW_OLANO_GATEWAY_*` is read second in env and vault for good (`gateway_key.LEGACY_NAMES`, explicit because `env_aliases` would pair `OLANO_GATEWAY_KEY` with `LIONCLAW_GATEWAY_KEY`, which never existed) and the vault rows move once via `migrations/0025_gateway_vault_key_rename`. Same for the unlock key: `OLANO_VAULT_KEY` is the spelling every message and deploy file shows, `LIONCLAW_VAULT_KEY` is still read, and both go through `vault/store.vault_key_from_env()` / `set_vault_key_env()` because a value set after import (a monkeypatch, a daemon child env) reaches only the spelling it was set under. |
| `olano/tools/_credentials.py` | Per-agent credential resolver. `get_credential(name)` / `require_credentials()` resolve **`config.env` overlay → vault (per-agent override → common) → `os.environ` → default**; toolkits call these instead of `os.environ.get`. `agent_runtime_context(name, env)` binds `current_agent` + Google `AGENT_CTX` + the `config.env` overlay + a per-turn vault memo. The vault is read directly per-agent (`vault/store.py` `credential_overrides` table; `get(name, agent=…, touch=False)`), and secrets are **not** hydrated into global `os.environ` by default (`maybe_hydrate_env_from_vault`, opt back in with `LIONCLAW_LEGACY_ENV_HYDRATE=1`); stdio-MCP children get a scoped per-agent env via `mcp_setup.agent_secret_env`. |
| `olano/backends/interpreter_shims.py` | **A bare `python` resolves on every agent shell lane without depending on an image.** The alias was baked into the sandbox image (`python-is-python3`) and still failed in the field: a box on an older `olano-sandbox:latest`, or a persistent container created from one, has no `python`, and re-pulling never recreates a running container (the signature hashes the tag, not a digest). The runtime now writes `python` → `python3` and `pip` → `python3 -m pip` POSIX shims into the shared tool layer (`<home>/sandbox/tools/shims`, mounted at `/opt/agent-tools/shims` in every sandbox) and **appends** that dir to PATH on every lane: `lionclaw_docker._exec` + `mcp_stdio_shell_script` (via `shell_path_export()`), the open-posture `LocalShellBackend` (deepagents gives it an **empty** env by default — no PATH, no HOME — it now gets `sanitized_shell_env()` like `run_local`), `shell_guard.run_local`, `safe_shell`, `sandboxed_run`'s host branch (via `with_interpreter_shims()`), and the dashboard Terminal (`bash --rcfile …/shims/terminal.bashrc -i`, rendered from the same constants, because `bash -l`'s `/etc/profile` resets PATH and hid the whole tool layer from the Terminal). **Appended, never prepended** — a real `python` (image alias, venv, pyenv) always wins — which is also why it needed **no `_container_signature` schema bump**: same mount, PATH is per exec, so existing containers pick it up on their next command. **A bind mount shadows, it does not merge** — so the image's own `/opt/agent-tools/{python,npm,cache,bin}` do not exist under the mount, and the host side has to create them (`builder.ensure_tool_layer_layout`, called by **both** preparers: `_resolve_sandbox_shared_mounts` for agent sandboxes and `mcp_setup._prepare_stdio_sandbox_paths` for the ephemeral stdio-MCP/job containers, which mount the same directory without coming through the resolver). Missing them is not symmetric: pip is fine (`PIP_USER` + `PYTHONUSERBASE` is a tree Python builds on demand) and npm is not — it never creates `npm_config_prefix`, and npm 9 and 10 (Debian bookworm's, the image's until it moved to Node 24's npm 11, which does not need it) `lstat` **`<prefix>/lib`** on every `npx` (measured: `npm/` alone moves the ENOENT one level down), so a missing tree was every `npx`, every `npm install -g` and **every npx-launched stdio MCP server** dying `ENOENT` while `pip install` worked in the same shell. The layout is **derived, not listed** (`interpreter_shims.tool_layer_layout()`: every path in `CONTAINER_TOOL_LAYER_ENV` and `CONTAINER_TOOL_LAYER_PATH`, plus per-installer `INSTALLER_SKELETONS` such as npm's `lib/node_modules` + `bin`, ancestors first so every level gets the uid-1000 hand-off) — a new install target added to the env gets its directory by construction; an installer that needs a skeleton it will not create gets one entry in `INSTALLER_SKELETONS`. The container-side constants (`CONTAINER_TOOL_LAYER_*`) live here; `lionclaw_docker` re-exports them under its underscore names. Remote sandboxes (Daytona/Modal/…) are deepagents-native and get none of this. |
| `whatsapp-bridge/index.js` + `olano/platforms/whatsapp.py` | **WhatsApp media is encrypted, so the adapter can never download it — only the bridge can.** A message carries a CDN url plus a `mediaKey` that only Baileys can use, so unlike `telegram.py` (`msg.voice.get_file()`) `whatsapp.py` has no way to fetch an attachment: the bridge must decrypt it, write a file, and report the **absolute path** on `mediaUrls`, which is what `_build_message_event`'s `os.path.isabs(url)` branches consume. The bridge shipped `mediaUrls: []` hardcoded with no `downloadMediaMessage` call anywhere in the tree, so **every** inbound attachment was dropped — invisible for a photo (the caption still carried the turn) and fatal for a voice note, which has no body: `build_agent_message` took its `if not media_urls: return text` path and the runner logged `chars=0` against a generic reply, while the same voice note transcribed fine on Telegram. Four rules hold the fix together. **The extension is the transcription contract** — `speech.transcribe_file` posts the file under `path.name` and the provider reads the container off that name, so a forwarded `audio/mpeg` written `.ogg` is a format error, not a transcript; the bridge picks the extension from the sender's real mimetype and `_bridge_media_mime` reads the mime back **off the extension**, never off the event's `mediaType` (coarse by design: it selects PHOTO/VOICE/VIDEO/DOCUMENT and says `image/jpeg` for every image, and `uploads.sanitize_filename` would then write PNG bytes to a `.jpg`). A declared `mediaMime` is honoured only within its branch's own family, so a sender cannot move an attachment between kinds. **The download is awaited inside `messages.upsert`** — the adapter drains `/messages` every second, so a path landing after that read belongs to a message already answered empty — bounded by `WHATSAPP_MEDIA_MAX_BYTES` (25 MB; a 100 MB video is buffered in memory to decrypt) and `WHATSAPP_MEDIA_TIMEOUT_MS`, with `reuploadRequest: sock.updateMediaMessage` for an expired CDN copy. **No file ⇒ an explicit note, never silence**, so oversized/expired/failed/old-bridge cannot bring `chars=0` back by another route; the document filename is sender-controlled, hence `safeFileName` before it becomes a path. And **a running bridge outlives the runtime that spawned it** (`setsid`) and `connect()` re-adopts any bridge whose `/health` says `connected` — so new bridge code changes nothing until the process restarts: the bridge advertises `inbound-media` in `GET /`'s `capabilities` and `_bridge_lacks_inbound_media()` refuses to adopt one without it (session dir untouched, so no re-pairing). That probe is deliberately asymmetric — a parsed answer missing the capability counts as stale (a `404` included: `/health` just answered on the same port), a transport error counts as fine, because guessing "stale" on an unreachable endpoint restarts a healthy bridge on every boot. Same shape as the sandbox `_container_signature` schema bump. |
| `olano/core/mcp_setup.py` | MCP transports, OAuth token store, `build_connection_params`, probing. Also the **boot failure memo**: agents boot serially, so a dead server's 35s bound (`BOOT_CONNECT_TIMEOUT` + `BOOT_CANCEL_GRACE`) was paid once per *agent*. Failed connects are remembered for `BOOT_FAILURE_TTL` (300s, `LIONCLAW_MCP_FAILURE_CACHE_TTL`, `0` disables) so later agents skip them. **Only failures** — caching a success would hand agent B a toolset discovered with agent A's credentials. Timeouts key on `connection_reach_key` (transport+endpoint, +command/args/env for stdio; **excludes** headers/tokens, since nothing answered) so agents with different OAuth tokens share one discovery; every other failure keys on `connection_full_key` (+headers +token digest) so a 401 stays that agent's. Credentials are hashed; an unreadable token digests per-agent (never share what you can't prove is shared). A late success on an abandoned connect evicts its entry; `reload_agent_mcp` clears the memo — an explicit retry must always win. |
| `olano/core/mcp_health.py` | **Keeps** MCP connections up, where `mcp_setup` only establishes them. Driven by `server._mcp_health_loop` (settings block `mcp_health:`, re-read each tick): renews stored OAuth grants ~20 min before expiry via `mcp_setup.refresh_oauth_token` (a direct token-endpoint POST — works while the MCP server is down; the lazy SDK path only fires on the next tool call, which for an idle agent may be after the grant is unrecoverable), and re-connects servers whose last build summary reads `timeout`/`error` with per-server exponential backoff (5 min → 6 h). `auth_required` with no usable token is **never** retried — reconnecting can't invent consent, which is why the boot path must file a consent failure under that status and not `error` (`error` *is* recoverable, so the misfiling had the sweep rebuilding an agent's whole graph on a timer forever; `mcp_setup.needs_authorization()` matches the typed `McpAuthorizationRequired` fuse through anyio's `ExceptionGroup`, never on wording and never via `_exc_indicates_auth`, which also matches a broken gateway's 401). When consent really is needed, `server._report_mcp_auth_required` puts it on the bell. Decision logic is runtime-free (`check_agent` takes config entries + `get_mcp_summary` and returns a report); `server._apply_mcp_health` performs the reloads with `reset_backoff=False` (a human reload resets it, the sweep's own must not). Surfaces: `GET /api/diagnostics/mcp`, `olano mcp health`, dashboard **Config → MCP connection health**. **The bug this exists to make impossible**: RFC 6749 §5.1 makes `refresh_token` optional on renewal (= keep the previous one) and the MCP SDK persisted the renewal verbatim, so the first successful refresh against Zoho/Salesforce-style providers dropped the refresh token and killed the connection an hour later — `FileTokenStorage.set_tokens` now carries `refresh_token`/`scope` forward. Its sibling: **a 404/405/410 from a token endpoint is not a refused grant** (RFC 6749 §5.2 spells a refusal `400` + `invalid_grant`) — it says the POST never reached one, because discovery came back empty and the SDK guessed `<origin>/token`, or the AS moved an endpoint `_token_endpoint` had cached. Clearing on it destroyed a refresh token nobody rejected; it now keeps the tokens and drops both the in-memory `oauth_metadata` and the cached `token_endpoint`, so the re-init that `return False` triggers rediscovers the real one and renews with no human involved. |
| `olano/a2a/` | **Outbound A2A client** on the official `a2a-sdk` (Agent Card resolution, JSON-RPC/HTTP+JSON transports, interceptor-injected credentials — the SDK's job) plus Olano policy (ours): only names in the calling agent's `agent.json5 → remote_agents` are addressable (no URL parameter, ever); HTTPS + `security/ssrf` at **two** points — the configured base URL and every endpoint the fetched card advertises — with a same-origin pin so a hostile card cannot redirect the credential; `${vault:NAME}` credentials resolved per agent via `mcp_setup._resolve_agent_ref`; bounded timeout/message/reply; every send+reply published as an `agent_message` frame (`kind: "remote"`, `to: "a2a:<name>"`) through `talk_to.publish_activity_event` so it lands in `a2a_activity.jsonl` and the Agent to Agent view. Toolkit `tools/a2a_tools.py` (`a2a_list_agents` / `a2a_discover_agent` / `a2a_send_message` / `a2a_get_task`) is builder-granted when a remote agent is listed (`internal_tools.available_a2a_tool_names`, mirrored by `resolve_effective_tool_names` and `whoami`); `a2a_send_message` sits in the `write_external` HITL category. Fleet knobs: `config.yaml → remote_agents` (`RemoteAgentSettings`; ad-hoc card discovery **off** by default). `a2a` imports lazily (~0.6s). Tests spin a real a2a-sdk server behind `httpx.ASGITransport` — protocol, not mocks. |
| `olano/mcp_server/` + `olano/a2a/server.py` | **External access — the inbound half**: agents with `external_access: {mcp, a2a, description}` (description **compulsory** while either is on; it is what callers see, never the system prompt) become `ask_<agent>` tools at `/api/mcp` and/or A2A Agent Cards + JSON-RPC at `/api/a2a/agents/<name>`. Home switches `config.yaml → external_access` (`mcp.enabled` / `a2a.enabled` both **off**, `require_https` on). Built from the official `mcp` SDK resource-server pieces as one ASGI chain (bearer backend → auth context → RequireAuth 401/403 → stateless session manager with DNS-rebinding 421) and `a2a-sdk` server pieces (`create_jsonrpc_routes` + `DefaultRequestHandler` + an `AgentExecutor` over `AgentRunner`, which must enqueue the initial `Task` in 1.x); tasks live in `a2a/task_store.py` (SQLite, owner-scoped, swept to `external_access.a2a_task_retention_days`) because the SDK's in-memory store never evicts and forgets every id on restart. **Olano is its own OAuth 2.1 authorization server** (`mcp_server/oauth.py`, `/api/oauth`): the SDK's `OAuthAuthorizationServerProvider` seam — DCR, `/authorize` (parks a consent, redirects to the dashboard's `/oauth/consent` page where an **admin** ticks agents), single-use codes, `/token` with PKCE + rotating refresh, Olano's own public-client-friendly `/revoke`; metadata at the RFC 8414 path-insertion location **and** the path-appending fallbacks (proxies forward `/.well-known/*`). Tokens (`tokens.py`, hashed, 0600) carry `kind` manual|oauth, `client_id`, `subject`; client secrets are hashed too (`oauth.py` `HashedSecretClientAuthenticator` — the SDK's authenticator assumes plaintext, which is why `build_routes` assembles the handlers itself instead of `create_auth_routes`; a legacy plaintext file is digested on first load); verifier (`auth.py`) also takes external JWTs (JWKS, audience-bound). Inbound turns run as `source="mcp"|"a2a"`, `is_owner=False`, origin `external` → HITL defers to Approvals; frames `kind: "inbound"` + `protocol: "mcp"|"a2a"` (outbound: `kind: "remote"`). **They are their own kinds, never folded into `peer`**: `api._a2a_kind`/`_a2a_thread_key` keep `inbound:`/`remote:` directional keys and carry `protocol` + the agent-side `thread_id`, the Agent to Agent view has an **External** segment, MCP/A2A badges and a globe avatar for the outside party (`activity/threads.ts:externalParty`, `ui.tsx:Party`), the chat rail badges the `mcp::`/`a2a::` threads EXTERNAL + MCP/A2A (`thread_labels.ORIGIN_EXTERNAL`, channels `mcp`/`a2a` registered in `chat/channels.tsx`), and the agent's External access tab lists **Recent calls** off `GET /api/a2a/threads?kind=external`. Exemptions: `auth.is_external_access_path` (never `/api/mcp/directory`, `/api/mcp/oauth/*`, `/api/a2a/threads|activity`, `/api/oauth/consent*`); `/api/mcp-server/*` + `/api/oauth/consent` admin-only. Tools gated by `tools/_human_gate.admin_human_denial` (admin human present, never peer/scheduled/cognition/mcp/a2a): `olano_set_agent_external_access`, `self_set_external_access` (capability `external_access`), `magic_link_mint_access_token` (flow `access-token`; the raw token rides `reveal` on one response only — `service.act_on_link` never persists it). Dashboard: agent **External access** tab, **Config → External access**, consent page (`views/external/`, `views/oauth/`). CLI: `olano mcp token …`, `olano mcp serve-status`. |
| `olano/core/connect_relay.py` | Box client for the **official-connector** auth relay (`/connect/*` on auth.olano.ai) — a deliberate **sibling of `mcp_relay`, never part of it**: same Ed25519 instance identity + frozen `signed_message` contract, new `connect_register`/`connect_pending`/`connect_refresh` action names (a signature for one flow can never authorize the other; golden vector `tests/fixtures/relay/connect_signing_golden.json`, regenerated from the cloud repo's `gen-relay-golden-vector.py --sync-olano`). The relay performs the code **exchange and every refresh centrally** so the official client secret never reaches a box; refresh is stateless, binding `sha256_hex(refresh_token)` in the state slot. The broker fork lives in `core/connectors/base.py`: `relay_capable()` (standard-POST exchanges only — Shopify/Meta stay BYO), the official floor in `_resolve_client_creds` (**BYO always beats official**), `_relay_pump` (daemon thread shipping the sealed bundle home, finalizing via the same `_finalize_from_payload` as the on-box callback), and a per-record refresh fork on `auth_mode == "relay"` with unchanged stale-while-valid semantics. Relay records carry `client_secret: ""` — that is not a bug to fix. Only token-URL **template** params travel to the relay (`_relay_params`); box-only params (QuickBooks `environment`) would be refused by its allow-list. Reference service: `services/connect_relay/`. |
| `olano/catalog/connectors_registry.py` | The `connectors` catalog: official OAuth **client ids only** (secrets live cloud-side; provider definitions stay in the wheel — the runbook §6 fuller registry is deliberately unbuilt). Read path in-process → disk → bundled-**empty**, and — unlike its `credits_registry` template — **never a network attempt on read**: `official_client()`/`official_ids()` are called from `/api/auth/status` on the event loop and from every connect click. Client ids are charset-guarded on ingest (poisoned-catalog defense; mirror of the cloud route's guard). `official_client(id)` is the single predicate the broker floor and `auth_status`'s `official_available` both ask, so no surface can disagree. `kick_refresh_if_stale()` (called fire-and-forget from `auth_status`) closes the hourly-poll gap on a no-SSH box: a >15-min-stale disk copy triggers one throttled daemon-thread refresh, so opening Connections surfaces a newly enabled official client in seconds; pinned off in `tests/conftest.py`. Dashboard: Config → Cloud catalogs (`/api/catalog/status` + Sync now → `/api/catalog/refresh`); ConnectionsView quiet-reloads on the `catalog_updated` SSE. |
| `olano/cartography/` | Workspace map/index. **The refresh runs OFF the boot path** (`builder._spawn_cartography_refresh`: niced daemon thread, one walk at a time process-wide, deduped per workspace root; `LIONCLAW_SYNC_CARTOGRAPHY=1` runs it inline — pinned in tests/conftest.py). The boot serves the previous run's `workspace_map.md`; an inline walk of an 11 GB workspace once cost 130.9s of a 136.0s boot. `cartography/walker.py` prunes by **marker, not name**: a non-root dir containing `.git` = embedded repo (one "external repository" index entry, never descended), `pyvenv.cfg` = venv whatever its name, `.package-lock.json`/`.modules.yaml` = npm/pnpm tree even renamed, plus cache/store names (`node_modules`, `.pnpm-store`, `.yarn`, mypy/ruff/pytest caches, …) and `.olanoignore` `dir/` patterns at walk time. One walk per refresh: unchanged mtimes reuse cached classifications, deleted files drop out, and the map is generated from the index (no second walk). |
| `olano/core/boot_profile.py` | Per-agent boot timing tree. `profile_boot(agent)` (from `RuntimeServer._boot_agent`) + `phase(label)` / `record(label, secs)` throughout `builder.py` and `_boot_agent_locked`. **Collection is unconditional**, so a slow boot is diagnosable after the fact via `GET /api/diagnostics/boot`; `LIONCLAW_BOOT_PROFILE=1` also logs the tree, and a one-line fleet summary is always logged. `phase()` outside a `profile_boot` is a **no-op** — that is what stops `/model` switches, `delegate_task` and cognition workers (which re-enter the same builder) from clobbering the boot profile. Context propagates through `asyncio.to_thread` (build phases nest correctly) but **not** through a bare `threading.Thread` (the background RAG ingest stays unattributed, by design). `(unattributed)` rows = parent minus children = thread/GIL wait, not work. |
| `olano/security/reply_policy.py` | **`agent.json5 → message_policy` — three caps over one pure seam.** Five surfaces ask it (both channel handlers in `runtime/server.py`, `runtime/api._screen_message_policy`, `platforms/api_server._screen_message_policy`, `runner`'s stream filter) and a disagreement between them is the whole risk, so the module has no runtime and no I/O. Everything is off by default: `resolve_policy()` returns `None` for an untouched agent, and each call site costs one `getattr`. Enforced at **external ingress only** — the same boundary as the rate limiter, so a capped support desk still writes long reports on a timer — and never on slash commands (`is_control_message`), or a broad pattern would lock an operator out of `/new`. Patterns are checked **before** the size cap: a spam blast that is also over-long must drop silently, not get a "shorten your message" notice that confirms a live bot. **The marker**: a rule decision has to travel from the model back to the runtime and its own text is the only reliable channel, so the prompt block asks for exactly `[[no_reply]]`. The marker counts at the reply's **opening or on its own line, never mid-sentence** (`_MARKER_LINE`): an agent discussing the marker, or a sender pasting it, cannot silence a turn that was answering — but a model that prefaces its decline ("Let me check that.\n\n[[no_reply]]") is still declining, and that preface shape is exactly the leak Hermes ([#110782](https://github.com/NousResearch/hermes-agent/issues/110782)) and OpenClaw ([#8347](https://github.com/openclaw/openclaw/issues/8347)) shipped verbatim into customers' chats. `SilenceFilter`, installed in `astream_events`'s `_take_text` (the single text chokepoint), **re-arms at every line start**: it holds at most `len(SILENCE_MARKER)` chars plus that line's leading whitespace while deciding, releases the moment the line cannot be the marker, and passes text through until the next newline — one `startswith` on a ≤12-char probe per line, so a code block costs nothing a stream can feel. It is flushed twice: on the last yielding path (a reply shorter than the marker, `"Hi"`, would end still held) and in the `finally` for record-only; a turn cut off *inside* the marker counts as the decline it was becoming, whitespace alone does not. A preamble that streamed before the decision is kept (the console shows it, then the note); on a messenger the handler drops the whole turn. **Patterns run off the event loop** (`ascreen_inbound` → `asyncio.to_thread`, only when patterns exist): `re` has no timeout and `^(a+)+$` takes 10 s on a 29-char input, so an operator's slip plus an attacker's message used to freeze every agent, channel and the dashboard together — now it costs one thread. The scan window is `PATTERN_SCAN_CHARS` (20k); the size cap, checked after, still sees the whole message. Two traps this is shaped around. **`render_events` would answer a silenced turn** — in `normal` verbosity a turn with no text but some tool calls renders `(done — N tool call(s): …)`, so both handlers ask `declined_reply(collected, policy)` *before* calling it (one helper, keyed on the runner's `message_policy` event; the pin test counts the calls and asserts the order in each handler — there is no `RuntimeServer` harness, so the decision lives where it can be tested). The block also has to be listed by name in **`_build_minimal`** (minimal prompt mode rebuilds from a short list and drops everything L0 generates) and in **`stable_sections()["policies"]`** (what the prompt-refresh sweep diffs — without it a dashboard edit to `ignore_rules` waits for a restart while the size cap and patterns, read per message, apply at once). And **`_continue_truncated_response` would defeat the output cap and multiply the bill** — it re-invokes the whole graph on `finish_reason: "length"` up to `truncation_retry_limit` times, which under an explicit ceiling is the *expected* end of a capped reply; it returns `[]` when `max_output_tokens` is set, without which the feature would have raised cost instead of lowering it. A bad regex is **rejected at save time** (so the dashboard shows it next to the field) and **skipped at runtime** (ingress must never fail a message over an unbalanced paren). `models/output_limit.py` is the provider mapping — sibling of `gate_reasoning_kwargs`, applied *above* every branch in `build_model` so the early-returning `olano:*` tiers get it: `max_tokens`, except `max_output_tokens` (google) and `num_predict` (ollama, which has no `max_tokens` at all and would accept-then-ignore the default spelling). **Never forwarded to subagent models** — their output is working material the parent reads, not the reply the cap is about. |
| `olano/dashboard_2.0/src/core/navGuard.ts` + `core/unsavedChanges.ts` | **A form page can stop the shell from navigating away with unsaved work.** The app mounts a declarative `<BrowserRouter>` (`app.tsx`), and react-router's `useBlocker`/`usePrompt` only work under a data router (`createBrowserRouter`) — they throw otherwise — so the guard is a pure module-level registry the shell consults at its two exits: a **capture-phase** `onClickCapture` on the Layout root over every internal `<a href>` (sidebar, account menu, links inside a page; runs before `<Link>`'s own handler pushes history), and the command palette's `go(to)`. `isGuardedLinkClick` is the rule for which clicks count — plain left-click, same origin, no `target`/`download`, no modifier (those open a new tab and leave nothing) — and is node-tested without a DOM. `useUnsavedChanges({dirty, onLeave, onIdle, editSignal})` is the page-side contract: registers the guard while dirty, arms `beforeunload` (the browser's own prompt for close/refresh — Playwright only surfaces that dialog on `page.close(run_before_unload=True)`), and fires **one** idle nudge per dirty episode, timer restarted by every edit. **The browser Back button is not intercepted** — that needs the history-level blocking only a data router has; the user guide says so. A page's "Save and leave" must await a `save()` that **returns** its result (ConfigView's does) — a toast is not something the dialog can see. First (only) user: `views/config/ConfigView.tsx`, whose Save/Discard also moved into the `.topbar` (already `position: sticky` app-wide) with an `Unsaved changes` pill, because on a 3000-line settings page the header-row button scrolled away. The agent page's older `guardExit` wraps only its own Back/Chat buttons and is *not* on this registry — the sidebar bypasses it; folding it in is a follow-up. |
| `olano/core/tool_failures.py` + `olano/security/shell_output.py` | **A failing tool call is handed back to the model every time; the breaker only stops an unchanged repeat.** The runtime never retries a tool on its own: a failed result (`status="error"`, or a `[blocked]` / `Error:` / error-boundary / `[connector-auth]` prefix, one definition in `is_failed_tool_result`) goes back into the graph as a normal `ToolMessage`, and `runner.astream_events`'s circuit breaker (`tool_error_retry_limit`, default 3) ends the turn only when the *identical* call (`tool_call_signature`: name + the registry's serialized args) has failed that many model steps. Three things shape the feedback. **A successful `write_file` / `edit_file` clears every count** (`WRITE_TOOL_NAMES`): an agent that fixes a file between two red runs of the same test command is in a new situation, and the breaker used to cut that cycle off on the third run. **The warning is written on the failing result the model reads**, not on the dashboard stream: the runner can only count after the fact, so it binds a `TurnToolFailures` ledger for the turn (`TURN_TOOL_FAILURES`) and `deepagents_middleware._note_turn_failure` appends `[repeat-failure] … one more identical failing call ends the turn` once a signature has failed `limit - 1` times (the middleware counts results, the runner counts steps, so on parallel identical calls the notice can come a step early; the runner's count decides, and `_repeated_failure_response` strips the notice from the stop message). **A failing command's inline preview is chosen for diagnosis, not position**: the full stdout/stderr is always written to `<workspace>/.olano/artifacts/shell/<date>/<time>/*.log` when large and the result names the path, but the old head-8/tail-20 cut dropped a 41-line unittest report's only `AttributeError` into its `[... 13 lines omitted ...]` gap while a 450-char dots line ate the 1600-char budget; `_diagnostic_preview` keeps every traceback/error/frame line (plus the source line under a Python frame), clips lines at 240 chars, gets a 4000-char budget and drops the middle first when over it, and the hint says to read the log before re-running. `tests/test_tool_failure_feedback.py` pins all three, including one real graph where the model's third prompt holds the notice. **The summariser must not cost the agent calls either** (one managed box spent 23 calls on a two-field change, about nine of them on this): output up to `INLINE_MAX_CHARS`/`INLINE_MAX_LINES` (8000 / 200; they were 1200 / 24, which sent a 31-line `--help` to a log and cut its subcommand list) is returned verbatim; the `Full log:` path is the **host** path, never the `/workspace/...` alias (an agent "corrected" the alias into a host path that did not exist and had the read refused; same one-path-namespace rule as the sandbox mounts); "read the log" is said only when a preview lost something (`_shell_preview` reports whether a stream is shown whole, and the overall cap counts as a loss), otherwise `COMPLETE_HINT` says the log is only a copy; and a lossy preview of a search (`is_search_command`: `rg`/`grep`/`ag`/`ack`/`git grep`, behind prefixes, paths and pipes) adds `SEARCH_HINT`, pointing at the `grep` tool's whole lines before an `edit_file` copies an `old_string` from a line clipped at 240 chars. `tests/test_shell_output_inline.py` pins all four on the live output shapes. |
| `olano/observability/` | **Opt-in turn tracing to an operator's Langfuse project, off the import path when off.** `config.yaml → observability.langfuse` (off by default) with the per-agent `agent.json5 → observability.langfuse` override (three-state, agent wins), resolved only by `policy.effective_trace_policy` (never read `enabled`); keys are reserved vault rows (`OLANO_LANGFUSE_*`, written only by the admin `/api/observability` routes, stripped from shells) with the `LANGFUSE_*` env as fallback, and keys alone never enable it. `runner.astream_events` opens one non-current root span per turn (`tracing.begin_run`, deterministic id from `ids.turn_seed`) and `_run_config` adds the LangChain handler to every graph run; the contextvar it sets is how detached in-graph calls (`vision._invoke_vision`, `cognition/worker`) re-attach via `nested_config` / `begin_background_run` without rejoining the stream. **All masking happens in `exporter.MaskingSpanExporter`, per trace id**, because the SDK's `mask_otel_spans` cannot reach a span's status description (a failing tool's error text) and agents with different capture modes share one client; it fails closed (a masking error drops the batch). `metadata` capture withholds all content; both modes replace every vault/env secret value and credential shape. The SDK keeps one resource manager per public key process-wide, so a changed secret goes through `_drop_sdk_instance`. **Its media manager would upload every embedded image to Langfuse**, on span creation and again at export, before any mask: `_install_media_guard` overrides `_find_and_process_media` on our client's instance (strip media, never upload; in `metadata` capture withhold input/output before the SDK serializes the whole prompt), and in `metadata` capture the handler runs `run_inline` (a thread-pool hop per callback was most of the cost; full capture keeps the hop so serializing a long prompt never holds the loop). Measured on a fake tool-calling turn: +10 ms on, 0 off. Only `tracing.py` imports `langfuse`, inside functions: `tests/test_observability_turn.py::test_tracing_off_never_imports_langfuse` pins it. Changing an agent's block from an agent tool needs an admin human (`olano_admin._observability_denial`); `olano_update_home_config` cannot write the home block at all. **Dashboard side:** Config → Observability (`views/observability/ObservabilityConfigSection.tsx`, switches on the page Save, keys/test/status immediate), the agent's Overview card (`ObservabilityCard.tsx`; `observability` is in `_MANAGED_AGENT_FIELDS` so Advanced shows no raw editor), and admin-only "Langfuse" links built from `GET /api/observability/langfuse/links?agent=` (`links.ts`, pure builders in `linkUrls.ts`): on a reply (`trace_id` on the assistant JSONL row and on the chat `done` frame via `runner.last_trace_id`) and on an Insights drill-down thread (its scoped thread id IS the Langfuse session id). An agent with its own keys links to its own project (`OLANO_LANGFUSE_PROJECT_ID` override, stored by Test connection). Deleting a thread deletes its traces (`observability/deletion.py`, ids read from the transcript before it goes, background). **Reply feedback** (`core/feedback.py`) works with Langfuse off: thumbs under a reply post to `POST /api/chat/feedback`, which keys the vote on the `turn_id` the runner stamps on assistant rows (`runner._TURN_ID`) and takes the trace id from the transcript, never the client; votes live in `<thread>.feedback.ndjson` (**never `.jsonl`**: every transcript reader globs `*.jsonl` in the sessions dir), are read back per caller on `GET …/threads/{id}`, counted by `GET /api/analytics/feedback` (Insights), deleted with the thread, and sent as a `user_feedback` score under a salted per-(trace, person) id only when the turn was traced and tracing is still on (`observability/feedback.py`; comment only in full capture, masked first, because scores bypass the span exporter). Live check: `OLANO_LANGFUSE_LIVE=1 uv run pytest tests/integration/test_langfuse_live.py` with `LANGFUSE_*` keys set (conftest strips them from every other test). |
| `olano/core/actionable_errors.py` | Structured error classification — `classify_exception()` → `ActionableError(code, message, remediation)`; `to_error_frame()` (dashboard SSE) + `channel_text()` (chat channels). `runner._classify_error` delegates here. Auth-expired → reconnect, invalid key → set-key, billing/rate/context/timeout. |
| `olano/platforms/progress.py` | **Pure** live-progress rendering: folds `astream_events` tuples into a `ProgressState` (the `write_todos` plan as a checklist + tool calls) and renders it per verbosity + `MarkupDialect`. `describe_tool()` matches *normalized* name fragments (MCP/namespace prefixes stripped), so an unknown tool still renders a useful line. `normal` = one line per step (icon, verb, single most salient input); `verbose` = all inputs + result excerpts; `quiet` = nothing. |
| `olano/platforms/progress_reporter.py` | Delivery for the above. Pushes run on a **background pump**, never inline in the agent's stream — a flood-wait must cost a stale line, not a stalled agent. Coalesces to one push per interval (2s `edit` / 8s `append`), skips unchanged renders, retires after 3 failures. Hand-off at turn end (every verbosity): the view is **deleted** and the answer arrives as a new message — the openclaw-style vanish; `extra.progress_keep_log` / `LIONCLAW_PROGRESS_KEEP_LOG` keeps the settled log instead and **releases** it so the adapter's orphan sweep doesn't delete it. Mode from `PROGRESS_MODE` on the adapter, overridable via `LIONCLAW_PROGRESS_UPDATES` / `extra.progress_updates`; `on` means "the adapter's default", never forcing progress onto an opted-out surface. |
| `olano/cli/commands.py` | Slash command dispatcher (`/model`, `/new`, `/memory`, etc.) for the messaging platforms, reached through `platforms/inbound.maybe_handle_command`. It lives under `cli/` for history only: the interactive terminal chat (`olano chat`, `cli/tui.py`) was removed, and `olano chat` is now a hidden stub that runs `-n`/`-m`/piped input one-shot and otherwise points at the dashboard. |
| `olano/config/agent_config.py` | `AgentConfig` Pydantic model — source of truth for agent.json5 schema |
| `olano/config/workspace.py` | Workspace path resolution (env var → `./workspace/` → `~/.olano/workspace/`) |
| `olano/memory/markdown_memory.py` | MEMORY.md + `memories/YYYY-MM-DD.md` daily logs + 6 agent tools |
| `olano/memory/self_learning.py` | Background asyncio loop: distills JSONL sessions → daily log + MEMORY.md; weekly distillation. **The distiller records facts, not work** — `FACT_DISTILL_PLAYBOOK` skips the transient by design, and it shares one daily deep-run cap with every Cortex phase (`orchestrator.deep_gate`), so on a busy day it is skipped and even when it runs it sees only `turns[-40:]`. The record of *work* is `memory/activity_log.py:ActivityLogger`, called first in `_run_cycle` before any gate: no model call, folds the agent's own transcripts + the workspace cognition audit into one bounded `Activity:` block per UTC day (scheduled runs, heartbeat findings, peer exchanges, `cortex_*` outcomes — never human chat), persisted watermark under `.olano/state/self_learning/`. Cortex workers write **no** JSONL row (`run_worker` runs the raw graph), so the audit log is the only source for them — do not "fix" that by giving workers a transcript: the distiller would then distil its own distillation prompts. |
| `olano/scheduler/cron.py` | APScheduler + HEARTBEAT.md polling (every 5 min, state in `memories/heartbeat-state.json`) |
| `olano/scheduler/clock.py` + `core/clock_middleware.py` | **An autonomous run knows what day it is, and a late firing runs late instead of never.** The system prompt carried no date and the scheduled-task preamble no fire time, so an agent with a "weekdays only" brief inferred Saturday from its own files on a Monday (2026-11-02, two managed boxes). `clock.autonomous_preamble` opens every DB task, `agent.json5` schedule entry, heartbeat and customer-bound turn with the weekday, date and time in the job's own timezone (UTC beside it), and `ClockMiddleware` appends `clock.date_section` to every model request's system message at **day** granularity (it sits at the end of a prefix-cached prompt; a time of day would break that cache every minute; `LIONCLAW_CLOCK_STAMP=0` removes it, `LIONCLAW_CLOCK_TIMEZONE` names a second zone). The scheduler half: DB tasks and config entries are added with `misfire_grace_time` = `config.yaml → scheduler.misfire_grace_minutes` (360; the heartbeat, issue polls and Cortex phases keep the 300 s job default), so APScheduler runs a firing late inside the window and the preamble says how late (`clock.latest_due_fire` off the trigger; a dashboard Run now passes `manual=True` and is never "late"). `_load_db_tasks` passes `catch_up=True` to `sync_db_task`, which asks `clock.missed_fire` (the trigger's newest fire inside the grace with no `last_run` since and not before `created_at`) and adds the job with `next_run_time=now`; a dashboard save never catches up. A boot-time load that cannot read `scheduler.db` used to log at DEBUG once and leave every saved task unregistered until the next restart; it now warns, retries `DB_LOAD_RETRIES` times and raises `scheduler_db_unreadable`. Skipped (`_record_skipped_run`) and failed runs raise one `scheduled_run` notification per job (`dedupe_key` `scheduled_run:<id>`, action to `/scheduler?task=<id>`), resolved by the job's next completed run. **The third defect was the real one on a managed box**: scheduled turns have no wall clock, three of one agent's campaign runs had been going for 5 to 15 hours (84 model calls in one) when the 0.10.13 restart ended them, and each held its job's `max_instances=1` slot so the job's next firing was dropped as "previous run still executing"; `_bounded` wraps every scheduled turn (DB task, customer turn, config entry, heartbeat) in `asyncio.wait_for` under `scheduler.max_run_minutes` (180, `0` = unlimited) and raises `ScheduledRunTimeout`, which the callers record and notify like any failure. The Scheduler tab's Next column read a `tasks.next_run` cell nothing ever writes, so every saved task showed a dash; `routes/scheduler.py` now fills it from `OlanoScheduler.next_run_for_task` (plus `live`), so a dash on an active task means "no job registered". `tests/test_scheduler_clock.py` pins all of it. |
| `olano/scheduler/clock.py` (weekdays) + `tools/scheduler_tools.py` | **Schedules are standard cron: day-of-week 0 or 7 is Sunday, `1-5` is Monday to Friday.** APScheduler counts the week from Monday = 0 and the field used to reach it as written, so six campaign tasks an agent created as `* * 1-5` ran Tuesday to Saturday and never on a Monday (2026-11-23, one managed box), and the Cortex presets written `* * 0` for Sunday ran on Mondays. Models, people and the guide all write standard cron, so that is the contract, translated in exactly one place: `clock.standard_weekdays(field)` turns the field into weekday names (which APScheduler reads the way everyone does) and **every** `CronTrigger` built from a cron string or a `day_of_week` field passes through it (DB tasks, `agent.json5` schedule entries, Cortex cadences, the heartbeat's `when:` matcher, the customer scheduler's rate check). A new trigger site takes the same call; a bare `day_of_week=<user text>` brings the off-by-one back. Migration `0030_standard_cron_weekdays` rewrote every stored numeric field (scheduler DB, `agent.json5` schedule entries and Cortex `*_cron` overrides, `HEARTBEAT.md` `when:` lines) into the **names of the days it was already firing on**, so no existing task moved; a row cannot say which convention its author meant (the dashboard and the tools stamp the same `created_by`), so one written as standard cron keeps running a day late but now reads `tue,wed,thu,fri,sat` and is one edit from right. The dashboard's builder writes names (`recurrence.ts`), and it and the calendar (`calendar/cron.ts`) read standard numbers and names. Every agent-facing readout names the days (`weekday_note`: `Runs on: Mon, ...` on `scheduler_create` / `scheduler_update` / `scheduler_get` / `scheduler_list` / `cortex_schedule`), and `Next run` comes from the live job (`next_run_for_task`, else the task's own trigger), because the `tasks.next_run` column is never written and the tools printed "unscheduled" for every task. `tests/test_scheduler_weekdays.py` pins the numbering at each trigger site and that a migrated field fires on the same days as before. |
| `olano/runtime/disk_monitor.py` | Disk monitor + auto-cleanup engine — threshold tick (`disk_monitor_tick`), fixed `ACTION_REGISTRY` allow-list, every action on by default (`olano_caches` — renamed from `lionclaw_caches`, legacy name normalized via `DISK_CLEANUP_ACTION_ALIASES` — /`revisions_gc`/`olano_stale_images`/`docker_image_prune`/`npm_cache`/`journald_vacuum` safe; `docker_prune` keeps its aggressive badge and deselection is the opt-out; docker actions gate on `docker_daemon_reachable()` — socket/`DOCKER_HOST` — **not** on being in a container, since the all-in-one mounts the socket), state in `~/.olano/run/disk-monitor-state.json`. Driven by `server._disk_monitor_loop`; settings block `disk_monitor:` in `config/system_settings.py` (re-read each tick — applies live); surfaces: `/api/diagnostics/disk`, `olano disk`, dashboard Overview DiskCard + Config section. The tick also schedules the **daily directory-size scan** (`runtime/disk_scan.py`: throttled+niced one-walk of `~/.olano`, depth-2 buckets + depth-2 below each `agents/<name>`, snapshot `~/.olano/run/disk-scan.json`, `disk_scan` SSE; feeds DiskCard "Largest directories", `/api/files` `scan_bytes`, `olano disk --scan`) and `deployment/disk_reporter.py` posts a daily `metrics.disk` summary (fs totals + scan top-N + `docker system df` + the breakdown below) to the cloud `POST /api/v1/health` |
| `olano/runtime/disk_breakdown.py` | **Whole-disk attribution — one level above `disk_scan`.** The card used to show *61% used (14 GB)* next to a "largest directories" list totalling *759 MB*, and nothing on the box could name the other 13 GB: the runtime is containerised, so `/var/lib/docker`, `/swapfile` and `/var/log/journal` are outside its mount namespace. Built from the three things it CAN see — `docker system df` over the mounted socket (images/containers/volumes/build cache + reclaimable; `collect_docker_df`/`parse_docker_size` live here now and `disk_reporter` re-exports them), the `disk_scan` snapshot, and file-backed swap from `/proc/swaps` — plus a **labelled residual** (`System & other host files` = used − attributed) so the gap has a name instead of reading as a bug. **Never compare `st_dev` to decide "same filesystem"**: in the container `/` is overlayfs and the home is a bind mount, so their device numbers differ while the bytes land on one disk — `_same_volume()` compares `statvfs` totals. `docker system df` sizes every local volume, so `cached_breakdown()` memoises for 300s (`/api/diagnostics/disk` is polled every 5s); `invalidate_cache()` fires on "Scan now" and at the end of `run_cleanup()`. Every category degrades to `bytes: null` + a reason rather than failing the report, and a negative residual (a category on another disk) clamps to 0 with a warning. |
| `olano/runtime/avatar_media.py` | **Derived avatar renditions + the media cache contract.** Two independent defects, multiplying each other. The generators ask for `1024x1024` and write the model's bytes verbatim (measured across 15 captured generations: **median 888 KB, max 1.5 MB**), and the dashboard draws that at 24–44 px on cards/rails/chat heads, 88 px at its largest (`BotProfilePanel`). And *every render re-downloaded it*: the endpoint sent `Cache-Control: no-cache`, and Starlette's `FileResponse` emits an `ETag` then **ignores `If-None-Match`** — a revalidation came back `200` with the whole body. Eight agents = ~7.9 MB on every mount of every view holding the roster. Now: one `avatar-256.webp` derived beside the source (median **7.0 KB**, max 8.8 — 127×), and `?v=<stamp>` on every media URL. Measured end to end, a 8-agent roster goes **7.89 MB → 53.6 KB** first load, **→ 0 bytes** on revisit. **One size, not a `srcset` ladder** — 256 clears the 88 px header at 2.9× DPR, so nothing can out-resolve it. **The `?v=` asymmetry is a safety property, not an inconsistency**: a stamped URL is content-addressed so it earns `max-age=31536000, immutable`; a *bare* one is stable, so pinning it would strand an old bundle on a stale avatar with nothing able to bust it — those get `must-revalidate` + a real `ETag` and a genuine `304`. `private`, never `public` (`/api/agents/*` is behind `auth.access_gate`). The stamp is `(mtime_ns, size)`, **never the bytes** — `_agent_avatar_url` runs once per agent inside the roster loop, and hashing 900 KB per agent per request would cost more than the download it saves. **Never persist a stamped URL into `agent.json5`** (`_agent_sprites_urls(..., stamped=False)` for the config write): every reader re-derives from disk, so a stored stamp only bakes in something that goes stale. Derivation is lazy (every existing avatar predates this), atomic (write-then-rename — two requests can race), and never raises: an undecodable source serves as-is and is memoed as underivable. The sprite endpoint takes the caching half only — frames are **never resized**, their foot baseline is pinned to an exact pixel row the renderer relies on. This also retired three hand-rolled client-side cache-busters (`AvatarEditor`, `BotProfilePanel`, `PlaygroundView.bustSprites`); the server stamp does it correctly, and a `?t=Date.now()` on top defeats the caching outright. |
| `olano/mascots.py` | **The face of an agent nobody gave a picture.** A shape (`star`, `circle`, `square`, `triangle`, `flower`, `spark`; the last two traced from the brand mascots) and a color, drawn as SVG by `render_svg` and served at `/api/mascots/<shape>?color=<hex>&v=<RENDER_VERSION>`, an address that carries the whole picture, so it is cached for good: bump `RENDER_VERSION` when a drawing changes. `routes/avatar._agent_face_url` is the one precedence (own image, external `avatar_url`, mascot, `None` = emoji) and its answer travels as the roster's `avatar_url`, which is why the phone app and older clients show mascots with no code of their own. Every drawing stays inside the circle inscribed in its box, because most surfaces crop faces round. Creation writes a random look (the create route, `admin.create_agent`, `installer._guarded_agent_config_write`, which keeps the old one on a reinstall); an agent without the block gets a stable one from its name, so nothing was migrated. The pickers are `views/agents/MascotPicker.tsx` in both dashboard shells and `mobile/src/screens/agents/MascotSection.tsx` in the phone app (which reads the current look off the address, `mobile/src/agents/mascot.ts`), all saving through `PUT /api/agents/{name}/mascot`. |
| `olano/skills/loader.py` | `discover_skills()` — SKILL.md files **must** have YAML frontmatter (`---\nname: ...\n---`). Also `skill_name_violation()`, a mirror of deepagents' `_validate_skill_name` (the Agent Skills rule that `name` equal its folder), surfaced as `spec_error` on every discovered skill and pinned to upstream by `tests/test_skill_name_spec.py`. **Reported, never enforced** — deepagents warns and loads anyway, so dropping the skill would cost a working skill over a naming rule. `admin/skills.install_skill` normalizes the frontmatter to the destination slug (it was the one code path that could mint a mismatch); `admin/skills.repair_skill_names` fixes existing ones by renaming the **folder** to the name, never the reverse — the name is the identity in the prompt, `delegate_task` and shadow dedupe, the folder is re-resolved each boot. |
| `olano/models.py` | `PROVIDERS` dict + `build_model()` + `list_ollama_models()` |
| `olano/catalog/agents_registry.py` | The agent archetype pack as a **synced cloud catalog** (`GET {CLOUD}/api/v1/agents`), replacing the one-shot `git clone` of olano-agents that ran at provisioning time, best-effort, with no retry anywhere — one blip and the box was stuck on the in-package templates forever with nothing reporting it. **Materializes to disk** (`<home>/catalog/archetypes/<slug>.json5`) rather than serving from memory: the whole archetype layer is defined over files in a search dir, so writing files means `find_archetype_path` / `build_archetype_catalog` / `install_archetype` / `from_archetype` resolution all work unchanged. Filename is the **slug** (original filename stem) because that is what `from_archetype:` resolves against. A failed fetch or an empty payload leaves the existing copy alone. Refresh owned by `CatalogSyncService` (`_HANDLERS["agents"]`); status at `/api/catalog/status` → `catalogs.agents`. |
| `olano/catalog/skills_registry.py` | The common skills pack (private `olano-ai/skills`) as a **token-gated cloud catalog** (`GET {CLOUD}/api/v1/skills?include=files`, sent with the deployment token). `olano skills update` and `olano archetypes update` both defaulted to `git clone` of a private repo, and a managed box holds no GitHub credential — so they failed on **every** managed box, non-fatally and therefore silently. Now: explicit `--url` / `LIONCLAW_*_REPO_URL` ⇒ git; managed box ⇒ the cloud catalog, **never a bare clone**; unmanaged ⇒ the default clone (works wherever a credential exists). Materializes file-by-file (utf8 / base64, slug + relative-path validation mirroring the cloud's ingest guard) into the **same directory the clone used** (`<home>/skill-packs/olano-skills/skills/`), so the existing overlay into `<home>/skills/` and its `.olano-skillpack` sentinel are untouched; per-skill `contentHash` recorded in the store payload so an unchanged skill is never rewritten; an empty catalog is refused. Seeded cloud-side by `seed-skill-registry.mjs` from the `sync-packs` workflow — the only place a GitHub credential is needed. `_HANDLERS["skills"]`; status at `/api/catalog/status` → `catalogs.skills` (`token: false` = unmanaged) and `olano catalog status`. |
| `olano/catalog/` | Cloud catalog sync — providers/models (capabilities, context windows, pricing) + the MCP directory, fetched from cloud.olano.ai. Read path is **in-process → disk (`<home>/catalog/`) → generated bundled snapshot** (never a network wait on browse); `CatalogSyncService` polls the ~200-byte `GET /api/v1/catalog/manifest` (jittered, `catalog_sync:` settings block) and re-fetches only catalogs whose revision moved, then emits a `catalog_updated` SSE. Consumers resolve catalog-first: `/api/catalog/providers` `model_meta`, threadcost pricing, `context_report.model_context_window`. Regenerate `catalog/bundled.py` with `scripts/gen_bundled_catalog.py`. The MCP directory's offline baseline is separate and has **one source of truth**, `olano/core/bundled_mcp.json` (`scripts/gen_bundled_mcp.py`): the dashboard's own fallback lists are generated from it into `mcpBundled.generated.ts` because its Vite root and Docker build context are both `olano/dashboard_2.0/` and cannot reach `olano/core/`, so `--check` (run by `tests/test_bundled_mcp_snapshot.py`) is what keeps the two files from drifting — they previously disagreed on the id of the same server. `--sync-ts` re-emits with no network. Surfaces: `olano catalog status\|refresh`, `GET /api/catalog/status`, `POST /api/catalog/refresh`. **`GET /api/catalog/providers` is expensive** — the full payload costs ~10s on a cold process because `models/reasoning.py:_probe()` imports a langchain package and instantiates a chat class *per model* (~83 of them), plus `ollama list` (5s timeout). It runs in `asyncio.to_thread`; callers needing only the provider list + key/auth state pass **`?fields=basic`** (~8ms, no `models`/`model_meta`). Don't add per-model work to the basic path. The runtime pre-pays the reasoning probes in `server._warm_catalog_caches` (boot warm thread), so the first full request after a restart is ~0.1s — the ~10s figure applies only to a process that never ran the warm thread. |
| `olano/config/json5_fast.py` | **The** JSON5 entry point — `agent.json5`, archetype templates, ToolkitAgent defs, orchestration subagents all route here. A string-literal-aware character walk strips comments + trailing commas, then stdlib `json` (C) parses: the 202-file `olano-agents` archetype pack goes from ~24s (pure-Python `json5`, ~84ms/file) to ~0.28s. `json5` stays as the fallback for exotic grammar (unquoted keys, single quotes), so nothing that parsed before stops parsing. **Never a regex** — `re.sub(r"//.*$")` truncates any value containing `//` (every URL in a config) and `re.sub(r",\s*([}\]])")` eats commas inside strings; both were live in this repo, in four separate copies of the parser. Don't add a fifth. |
| `olano/archetypes/catalog_index.py` | Compiled Team/Expert catalog behind `GET /api/archetypes`. Read path **in-process → `<home>/catalog/archetypes.json` → rebuild**, persisted via `catalog/store.py`, so a process that missed the boot warmer still answers in ~10ms. Freshness is a **fingerprint** — (path, mtime, size) over every discovered archetype file — not a TTL, so an added/edited/deleted archetype invalidates it with no cache-busting; the walk is throttled 30s and `invalidate()` covers every in-process write (`archetypes update` calls it). `installer.discover_archetype_files()` is the one definition of "what is an archetype file": one `os.walk`, dot-dirs pruned (the pack is a **git clone** under `<home>/archetypes/`), duplicate stems resolved by (search-dir, depth, path) to match `find_archetype_path` exactly, `.json5`/`.yaml` only. Status via `/api/catalog/status` → `catalogs.archetypes` (counts + `pack_installed`) — that is how "only 5 experts instead of 187" is diagnosable without SSH. **Precedence: operator `archetype_dirs` → `<home>/catalog/archetypes/` (the synced cloud pack) → `<home>/archetypes/` (a git clone) → in-package templates.** Bundled used to win, silently shadowing the pack's canonical archetype with a stale copy; the synced copy outranks the clone because a one-shot clone goes stale and the sync cannot. An archetype whose `from_archetype` refs don't resolve is **skipped with a warning, never listed** — `AgentConfig` raises on a dangling ref, so listing one offers an install that then can't boot (exactly how `lionDev`/`lionFinance`/`lionMarketing` shipped broken in-package; they now live only in the pack). |
| `olano/dashboard_2.0/src/core/catalogResource.ts` | One store for every dashboard catalog, replacing three hand-rolled module singletons. **A failed fetch is never cached as data** — the old loaders did `.catch(() => ({}))` and wrote the empty result into the cache permanently, so one 401/429/timeout left every picker reading "Nothing available." until a page reload. Here an error keeps the last good value, exposes `status: "loading" \| "ready" \| "error"` so the UI can tell in-flight from genuinely-empty, retries with bounded backoff, single-flights per key, and drops on `catalog_updated` SSE. `useIdlePrefetch` warms catalogs from the app shell (mirrors `useRouteChunkPrefetch`'s Save-Data/2g guards). |
| `olano/issues/` | Issue tracker connecting **principals** — agents `ai-<name>`, dashboard humans `human-<user slug>` (`principals.py`; hyphen prefix because GitHub/Gitea usernames permit it, so Phase-2 user mapping is identity; bare names resolve when unique, shared names error with both forms, `system` reserved). `issues.db` (head table incl. `type` + append-only `issue_events` audit log), seven `issue_*` tools, `olano issues` CLI. Actor is **never** a parameter: tools bind `current_agent` → `ai-*`, dashboard binds `auth.current_user()` → `human-*`, CLI defaults `human-owner` (`--as` overrides). Delivery is per-kind: agents via a **dedicated per-agent issue poll** (`cron.py:_add_issues_job` — independent of the heartbeat, which is off for many agents; watermarks in the store's `issue_watermarks` table; `issues:` settings block + `agent.json5 → issues:` override, `auto_process: false` = manual mode where issues wait for a human prompt or scheduled job), humans via a dashboard notification (`delivery.py`). Search is **hybrid**: FTS5 over title/body/comments (BM25, per-write reindex, LIKE fallback) + a semantic sidecar (`semantic.py`: fastembed vectors as BLOBs in `issue_embeddings`, brute-force numpy cosine — deliberately no sqlite-vec/Chroma at this scale) fused with RRF; embedding runs off the write path (`notify_index`, `LIONCLAW_SYNC_ISSUE_EMBED=1` inline for tests) and `issue_create` refuses probable duplicates of OPEN issues (`allow_duplicate=true` overrides). Dashboard seam `/api/issues*` (+ `/api/issues/similar`) + `issue_updated` SSE; tool surface is the stable Phase-2 backend-swap contract (section 6 of the issue-tracking design record, `plans/ISSUE_AND_REVISION_TRACKING_PROPOSAL.md` in the internal engineering notes). |
| `olano/revisions/` | Automatic home revision history: an **allowlist** (never a denylist; new files are ignored until deliberately added): the home YAML files, every `agents/*/agent.json5`, and files of an allowed **type** (`engine.TEXT_EXTENSIONS` + `BINARY_EXTENSIONS`: markdown, documents, data, scripts and source, images, audio, video) inside `workspace/`, `agents/*/workspace/` and `skills/`. `engine.is_tracked_path` is the one name-level definition (hidden segments, the cartography walker's `SKIP_DIR_NAMES`, credential-named config files excluded); the walk also prunes embedded repos and install trees by marker. Committed to a **bare** repo `<home>/revisions.git` **without copying**: each file is `hash-object -w`'d by name (git never walks the live home), the tree is built in the repo index (`read-tree --empty` + `update-index --index-info`, so `index.lock` semantics hold), and a stat cache (`revisions.git/olano-stat-cache.json`) skips unchanged files (90 MB video + 2000 notes: 7.6 s first snapshot, 0.1 s after). Executable bits are kept. A file is **held back** (its HEAD version carried forward, never recorded as deleted, listed by `held_back()`) when over `max_file_kb` (default 50 MiB, under GitHub's per-file warning; ceiling 100 MiB, its hard limit), when a text file or redacted `agent.json5` matches `contains_secret` (narrow credential shapes; GitHub push protection would reject it anyway), or when an `agent.json5` is unparseable. `agent.json5` `env` values redact to `__vault__`; symlinks never followed. Debounced single-writer worker (`worker.py`) runs **only in the runtime server**; commits are authored per acting agent via `runner._notify_revisions()` turn-end pings. Settings block `revisions:`; reads via `/api/revisions*` (`routes/revisions.py`: log, file, `commit` = per-file status + line counts against the first parent, `diff` = plain `git diff` text the dashboard renders with react-diff-view); `revisions_gc` disk action. **GitHub sync** (`remote.py`, settings `revisions.remote`, admin-only `/api/revisions/remote*`) is the one path that writes history into the live home, so a pull is a gate, not a copy: every incoming path must pass `engine.is_tracked_path` (the snapshot's own allowlist), `agent.json5` gets the live `env` merged back over `__vault__`, `config.yaml` keeps the live `revisions:` block, config/agent deletions are never applied, everything parses before anything is written, and a file an agent touched mid-pull aborts it. Merging (`git merge-tree --write-tree` inside the bare repo) exists only there; `engine.py`/`worker.py` stay merge-free (test-pinned), and a conflict is parked in `revisions.git/olano-merge.json` for the dashboard to resolve. Pushes are never forced automatically. The token is a reserved vault entry (`OLANO_REVISIONS_REMOTE_TOKEN`) and reaches git only as an env-borne `extraheader` scoped to github.com. All git writers share `remote.WRITER_LOCK`, and **at most one remote operation runs per home** (`remote.remote_operation`: a non-blocking in-process gate plus an `flock` on `revisions.git/olano-sync.lock` for other processes; always taken *before* `WRITER_LOCK`). A second admin's push/pull is refused at once with `busy` naming who runs what, never queued, the worker's automatic push steps aside, and a non-forced push of a HEAD the remote ref already has sends nothing (three simultaneous Push clicks used to push the same commit three times). Single-file restore is still unshipped. |
| `olano/runtime/server.py` | Boots all agents, channels, scheduler, self-learning as one long-running process |
| `olano/runtime/routes/` | **The dashboard API routes, one module per topic.** `api.create_api` used to hold every route as a closure inside one 14k-line function; it now builds the app, the middleware and the exception handlers, then calls `routes.register_all_routes(app, runtime)`, which calls each `register_<topic>_routes(app, runtime, closures)` in a fixed order. Handler bodies moved verbatim; `app` is typed `FastAPI` in every register function so the `@app.<method>` decorators keep each handler's declared type for mypy (as `Any` they erase it, and a handler returning a decorated sibling's result then fails `warn_return_any`). Two conventions: helpers that still live in `api.py` are reached as `_api.<name>` (never imported by name) so tests that monkeypatch them on `olano.runtime.api` keep working, and the few closures used by more than one topic (`_vault_or_unlock`, `_agent_avatar_url`, `_welcome_new_agent`, `_resolve_agent_for_pulse`, ...) are published by their defining module into `closures` and bound by the later ones, which is why the registration order in `routes/__init__.py` is load-bearing (definers first). Route order inside a topic is the original order. A new route goes in its topic module; a new api-level helper that routes need can be a plain module-level function in `api.py`, reached as `_api.<name>`. The older `groups_routes`, `issues_routes`, `pages_routes` and webhook modules predate the package and stay where they are. |
| `olano/env_aliases.py` | **`OLANO_<X>` and `LIONCLAW_<X>` are one variable**, mirrored onto each other in `os.environ` at import and again after `cli/main._load_env` overlays `.env`; `LIONCLAW_*` wins a disagreement, `HOME` is left to `config/home.py`. **The deployment layer's names are never mirrored** (`DEPLOYMENT_SUFFIXES`): the compose file, the deploy scripts and the managed update agent write `OLANO_BACKEND_IMAGE` / `OLANO_DASHBOARD_IMAGE` / `OLANO_SANDBOX_IMAGE` (registry-tag pins), `OLANO_HOME_DIR`, `OLANO_PG_NAME` (the Postgres sidecar's role, database and volume stem) and `OLANO_PULL_IMAGES` into a box's `.env`, and `LIONCLAW_SANDBOX_IMAGE` is something else entirely: the image the runtime spawns per agent, by default the local `olano-sandbox:latest` tag the update agent re-tags after each pull. Mirroring the pin onto it made every managed update recreate every persistent sandbox under a new image name and boot agents with no shell until that private image was pulled. Before adding an `OLANO_*` variable to anything under `deploy/`, check that its legacy twin is not a runtime setting; `tests/test_env_aliases.py` scans for exactly that collision. |

## Workspace bootstrap

The live path is `core/prompt_assembler.py`, not `workspace.build_system_prompt_context()` (legacy, no callers). Two layers:

- **L0** (`build_l0`) — `CORE_VIBES.md`, `SAFETY_BOUNDARIES.md`, `EXECUTION_BIAS.md` via `_read_layered` (zone precedence `extensions/prompts/` → `<root>/` → `system/prompts/`), plus generated blocks (channel security, secrets guidance, workspace environment, `.olano/workspace_map.md`).
- **L1** (`build_l1`) — `IDENTITY.md`, `SOUL.md`, `USER.md` via `_read_authored` (a pristine scaffold reads as empty, so a placeholder never shadows the configured prompt), `.olano/workspace_bridge.md`, `MEMORY.md`, `memories/YYYY-MM-DD.md` (today + yesterday), `IDEAS.md`, `BRAINSTORMING.md`, `TOOLS.md`, the tool inventory, the MCP block, PULSE. **`AGENTS.md` is deliberately excluded from L1** — it *is* the system prompt in L0.

`system/knowledge/USER_GUIDE.md` is **not** in the prompt: it reaches the agent through RAG (`builder` ingests `system/knowledge/*.md` into the `knowledgebase` collection) and on demand via `workspace_context`. `system/DEFAULTS.md` and `system/ONBOARDING.md` do not exist — nothing writes or reads them.

Workspace is auto-detected: `LIONCLAW_WORKSPACE` env → `./workspace/` (if it has `AGENTS.md`) → `~/.olano/workspace/`.

## Agent config locations

```
~/.olano/agents/<name>/agent.json5    # global
<project>/agents/<name>/agent.json5       # local (takes precedence)
```

The project-local dir is **dev-only**: it is excluded from shipped artifacts (`.dockerignore`, the fleet tooling's `ship.sh`), and on a managed deployment the loader drops it from the search path entirely (`loader._local_agents_dir_enabled()`; override `LIONCLAW_DISABLE_LOCAL_AGENTS_DIR`). `list_agents()` excludes `hidden: true` agents unless a caller passes `include_hidden=True` — the opt-in call sites are frozen by `tests/test_hidden_agents_policy.py`, so add one deliberately or not at all.

## Checkpoint history: a step's write is a delta, and the history is swept

deepagents stores `messages` (and `files`) as a LangGraph **`DeltaChannel`**
(`snapshot_frequency=50`): a full snapshot blob every 50 updates, and between
snapshots only each step's write. Loading a thread is the latest checkpoint plus
**every `messages` write since the last snapshot, replayed**
(`AsyncPostgresSaver.aget_delta_channel_history`, a parent-chain walk back to
each channel's *seed*: the newest ancestor holding a blob or an inline value).
Two consequences shape three pieces of code.

- **A middleware hook's return value is that step's write.** The security
  middleware (`security/deepagents_middleware.py`) returned the whole message
  list whenever its PII scan, credential scrub or a hook rewrote one message;
  the reducer merged it by id, so the state was right, but on a long thread
  every model step wrote the entire conversation (42 MB per step on one managed
  box's peer thread, 40 GB of `checkpoint_writes`), and every load replayed up
  to 50 of those: 3 to 8 GB per turn, the runtime OOM-killed at its cgroup cap
  and "the deployment is not responding" in every client. The hooks now return
  only the message they rewrote (`_replacement_update`; the full list only for a
  message with no id, which LangGraph never persists). Any new hook that touches
  `messages` follows the same rule, pinned by
  `tests/test_security_middleware_write_size.py`.
- **Nothing in LangGraph deletes a checkpoint.** `core/checkpoint_gc.py` keeps,
  per `(thread, namespace)`, the chain from the latest checkpoint back to the
  oldest delta-channel seed (a channel with no seed keeps back to its oldest
  write), always at least `keep_min`, and removes older checkpoints and writes
  plus the blobs no surviving checkpoint names (blobs are keyed by version, so
  the sweep is by reference, never by age). The runtime runs it
  `boot_delay_minutes` after boot and every `interval_hours`
  (`config.yaml → checkpoint_gc`, `LIONCLAW_NO_CHECKPOINT_GC=1` for one boot),
  admins at `GET|POST /api/diagnostics/checkpoints[/gc]`. Postgres only; the
  sqlite saver has its own delta layout and is untouched. The honest test is
  `tests/test_checkpoint_gc.py` against a real Postgres: a real graph with the
  delta reducer, a whole-list-rewriting node and sub-namespaces, swept, and the
  reconstructed state compared byte for byte. The seed may be the tip itself:
  a checkpoint holding the channel's value is restored from it (the loader
  walks only for a channel with nothing stored, `_delta_channels_to_replay`),
  and the next step's walk starts at its parent, which is the tip.
  **A channel that never snapshotted pins the whole chain, and the sweep
  writes the snapshot itself.** `files` snapshots every 50 file updates or
  5000 steps, so a conversation that touched a file once early on never gets
  one, its oldest `files` write is the cut, and nothing above it can go; the
  retired generations of agent-to-agent threads never step again, so they
  would hold their history forever (one managed box: 8,257 checkpoints and 4 GB of
  writes on one thread a day after its last step, five sweeps that removed
  nothing). With the saver (`checkpoints.aget_postgres_saver`),
  `collect` compacts: a seedless channel, or a seeded one whose writes since
  the seed outweigh `resnapshot_bytes` (8 MB, the replay a thread that never
  steps again would pay on every load), is rebuilt the way a load rebuilds
  it but **one stored write at a time** (`_materialize`: the seed's blob, then
  each write through the channel's own `replay_writes`; reducers are
  batching-invariant by contract), so a 700 MB replay of whole-conversation
  writes costs the running value plus one write, never the history; then one
  checkpoint carrying a `_DeltaSnapshot` goes on the tip through
  `saver.aput` (what the pregel loop writes at a snapshot step, minus the
  step) and the sweep cuts behind it. **The publish is serialized against
  the writers** (`core/thread_locks.py`): the saver orders single operations,
  not the compactor's rebuild-then-publish, so a turn that resumed the thread
  between the guards and the publish used to be rolled back (its checkpoint
  sat under the compactor's newer-id row carrying the pre-turn versions;
  reproduced on a real Postgres by the review of #682). Now the runner holds
  one lock per checkpoint thread id for the whole turn (`astream_events`,
  under the agent-scoped id) and so does `cognition.worker.run_worker`
  (under its `cog::` id); the compactor rebuilds unlocked, then
  `try_acquire`s, re-reads the tip and the pending writes under the lock,
  publishes and releases within milliseconds, and skips the namespace when
  a turn holds it or the tip moved. The quiet window (`quiet_seconds`,
  30 min) and the pending-write check stay as the belt for a writer outside
  this process (a one-shot CLI run against a live server's database), which
  the lock cannot see. `channel_specs` come off deepagents' own state
  annotations (`default_channel_specs`), so the reducer and cadence are the
  running graph's. `tests/test_checkpoint_gc.py` drives both shapes on a
  real Postgres, compares the reconstructed state before and after, and
  replays the review's race (a turn completing inside the rebuild) expecting
  the turn to survive; `tests/test_thread_locks.py` pins the hand-off and
  that the runner holds the lock for the turn.
  **Deleting an agent deletes its history too** (`checkpoints.delete_agent_threads`,
  from both the admin function and the dashboard route): every thread under
  the agent's `<name>::` prefix **and its background runs**, which a
  cognition worker or `delegate_task` child writes under a raw
  `cog::<parent>__cog__<label>__<hex>` id (`__sub__` for a delegate) that
  never carries the parent's prefix. `checkpoints.thread_owner` is the one
  definition of whose thread an id is; it used to leave the rows as
  "harmless" orphans, and on one managed box those were the largest rows in the store.
  The sweep reports `orphan_namespaces` for threads whose owner is no live
  agent and deletes none of them (reading `cog` as an agent name counted
  every background run of every live agent as an orphan). A box upgraded from the whole-list release still
  replays its old large writes until each thread's next snapshot, so migration
  `0029_checkpoint_history_resnapshot` arms every root thread with 5+ pending
  `messages` writes by setting `counters_since_delta_snapshot.messages` past
  any `snapshot_frequency` in the latest checkpoint's metadata (what the pregel
  loop reads back): the next update writes a snapshot, and the sweep ten minutes
  after that boot takes the rest. Nothing on the box has to be run by hand.
- **A peer thread rolls over.** `talk_to.py:_pair_thread_id` resumed
  `acp::<caller>::<callee>` forever (20,078 checkpoints on one pair);
  `_peer_thread_id` now moves to `acp::<caller>::<callee>::<stamp>` once the
  callee's transcript holds `peer_threads.max_turns` rows (200) or is older
  than `peer_threads.max_age_days` (3), measured off the JSONL with a stat-keyed
  cache (rows and first timestamp cached per file; the bounds apply at call
  time, so `config.yaml → peer_threads`, edited from Config → Agent-to-agent
  conversations, takes effect on the next call with no restart;
  `rotate: false` keeps the one thread forever). The prefix and the pair stay
  in the id, which is all any consumer parses (`_is_user_thread`,
  `thread_labels`, the A2A view keys on from/to). Both this block and
  `checkpoint_gc` are patchable through `admin/config._SECTION_WRITERS`
  (`olano_update_home_config`) and `PUT /api/system/config`.

The per-turn checkpoint loads are not the lever: the streaming path loads the
thread once (plus once more only when a tool approval is pending or on a
resume); `_billed_message_ids` and `estimate_thread_context_tokens` serve the
no-text fallback and `/compact`. What a turn costs is the write size and the
replay depth above.

**The other reader of whole threads is the Insights cost miner, and it runs on
dashboard requests, not on turns.** `analytics/threadcost/service.warm_cache`
(behind every `/api/analytics/threadcost/*` route, and behind
`/api/analytics/overview` only when the window reaches back before the usage
ledger's first day, so the Overview page's 30-day teaser mines nothing on a box
whose ledger is older than that) re-mines each thread whose version moved by
loading its full state through a sync `PostgresSaver`, up to 150 per request,
inline in the request's worker thread; `thread_calls` does the same for one
thread on every thread open, from the dashboard and the mobile app alike. The
same two reader functions serve the raw-call inspector (`call_raw`), the
Insights tools card (`tools_rollup`), the health page's probe (`diagnostics`)
and the boot-time credits backfill's replay (`backfill._replay_thread_credits`),
and every one of them asks `history_too_large` first: a cap on the warmer alone
leaves a drill-down click as the one request that loads the thread everything
else refused. On the box above, 0.10.5 cleaned the
stored history and the kills went on: three climbs from under 1 GB to 12 GB in
5 to 7 minutes with no inbound message anywhere near them, because the heavy
peer threads had not turned yet (nothing re-snapshotted them) and a page load
read them whole. Three bounds now hold, all in `service.py`: a thread whose
pending `messages` history (`reader.pending_history_bytes`, the writes from
the channel's seed onwards plus the seed blob, bytes only, Postgres only; *from*
the seed because the saver's chain walk replays the step written on top of the
snapshot too) is over
`LIONCLAW_THREADCOST_MAX_HISTORY_MB` (64) is not read and not retried until
its version moves; one warm pass runs at a time per process (a concurrent
request serves the cache); and staleness compares the newest checkpoint id
only (`reader.version_key`), never the row count, because the sweep changes
the count of every thread it trims and used to mark them all stale at once.
A too-large thread shows "—" in Insights until its next turn snapshots it and
the sweep drops the old writes, which brings it under the cap by itself (or
the sweep's compaction does, for a thread that never turns again). The pass
itself is bounded too: 40 threads per request, not 150, and `_release_heap`
after every pass that read anything. Every thread the warmer reads is
deserialized whole and freed, and glibc keeps freed arenas mapped, so on
core each Insights load left RSS a gigabyte higher (270 MB traced behind
4.6 GB of RSS) and the sampler read it as a leak. That gap is consistent
with retained freed heap and was reproduced locally, but RSS minus traced
bytes does not *prove* it: native allocations tracemalloc never sees,
tracing's own bookkeeping and allocations made before tracing began all
land there too, which is what the `allocator` block of
`GET /api/diagnostics/memory` (`admin/memory.glibc_allocator`, `mallinfo2`)
is for: `free_mb` says retention, `allocated_mb` says the memory has an
owner and attribution still needs a native profiler. `malloc_trim` and
`MALLOC_ARENA_MAX=2` address retention only; neither bounds live memory.
Note also that the sweep's deletions make Postgres space reusable inside
the relation; the 40 GB `checkpoint_writes` file shrinks only with a
`VACUUM FULL` or a rewrite, so judge the sweep by live rows, not by the
relation size.

## Sessions (JSONL)

Stored at `~/.olano/sessions/<agent>/<thread_id>.jsonl`. Each line: `{"ts": "...", "role": "user"|"assistant"|"system", "content": "..."}`, plus an optional `channel` (and `sender` on user rows) stamped by `runner._append_session` from the live `RequestContext` — the **only** record of which surface a turn arrived on, since a platform conversation is persisted under the bare platform chat id and nothing in the file name says "Telegram". Both are optional and every reader uses `.get`, so `SESSION_SCHEMA_VERSION` stays at `1`. Used by self-learning, dashboard transcript rendering, and cold-start context fallback (the model's resumable context lives in the checkpointer, not here).

## Test fixtures

`conftest.py` provides:
- `tmp_workspace` — temp dir with `MEMORY.md` + `memories/`
- `base_config` — `AgentConfig` with `backend="filesystem"` pointing at `tmp_workspace`
- `mock_agent` — `MagicMock` with `ainvoke`/`astream` stubs

Patch `deepagents.create_deep_agent` (not `olano.core.builder.create_deep_agent`) since it is imported inside the function.

## CI runs the suite in parallel

CI runs `pytest -n auto --dist loadfile` (pytest-xdist, already in the `dev`
group) under `timeout-minutes: 25`. Run serially under the old 15-minute limit
the suite sat right on the wall, so which side of it a run landed on was runner
variance — `main` was cancelled mid-suite roughly half the time with **nothing
failing**. A red check that means nothing is worse than no check: the next real
failure gets read as "the usual timeout".

Both halves of that fix are load-bearing, and the measurements say why. On the
`Run tests` step alone:

| | serial | parallel |
|---|---|---|
| CI, fast runner | 10m06s | **9m07s** |
| CI, slow runner | >14m45s (killed at 99%) | — |
| local, 4 cores | 946s | **266s** (3.6×) |

The 3.6× is a 4-core box; a GitHub runner has fewer, so against the *fast*
serial run parallelism bought about a minute (1.11×). The dominant term is not
the suite's length but the ~50% spread between runners — the same commit ran
10m06s and >14m45s. Parallelism cannot compress that spread; only headroom can.
So the timeout carries the variance and the parallelism carries the duration,
and removing either one brings the coin flip back.

Two things this asks of test code:

- **A `parametrize` value must be identical in every process.** xdist compares
  the workers' collections and refuses to run when they disagree (`Different
  tests were collected between gw0 and gw1`). Anything computed at *collection*
  time — `uuid.uuid4()`, `random`, a timestamp — puts a different test id in
  each worker. It is worth avoiding even serially: a moving id means `--lf`,
  `--deselect` and any per-test history can never name the case.
  `test_checkpoints.py::TestScopeThread::test_roundtrip` was the one instance.
- **`--dist loadfile` keeps a file's tests on one worker**, so module-scoped
  fixtures and within-file ordering behave exactly as they do serially, and
  assignment is deterministic instead of reshuffled per run. Tests still must
  not depend on *another file* having run first.

Parallelism is safe here because the autouse `lionclaw_home` fixture gives every
test its own tmp home — workers share no state. Locally `uv run pytest tests/ -q`
stays serial, which is easier to debug; add `-n auto` when you want the speed.

### Coverage runs on `sys.monitoring`, not the C tracer

The coverage run (post-merge only — PRs run plain pytest) sets
**`COVERAGE_CORE=sysmon`**. coverage.py's default core calls back into Python on
every line; since 3.12 it can drive `sys.monitoring` instead, where the
interpreter simply does not instrument what it is not asked about. Measured at
the shape CI runs (`-n 4 --dist loadfile`, 3.13.7, 24-file subset): **16.0s
uninstrumented, 19.5s default core (+21.9%), 16.2s sysmon (+1.3%)** — and
**byte-identical** results on both cores (110981 statements / 89221 missed / 20%,
serial and under xdist). It is not trading measurement for speed. On CI the
coverage step was 14m35s against 9m28s for the same suite without it, so ~5
minutes of every post-merge run was tracer overhead.

If the matrix ever gains an interpreter without `sys.monitoring`, coverage emits
a `no-sysmon` warning, falls back to the default core and still passes (verified
on 3.11.15) — it degrades to slow, never to wrong.

Two related things worth knowing before "optimizing" CI further. The **test job
is ~80% of the bill and is one runner** — `-n auto` gets a standard runner's 4
cores and no more; sharding across N runners cuts wall clock ~N-fold and *raises*
the billed total, so it is a money-for-latency trade rather than a win. And a
merged PR pays for **two** runs of `ci.yml` (the PR run and the post-merge push
run), ~31 billed minutes per feature; `ci.yml`'s header carries the measured
per-job breakdown.

## Images: `:edge` is `main`, `:latest` is a release

`build-images.yml` builds `main` every 3 hours into `:edge` plus `:<sha>`, and
only from a commit whose workflow runs are all green
(`.github/scripts/checks-green.sh`; a commit with no runs counts as green,
because `ci.yml` ignores docs-only commits). It never touches `:latest`.
A pending verdict skips the scheduled window, but a **dispatch** waits for
the running checks (`CHECKS_WAIT_SECONDS`, 75 minutes: e2e.yml's job timeout)
and so does the release gate; failing at once only sent the person to
`force=true`, which publishes an image nothing has tested.
`release.yml` runs on a `vX.Y.Z` tag, or on a dispatch that names the version
and creates that tag itself once the gate has passed (an agent session can
dispatch a workflow but cannot push a tag), and **promotes** that commit's
existing `:<sha>` image to `:X.Y.Z`, `:X.Y` and `:latest` by re-tagging
(building only when no edge build has published it), so the image the fleet
gets is the one the canaries ran. Both workflows build through the one definition in
`.github/actions/build-images`. Managed deployments and fresh provisioning
pull `:latest`, which is why a merge to `main` cannot reach a customer on its
own.

Three things the scheme depends on. The tag's version must equal
`pyproject.toml`'s (bump it in a PR and run `uv lock`, or the release refuses
the tag). A pre-release tag (any hyphen) moves neither `:latest` nor `:X.Y`.
And the cloud's image-freshness alarm must watch `:edge`, not `:latest`: by
design `:latest` now sits still between releases, and an alarm that compares
it with `main`'s tip would page forever. `tests/test_release_pipeline.py` pins
the workflow shape and runs the gate script against saved API shapes for every
verdict. The procedure, hotfixes and rollback: `docs/RELEASING.md`.

## Sandbox backend: verify against a real container

`OlanoDockerBackend` subclasses deepagents' `BaseSandbox`, so deepagents
implements every file operation (`ls`/`als`/`read`/`write`/`edit`/`glob`/`grep`/
`delete`) on top of the three primitives the backend supplies — `execute()`,
`upload_files()`, `download_files()` — plus an `id` property. **Don't hand-roll
the file operations**: deepagents runs server-side `python3` scripts and parses
their JSON into `LsResult`/`ReadResult`/… dataclasses, and a class that only
looks like a backend satisfies none of that (it also loses the `execute` tool,
which is gated on `isinstance(backend, SandboxBackendProtocol)`).

### Docker in an agent session: installed, not running

**A Claude Code / agent session has docker available, and one `docker info` will
tell you it does not.** The binaries are installed (`/usr/bin/dockerd`) but no
daemon runs and no socket exists, so the first probe answers *"Cannot connect to
the Docker daemon"* — which reads exactly like "this environment has no docker",
and on that reading `make test-sandbox`, everything under `tests/integration/`
and the whole sandbox egress lane get written off as unverifiable in an
environment where they run fine. **One failed socket check is not a capability
check.** `.claude/session-start.sh` now starts the daemon on every session, so
normally it is already up; when it is not, start it and re-probe before
concluding anything:

```bash
( nohup dockerd >/tmp/dockerd.log 2>&1 & ) ; sleep 8 ; docker info
```

`.gitignore` ignores `.claude/*` and negates that hook and `settings.json`
explicitly — a hook that exists only inside one container dies with it, which is
the same as not having one, so don't "tidy" those two negations away.

Three things make that fail in ways worth recognising:

- **A stale `/var/run/docker.pid`.** A recycled session leaves the pidfile
  behind with a PID something unrelated has since been assigned, and dockerd
  refuses: *"ensure docker is not running or delete /var/run/docker.pid:
  process with PID N is still running"*. Delete it **only** when
  `pgrep -x dockerd` finds nothing, so a genuinely running daemon is never
  disturbed — that is what the hook does.
- **Docker Hub half works, which is worse than not working.** The registry API
  answers (`registry-1.docker.io/v2/` → 401, the normal auth challenge) but the
  agent proxy denies CONNECT to `production.cloudfront.docker.com`, so a pull
  authenticates, resolves the manifest and *then* dies `Forbidden` on whichever
  layers that CDN serves. Which ones those are varies by image — measured the
  same minute, `docker pull busybox:1.36` succeeded and
  `docker pull debian:bookworm-slim` failed on its first blob — so one
  successful Hub pull proves nothing about the next. **`mirror.gcr.io` and
  `public.ecr.aws` both work reliably** — `docker pull
  mirror.gcr.io/library/alpine:3.20 && docker tag
  mirror.gcr.io/library/alpine:3.20 alpine:3.20` is the standing recipe, and
  `tests/integration/test_sandbox_egress_live.py` takes
  `LIONCLAW_EGRESS_TEST_IMAGE` for exactly this. `ghcr.io` is reachable but
  `ghcr.io/olano-ai/olano-sandbox` is private, so `make test-sandbox` proper
  still needs a credential; the live tests that only need *a* container do not.
- **`/var/lib/docker` survives** a daemon stop and (in practice) a session
  recycle, so images pulled earlier are often still there — check
  `docker images` before pulling anything.

The kernel side works too: `iptables` is present and `DOCKER-USER` is
insertable as root, which is what makes the sandbox egress firewall testable
here (`tests/integration/test_sandbox_egress_live.py`).

Anything touching the container boundary must be checked with
`make test-sandbox` (`tests/integration/test_sandbox_live.py`) — the unit suite
fakes the `docker exec` hop and is blind to whatever the kernel decides.
Bugs that only appear there: a login shell printing its profile into the JSON
deepagents parses (hence `sh -c`, not `sh -lc`), a workspace the runtime seeded
as root that the uid-1000 agent can't write (hence
`_ensure_sandbox_shared_dir(ws, recursive=True)`), and 0600 files the agent is
told to read but can't open (hence `builder.chown_for_sandbox`).

CI runs the same suite (`.github/workflows/sandbox-live.yml`, as root, against
the published sandbox image) on pull requests that touch `olano/backends/`, the
egress firewall, `docker/olano-sandbox/` or `tests/integration/`, and on demand
from the Actions tab for any branch. A skip for a missing prerequisite (no
Docker, no image, no iptables) fails that job instead of reading as green.

Note `execute()` returns stdout+stderr merged per the deepagents protocol;
Olano callers that need them apart use the backend's own `run()`.

**The image carries the document toolchain, and existing containers reach it
only through a signature bump.** LibreOffice, `tesseract` (`eng`+`osd`),
ImageMagick, `qpdf` and the Liberation 2 + Noto core fonts are baked in by
default — `SANDBOX_EXTRAS` is an opt-**out** now (`=0` builds the lean image) —
and `install.sh` puts the same tools on the host lane (`--no-office` declines;
macOS needs an explicit `--office`). `_container_signature` hashes the image
**tag**, never a digest, so re-pulling never recreates a running container:
baked content reaches existing boxes only when `"schema"` moves (3 → 4 here).
Three things in that layer are load-bearing: the language data are apt
*Recommends* under `--no-install-recommends` so `tesseract-ocr-eng`/`-osd` are
named explicitly, LibreOffice ships no fonts of its own, and the first `soffice`
run builds a user profile (pre-built at build time as uid 1000, because 15-40 s
on a 0.5-CPU sandbox loses to a 60 s exec timeout). ImageMagick cannot read or write PDF/PS/EPS by distribution
policy, and that stays; `pdftk` is absent on purpose (a JRE for a subset of
qpdf). The skill fonts ride the existing tool-layer mount
(`interpreter_shims.ensure_skill_fonts` → `/opt/agent-tools/fonts`, registered by
a fontconfig fragment) and needed no bump.

**The document skills are not in this repository.** `docx`, `pdf`, `pptx` and
`xlsx` are Olano-authored under a proprietary license, so they live only in the
private `olano-ai/skills` catalog and reach managed boxes through the cloud
skills catalog; a self-hosted install has the toolchain above and not those
skills. Never bundle them back into `olano/skills/built_in/` (it ships in the
public wheel and images): `tests/test_retired_document_skills.py` fails on any
built-in skill whose license forbids redistribution. Until 0.3.1 the package
bundled Anthropic's proprietary versions under the same names, and a box that
synced them keeps them until something removes them: the built-in removal pass
takes the package's copies, `skills/sync._copy_pack_skills` refuses to install
one from a stale pack on disk, and the startup-upgrade hook runs
`retire_proprietary_skill_copies` once per release. All three match by name
**and** license (`built_in_sync.is_retired_proprietary_copy`) and touch only
sync-managed, unpinned copies, so an operator's own `pdf` skill survives.

**Every runtime write into a workspace is handed to the agent.** The sandbox
agent is uid/gid 1000 and a bind mount preserves host ownership, so a chart the
runtime rendered is one the agent can read and cannot overwrite. A write that
goes through `markdown_memory.atomic_write_text` needs nothing more: it calls
`_sandbox_exec.handoff_workspace_write`, which finds the live sandbox whose
workspace holds the path (no agent name, no contextvar) and re-owns the file and
every directory the write created, so MEMORY.md, the daily logs, CORTEX.md and
the activity log belong to the agent by construction. It also keeps the target's
mode across the rename: mkstemp stages at 0600 and the rename used to carry that
onto MEMORY.md, taking the file away from the agent on every `memory_save`. Any
other writer (`open().write`, `shutil`, a library saving a PNG) still calls
`_sandbox_exec.handoff_to_sandbox(path, created=…, agent=…)` after the write —
`missing_parents()` **before** the `mkdir` collects `created`. Two traps: the
gate is a **live sandbox**, not the posture (a *sidecar* counts, so never ask
`sandbox_is_backend`), and the default reads the turn's contextvar, which is
**unset in a dashboard request handler** — those surfaces pass `agent=` by name
or the hand-off silently no-ops exactly where the Files view writes.
`builder.chown_for_sandbox` stays the single `os.chown` in the tree.

**An in-process tool that shells out never reaches the runtime host on a managed
box.** `tools/_sandbox_exec.sandboxed_run` is the one seam: the agent's live
sandbox (a sidecar counts) when there is one, the host only under the open
posture, and otherwise a refusal shaped like a failed command (`returncode ==
EXIT_REFUSED`, stderr `HOST_EXECUTION_REFUSED`, `host_execution_refused(result)`
to tell the two apart) so every subprocess-shaped caller keeps working. The
`safe_shell` / `node_run` / `npm_install` tool bodies go through it (they used to
call `subprocess.run` in the runtime container directly, gated on a feature flag
that failed open), as does `video_to_text`'s ffmpeg. In an agent turn the
security middleware intercepts those tools **by name** before the body runs
(`deepagents_middleware._run_shell_command`, already fail-closed), so the body is
the belt for callers outside the graph; `tests/test_shell_tools_managed_posture.py`
pins both gates and that `_SHELL_TOOL_NAMES` lists every tool `shell.py` and
`node.py` export. A new tool that spawns a process takes `sandboxed_run`, never a
bare `subprocess.run`. `tests/integration/test_sandbox_tooling_live.py` runs the
real paths (middleware lane, tool bodies, `pip install`, `npm install -g`) against
a container under a managed posture.

**An agent's sandbox home is a bind mount, and no container is replaced before
it is one** (`backends/sandbox_home.py`). `/home/sandbox` used to live in the
container's own layer, so every release that moved the signature wiped the
sign-ins command-line tools keep there (`~/.openjobs`, `~/.config/gh`). It is now
`<home>/sandbox/homes/<container name>`, filled as `.tmp` and renamed into place,
so the folder existing IS the "safely copied" state. `_start_persistent` calls
`_prepare_home` before any `docker rm -f`: an existing container without a kept
folder is stopped, its home piped out through `docker cp` into a helper container
(written as the sandbox user, counted against the tar stream), and a failed copy
**holds** the old container (`_hold_container`: started again only if it mounts
nothing the new plan does not, else left stopped and the agent gets no shell). A
new `docker rm -f` or prune that can reach a `lionclaw.signature` container needs
the same question asked first. The home key joins the signature payload only when
a home is kept. `tests/integration/test_sandbox_home_live.py` runs it all for real.

**A matching signature is not proof the container still reaches anything.** The
signature hashes the *recipe*, so a persistent sandbox is re-adopted across
runtime restarts — and a **docker daemon** restart (engine upgrade, a firewall
reload re-installing netfilter rules, live-restore) can leave a running
container's veth no longer plumbed into the bridge. It keeps its `eth0`, its
`resolv.conf` and its default route and reaches nothing: ARP for the gateway
never completes, so every connect ends `EHOSTUNREACH` or times out and DNS is
the loudest casualty. The symptom is every `npx` dying `EAI_AGAIN` after 144 s
in one container while an identical sibling is fine, and nothing recreates
the container because nothing changed its recipe. `_start_persistent` now
proves reachability before reusing one (`probe_container_network`: a connect to
the gateway that opens *or* is refused, or the gateway's `/proc/net/arp` entry —
the second signal is what keeps a host firewall that deliberately drops
container→host traffic from reading as a fault) and rebuilds it when stranded,
which re-plumbs the veth. **The probe is a polling loop, not one connect**,
because `/proc/net/arp` shows flag `0x2` for every `NUD_VALID` state — `STALE`
included — so a container stranded while *idle* still carries the gateway's old
MAC and a single 1.5 s connect reads it as healthy while the kernel sits in
`DELAY`; the loop says `ok` the instant anything answers, `stranded` once the
entry is absent/incomplete after a 1.5 s grace, and only in the ambiguous case
waits up to 9.5 s for `DELAY`+`PROBE` to settle a stale entry either way (that
cap is the per-agent boot cost on a box whose firewall drops container→host TCP,
and only there). **A lane is also unusable when docker refuses an endpoint
outright**, and that path must reach the same repair: a Linux bridge holds
`BR_MAX_PORTS` = 1024 interfaces and `br_add_if` then returns `-EXFULL`, so
`failed to create endpoint … adding interface vethX to bridge docker0 failed:
exchange full` is docker0 out of port slots (leaked veths). `docker run` failing
that way used to raise straight out of `_start_persistent`, failing every agent
closed with the repair sitting unused below it; `is_network_creation_failure()`
now routes it into the escalation, while a non-network failure (missing image,
bad mount) still raises exactly where it did. Still stranded on a container
built seconds ago ⇒ the bridge itself is broken ⇒ one move to the other lane —
`bridge` ⇄ a dedicated `olano-sandbox` network, both directions, never against
an operator's pin —
remembered in `<home>/run/sandbox-network` so the next boot computes its
signature there instead of rebuilding every start; a remembered network that has
gone is re-created on resolve, or the lane reverts to `bridge` (the marker must
never become a `docker run` that fails for every agent). `resolve_bridge_network()`
is the one resolver, and the ephemeral stdio-MCP lane reads it too. Two rules
keep the cure cheaper than the disease: **an inconclusive probe counts as
healthy** (a rebuild costs the agent every package it installed), and the
escalation happens **once** — after that the runtime reports (`sandbox_status`
→ `admin.diagnostics`, the Terminal tab) rather than looping (and **raises** when
neither lane yielded a container at all, so the builder still fails closed to a
no-shell filesystem backend instead of registering a dead sandbox), because
`ip_forward=0`, a `DROP` in `DOCKER-USER` or a missing `MASQUERADE` is host-side
and nothing in this process can fix it. `LIONCLAW_SANDBOX_NETWORK=bridge` pins
the old lane, `LIONCLAW_SANDBOX_NETCHECK=0` disables probe and repair.

**No container may open a connection to a sandbox, and docker enforces it.** On
a network with inter-container communication on (docker0 always has it) every
container reaches every other container's IP, so a server one agent ran bound
to all interfaces (Express's `app.listen(PORT)`, Python's `http.server`: most of
them) was reachable from every other agent's sandbox, around the page password.
The default lane is now `olano-sandboxes`, a bridge created on demand with
`com.docker.network.bridge.enable_icc=false` (`ensure_isolated_network`,
`default_lane`), so the daemon drops that traffic in its own rules. It had to be
docker, not `iptables`: a containerized runtime (every managed box) writes
iptables into its own network namespace, which is exactly why the egress
firewall degrades there, while the docker socket it always has. Gateway (egress
proxy, embedded DNS) and NAT egress still work; nothing Olano runs needs a
connection *into* a sandbox (page keeper, browser relay and stdio MCP all cross
over exec pipes). The lanes become `olano-sandboxes` ⇄ `olano-sandbox`, and the
rescue network is created ICC-off too while isolation is on, so a repair keeps
the guarantee; an old `bridge` marker resolves to the isolated lane.
`network_isolated(name)` reads the network's own option (truth about the bridge
in use), feeds `network_report()["isolated"]`, the sandbox status reason and the
page card's listen warning (shown only when the port really is reachable). A
same-named network without the option is refused, not used. A box that cannot
create the network falls back to `bridge`, warns once and reports
`isolated: false`; a failed create is retried at most once a minute.
`LIONCLAW_SANDBOX_ISOLATION=0` (or any `LIONCLAW_SANDBOX_NETWORK` pin) restores the
shared bridge. The lane is in the container signature, so turning it on rebuilds
each persistent sandbox once (tool-layer installs survive). `tests/conftest.py`
pins isolation off for the unit suite (no unit test may create a network on a
developer's daemon); the integration suite runs the real default, and
`tests/integration/test_sandbox_isolation_live.py` proves both the block and,
as a control, that the same probe connects on the shared bridge.

**The bridge fills with the runtime's own throwaway containers, and the runtime
reaps them.** A bridge near its 1024-port limit with no orphaned veths means
docker accounts for every port: not leaked interfaces but hundreds of **live
containers** — and the only family the runtime
creates by the hundred is the `--rm` stdio-MCP session (`mcp_stdio_run_args`,
one `docker run -i` per tool call and per boot connect) plus connected jobs.
Their teardown has a gap: the mcp SDK closes stdin, waits 2 s, SIGTERMs the
docker CLI (which proxies it into the container) and 2 s later SIGKILLs the CLI
— and a SIGKILLed CLI proxies nothing, so on a daemon too busy to deliver the
SIGTERM in time, or with a server that shuts down slowly or ignores EOF, the
container keeps running with nobody attached and `--rm` never fires. One bridge
port each, forever, and the busier the daemon gets the more teardowns miss.
`lionclaw_docker.reap_ephemeral_containers()` is the bound: at boot (a
background task beside the agent boot, never ahead of it — removing a thousand
containers takes minutes) and on every `_mcp_health_loop` tick, any container
carrying `olano.mcp=1` / `olano.job` **older than
`LIONCLAW_EPHEMERAL_CONTAINER_MAX_AGE`** (3 h; a `created` husk gets 10 min) is
`docker rm -f`'d. **Age, never the label alone** — a second olano process on the
same daemon (a dev box running a one-shot `olano -n` beside `olano serve`) keeps its
in-flight session. The report rides `GET /api/diagnostics/mcp` →
`ephemeral_containers`; `LIONCLAW_NO_EPHEMERAL_REAP=1` skips it for a boot. An
agent's persistent sandbox cannot leak this way (found by name, reused), but a
**worker's** did: a cognition / `delegate_task` run builds its graph under a
unique name (`<parent>__cog__<label>__<hex>`) and the sandbox keyed on it was a
new persistent container per run that nothing stopped. A month after the MCP
leak the same box read `docker0=2/1024 … top=br-…:959 SATURATED … mcp=0
sbx=960` on twelve agents: the dedicated `olano-sandbox` network full of
sandboxes, the family the census calls "agent sandboxes", and a console that
summarised docker0 and so reported two ports in use beside a saturated badge.
`builder.sandbox_owner(config)` (`credential_scope or name`, the same seam that
makes a worker resolve credentials as its parent) now decides whose container a
build attaches to: a worker is handed its parent's live backend when the parent
is in the registry, else starts one under the **parent's** name, and
`release_agent_sandbox` drops the child's registry/status rows when the run
ends (`worker._release_sandbox_registration`). The sweep's third family,
`worker`, is `label=lionclaw.signature` + `name=__cog__` / `name=__sub__`:
only a container a previous release minted matches, since nothing creates
those names any more.

**One path namespace.** The model only ever sees host paths (prompt workspace
root, middleware path normalization, deepagents' skills prompt), so the sandbox
mounts the workspace, out-of-workspace skill roots (ro), and shared sources at
their host paths too — `/workspace` is an alias, not the canonical root. Never
"fix" a sandbox path issue by teaching the prompt or middleware container-only
paths; extend the mount plan (`builder._resolve_sandbox_shared_mounts`,
`OlanoDockerBackend._base_run_args`) and bump the signature `schema` if
`_base_run_args` changes what an existing persistent container is missing.
Scenario coverage lives in `tests/integration/test_sandbox_path_namespace_live.py`.

**The skills scan reads the host, not the sandbox.** deepagents builds
`SkillsMiddleware(backend=<the agent's backend>, sources=...)` inside
`create_deep_agent` and loads `skills_metadata` once per thread, in
`before_agent`: one `ls` per source plus one `download_files` per SKILL.md,
and on `OlanoDockerBackend` each of those is a `docker exec` (110-250 ms
each; 7-17 s for the first turn of every thread on a box with 38 skills,
measured on a managed box and reproduced locally with `fake:instant`).
`builder._ensure_skills_host_scan_patch` rebinds `deepagents.graph.SkillsMiddleware`
to a same-named subclass whose constructor swaps a docker backend for a host
`FilesystemBackend(root_dir="/", virtual_mode=False)`, which is correct
precisely because of the paragraph above: the skill roots are host directories
mounted path-identically, so the host read lists the same directories and
advertises the same SKILL.md paths, and the agent's own `read_file` of a skill
still runs in the sandbox. The class keeps its name because deepagents matches
the skills slot by `name` (the class name). `LIONCLAW_SKILLS_HOST_SCAN=0` restores
the sandbox scan; `tests/test_skills_host_scan.py` pins the rest.
The same subclass also reads the files **once per process, not once per
thread**: its `before_agent` keeps the loaded list in `_SKILLS_LIST_CACHE`
keyed on the source directories and a fingerprint of every
`<dir>/<skill>/SKILL.md` (name, mtime_ns, size; one `stat` per skill), so a
new thread costs a few stats and gets its own copy of the list, and an
installed, edited or removed skill moves the fingerprint and is read on the
next thread. deepagents' own loader and parser still do the reading, so the
list is byte-for-byte what upstream would have built; the cache is skipped
for a backend whose files are not host files (a `StateBackend`, a remote
sandbox) and under `LIONCLAW_SKILLS_LIST_CACHE=0`. Two things the hooks must
keep: the `(state, runtime, config)` signature with `config: RunnableConfig`
(langchain injects `config` only when the annotation says so; typed `Any` the
hook is called without it and every first turn dies), and the per-thread
snapshot semantics (a thread that already holds `skills_metadata` is left
alone, so the "skills added since this chat began" notice keeps working).

## Dashboard: verify at both viewports

Any change under `olano/dashboard_2.0/src/views/**` or `src/styles/**` must be checked at both the desktop and mobile breakpoints before merge:

```bash
# needs the dashboard's npm tree: cd olano/dashboard_2.0 && npm install
uv run python .claude/skills/olano-tester/verify_dashboard.py --launch --viewport both
```

and eyeball the paired screenshots. Run it with `uv run` (or an activated venv) — a bare `python` misses Playwright and the harness, and without `node_modules` the Vite server never starts, so **both failure modes look like a red run rather than a missing prerequisite**.

The e2e suite (`make test-e2e`) already runs every `page`-fixture test at both viewports (`tests/e2e/conftest.py:VIEWPORTS`); don't pin a test to one viewport (`@pytest.mark.parametrize("page", ["desktop"], indirect=True)`) without a comment saying why.

New dashboard routes get an entry in **`tests/e2e/route_checks.py:ROUTE_CHECKS`** — the single list read by both `tests/e2e/test_route_checks.py` (what CI runs) and the skill above. Prefer a selector keyed on the section's own content over one that only proves the shell mounted, and prefer body text unique to one card over a heading two cards can share: the checks run in Playwright's strict mode, so an ambiguous selector fails as loudly as a missing one. The `e2e` workflow runs this suite on any PR touching `olano/dashboard_2.0/**`, `olano/runtime/**`, `tests/e2e/**` or the skill, so a UI move that strands a selector fails on the PR that causes it.

The same module owns the **app-shell contract** — `SIDEBAR` / `HAMBURGER` and `open_mobile_nav()` / `close_mobile_nav()` — for the same anti-drift reason: three suites drive the mobile drawer, and they had three copies of "click the hamburger, wait for `.app-shell.mobile-nav-open`". Drive it through the helpers rather than re-typing the selectors. A failed `page` test drops a screenshot, the DOM and the console into `.olano-tester/failures/<test id>/`, which is the path the workflow uploads on failure — before that, a browser-only failure reached us as a one-line Playwright timeout and nothing else.

### A popover's own CSS cannot know where its trigger is

Every dropdown anchored to a control that can wrap, collapse or sit near a viewport edge goes through **`ui/AnchoredPopover`** (over `ui/anchoredMenu.ts`): portal to `<body>`, position from the trigger's measured rect, clamp into the viewport, `auto`-flip above when there is no room below, cap `max-height` at the room on the chosen side, own the outside-click/Escape dismissal. A pointer-positioned right-click menu goes through **`ui/ContextMenu`**, which clamps the same way. Do not hand-roll `position: absolute; top: calc(100% + 6px); left/right: 0` again.

`.chat-header` is the reason: it is a `flex-wrap: wrap` chip row, so on a 390px phone a chip lands wherever the wrap puts it, and a 330px panel pinned with `right: 0` started at **x = −216** — the MCP status popover, mostly off the left edge. The model/effort menus were the same defect mirrored (`left: 0`, off the *right* edge); their `max-width: 80vw` capped the width and never touched the position. `tests/e2e/test_chat_header_popovers.py` asserts every header dropdown's box lies inside the window, at both viewports.

Two things this asks of the panel's CSS. The class is **chrome only** — position, width and height are inline, from the measurement. And the height clamp works only if the scrolling child can shrink: the panel gets `overflow: hidden`, its list gets `flex: 1 1 auto; min-height: 0` (without the `min-height` a flex child keeps its content height and spills past the clamp instead of scrolling inside it). Note also that a portaled panel is **no longer a DOM descendant of its trigger**, so a test selector scoped to the trigger's wrapper stops matching — give the panel its own `testId`.

## Dashboard UX: every field ships with a full explanation

Any user-configurable control in the dashboard — connector forms, config forms, the agent edit UI, onboarding — **must** carry a help/hint description detailed enough that a user who has never read the code can fill it in correctly. "Too short" is a defect; missing is a bug. A field's description must state, in plain language:

1. **What it does** — which runtime behavior the value changes, not a restatement of the label.
2. **The exact accepted format(s)** — with a concrete example (e.g. "numeric Telegram user IDs like `123456789`, or `@usernames`"), and how lists are entered (one per line or comma-separated).
3. **The default when left empty** — what the backend does with an unset key ("Empty allows anyone…", "Leave empty to use the bundled bridge").
4. **Interactions and caveats** — other fields it combines with, external platform toggles it depends on (e.g. a @BotFather setting), and anything that silently disables it.
5. **Every dropdown option** — `select` controls render only option labels, so the field's help text must explain what *each* option does and which one is the default (see the WhatsApp "Group listening" field for the pattern). The first `select` option must describe the backend default per the `options` contract in `connectorCatalog.ts`.

**An error's fix-it button follows the same rule.** `views/chat/ErrorRemediation.tsx` renders **nothing at all** for a remediation without an `action`, so a backend rule in `core/actionable_errors.py` that carries only a `summary` ships a message telling the user what to do above no way to do it. `kind` and `action` are independent — `kind` drives the chat-channel text tail (`REMEDY_NONE`/`REMEDY_RETRY` suppress it), `action` draws the button — so a `REMEDY_NONE` rule still needs an action to be visible in the dashboard. Never put a `label` on the action: the component localizes it, the backend cannot. Every action type must also degrade where its target does not exist — the same component is mounted by `cortex/AutonomyPanel` and `cortex/ThinkDrawer` for background runs with no chat — rendering a sentence rather than a button that cannot work, exactly as the member/credential branch already does. And mind `_provider_name(None)`: it is the lowercase "the model provider", fine mid-sentence and wrong as a message's first word, which matters because `/api/chat/stream` classifies with no provider.

Descriptions are **verified against the backend adapter** (`olano/platforms/*.py`), never guessed — the help text is a contract about runtime behavior, and a wrong description is worse than none. Connector field definitions live in `olano/dashboard_2.0/src/views/agents/connectorCatalog.ts` (`help` renders as a wrapping hint under the input, so length is fine); the same catalog feeds the connector panel and the onboarding wizard, so one edit covers both. When you add a field, config key, or option anywhere in the dashboard, writing this description is part of the change, not a follow-up.

## Knowledge base maintenance

Four knowledge documents plus five platform skills, split by **who is allowed to read them**. That, not the size of the change, decides which ones you update.

| Document | Source | Audience | Ships to customers? |
|---|---|---|---|
| **User guide** | `docs/user-guide/` (one page per section; `mkdocs.yml` is the nav). `scripts/gen_user_guide.py` concatenates the pages into `olano/archetypes/knowledge_user_guide.md`, which is **generated, never edited**; `tests/test_user_guide_generated.py` fails when it is stale | Deployment operators (docs.olano.ai: `docs.yml` writes `gh-pages`, `edge` from `main` and `X.Y` + `latest` from each release, and the `olano-docs` App Platform static site serves that branch), and AgentFather building agents from natural language | **Yes** — seeded to `<workspace>/system/knowledge/USER_GUIDE.md`, RAG-indexed, quotable by the agent on any channel |
| **Platform skills** | `olano/skills/built_in/olano-{platform,agent,cloud}/SKILL.md` | Every agent (procedures: the map of the platform, how to act inside it MCP-first with `self_*` + `magic_link_*`, cloud/credits/usage) | **Yes** — synced into `<home>/skills/` and advertised in every prompt |
| **AgentFather playbooks** | `olano/skills/built_in/olano-{admin,agent-builder,import}/SKILL.md` (`olano-import` also carries its planner, `scripts/olano_import.py`, stdlib only) | AgentFather only: `requires_tools:` (the admin tools each one needs) gates them out of every other agent's prompt | **Yes**, on disk everywhere; visible only to agents holding the admin tools |
| **Architecture** | `docs/olano-dev/knowledge/knowledge_architecture.md` in the private `olano-ai/cloud` repo | Us | No |
| **Commands** | `docs/olano-dev/knowledge/knowledge_commands.md` in the private `olano-ai/cloud` repo | Us | No |
| **Troubleshooting** | `docs/olano-dev/knowledge/knowledge_troubleshooting.md` in the private `olano-ai/cloud` repo | Us | No |

The skills are procedures, the guide is the reference: a skill names the tool and the order, the guide holds the field tables and defaults, and neither restates the other. Platform skills live **only** in `olano/skills/built_in/` (never in the `olano-ai/skills` catalog) because they teach the tool surface of the installed version.

### Which one do I update?

Usually **both sides**, saying different things about the same change. A new `agent.json5` field gets its accepted values, default and purpose in the user guide, and its resolution order, validators and failure modes in `knowledge_architecture.md`.

- **User guide** — whenever the change is user-visible: a new or renamed dashboard tab or field, a new/changed/removed `agent.json5` or `config.yaml` key, a changed default, a new feature or connector, a new slash command, a new model tier, or a new user-facing error worth a troubleshooting entry. Writing that update is part of the change, not a follow-up. Edit the page under `docs/user-guide/` (a new dashboard tab gets `dashboard/<tab>.md` plus a `mkdocs.yml` nav entry and a row in `dashboard_2.0/src/core/docsLinks.ts` so Help deep-links to it), then run `uv run python scripts/gen_user_guide.py`; `uv run mkdocs build --strict` is what the Docs workflow runs, so a broken page link fails there too. **Screenshots** on those pages come from `uv run python scripts/capture_docs_screenshots.py [name ...]`, which seeds a fictional four-agent team into a throwaway dashboard through the e2e harness (no keys, no model calls) and writes `docs/user-guide/assets/screenshots/<name>.webp`; re-take the shots a visible dashboard change affects, and keep them clear of anything the guide may not show (the Config shot is scrolled past the model cards for that reason). `tests/test_user_guide_assets.py` fails on an image a page names that does not exist, a screenshot no page uses, or a mismatch with the script's list. **Diagrams** are ```` ```mermaid ```` fences (wired by `docs/mkdocs_hooks.py`, so `mkdocs.yml` stays `safe_load`-able); the agent's single-file copy keeps them as text and drops every picture.
- **Platform skills** — whenever an agent-facing procedure changes: a new or renamed `self_*` / `magic_link_*` / `olano_*` tool, a changed wiring order, a new mode an agent must reason about. Same commit as the tool.
- **architecture** — data flow, environments, tools, config fields, memory, scheduler, channels, security, prompt assembly.
- **commands** — CLI commands, dashboard sections, agent edit/config UI. **The CLI is documented here and nowhere customer-facing.**
- **troubleshooting** — user-visible errors and behaviours, and how they were diagnosed.

The internal three live in the private `olano-ai/cloud` repository (`docs/olano-dev/knowledge/`), not in this one, so they are free to stay as detailed as they are; a change here that needs them updated gets a companion commit there.

### The user guide and the skills never mention the CLI

An agent must never run or recommend the `olano` / `lionclaw` command line: a person in a chat has no shell, and every platform task has a built-in tool (`self_*`, `magic_link_*`, `olano_*`) or a dashboard tab. `tests/test_user_guide_policy.py` pins it — no backticked `olano <verb>` in the guide or the `olano-*` skills — and pins that the guide names the tool families it exists to emphasise. The same rule applies to archetype prompts (`agentfather.json5` included).

Magic links are the default for anything that needs a browser (connectors, MCP sign-in, a key into the vault, a messenger by QR, a file edit, the dashboard on a phone): the family is bound to every agent under the `magic_links` autonomy capability (`config/autonomy_defaults.py`, a second map next to `SELF_CONFIG_TOOL_CAPABILITY`), with the same off switches as every other implicit grant — per-agent `disabled_tools` (Tools tab / `olano_update_agent`), `default_internal_tools: false`, Config → Agent self-configuration, the per-agent Autonomy override — plus the call-time `_capability_gate` in `magic_link_tools.py`. Customer-service agents inherit it off.

### The user guide is the only file that reaches a workspace

`installer._scaffold_system_static_files` writes exactly one entry under `system/knowledge/`, and that is the **only** code that puts content there (`config/workspace.py` and `sync_system_zone` create the directory but write nothing into it). Both provisioning (`scaffold_agent_workspace`) and upgrade (`sync_system_zone`, via `olano update` / `olano agents refresh`) go through it. The upgrade path also **deletes** the three legacy files an older release seeded (`_LEGACY_KNOWLEDGE_FILES`, an explicit list — an operator's own document there survives), and the builder indexes `system/knowledge/` with `sync_directory(delete_removed=True)` so a purged file leaves the `knowledgebase` collection on the next boot instead of staying quotable forever.

A skill that assumes a toolkit declares it: `requires_tools:` in `SKILL.md` frontmatter (`skills/loader.py:compute_gated_skills`) hides the skill from every agent whose effective tool set lacks a listed tool — the same four enforcement points as `disabled_skills` (prompt filter, `delegate_task` registry, `iter_agent_skills`, the `/tools` banner), listed as *gated* with the missing names rather than switchable. It is how the AgentFather playbooks stay out of every other agent's prompt without a per-agent denylist.

Adding a second entry puts that file on every customer box. `tests/test_installer.py::test_scaffold_seeds_only_the_user_guide_into_system_knowledge` asserts the directory holds `USER_GUIDE.md` and nothing else, across both paths — it is guarding a confidentiality boundary, not a naming convention.

Do not bring the internal three back into this repository: it is public, and `[tool.hatch.build.targets.wheel] packages = ["olano"]` means anything under `olano/` additionally ships in the wheel whether or not it is ever seeded. That is how 1.07 MB of module paths, trust-model bypass analysis and defect history once reached every install.

### What must never appear in the user guide

Internal module paths or function names · trust-model or bypass analysis · defect history · model pricing, credit rates or multiplier factors · which infrastructure provider backs managed deployments · per-deployment economics · the provider/model identity behind the `olano:*` tiers (routing is deliberately opaque so it can change) · cloud plan names, machine sizes or credit allowances (the offering changes; point at cloud.olano.ai).

Describe **behaviour and the surfaces that control it**, never the implementation.

The trap this used to guard against is gone: the top tier's display name and its config value are both **Max** now (`olano:max`). The old id `olano:reasoning` was **retired, not aliased**, so a doc that still teaches it produces configs that fail to load — exactly the failure this line used to warn about, with the two spellings swapped. Note that `reasoning_effort` is unrelated and keeps its name.
