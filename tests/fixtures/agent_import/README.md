# Fixtures for the OpenClaw and Hermes Agent importer

`tests/test_olano_import.py` builds made-up OpenClaw and Hermes Agent homes on
top of these files, so the importer is tested against what those projects
really write rather than against our guess of it.

| File | Copied from | Commit |
|---|---|---|
| `openclaw_templates/*.md` | `openclaw/openclaw`, `docs/reference/templates/` (verbatim) | `6160db086df0ae1bdf4f2a3604bce840f224d3ae` (2026-12-10) |
| `hermes/cli-config.yaml` | `NousResearch/hermes-agent`, `cli-config.yaml.example`, comments and blank lines removed, then its commented-out `mcp_servers` example turned on | `e6c951e777655d43c590bb0da13aa87fc2275d1a` (2026-12-10) |
| `hermes/default_soul.md` | `NousResearch/hermes-agent`, `DEFAULT_SOUL_MD` in `hermes_cli/default_soul.py`, with each em dash written as `{EM_DASH}` (the test puts the character back) | same |

Both projects are MIT licensed: OpenClaw "Copyright (c) 2026 OpenClaw
Foundation", Hermes Agent "Copyright (c) 2025 Nous Research".

When either project changes a template, copy the new file here and update the
hashes the importer uses to recognise untouched templates (`STOCK_NORMALIZED`
in the script); `test_every_upstream_template_is_recognised_as_stock` fails
until both agree.
