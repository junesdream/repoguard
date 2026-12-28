# Architecture

> Loading and splitting pull requests (`fetch_pr`), retrieving team rules (`load_rules`) and
> running the scanners (`run_scanners`) work. The other steps are planned.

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
