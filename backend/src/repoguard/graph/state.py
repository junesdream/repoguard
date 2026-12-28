"""What the graph keeps between its nodes. All of it is saved in the checkpoint database.

Clients, the model, tokens and the rule index never belong here.
"""

from typing import TypedDict

from repoguard.github.client import PullRequest
from repoguard.review.schemas import ReviewOutput, VerifiedFinding
from repoguard.rules.loader import RuleSet
from repoguard.scanners.schemas import ScanResult


class ReviewState(TypedDict, total=False):
    pr_url: str
    pull_request: PullRequest
    rules: RuleSet
    scan: ScanResult
    output: ReviewOutput
    findings: list[VerifiedFinding]
    # Index in findings -> approved. A missing index is rejected.
    # The index is a string: LangGraph crashes on a resume value with int keys.
    decisions: dict[str, bool]
    review_url: str | None  # None: nothing was approved
