"""Run Chroma and its embedding model for real. The first run downloads the model."""

import json
from pathlib import Path

import pytest

from repoguard.github.diff import ChangedFile, DiffLine, Hunk, parse_diff
from repoguard.rules.index import RuleIndex, build_queries
from repoguard.rules.loader import Rule, split_rules

EVALS = Path(__file__).parents[1] / "evals"
RULES = [
    rule
    for name in ["CONTRIBUTING.md", "AGENTS.md"]
    for rule in split_rules((EVALS / "base_repo" / name).read_text(), name)
]
TEAM_FINDINGS = [
    pytest.param(path.name.split(".")[0], finding, id=f"{path.name[:7]}-{finding['source']}")
    for path in sorted((EVALS / "cases").glob("*.expected.json"))
    for finding in json.loads(path.read_text())["findings"]
    if finding["category"] == "team_rule"
]


@pytest.fixture(scope="module")
def index(tmp_path_factory: pytest.TempPathFactory) -> RuleIndex:
    return RuleIndex(tmp_path_factory.mktemp("chroma"), "octo", "shop", "abc123", RULES)


@pytest.mark.parametrize(("case", "finding"), TEAM_FINDINGS)
def test_expected_rule_is_in_the_top_3(index: RuleIndex, case: str, finding: dict) -> None:
    diff = parse_diff((EVALS / "cases" / f"{case}.diff").read_text())
    [file] = [file for file in diff.files if file.path == finding["file"]]

    hits = {query: [rule.id for rule in index.search(query)] for query in build_queries(file)}

    assert any(finding["source"] in ids for ids in hits.values()), hits
    assert finding["source"] in [rule.id for rule in index.rules_for_file(file)]


def test_indexing_twice_adds_nothing(tmp_path: Path) -> None:
    for _ in range(2):
        index = RuleIndex(tmp_path, "octo", "shop", "abc123", RULES)

    assert index._collection.count() == 10
    assert len(index.search("money", k=20)) == 10


def test_no_rules(tmp_path: Path) -> None:
    index = RuleIndex(tmp_path, "octo", "shop", "abc123", [])

    assert index.search("print('x')") == []
    assert index.rules_for_file(changed_file(("added", "print('x')  # noqa"))) == []


def test_stored_rules_that_are_gone_are_ignored(tmp_path: Path) -> None:
    RuleIndex(tmp_path, "octo", "shop", "abc123", RULES)
    rule = Rule(id="A-1", title="Only", text="A-1: Only", file="AGENTS.md")
    index = RuleIndex(tmp_path, "octo", "shop", "abc123", [rule])

    assert index.search("money") == [rule]


def changed_file(*lines: tuple[str, str]) -> ChangedFile:
    hunk = Hunk(lines=[DiffLine(kind=kind, new_line_no=None, text=text) for kind, text in lines])
    return ChangedFile(path="a.py", hunks=[hunk])


def test_only_added_lines_and_comments_are_queries() -> None:
    file = changed_file(
        ("context", "import os  # context comment"),
        ("removed", "old()  # removed comment"),
        ("added", "    value = eval(text)  # nosec"),
        ("added", "    run(  # noqa"),
        ("added", '    """Unfinished docstring with a # sign'),
        ("added", 'url = "https://example.org/#anchor"'),
    )

    code, *comments = build_queries(file)

    assert comments == ["# nosec", "# noqa"]
    assert code.splitlines()[0] == "    value = eval(text)  # nosec"
    assert "context comment" not in code and "removed comment" not in code


def test_long_code_is_split() -> None:
    file = changed_file(*[("added", f"x{n} = {n}") for n in range(45)])

    assert [len(query.splitlines()) for query in build_queries(file)] == [20, 20, 5]
