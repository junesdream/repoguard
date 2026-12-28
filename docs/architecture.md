# Architecture

> All steps and the graph that connects them work, used from the command line. A web frontend
> does not exist yet.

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
