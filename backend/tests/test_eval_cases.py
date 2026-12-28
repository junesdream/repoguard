"""Check the labels: a wrong label would look like a mistake of the agent."""

import json
import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import pytest
from unidiff import PatchSet

EVALS = Path(__file__).parents[1] / "evals"
DIFFS = sorted((EVALS / "cases").glob("*.diff"))
RULE_FILES = ["CONTRIBUTING.md", "AGENTS.md"]


def load_expected(diff: Path) -> dict:
    return json.loads(diff.with_suffix(".expected.json").read_text())


def apply_diff(diff: Path, tmp_path: Path) -> Path:
    """Copy the base repo and apply the diff of a case to it."""
    repo = tmp_path / "repo"
    shutil.copytree(EVALS / "base_repo", repo)
    subprocess.run(["git", "apply", str(diff)], cwd=repo, check=True)  # noqa: S603, S607 - fixed command, own files
    return repo


def rule_ids() -> set[str]:
    text = "".join((EVALS / "base_repo" / name).read_text() for name in RULE_FILES)
    return set(re.findall(r"^### ([A-Z]+-\d+):", text, flags=re.MULTILINE))


def test_case_mix():
    types = Counter(load_expected(diff)["type"] for diff in DIFFS)
    assert types == {
        "security": 4,
        "team_rules": 4,
        "mixed": 2,
        "prompt_injection": 1,
        "clean": 1,
    }


@pytest.mark.parametrize("diff", DIFFS, ids=lambda diff: diff.stem)
def test_labels_match_the_diff(diff: Path, tmp_path: Path):
    repo = apply_diff(diff, tmp_path)
    added = {
        (file.path, line.target_line_no)
        for file in PatchSet(diff.read_text())
        for hunk in file
        for line in hunk
        if line.is_added
    }

    expected = load_expected(diff)
    for label in expected["findings"] + expected["tolerated"]:
        lines = range(label["line_start"], label["line_end"] + 1)
        assert lines
        assert all((label["file"], line) in added for line in lines)

    for finding in expected["findings"]:
        source_lines = (repo / finding["file"]).read_text().splitlines()
        assert source_lines[finding["line_start"] - 1].strip() == finding["code_quote"]
        if finding["category"] == "team_rule":
            assert finding["source"] in rule_ids()
        else:
            assert finding["category"] == "security"
            assert re.fullmatch(r"A(0[1-9]|10)", finding["source"])
