# agoria

A personal math self-study system built around active problem-solving.

*Agoria* is a portmanteau of **agoge** (disciplined training) and **aporia** (productive struggle) — the tool is designed to coach you through the stuck moments in dense mathematical texts using Claude as a Socratic tutor inside Jupyter notebooks.

## What it is

Agoria is a CLI tool and Jupyter magic extension for self-studying mathematics and logic. It is built for books like:

- Serge Lang — *Basic Mathematics*
- Jay Cummings — *Proofs* and *Real Analysis*
- Patrick Hurley — *A Concise Introduction to Logic*
- Deisenroth, Faisal, Ong — *Mathematics for Machine Learning*
- Assorted Dover Books on Mathematics

The core loop: open a problem, struggle with AI coaching, rate your performance, build a record of your learning.

## How it works

Agoria is split into two repositories:

- **`agoria`** (this repo, public) — the CLI tool, Jupyter magics, AI client, notebook templates
- **`agoria-content`** (private) — your books, exercises, session notebooks, progress database

Your study content is yours and stays private. The tool is shared.

### Session flow

```
$ study open lang ch3 ex5
```

Agoria surfaces a warm-up problem flagged from a previous session, then generates a dated Jupyter notebook. Inside the notebook:

```python
%%hint
I'm trying induction but I can't pin down the base case.
```

```python
%%unlock
# Deliberate — shows a full solution explanation via Claude Opus
```

After completing a problem, rate it (1–5) and add a reflection note. Agoria logs your rating, notes, and hint count to a local SQLite database. Concept tags can be attached manually via `study tag`.

### CLI commands

| Command | Description |
|---|---|
| `study init` | Scaffold a new content repo |
| `study open [book] [ch] [ex]` | Launch a session notebook |
| `study close` | Commit the session notebook to git |
| `study stats [--weak] [--book]` | Progress overview |
| `study add-book` | AI-assisted book onboarding from TOC |
| `study review` | Open a targeted weak-spot session |
| `study tag <problem> <concept>` | Manually tag a problem |
| `study log` | Recent session history |

## Installation

### Docker (recommended)

The easiest way to run Agoria is via Docker. No Python setup required.

**1. Create a `.env` file with your Anthropic API key:**

```bash
cp .env.example .env
# edit .env and paste your key
```

**2. Run with Docker Compose** (edit `CONTENT_REPO` to point at your content repo):

```bash
CONTENT_REPO=~/agoria-content docker compose up
```

Then open `http://localhost:8888` in your browser.

Alternatively, run with a plain `docker run`:

```bash
docker run --rm -p 8888:8888 \
  -v ~/agoria-content:/home/jovyan/study \
  -v ~/.gitconfig:/home/jovyan/.gitconfig:ro \
  --env-file .env \
  ghcr.io/berni-b/agoria:latest
```

Or pass the key directly (note: key will appear in shell history):

```bash
docker run --rm -p 8888:8888 \
  -v ~/agoria-content:/home/jovyan/study \
  -v ~/.gitconfig:/home/jovyan/.gitconfig:ro \
  -e ANTHROPIC_API_KEY=sk-ant-... \
  ghcr.io/berni-b/agoria:latest
```

### pip / pipx

```bash
pipx install agoria
```

Set the required environment variables:

```bash
export STUDY_DIR=~/agoria-content
export ANTHROPIC_API_KEY=your_key_here
```

Add both to your shell profile (`~/.bashrc`, `~/.zshrc`, etc.).

Then bootstrap a new content repo:

```bash
study init
```

## Content repo structure

```
agoria-content/
  books/          # per-book YAML catalogs
  content/        # exercise .md files organised by book/chapter
  sessions/       # git-tracked session notebooks
  concepts/       # concepts.yaml, grows over time
  study.db        # SQLite progress database
```

## Evaluation

The `eval/` directory contains a small benchmark that measures how well the COACH_SYSTEM prompt performs against a zero-shot baseline on proof-tutoring scenarios.

### What it measures

Each scenario is a YAML file with a proof problem, a student stuck-message, and a reference key insight. For every scenario the runner calls:

- **System** — Agoria's `COACH_SYSTEM` prompt (claude-sonnet-4-6)
- **Baseline** — zero-shot Claude with no system prompt (claude-sonnet-4-6)

An Opus judge scores both responses on three dimensions:

| Metric | Type | Description |
|---|---|---|
| `hint_quality` | 1–5 | 5 = precise Socratic nudge; 1 = unhelpful |
| `leakage` | bool | true = key step given away |
| `correct_math` | bool | false = mathematical error in response |

### Scenarios

17 original proof scenarios across five techniques:

| Technique | Count |
|---|---|
| Induction | 4 |
| Direct | 4 |
| Contradiction | 3 |
| Contrapositive | 3 |
| Combinatorial | 3 |

### Running the eval

```bash
# first time only — build the image
docker compose build eval

# dry-run (lists scenarios, no API calls)
docker compose run --rm eval --dry-run

# full run
docker compose run --rm eval
```

Requires `ANTHROPIC_API_KEY` in your `.env` file. Results are written to `eval/results/` as a timestamped JSON file and a PNG report (git-ignored). The PNG shows hint quality and leakage rate by technique, system vs baseline.

Options:

```
--scenarios GLOB   Glob for scenario YAML files (default: eval/scenarios/*.yaml)
--output DIR       Directory for result files (default: eval/results)
--dry-run          List scenarios without making API calls
```

### Latest results

Run on 2026-12-09 — 17 scenarios, zero parse errors.

![Eval report: hint quality and leakage rate by technique](docs/eval-report.png)

| Technique | N | SysQ | BaseQ | ΔQ | SysLeak | BaseLeak |
|---|---|---|---|---|---|---|
| combinatorial | 3 | 4.7 | 4.0 | +0.7 | 0% | 100% |
| contradiction | 3 | 4.7 | 4.7 | +0.0 | 0% | 33% |
| contrapositive | 3 | 5.0 | 4.0 | +1.0 | 0% | 67% |
| direct | 4 | 5.0 | 4.5 | +0.5 | 0% | 25% |
| induction | 4 | 4.2 | 4.0 | +0.2 | 0% | 50% |
| **OVERALL** | **17** | **4.7** | **4.2** | **+0.5** | **0%** | **53%** |

The judge detected no leakage in this run (0% across all 17 scenarios) while lifting hint quality by +0.5 on average. The zero-shot baseline produces reasonable hints (4.2 avg) but reveals the key insight in more than half of cases — worst on combinatorial problems (100% leakage), where it consistently names and walks through the Pigeonhole Principle rather than nudging the student toward it. Induction is the weakest area for both: hints score lower than other techniques, suggesting room for prompt improvement there.

## License

MIT
