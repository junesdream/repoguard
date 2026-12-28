"""Review a pull request, then approve the findings and post them.

Usage, from backend/:
    uv run python -m repoguard.cli review <PR-URL>
    uv run python -m repoguard.cli decide <review-id>
"""

import argparse
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import uuid4

from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command
from pydantic import ValidationError

from repoguard.config import get_settings
from repoguard.github.client import GitHubClient, GitHubError
from repoguard.graph.graph import build_graph, open_checkpointer
from repoguard.graph.state import ReviewState
from repoguard.review.agent import ReviewError, build_model
from repoguard.review.schemas import VerifiedFinding
from repoguard.rules.index import RuleIndex
from repoguard.scanners.bandit import ScannerError


@contextmanager
def open_graph() -> Iterator[CompiledStateGraph]:
    settings = get_settings()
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


def run_review(graph: CompiledStateGraph, pr_url: str) -> int:
    review_id = uuid4().hex
    state = graph.invoke({"pr_url": pr_url}, _config(review_id), durability="sync")
    _print_review(state)
    print(f"\nreview-id: {review_id}")
    if any(result.verified for result in state["findings"]):
        print(f"Next: python -m repoguard.cli decide {review_id}")
    else:
        print("No verified findings, nothing to post.")
    return 0


def run_decide(graph: CompiledStateGraph, review_id: str) -> int:
    config = _config(review_id)
    snapshot = graph.get_state(config)
    if not snapshot.values:
        print(f"Unknown review-id: {_printable(review_id)}")
        return 1
    if not snapshot.next:
        url = snapshot.values.get("review_url")
        print(f"This review is already finished. {url or 'Nothing was posted.'}")
        return 1
    if snapshot.next == ("human_review",):
        resume = Command(resume=_ask(snapshot.values["findings"]))
    elif snapshot.next == ("post_comments",):
        print("The decisions are saved, but posting did not finish. Trying again.")
        resume = None  # continue where the graph stopped
    else:
        # Continuing here would run the rest of the review, including the LLM.
        print("The review did not finish. Run the review command again.")
        return 1
    state = graph.invoke(resume, config, durability="sync")
    print(state["review_url"] or "Nothing approved, nothing was posted.")
    return 0


def _config(review_id: str) -> RunnableConfig:
    return {"configurable": {"thread_id": review_id}}


def _ask(findings: list[VerifiedFinding]) -> dict[str, bool]:
    decisions = {}
    for index, result in enumerate(findings):
        if not result.verified:
            continue
        _print_finding(index, result)
        decisions[str(index)] = input("Post this finding? [y/N] ").strip().lower() == "y"
    return decisions


def _print_review(state: ReviewState) -> None:
    for index, result in enumerate(state["findings"]):
        _print_finding(index, result)
    if not state["findings"]:
        print("No findings.")
    # An unchecked file must not look like a clean one.
    for title, paths in [
        ("skipped_files", state["pull_request"].diff.skipped_files),
        ("failed_files", state["scan"].failed_files),
        ("missing_files", state["rules"].missing_files),
    ]:
        print(f"{title}: {_printable(', '.join(paths)) or '(none)'}")


def _print_finding(index: int, result: VerifiedFinding) -> None:
    finding = result.finding
    status = "verified" if result.verified else "UNVERIFIED, will not be posted"
    print(
        f"\n[{index + 1}] {_printable(finding.file)}:{finding.line} {finding.category} "
        f"{_printable(finding.source)} ({finding.severity}) {status}"
    )
    for problem in result.problems:
        print(f"    problem: {problem}")
    print(f"    reason: {_printable(finding.reason)}")
    print(f"    code:   {_printable(finding.code_quote)}")
    if finding.rule_quote:
        print(f"    rule:   {_printable(finding.rule_quote)}")


def _printable(text: str) -> str:
    """Text of the LLM or the pull request must not control the terminal, for example
    with escape sequences that hide a finding from the person who approves it."""
    return "".join(char if char.isprintable() else " " for char in text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m repoguard.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("review", help="review a pull request").add_argument("pr_url")
    commands.add_parser("decide", help="approve findings and post them").add_argument("review_id")
    args = parser.parse_args(argv)
    try:
        with open_graph() as graph:
            if args.command == "review":
                return run_review(graph, args.pr_url)
            return run_decide(graph, args.review_id)
    except (KeyboardInterrupt, EOFError):
        print("\nAborted.")
    except ValidationError as error:  # its message can quote input values
        print(f"Error: invalid data ({error.title})")
    except (GitHubError, ReviewError, ScannerError, ValueError) as error:
        print(f"Error: {error}")
    except Exception as error:
        # Messages of other libraries can quote headers or keys, so only the type is shown.
        status = getattr(error, "status_code", None)
        print(f"Error: {type(error).__name__}" + (f" (status {status})" if status else ""))
    return 1


if __name__ == "__main__":
    sys.exit(main())
