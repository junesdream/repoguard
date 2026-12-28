# Decisions

Oldest first. Each step records What, Why, Alternative and Learned.

## Step 0: Project setup

**What:** Monorepo with a `backend/` package (uv, src layout), ruff, pytest and GitHub Actions.
Settings come from `.env` through pydantic-settings.

**Why:**
- The src layout makes tests import the installed package, not files that happen to be in the
  working directory.
- `uv.lock` and `uv sync --locked` give CI the same versions as a local machine.
- Ruff also runs the bandit rules (`S`), so RepoGuard's own code meets a basic security check.
- API keys are optional and stored as `SecretStr`. CI runs without secrets, and keys do not show
  up in logs.
- CI has read-only permissions, and its actions are pinned to a commit.

**Alternative:** Separate repos for backend and frontend. Rejected, because one repo is easier to
review and one pull request can change both sides.

**Learned:** An empty `GITHUB_TOKEN=` in a copied `.env` is read as an empty string, not as
missing. `env_ignore_empty=True` fixes this.

## Step 1: Test cases first

**What:** 12 labeled pull requests in `backend/evals/cases/`, the metrics in
[evaluation.md](evaluation.md), and a test that checks every case. The team rules live in
[repoguard-demo](https://github.com/junesdream/repoguard-demo).

**Why:**
- The labels are fixed before the agent exists, so they cannot be bent to fit its output.
- The evals use a frozen copy of the demo repo. They run offline, and a later change in the demo
  repo cannot shift line numbers.
- Some cases need judgment, not only scanners: no scanner reports the missing owner check (04),
  the SQL in 08 breaks a rule but is safe, and bandit warns about correct code in 12.
- The test applies each diff and compares every label with the changed line, because a wrong label
  would look like a mistake of the agent.

**Alternative:** Run the evals against live pull requests on GitHub. Rejected, because results
would depend on the network, the API limit and later edits. Real pull requests are only for the
demo.

**Learned:** A rule such as "every function needs a test" makes labels unclear, since almost every
case would break it. The demo rules only cover what can be seen in a changed line.

## Step 2: Load pull requests and diffs

**What:** `repoguard.github` loads a pull request from its URL and splits the diff with `unidiff`
into files, hunks and lines numbered as in the new file. Only Python files are kept. The client
only sends GET requests.

**Why:**
- The API returns the same diff format as the eval cases, so one parser serves both.
- Skipped files (deleted, binary, not `.py`) stay visible in `skipped_files`. An unchecked file
  must not look like a clean one.

**Alternative:** The endpoint `/pulls/{n}/files`. It returns one patch per file as JSON, which is
a second format beside the eval cases and has to be paged.

**Learned:**
- Git quotes and escapes non-ASCII file names (`"b/sch\303\266n.py"`), and `unidiff` keeps them
  that way. Without decoding, `schön.py` would be skipped as not being a Python file.
- An HTTP error for an illegal header quotes the header, which can be the token. The client drops
  the original error instead of chaining it.

## Step 3: Retrieve team rules

**What:** `repoguard.rules` loads `CONTRIBUTING.md` and `AGENTS.md`, stores one chunk per rule in
Chroma and finds the rules for each changed file from its added lines.

**Why:**
- A small `CONTRIBUTING.md` would also fit into the prompt as a whole. Retrieval gives each file
  only the relevant rules, every rule has an ID and a text to quote, and it scales to a whole
  `docs/` folder.
- Rules come from the base commit, so a pull request cannot change the rules it is reviewed
  against.
- The embedding runs locally: free, without a key, and with the same result in CI.

**Alternative:** Embeddings from an API. Rejected, because they need a key and cost money, and CI
runs without secrets.

**Learned:**
- In case 10, `# nosec` gets lost next to the code: a query with the code alone ranks AGENT-01 8th
  of 10. The comment as its own query ranks it 1st.
- `MarkdownHeaderTextSplitter` merges neighboring sections with the same heading, so a copied rule
  would vanish without an error. Splitting line block by line block keeps both.
- `tokenize` cannot finish a line such as `run(  # nosec`, but it returns the comment before the
  error, so that comment is kept.

## Step 4: Scanners as evidence

**What:** `repoguard.scanners` runs detect-secrets and bandit over the changed Python files and
keeps the hits on added lines. A hit is evidence for the LLM, not yet a finding.

**Why:**
- Existing scanners instead of own regular expressions.
- The LLM judges, because scanners can be wrong (case 12) and cannot see logic errors (case 04).
- The pull request cannot switch the scanners off: `# nosec` and `# pragma: allowlist secret`
  are ignored, the files get own names, and bandit only parses them.
- The diff and the files come from the same commit.

**Alternative:** Ask for the head SHA again after loading the diff and stop if it changed.
Rejected, because the compare endpoint avoids the problem altogether.

**Learned:**
- The message of bandit for a hardcoded password (B105 to B107) quotes the password, so it is
  replaced.
- A lone `\r` is a line break for Python but not for git. It shifts the line numbers of the
  scanners away from the added lines, so they are mapped back to the lines of git.

## Step 5: Review agent

**What:** `repoguard.review` gives an LLM the diff, the retrieved team rules and the scanner
evidence, and gets structured findings back. The agent can search the rules and read lines of
Python files, at most 8 model calls per review. `evals/run_cases.py` runs single eval cases.

**Why:**
- One agent node, because only this step needs judgment.
- Prompt injection: everything the pull request controls stands in a data block with a random
  delimiter, and the system prompt says never to follow instructions inside it. This lowers the
  risk, it does not remove it.
- The LLM chooses the path for `get_file_context`, so only relative `.py` paths are read. Otherwise
  an injected comment could make us request other API URLs with our token.
- A review that hits a limit or returns no result raises `ReviewError`. It must not look like a
  review without findings.
- The model is now `openai/gpt-6-luna`, because `gpt-5-mini` was shut down on 2026-12-11. GPT-6
  rejects tools together with reasoning on Chat Completions, so the Responses API is used.

**Alternative:** One LLM call with the diff and no tools. It becomes the baseline in P7.

**Learned:**
- File names come from the pull request too. Outside the data block, the files are only referred to
  by number.
- The Responses API of OpenRouter is stateless, so `store=False` is needed. Without it, LangChain
  refers back to earlier items by ID.

## Step 6: Verify

**What:** `verify` in `repoguard.review` checks every finding with plain Python: the file is
changed, the line is added, the code quote equals that line, and the source is an OWASP ID or a
retrieved rule that contains the rule quote. Only whitespace is normalized.

**Why:**
- Code checks the evidence, not the LLM that reported it.
- Failures stay visible: a finding is marked as unverified with its problems, never dropped or
  corrected.

**Alternative:** `difflib` with a similarity threshold. Rejected, because two lines that differ
only in `shell=True` and `shell=False` are about 90 % similar and would pass.

**Learned:** Verify proves that the line and the quote exist, not that the reasoning is right. A
verified finding can still be wrong.

## Step 7: Baseline and eval

**What:** `evals/run_eval.py` runs the agent and a baseline (one LLM call with the diff) on all
cases and computes the metrics of [evaluation.md](evaluation.md) in `evals/metrics.py`. It reports
tokens and runtime, saves every finding, compares with the last complete run and writes the table
into the docs.

**Why:**
- The numbers need something to compare with. The baseline shows what rules, scanners, tools and
  verification add together.
- The metrics are plain Python with tests, so no LLM grades another one.
- "Verified only" is a filter on the agent run, so it shows what verification changes without
  further calls or another random run.
- A run with a failed case is marked as incomplete, is not used for comparison and does not change
  the docs. A missing result must not look like a review without findings.
- The baseline gets the same data block against prompt injection as the agent. Without it, the
  injection case would compare two differences at once.

**Alternative:** An LLM as judge that decides whether a finding fits a label. Rejected, because it
costs more and adds its own errors. Matching by file, category, line and rule ID can be repeated.

**Learned:**
- `with_structured_output` returns `None` when the model answers without the tool call, and raises
  when the arguments do not fit the schema. Both have to become an error, not an empty list.
- The result of one run is one sample. A small difference to the last run may be chance.

## Step 8: Graph, human approval and posting

**What:** `repoguard.graph` connects all steps as a LangGraph `StateGraph` with a SQLite
checkpointer. `repoguard.cli` has `review`, which stops before anything is posted, and `decide`,
which asks for each verified finding and posts the approved ones as one PR review.

**Why:**
- A person decides what gets posted. The LLM can be wrong even when a finding is verified.
- The checkpoint lets the decision happen later, in another process, without paying for the
  review a second time. A failed post is repeated by running `decide` again.
- `human_review` only calls `interrupt()`, because the node runs again from the start on resume.
- The comment has no code quote, which could contain a secret. Text of the LLM is defused (no
  mentions, HTML, links or images), and the terminal output has no control characters.
- Before posting, the client looks for the marker of this review and then compares the head.
  In this order, a retry after a lost response still finds the review if someone pushed since.

**Alternative:** Ask for approval in the same run with `input()`. Rejected, because the result
would be lost when the process ends, and a web frontend needs the two steps apart.

**Learned:**
- `Command(resume={0: True})` raises a `TypeError`: LangGraph checks whether the keys of a dict
  are interrupt IDs and expects strings. The finding index is therefore passed as a string.
- The checkpoint serializer needs an explicit list of own types (`allowed_msgpack_modules`),
  otherwise it warns and, in a later version, may refuse to load them.
- Defusing does not remove a secret that the LLM repeats in its reason. The person who approves
  has to check this.

## Step 9: API with server-sent events

**What:** `repoguard.api` starts reviews, streams their progress and takes the decisions, on the
same graph and checkpoint database as the command line. The shared parts moved to
`repoguard.workflow`.

**Why:**
- The frontend needs the two steps of Step 8 over HTTP, and a review takes long enough to show
  progress.
- SSE, because the data only flows from the server to the client.
- The API will be public, and a review costs money and can post to GitHub. So there is one token,
  one allowed repository and one review at a time. One at a time is also needed because
  detect-secrets has global settings.
- The token is checked in a middleware, before the body is read, and no new route can forget it.
- Only error messages of RepoGuard itself reach the client. Others show the type only.
- What follows the progress is built from the checkpoint, so it is the same after a restart.

**Alternative:**
- WebSockets. Rejected, because the client has nothing to send during a review.
- A task queue with workers. Rejected, because one review at a time needs only a thread.
- `BackgroundTasks` of FastAPI. It ties the run to the request, and `TestClient` waits for it, so
  "a second review while one runs" could not be tested.

**Learned:**
- The command line showed every `ValueError` message, but libraries raise subclasses of it. Own
  input errors are now `InputError`.
- A stream has already sent status 200, so an unknown id has to be rejected in a dependency.
- LangGraph saves the decisions before posting, so a retry can only post those. A retry with
  other decisions gets a 409 that names the saved ones. Ignoring the new ones could post a
  finding that the person had just rejected.

## Step 10: Web frontend

**What:** `frontend/` is a Next.js 16 app with TypeScript and Tailwind. One page starts a review,
shows its progress and findings, and sends the decisions.

**Why:**
- Approving findings is easier to read and click than to answer in a terminal.
- Route handlers sit between browser and backend, so the API token stays on the server.
- The site will be public, so it has its own password. Basic auth needs no login page, session
  or library. The route handlers check it too, so a mistake in `proxy.ts` does not open them.
- The browser sends the Basic auth password also with requests that other sites cause. POSTs are
  therefore checked for `Sec-Fetch-Site` and the content type.
- The text of findings comes from an LLM that reads untrusted code. React renders it as text.
- No UI or state library: one page does not need one.

**Alternative:**
- `EventSource`. Rejected, because it reconnects on its own after the stream ends and cannot
  tell an early end from the normal one.
- The browser calls the backend directly. Rejected, because it would need the token.
- Server Actions for the POSTs. Route handlers make the three allowed calls explicit.

**Learned:**
- `next dev` writes `AGENTS.md` into the project unless `agentRules` is `false`.
- The template of create-next-app ignores all `.env*` files, also `.env.example`.
- A 502 means "posting failed, the decisions are saved". The frontend must not use it for its
  own errors, or the page would lock decisions that were never saved.
