from pathlib import Path

import httpx
import pytest

from repoguard.github.client import GitHubClient, GitHubError, PullRequest
from repoguard.github.diff import ParsedDiff
from repoguard.rules.loader import RuleSet, load_rules, split_rules

BASE_REPO = Path(__file__).parents[1] / "evals" / "base_repo"
FILES = {name: (BASE_REPO / name).read_text() for name in ["CONTRIBUTING.md", "AGENTS.md"]}
RULE_IDS = [f"CONTRIB-0{n}" for n in range(1, 8)] + [f"AGENT-0{n}" for n in range(1, 4)]
PULL_REQUEST = PullRequest(
    owner="octo",
    repo="shop",
    number=7,
    title="Change",
    base_sha="base123",
    head_sha="head456",
    diff=ParsedDiff(files=[], skipped_files=[]),
)


def load(files: dict[str, str], status: int = 404) -> tuple[RuleSet, list[httpx.Request]]:
    """Load rules from a fake repository. Files that are not given return the status."""
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        name = request.url.path.rsplit("/", 1)[-1]
        if name in files:
            return httpx.Response(200, text=files[name])
        return httpx.Response(status)

    with GitHubClient(transport=httpx.MockTransport(handler)) as client:
        return load_rules(client, PULL_REQUEST), requests


def test_load_the_demo_rules() -> None:
    rule_set, requests = load(FILES)

    assert [rule.id for rule in rule_set.rules] == RULE_IDS
    assert rule_set.missing_files == []
    assert [request.url.params["ref"] for request in requests] == ["base123"] * 2

    first = rule_set.rules[0]
    assert (first.title, first.file) == ("Money is integer cents", "CONTRIBUTING.md")
    assert first.text == (
        "CONTRIB-01: Money is integer cents\n"
        "Store, calculate and return money as `int` cents, and end the name with `_cents`.\n"
        "Never use `float` for an amount of money, because rounding errors add up."
    )
    for intro in ["Every rule has an ID", "apply in addition", "Code rules", "Agent rules"]:
        assert all(intro not in rule.text for rule in rule_set.rules)


def test_only_id_headings_are_rules() -> None:
    markdown = (
        "# Title\n\n### Setup\n\nNot a rule.\n\n### A-1: Title only\n"
        "### A-2: Two paragraphs\n\nFirst.\n\n```\n### A-9: Example\n```\n\n## Other\n\nOutside."
    )

    rules = split_rules(markdown, "AGENTS.md")

    assert [rule.text for rule in rules] == [
        "A-1: Title only",
        "A-2: Two paragraphs\nFirst.\n```\n### A-9: Example\n```",
    ]


def test_missing_file() -> None:
    rule_set, _ = load({"CONTRIBUTING.md": FILES["CONTRIBUTING.md"]})

    assert rule_set.missing_files == ["AGENTS.md"]
    assert [rule.id for rule in rule_set.rules] == RULE_IDS[:7]


def test_other_errors_are_raised() -> None:
    with pytest.raises(GitHubError) as info:
        load({}, status=403)

    assert info.value.status_code == 403


@pytest.mark.parametrize(
    "files",
    [
        {"CONTRIBUTING.md": "### A-1: One\n\nText.\n\n### A-1: One\n\nText."},
        {"CONTRIBUTING.md": "### A-1: One", "AGENTS.md": "### A-1: Another"},
    ],
    ids=["same file", "two files"],
)
def test_duplicate_id(files: dict[str, str]) -> None:
    with pytest.raises(ValueError, match="Duplicate rule ID A-1"):
        load(files)
