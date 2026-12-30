---
name: codebase-inspection
category: engineering
description: "Map an unfamiliar codebase, find definitions and callers by code structure, and make the same change safely across many files (ast-grep)."
---

# Codebase Inspection

A structured approach for orienting yourself in an unfamiliar repository, and
for changing one pattern everywhere it occurs.

## Entry-point discovery

1. Read `README.md` / `CLAUDE.md` / `pyproject.toml` for the project overview and commands.
2. Find the main CLI entry (`pyproject.toml [project.scripts]` or `__main__.py`).
3. Trace the top-level data flow from CLI → core → persistence.

## Pick the search

| Question | Use |
|---|---|
| Where does this word appear, in any file? | the `grep` tool, or `rg` |
| What is defined in this file or folder? | `ast-grep outline` |
| Who calls this function, with which arguments? | `ast-grep run` |
| Which calls are missing an argument, or sit inside something? | `ast-grep scan --inline-rules` |

`rg` matches text; `ast-grep` matches parsed code, so it finds a call spread over
several lines and skips the same words in comments and strings. It runs through
the shell. If `command -v ast-grep` finds nothing, `pip install ast-grep-cli`
installs it; without a shell, use the `grep` tool.

## Map the symbols

```bash
ast-grep outline src/server.py        # classes, functions, methods, with line numbers
ast-grep outline src/                 # what each file exports
ast-grep outline --items imports src/server.py
```

Outline a large file before reading it, then read only the lines you need.

## Find calls

```bash
ast-grep run -l py -p 'load_config($$$ARGS)' src/
ast-grep run -l ts -p 'useEffect($FN, [])' src/
ast-grep run -l py -p 'load_config($$$ARGS)' --files-with-matches .
```

- `$X` matches exactly one node, `$$$X` any number of them (including none).
- **Put the pattern in single quotes.** In double quotes the shell replaces `$X`
  and `$$` before ast-grep sees them, and the search finds nothing.
- Exit code 1 with no output means no match, not a failure. Do not repeat the
  command unchanged.
- `load_config($$$A)` does not match `self.load_config(...)`; search
  `$OBJ.load_config($$$A)` too. An import, an alias or a name in a string is
  text: check those with `rg`.
- To find a definition, use `outline`. A pattern such as `def $F($$$A): $$$B`
  misses functions that declare a return type.
- `.tsx` files need `-l tsx`; `-l ts` skips them.

Conditions on where a match sits, or on what it lacks, need a rule:

```bash
ast-grep scan --report-style short --inline-rules '
id: no-timeout
language: Python
message: subprocess.run without a timeout
rule:
  pattern: subprocess.run($$$ARGS)
  not:
    has: {kind: keyword_argument, regex: "^timeout=", stopBy: end}
' src/
```

`inside:` takes the same form as `has:`. When a pattern finds nothing you expected,
add `--debug-query=ast` to see how it was parsed.

## Change a pattern everywhere

1. **Start clean.** `git status` first, so the rewrite is the only change in the
   diff and `git restore` can undo it.
2. **Preview.** With `-r` and without `-U` it prints a diff and writes nothing:

   ```bash
   ast-grep run -l py -p 'old_name($$$A)' -r 'new_name($$$A)' src/
   ```

3. **Read the preview.** Narrow the path or the pattern until every hunk is
   wanted. If the change was not asked for, or reaches more files than the
   person expects, show them the count and an example before going on.
   To add an argument, put it before `$$$ARGS`, or after a first `$X`. Added at
   the end, it breaks every call that has a trailing comma (`a, b,, new=1`).
4. **Apply** the same command with `-U` added. Never use `-i`: it waits for a
   keyboard.
5. **Finish by hand.** Rename the definition, imports, docs and strings
   (`rg old_name` lists what is left).
6. **Check.** Run the project's formatter (a rewritten multi-line call loses its
   line layout), which also catches a rewrite that no longer parses, then its
   tests, then read `git diff`.

For one or two places, `edit_file` is simpler.

## Architecture map checklist

- [ ] Entry points
- [ ] Config / settings model
- [ ] Core data model (dataclass / Pydantic model)
- [ ] Persistence layer (DB, files, cache)
- [ ] External integrations (HTTP, queue, LLM)
- [ ] Test fixtures / mocks
