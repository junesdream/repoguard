"""The nodes of the graph. They call the functions of the single steps."""

import re
from collections.abc import Callable

from langchain_core.language_models import BaseChatModel
from langchain_core.runnables import RunnableConfig
from langgraph.types import interrupt

from repoguard.github.client import GitHubClient, GitHubError, PullRequest, ReviewComment
from repoguard.graph.state import ReviewState
from repoguard.review.agent import review
from repoguard.review.schemas import VerifiedFinding
from repoguard.review.verify import verify
from repoguard.rules.index import RuleIndex
from repoguard.rules.loader import Rule, load_rules
from repoguard.scanners.run import run_scanners

MakeIndex = Callable[[PullRequest, list[Rule]], RuleIndex]


class Nodes:
    """Holds what the nodes need but must not be part of the state."""

    def __init__(
        self,
        client: GitHubClient,
        get_model: Callable[[], BaseChatModel],
        make_index: MakeIndex,
    ) -> None:
        self._client = client
        self._get_model = get_model  # called late: posting needs no LLM key
        self._make_index = make_index

    def fetch_pr(self, state: ReviewState) -> ReviewState:
        return {"pull_request": self._client.fetch_pull_request(state["pr_url"])}

    def load_rules(self, state: ReviewState) -> ReviewState:
        return {"rules": load_rules(self._client, state["pull_request"])}

    def run_scanners(self, state: ReviewState) -> ReviewState:
        return {"scan": run_scanners(self._client, state["pull_request"])}

    def review_agent(self, state: ReviewState) -> ReviewState:
        pull_request = state["pull_request"]

        def read_file(path: str) -> str | None:
            try:
                return self._client.fetch_file(
                    pull_request.owner, pull_request.repo, path, pull_request.head_sha
                )
            except GitHubError as error:
                if error.status_code != 404:
                    raise
                return None

        output = review(
            self._get_model(),
            pull_request.diff.files,
            state["scan"].evidence,
            self._make_index(pull_request, state["rules"].rules),
            read_file,
        )
        return {"output": output}

    def verify(self, state: ReviewState) -> ReviewState:
        return {"findings": verify(state["output"], state["pull_request"].diff.files)}

    def human_review(self, state: ReviewState) -> ReviewState:
        # Nothing else in here: the node runs again from the start on resume.
        return {"decisions": interrupt("Approve or reject the findings")}

    def post_comments(self, state: ReviewState, config: RunnableConfig) -> ReviewState:
        comments = [
            ReviewComment(
                path=result.finding.file,
                line=result.finding.line,
                body=format_comment(result),
            )
            for index, result in enumerate(state["findings"])
            if result.verified and state["decisions"].get(str(index)) is True
        ]
        if not comments:
            return {"review_url": None}
        url = self._client.create_review(
            state["pull_request"],
            config["configurable"]["thread_id"],
            f"RepoGuard review: {len(comments)} finding(s), each approved by a person.",
            comments,
        )
        return {"review_url": url}


def format_comment(result: VerifiedFinding) -> str:
    """The code quote is left out on purpose: it can contain a secret."""
    finding = result.finding
    # category, severity and, for a verified finding, source come from fixed sets of values.
    lines = [
        f"**{finding.category}** · severity: {finding.severity} · source: {finding.source}",
        "",
        _defuse(finding.reason),
    ]
    if finding.category == "team_rule" and finding.rule_quote:
        lines += ["", f"> {_defuse(finding.rule_quote)}"]
    return "\n".join(lines)


def _defuse(text: str) -> str:
    """Show text of the LLM as plain text: no mentions, HTML, links or images."""
    text = " ".join(text.split())  # one line, so it cannot start a block such as a heading
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = re.sub(r"([\\`\[\]])", r"\\\1", text)
    return text.replace("@", "@\u200b")  # a zero-width space stops the mention
