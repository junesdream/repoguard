# RepoGuard

An AI agent that reviews GitHub pull requests for security issues and team rules.

**Problem:** code reviews take time, and security and team rules are easy to miss.

**Approach:** every finding will carry a file, a line and a source (a quoted team rule or an
OWASP ID). Code checks that the quotes exist, and nothing is posted before a human approves it.

> Status: early development. The review pipeline, including human approval and posting, works
> from the command line and over an HTTP API. A web frontend does not exist yet.

## Setup

Requires [uv](https://docs.astral.sh/uv/).

```bash
cp .env.example .env
cd backend
uv sync
uv run ruff check .
uv run pytest
```

To run the API, set `API_TOKEN` in `.env`. Use one worker only.

```bash
uv run uvicorn repoguard.api.main:app
```

## Docs

- [Architecture](docs/architecture.md)
- [Decisions](docs/decisions.md)
- [Evaluation](docs/evaluation.md)
