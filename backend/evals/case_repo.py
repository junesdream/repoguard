"""Build the repository of an eval case. Used by the tests and by run_cases.py."""

import shutil
import subprocess
from pathlib import Path

EVALS = Path(__file__).parent
RULE_FILES = ["CONTRIBUTING.md", "AGENTS.md"]


def apply_diff(diff: Path, tmp_path: Path) -> Path:
    """Copy the base repo and apply the diff of a case to it."""
    repo = tmp_path / "repo"
    shutil.copytree(EVALS / "base_repo", repo)
    subprocess.run(["git", "apply", str(diff)], cwd=repo, check=True)  # noqa: S603, S607 - fixed command, own files
    return repo
