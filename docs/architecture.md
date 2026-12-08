# Architecture

## Overview

Agoria is split across two repositories:

- **`agoria`** — the tool (public, pip-installable)
- **`agoria-content`** — your personal study data (private)

The tool repo is a standard Python package installed via `pipx`. The content repo is a plain directory initialized by `study init` and tracked in its own git repository.

## Tool repo layout

```
agoria/
  agoria/           # Python package
    cli/            # Typer CLI commands
    magics/         # IPython magic extensions (%%hint, %%unlock)
    ai/             # Claude API client (Sonnet for hints, Opus for unlock)
    db/             # SQLite access layer
    notebook/       # Session notebook generator
  templates/        # Jupyter notebook templates
  docs/
  pyproject.toml
  LICENSE
  README.md
```

## Content repo layout

```
agoria-content/
  books/            # per-book YAML catalogs (AI-generated from TOC)
  content/          # exercise files as Markdown + YAML frontmatter
    lang_basic_math/
      ch01/
        ex01.md
  sessions/         # dated session notebooks, git-tracked
    2026-12-08-lang-ch3.ipynb
  concepts/
    concepts.yaml   # concept vocabulary, grows incrementally
  study.db          # SQLite progress database
```

Located via the `STUDY_DIR` environment variable.

## Data model

### Exercise file (Markdown + YAML frontmatter)

```markdown
---
book: lang_basic_math
chapter: 3
section: 2
number: 5
difficulty: 2
tags: [induction, integers]
source: "Prove that for all n ≥ 1, ..."
---

Prove that for all $n \geq 1$, $\sum_{k=1}^{n} k = \frac{n(n+1)}{2}$.
```

### Book catalog (YAML)

```yaml
title: Basic Mathematics
author: Serge Lang
slug: lang_basic_math
chapters:
  - number: 1
    title: Numbers and Functions
    sections:
      - number: 1
        title: Integers
        exercises: 12
  - number: 2
    title: ...
```

### SQLite schema (key tables)

- `attempts` — problem_id, session_id, hints_used, rating, unlocked, completed_at
- `sessions` — id, date, notebook_path, committed
- `concept_tags` — problem_id, concept, source (ai|manual), created_at
- `concept_vocab` — slug, label, description, prerequisites (JSON)

## AI integration

### Models

| Action | Model |
|---|---|
| `%%hint` | claude-sonnet-4-6 |
| `%%unlock` | claude-opus-4-6 |
| `study add-book` (TOC parsing) | claude-sonnet-4-6 |
| Concept tag suggestions | claude-sonnet-4-6 |

### Tutor system prompt (guided coach)

The AI tutor is instructed to:
- Ask questions to surface the user's thinking
- Confirm or deny the direction of an approach
- State relevant facts and definitions when asked
- Never provide a complete solution or the next concrete step
- Treat `%%unlock` as an explicit override — explain fully

Conversation history is maintained for the duration of a single problem session and reset on `study open`.

### Session memory

The full conversation (system prompt + problem text + exchange history) is passed on each `%%hint` call. No cross-session memory is injected by default; concept tag history from SQLite can be optionally included in a future iteration.

## Session notebook structure

Generated notebooks follow this cell order:

1. **Problem statement** — read-only Markdown, renders LaTeX
2. **Attempt** — editable Markdown/code cell for scratch work
3. **Hint conversation** — collapsible; each `%%hint` appends here
4. **Unlock cell** — `%%unlock` magic; visually distinct
5. **Reflection** — rating (1–5) + free-text notes; feeds SQLite on `study close`

## CLI design

Built with [Typer](https://typer.tiangolo.com/). Each command is a thin wrapper that delegates to the appropriate module in `agoria/`.

`study close` commits the session notebook via `subprocess` git call. Commit message format: `session: {date} {book} ch{chapter}`.

## Concept graph

Concepts are free-form tags initially. `concepts/concepts.yaml` accumulates entries as the AI suggests them post-completion. Each entry has optional `prerequisites` list (slugs of other concepts). The `study stats` command can surface concept clusters where ratings are consistently low.
