"""Run the review agent: one LLM with tools to look up rules and code."""

import secrets
from collections.abc import Callable

from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware
from langchain.agents.middleware.model_call_limit import ModelCallLimitExceededError
from langchain.agents.structured_output import ToolStrategy
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_core.tools import BaseTool, tool
from langchain_openai import ChatOpenAI

from repoguard.config import Settings
from repoguard.github.diff import ChangedFile
from repoguard.review.prompts import system_prompt, user_prompt, wrap_untrusted
from repoguard.review.schemas import ReviewOutput, ReviewResult
from repoguard.rules.index import RuleIndex
from repoguard.rules.loader import Rule
from repoguard.scanners.schemas import Evidence

OPENROUTER_URL = "https://openrouter.ai/api/v1"
TIMEOUT_SECONDS = 120.0
MAX_RETRIES = 2
MAX_MODEL_CALLS = 8
MAX_PROMPT_CHARS = 60_000
MAX_CONTEXT_LINES = 200
MAX_CONTEXT_CHARS = 8_000


class ReviewError(Exception):
    """The review did not finish, so nothing is known about the pull request."""


def build_model(settings: Settings) -> ChatOpenAI:
    if settings.openrouter_api_key is None:
        raise ReviewError(
            "OPENROUTER_API_KEY is not set. Add it to .env in the repo root, see .env.example."
        )
    return ChatOpenAI(
        model=settings.openrouter_model,
        api_key=settings.openrouter_api_key,
        base_url=OPENROUTER_URL,
        # GPT-6 rejects tools together with reasoning on the Chat Completions API.
        use_responses_api=True,
        # OpenRouter stores no responses, so later calls must not refer to earlier items by ID.
        store=False,
        timeout=TIMEOUT_SECONDS,
        max_retries=MAX_RETRIES,
    )


def review(
    model: BaseChatModel,
    files: list[ChangedFile],
    evidence: list[Evidence],
    index: RuleIndex,
    read_file: Callable[[str], str | None],
) -> ReviewOutput:
    """read_file returns a file of the repository at the head commit, or None if there is none."""
    if not files:
        return ReviewOutput(findings=[], retrieved_rules=[])
    token = secrets.token_hex(16)
    file_rules = [index.rules_for_file(file) for file in files]
    seen = {rule.id: rule for rules in file_rules for rule in rules}
    system = system_prompt(token)
    prompt = user_prompt(files, evidence, file_rules, token)
    length = len(system) + len(prompt)
    if length > MAX_PROMPT_CHARS:
        raise ReviewError(f"The prompt has {length} characters, the limit is {MAX_PROMPT_CHARS}")

    agent = create_agent(
        model,
        tools=_build_tools(index, read_file, seen, token),
        system_prompt=system,
        response_format=ToolStrategy(ReviewResult),
        middleware=[ModelCallLimitMiddleware(run_limit=MAX_MODEL_CALLS, exit_behavior="error")],
    )
    try:
        state = agent.invoke({"messages": [HumanMessage(prompt)]})
    except ModelCallLimitExceededError as error:
        raise ReviewError(f"No result after {MAX_MODEL_CALLS} model calls") from error
    result = state.get("structured_response")
    if result is None:
        raise ReviewError("The model stopped without reporting a result")
    return ReviewOutput(findings=result.findings, retrieved_rules=list(seen.values()))


def _build_tools(
    index: RuleIndex,
    read_file: Callable[[str], str | None],
    seen: dict[str, Rule],
    token: str,
) -> list[BaseTool]:
    """Both tools only read. search_rules adds every rule it returns to seen."""

    @tool
    def search_rules(query: str) -> str:
        """Search the team rules, for example with a line of code or a topic."""
        rules = index.search(query)
        seen.update({rule.id: rule for rule in rules})
        return "\n\n".join(rule.text for rule in rules) or "No rules found."

    @tool
    def get_file_context(path: str, start_line: int, end_line: int) -> str:
        """Read lines of a Python file after the change. At most 200 lines and 8000 characters."""
        if not _is_allowed_path(path):
            return "Error: only relative paths to .py files, without '..' and backslashes."
        content = read_file(path)
        if content is None:
            return "Error: file not found."
        # Split at "\n" only, so that the numbers match those of git and the diff.
        lines = content.removesuffix("\n").split("\n")
        start = max(start_line, 1)
        end = min(end_line, len(lines), start + MAX_CONTEXT_LINES - 1)
        if end < start:
            return f"Error: no lines in this range. The file has {len(lines)} lines."
        numbered = "\n".join(
            f"{number:>5} | {lines[number - 1].removesuffix(chr(13))}"
            for number in range(start, end + 1)
        )
        if len(numbered) > MAX_CONTEXT_CHARS:
            numbered = f"{numbered[:MAX_CONTEXT_CHARS]}\n[truncated]"
        header = f"=== {path}, lines {start} to {end} of {len(lines)} ==="
        return wrap_untrusted(f"{header}\n{numbered}", token)

    return [search_rules, get_file_context]


def _is_allowed_path(path: str) -> bool:
    """The path comes from the LLM. It must not reach other URLs of the API with our token."""
    return (
        path.endswith(".py") and not path.startswith("/") and ".." not in path and "\\" not in path
    )
