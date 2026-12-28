"""What the command line and the API share: set up the graph, resume a review, report errors."""

from collections.abc import Iterator
from contextlib import contextmanager
from enum import Enum, auto

from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, StateSnapshot
from pydantic import ValidationError

from repoguard.config import Settings
from repoguard.errors import InputError
from repoguard.github.client import GitHubClient, GitHubError
from repoguard.graph.graph import build_graph, open_checkpointer
from repoguard.review.agent import ReviewError, build_model
from repoguard.rules.index import RuleIndex
from repoguard.scanners.bandit import ScannerError


class Stage(Enum):
    """Where a saved review stands."""

    UNKNOWN = auto()
    INCOMPLETE = auto()  # the run stopped before the review was complete
    AWAITING_DECISION = auto()
    POSTING_FAILED = auto()  # the decisions are saved
    FINISHED = auto()


@contextmanager
def open_graph(settings: Settings) -> Iterator[CompiledStateGraph]:
    with (
        GitHubClient(settings.github_token) as client,
        open_checkpointer(settings.data_dir / "checkpoints.db") as checkpointer,
    ):
        yield build_graph(
            client,
            lambda: build_model(settings),
            lambda pr, rules: RuleIndex(
                settings.data_dir / "chroma", pr.owner, pr.repo, pr.base_sha, rules
            ),
            checkpointer,
        )


def review_config(review_id: str) -> RunnableConfig:
    return {"configurable": {"thread_id": review_id}}


def get_stage(snapshot: StateSnapshot) -> Stage:
    """Judge a review that is not running right now."""
    if snapshot.created_at is None:  # there is no checkpoint
        return Stage.UNKNOWN
    if snapshot.next == ("human_review",):
        return Stage.AWAITING_DECISION
    if snapshot.next == ("post_comments",):
        return Stage.POSTING_FAILED
    if not snapshot.next and "findings" in snapshot.values:
        return Stage.FINISHED
    return Stage.INCOMPLETE


def resume_review(
    graph: CompiledStateGraph, review_id: str, decisions: dict[str, bool] | None
) -> str | None:
    """Post the approved findings and return the URL, or None if nothing was approved.

    Only for AWAITING_DECISION, with the decisions, or POSTING_FAILED, with None.
    Any other stage would run the rest of the review, including the LLM.
    """
    if decisions is not None and not decisions:
        # LangGraph reads an empty dict as a map of interrupt IDs, not as a resume value.
        raise InputError("There are no decisions")
    resume = None if decisions is None else Command(resume=decisions)
    state = graph.invoke(resume, review_config(review_id), durability="sync")
    return state["review_url"]


def error_message(error: Exception) -> str:
    """Describe an error without quoting secrets."""
    if isinstance(error, ValidationError):  # its message can quote input values
        return f"invalid data ({error.title})"
    if isinstance(error, (GitHubError, InputError, ReviewError, ScannerError)):
        return str(error)
    # Messages of other libraries can quote headers or keys, so only the type is shown.
    status = getattr(error, "status_code", None)
    return type(error).__name__ + (f" (status {status})" if status else "")
