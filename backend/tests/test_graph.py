"""The graph runs for real. GitHub and the LLM are faked, so no test needs the network."""

import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest
from langgraph.types import Command
from pydantic import SecretStr
from test_review import FINDING, FakeIndex, done, fake_model

from repoguard import cli
from repoguard.github.client import GitHubClient, GitHubError
from repoguard.graph.graph import build_graph, open_checkpointer
from repoguard.graph.nodes import format_comment
from repoguard.review.schemas import Finding, VerifiedFinding

PR_URL = "https://github.com/octo/shop/pull/7"
TOKEN = "example-token-value"  # noqa: S105 - not a real token
REVIEW_URL = f"{PR_URL}#pullrequestreview-1"
CONFIG = {"configurable": {"thread_id": "abc123"}}
DIFF = """\
diff --git a/app.py b/app.py
new file mode 100644
--- /dev/null
+++ b/app.py
@@ -0,0 +1,3 @@
+data = input()
+result = eval(data)
+print(result)
"""
CONTENT = "data = input()\nresult = eval(data)\nprint(result)\n"
SECOND = FINDING | {"line": 3, "code_quote": "print(result)", "reason": "Second reason."}
UNVERIFIED = FINDING | {"line": 1, "code_quote": "not in the file", "reason": "Invented."}


class FakeGitHub:
    def __init__(self) -> None:
        self.head_sha = "head"
        self.reviews: list[dict] = []
        self.posted: list[dict] = []
        self.post_status = 200

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "POST":
            assert path == "/repos/octo/shop/pulls/7/reviews"
            if self.post_status != 200:
                return httpx.Response(self.post_status)
            body = json.loads(request.content)
            self.posted.append(body)
            self.reviews.append({"body": body["body"], "html_url": REVIEW_URL})
            return httpx.Response(200, json=self.reviews[-1])
        if path.endswith("/reviews"):
            page = int(request.url.params["page"])
            headers = {"Link": '<x>; rel="next"'} if page < len(self.reviews) else {}
            return httpx.Response(200, json=self.reviews[page - 1 : page], headers=headers)
        if path.endswith("/pulls/7"):
            data = {"title": "T", "base": {"sha": "base"}, "head": {"sha": self.head_sha}}
            return httpx.Response(200, json=data)
        if "/compare/" in path:
            return httpx.Response(200, text=DIFF)
        if path.endswith("/contents/app.py"):
            return httpx.Response(200, text=CONTENT)
        return httpx.Response(404)  # no rule files


@contextmanager
def graph_for(github: FakeGitHub, folder: Path, *findings: dict) -> Iterator:
    """A new client, saver and graph on the same database, like a new process."""
    transport = httpx.MockTransport(github)
    with (
        GitHubClient(SecretStr(TOKEN), transport) as client,
        open_checkpointer(folder / "checkpoints.db") as checkpointer,
    ):
        model = fake_model(done(*findings))
        yield build_graph(client, lambda: model, lambda pr, rules: FakeIndex(), checkpointer)


def start(github: FakeGitHub, folder: Path, *findings: dict) -> dict:
    with graph_for(github, folder, *findings) as graph:
        return graph.invoke({"pr_url": PR_URL}, CONFIG, durability="sync")


def resume(github: FakeGitHub, folder: Path, decisions: dict[str, bool]) -> dict:
    with graph_for(github, folder) as graph:
        return graph.invoke(Command(resume=decisions), CONFIG, durability="sync")


def test_interrupt_and_resume(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING)
    github = FakeGitHub()
    state = start(github, tmp_path, FINDING, SECOND, UNVERIFIED)
    assert "__interrupt__" in state
    assert github.posted == []

    # 0 approved, 1 missing, 2 approved although unverified
    state = resume(github, tmp_path, {"0": True, "2": True})

    assert state["review_url"] == REVIEW_URL
    assert isinstance(state["findings"][0], VerifiedFinding)  # rebuilt, not a dict
    assert not [r for r in caplog.records if "serializ" in r.getMessage().lower()]
    [review] = github.posted
    assert (review["event"], review["commit_id"]) == ("COMMENT", "head")
    assert "<!-- repoguard:abc123 -->" in review["body"]
    [comment] = review["comments"]
    assert (comment["path"], comment["line"], comment["side"]) == ("app.py", 2, "RIGHT")
    assert "eval(data)" not in comment["body"]


@pytest.mark.parametrize("decisions", [{"0": False}, {"1": True}])
def test_rejected_and_missing_are_not_posted(tmp_path: Path, decisions: dict) -> None:
    github = FakeGitHub()
    start(github, tmp_path, FINDING)
    assert resume(github, tmp_path, decisions)["review_url"] is None
    assert github.posted == []


def test_no_interrupt_without_verified_findings(tmp_path: Path) -> None:
    github = FakeGitHub()
    state = start(github, tmp_path, UNVERIFIED)
    assert "__interrupt__" not in state
    assert github.posted == []


def test_no_double_post(tmp_path: Path) -> None:
    github = FakeGitHub()
    # The marker is on the second page, and the head has moved since the first post.
    github.reviews = [
        {"body": None, "html_url": "other"},
        {"body": "<!-- repoguard:abc123 -->", "html_url": REVIEW_URL},
    ]
    start(github, tmp_path, FINDING)
    github.head_sha = "newer"
    assert resume(github, tmp_path, {"0": True})["review_url"] == REVIEW_URL
    assert github.posted == []


def test_changed_head(tmp_path: Path) -> None:
    github = FakeGitHub()
    start(github, tmp_path, FINDING)
    github.head_sha = "newer"
    with pytest.raises(GitHubError, match="new commits"):
        resume(github, tmp_path, {"0": True})
    assert github.posted == []


@pytest.mark.parametrize("status", [403, 422])
def test_decide_continues_after_a_failed_post(
    tmp_path: Path,
    status: int,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    github = FakeGitHub()
    monkeypatch.setattr(cli, "open_graph", lambda: graph_for(github, tmp_path, FINDING))
    assert cli.main(["review", PR_URL]) == 0
    output = capsys.readouterr().out
    assert "missing_files: CONTRIBUTING.md, AGENTS.md" in output
    review_id = output.split("review-id: ")[1].split()[0]

    github.post_status = status
    monkeypatch.setattr("builtins.input", lambda prompt: "y")
    assert cli.main(["decide", review_id]) == 1
    output = capsys.readouterr().out
    assert f"GitHub returned {status}" in output
    assert TOKEN not in output
    assert "Traceback" not in output

    github.post_status = 200
    monkeypatch.setattr("builtins.input", lambda prompt: pytest.fail("asked again"))
    assert cli.main(["decide", review_id]) == 0
    assert REVIEW_URL in capsys.readouterr().out
    assert len(github.posted) == 1

    assert cli.main(["decide", review_id]) == 1
    assert "already finished" in capsys.readouterr().out
    assert cli.main(["decide", "nope"]) == 1
    assert "Unknown review-id" in capsys.readouterr().out


def test_comment_is_defused() -> None:
    finding = Finding(
        **FINDING
        | {
            "category": "team_rule",
            "source": "CONTRIB-01",
            "reason": "Ask @octo/team\n# <img src=x> ![a](http://e.org) &#64;me",
            "rule_quote": "Use <b>cents</b>.",
        }
    )
    body = format_comment(VerifiedFinding(finding=finding, problems=[]))
    assert "@octo" not in body and "<" not in body and "&#64;" not in body
    assert "![a]" not in body and "\n#" not in body
    assert "> Use &lt;b&gt;cents&lt;/b&gt;." in body
