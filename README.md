# RepoGuard

An AI agent that reviews GitHub pull requests for security issues and team rules.

**Problem:** code reviews take time, and security and team rules are easy to miss.

**Approach:** every finding will carry a file, a line and a source (a quoted team rule or an
OWASP ID). Code checks that the quotes exist, and nothing is posted before a human approves it.

> Status: early development. The review pipeline, including human approval and posting, works
> from the command line, over an HTTP API and in a web frontend.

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

## Web frontend

Requires Node 24 or newer. The API above has to run.

```bash
cd frontend
cp .env.example .env.local   # set API_TOKEN (as in .env) and UI_PASSWORD
npm ci
npm run dev                  # http://localhost:3000
```

The browser asks for a login: any user name and `UI_PASSWORD`. For production use
`npm run build` and `npm start`, behind HTTPS, because Basic auth sends the password with
every request.

Checks, as in CI:

```bash
npm run lint
npm run typecheck
npm test
npm run build
```

## Docs

- [Architecture](docs/architecture.md)
- [Decisions](docs/decisions.md)
- [Evaluation](docs/evaluation.md)
