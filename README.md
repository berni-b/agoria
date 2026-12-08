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

After completing a problem, rate it (1–5) and add a reflection note. Agoria logs hints used, your rating, and AI-suggested concept tags to a local SQLite database.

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

```bash
pipx install agoria
```

Set the `STUDY_DIR` environment variable to your content repo:

```bash
export STUDY_DIR=~/agoria-content
```

Then bootstrap a new content repo:

```bash
study init
```

## Configuration

Agoria requires an Anthropic API key:

```bash
export ANTHROPIC_API_KEY=your_key_here
```

Add both variables to your shell profile (`~/.bashrc`, `~/.zshrc`, etc.).

## Content repo structure

```
agoria-content/
  books/          # per-book YAML catalogs
  content/        # exercise .md files organised by book/chapter
  sessions/       # git-tracked session notebooks
  concepts/       # concepts.yaml, grows over time
  study.db        # SQLite progress database
```

## License

MIT
