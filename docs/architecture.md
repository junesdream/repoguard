# Architecture

> All steps and the graph that connects them work, used from the command line, the HTTP API or
> the web frontend.

```mermaid
flowchart LR
    fetch_pr --> load_rules --> run_scanners --> review_agent --> verify --> human_review --> post_comments
```

| Node | Type | Task |
|---|---|---|
| `fetch_pr` | Code | Load the PR and split the diff into hunks with line numbers |
| `load_rules` | Code | Load `CONTRIBUTING.md` and `AGENTS.md`, one chunk per rule, store in Chroma |
| `run_scanners` | Code | Run detect-secrets and bandit on the changed lines as evidence |
| `review_agent` | LLM | Judge the diff and return structured findings |
| `verify` | Code | Check lines, quotes and OWASP IDs, mark failures as `unverified` |
| `human_review` | Human | Approve or reject each finding (LangGraph `interrupt`) |
| `post_comments` | Code | Post one PR review with the approved comments |

The workflow is fixed, with a single LLM node. Loading, checking and posting stay deterministic
and testable, and the LLM only decides where judgment is needed.

The graph lives in `repoguard.graph`. It stops at `human_review` and can be resumed by another
process:

```
python -m repoguard.cli review <PR-URL>     # runs up to the interrupt, prints a review-id
python -m repoguard.cli decide <review-id>  # asks y/N per verified finding, then posts
```

- **State:** the results of the nodes, saved in `data/checkpoints.db` under the review-id. Only
  the types in `STATE_TYPES` are rebuilt from it. Clients, model, tokens and the rule index are
  passed to `build_graph` and never saved. The database holds the diff and the code quotes in
  plain text.
- **Approval:** the resume value maps the finding index, as a string, to `true` or `false`.
  A missing index is rejected. Unverified findings are shown but never posted. Without a
  verified finding, the graph ends after `verify`.
- **Posting:** one review with event `COMMENT` on the reviewed commit. A hidden marker with the
  review-id prevents a second post. If the pull request has new commits, nothing is posted.

## API

`repoguard.api` puts FastAPI on the same graph. `repoguard.workflow` holds what it shares with
the command line: graph setup, the stage of a review, resuming and safe error messages.

| Endpoint | Result |
|---|---|
| `POST /reviews` `{"pr_url": ...}` | `202 {"review_id": ...}`, the graph runs in the background |
| `GET /reviews/{id}/events` | Server-sent events, from the first one |
| `POST /reviews/{id}/decision` `{"decisions": {"0": true}}` | `{"review_url": ...}` |

| Event | Data |
|---|---|
| `progress` | `node`: a finished node |
| `findings` | `findings` (with `index`, `verified`, `problems`), `skipped_files`, `failed_files`, `missing_files` |
| `done` | `review_url`, `null` if nothing was posted |
| `error` | `message` |

- **Stream:** it ends when the run stops: at the interrupt, at the end or with an error. After a
  decision, connect again to get `done`. A browser `EventSource` reconnects on its own, so close
  it after `findings` or `error`. It also uses `error` for connection problems, without data.
- **Retry:** after a failed post (502), send the same decisions again. Other ones are refused
  with a 409 that names the saved ones.
- **Restart:** `findings` and `done` come from the checkpoint. `progress` events are not repeated.
  An interrupted run is an `error`.
- **Access:** every request needs `Authorization: Bearer <API_TOKEN>`. Without `API_TOKEN`, all
  are refused. Only pull requests of `ALLOWED_REPO` are reviewed and posted to. There are no
  docs pages.
- **Limits:** one review at a time. The locks live in the process, so run one worker, and do not
  run `decide` on the command line for a review that the API is posting. Shutting down waits for
  a running review.

## Web frontend

`frontend/` is a Next.js app with one page. The browser only talks to Next.js, which adds the API
token and forwards to the backend.

```mermaid
flowchart LR
    Browser -- "Basic auth" --> Next["Next.js route handlers"] -- "Bearer API_TOKEN" --> API["FastAPI"]
```

| Route handler | Backend |
|---|---|
| `POST /api/reviews` | `POST /reviews` |
| `GET /api/reviews/[id]/events` | `GET /reviews/{id}/events`, streamed through |
| `POST /api/reviews/[id]/decision` | `POST /reviews/{id}/decision` |

- **Settings:** `API_TOKEN`, `BACKEND_URL` and `UI_PASSWORD`, read on the server only.
- **Access:** `proxy.ts` asks for `UI_PASSWORD` on every request, and each route handler checks
  it again. Without `UI_PASSWORD` or `API_TOKEN`, everything is refused. Ids must be 32 hex
  characters. POSTs need `Content-Type: application/json` and, if the browser sends
  `Sec-Fetch-Site`, it must be `same-origin`. Other sites cannot put the page in a frame.
- **Page:** the review id is in the URL (`?id=`). The events are read once with `fetch`, without
  reconnecting. An early end of the stream is an error with a "Reload" button.
- **Errors:** after a 502, the decisions are locked and can be sent again. The frontend uses
  503 for its own failures, for example an unreachable backend.
- **Limits:** the events route runs for at most 300 seconds on platforms that apply
  `maxDuration`. There is no limit on failed logins, so use a long random password.
