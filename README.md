# RepoGuard

RepoGuard is an AI agent that reviews GitHub pull requests for security issues and team rules, and posts a review only after a human approves it.

![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white) ![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3C?logo=langchain&logoColor=white) ![Next.js](https://img.shields.io/badge/Next.js-000000?logo=nextdotjs&logoColor=white) ![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)

## Architecture

```mermaid
flowchart LR
    fetch_pr --> load_rules --> run_scanners --> review_agent --> verify --> human_review --> post_comments
```

The workflow is a fixed LangGraph graph with a single LLM node (`review_agent`). Loading, checking and posting are deterministic code. A person decides at `human_review`. Details: [docs/architecture.md](docs/architecture.md).

## Features

| Feature | What it does |
| --- | --- |
| Security review | Finds security issues in the diff and cites the matching OWASP Top 10:2025 category |
| Team rules | Reads `CONTRIBUTING.md` and `AGENTS.md`, splits them into one chunk per rule, and retrieves the relevant rules from Chroma |
| Scanner evidence | Runs detect-secrets and bandit on the changed lines and passes the results to the agent |
| Verification | Checks line numbers, code quotes and OWASP IDs; failed findings are shown but never posted |
| Human approval | Each finding is approved or rejected by a person before anything is posted |
| Single review | Posts one GitHub review with the approved comments, once per review |
| CLI and API | Runs reviews from the command line or through a FastAPI server with server-sent events, protected by a bearer token |
| Web frontend | A Next.js page that starts a review, shows its progress and collects the decisions |

![Review findings](docs/screenshots/screenshot-review-findings.png)

## Demo

[Watch the demo video](https://github.com/junesdream/repoguard/raw/main/docs/demo.mp4)

## Quickstart

Requires [uv](https://docs.astral.sh/uv/) and Node 24 or newer.

**Terminal 1: backend**

```bash
cp .env.example .env            # set API_TOKEN and the other values
cd backend
uv sync
uv run uvicorn repoguard.api.main:app   # use one worker only
```

**Terminal 2: frontend**

```bash
cd frontend
cp .env.example .env.local      # set API_TOKEN
npm install
npm run dev
```

Open http://localhost:3000.

## Evaluation

The agent is tested on 12 labeled pull requests (run of 2026-12-28):

- **Recall:** 100% for the agent, 54% for a single-prompt baseline without rules, scanners or verification
- **False positives on clean PRs:** 0

Twelve cases are a small sample, so read these numbers as a first measurement. Method, data and full results: [docs/evaluation.md](docs/evaluation.md).

## Known limitations

- **Python only:** only Python files are reviewed.
- **No GitHub App:** there is no installation flow. The backend is configured for one repository (`ALLOWED_REPO`).
- **Render free tier sleeps:** the demo service on Render's free plan goes to sleep when idle, so the first request after a pause is slow.

## Documentation

| Document | Content |
| --- | --- |
| [Architecture](docs/architecture.md) | Graph nodes, state, API endpoints and the web frontend |
| [Decisions](docs/decisions.md) | What was built at each step, why, and what was learned |
| [Evaluation](docs/evaluation.md) | Labeled test pull requests, metrics and measured results |

**RainbowDev** (@junesdream) – AI Engineering • Software & Full-Stack Development • Electronic 
