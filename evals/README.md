# Agent evals

The test suite proves the runtime works with a scripted model. These cases ask
the other question: with a real model, does an Olano agent still answer well,
use its tools and find its documents? A changed prompt, tool description or
dependency can break that with every unit test green.

[promptfoo](https://github.com/promptfoo/promptfoo) (MIT) runs and grades the
cases. `olano_provider.py` connects it to the runtime: each case is one turn of
an agent built by `build_agent_async`, in a throwaway home.

| Suite | What it scores | Needs | When it runs |
|---|---|---|---|
| `retrieval.yaml` | The right document for a question worded differently from it | nothing | Pull requests that touch retrieval, and every release |
| `agent.yaml` | Answers, tool use, answers from documents | `OPENAI_API_KEY`, about 4 cents | Every release, and on demand |

## Run it

Node 22.22+ or 24, then:

```bash
make evals                                                     # everything
uv run python evals/run.py agent --filter-pattern documents    # some cases
OLANO_EVAL_MODEL=openai:gpt-5.4-mini uv run python evals/run.py agent
```

A case that fails is run twice more and must pass both times; it is then
reported as `flaky` and does not fail the run. Full results, tool calls
included, are in `evals/results/`.

## Add a case

Add it to `agent.yaml`. `files` puts files in the agent's workspace,
`knowledgebase: true` gives it the documents in `knowledgebase/`. Check what the
agent did (`checks.py`: the tools it called, the files it changed) wherever
that settles it, and use `llm-rubric` only for what needs judgement.

Then break the thing the case protects and watch it fail. A case that has never
failed has not been tested.

## What leaves the machine

Prompts, documents and answers go to the model provider only. promptfoo's usage
reports, update check, sharing and hosted grading are switched off in `run.py`;
it still sends its maker (OpenAI, since March 2026) one "telemetry disabled"
ping per run with its version and the platform.
