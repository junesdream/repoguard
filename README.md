# RepoGuard

RepoGuard is an AI agent that reviews GitHub pull requests for security issues and team rules, and posts a review only after a human approves it.

## Live demo

A live demo is available. It is protected by a password. **Link: to follow.** Ask the maintainer for the password.

## Setup

Requires [uv](https://docs.astral.sh/uv/) and Node 24 or newer.

1. Create the environment file and fill in the values:

   ```bash
   cp .env.example .env
   ```

2. Install the backend dependencies:

   ```bash
   cd backend
   uv sync
   ```

3. Start the API (from `backend/`, with `API_TOKEN` set in `.env`; use one worker only):

   ```bash
   uv run uvicorn repoguard.api.main:app
   ```

4. In a second terminal, install and start the frontend (copy `frontend/.env.example` to `frontend/.env.local` first and set `API_TOKEN` and `UI_PASSWORD`):

   ```bash
   cd frontend
   npm install
   npm run dev
   ```

   Open http://localhost:3000 and log in with any user name and `UI_PASSWORD`.

5. Run the checks (optional):

   ```bash
   cd backend && uv run ruff check . && uv run pytest
   ```

## Human approval

Nothing is posted to GitHub without approval. Every review stops at a human review step, and only an approved finding is posted.

## Docs

- [Decisions](docs/decisions.md): what was built at each step, why, and what was learned.
- [Evaluation](docs/evaluation.md): the labeled test pull requests and the measured results.
