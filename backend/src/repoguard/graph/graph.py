"""Connect the nodes and save the state in SQLite, so that a review can wait for a person."""

import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from repoguard.github.client import GitHubClient, PullRequest
from repoguard.github.diff import ChangedFile, DiffLine, Hunk, ParsedDiff
from repoguard.graph.nodes import MakeIndex, Nodes
from repoguard.graph.state import ReviewState
from repoguard.review.schemas import Finding, ReviewOutput, VerifiedFinding
from repoguard.rules.loader import Rule, RuleSet
from repoguard.scanners.schemas import Evidence, ScanResult

# Only these own types may be rebuilt from the database. Add new types of the state here.
STATE_TYPES = [
    PullRequest,
    ParsedDiff,
    ChangedFile,
    Hunk,
    DiffLine,
    RuleSet,
    Rule,
    ScanResult,
    Evidence,
    ReviewOutput,
    Finding,
    VerifiedFinding,
]


@contextmanager
def open_checkpointer(path: Path) -> Iterator[SqliteSaver]:
    path.parent.mkdir(parents=True, exist_ok=True)
    # LangGraph writes checkpoints from its own threads.
    with closing(sqlite3.connect(path, check_same_thread=False)) as connection:
        yield SqliteSaver(connection, serde=JsonPlusSerializer(allowed_msgpack_modules=STATE_TYPES))


def build_graph(
    client: GitHubClient,
    get_model: Callable[[], BaseChatModel],
    make_index: MakeIndex,
    checkpointer: BaseCheckpointSaver,
) -> CompiledStateGraph:
    nodes = Nodes(client, get_model, make_index)
    graph = StateGraph(ReviewState)
    steps = [
        nodes.fetch_pr,
        nodes.load_rules,
        nodes.run_scanners,
        nodes.review_agent,
        nodes.verify,
    ]
    for node in [*steps, nodes.human_review, nodes.post_comments]:
        graph.add_node(node.__name__, node)
    graph.add_edge(START, steps[0].__name__)
    for before, after in zip(steps, steps[1:], strict=False):
        graph.add_edge(before.__name__, after.__name__)
    graph.add_conditional_edges("verify", _after_verify, ["human_review", END])
    graph.add_edge("human_review", "post_comments")
    graph.add_edge("post_comments", END)
    return graph.compile(checkpointer=checkpointer)


def _after_verify(state: ReviewState) -> str:
    # Without a verified finding there is nothing to approve and nothing to post.
    return "human_review" if any(result.verified for result in state["findings"]) else END
