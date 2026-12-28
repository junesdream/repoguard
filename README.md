# RepoGuard

An AI agent that reviews GitHub pull requests for security issues and team rules.

**Problem:** code reviews take time, and security and team rules are easy to miss.

**Approach:** every finding will carry a file, a line and a source (a quoted team rule or an
OWASP ID). Code checks that the quotes exist, and nothing is posted before a human approves it.

> Status: early development. Loading a pull request, splitting its diff, loading the team rules,
> running the scanners and the review agent work. Its findings are not verified yet, and the rest of
> the review pipeline is planned.

## Setup

Requires [uv](https://docs.astral.sh/uv/).

```bash
cp .env.example .env
cd backend
uv sync
uv run ruff check .
uv run pytest
```

## Docs

- [Architecture](docs/architecture.md)
- [Decisions](docs/decisions.md)
- [Evaluation](docs/evaluation.md)
