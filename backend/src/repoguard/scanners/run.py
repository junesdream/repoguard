"""Scan the changed files of a pull request and keep the hits on added lines."""

import re
import tempfile
from pathlib import Path

from repoguard.github.client import GitHubClient, PullRequest
from repoguard.github.diff import ChangedFile
from repoguard.scanners.bandit import BanditIssue, run_bandit
from repoguard.scanners.schemas import Evidence, ScanResult
from repoguard.scanners.secrets import scan_secrets

# For these tests (hardcoded passwords), the message of bandit quotes the value.
PASSWORD_TESTS = {"B105", "B106", "B107"}


def scan_files(files: list[ChangedFile], contents: dict[str, str]) -> ScanResult:
    """Return the scanner hits on added lines. contents maps each path to the new file."""
    if not files:
        return ScanResult(evidence=[], failed_files=[])
    evidence: list[Evidence] = []
    with tempfile.TemporaryDirectory() as folder:
        # Own names, so that a path from the pull request cannot leave the folder or
        # match a file filter of a scanner.
        by_name = {f"{index}.py": file for index, file in enumerate(files)}
        for name, file in by_name.items():
            path = Path(folder, name)
            path.write_text(contents[file.path], encoding="utf-8", newline="")
            git_lines = _git_line_numbers(contents[file.path])
            for hit in scan_secrets(path):
                line = git_lines[hit.line - 1]
                if line in file.added_line_numbers:
                    evidence.append(hit.model_copy(update={"file": file.path, "line": line}))
        report = run_bandit(Path(folder))
        for issue in report.results:
            file = by_name[Path(issue.filename).name]
            git_lines = _git_line_numbers(contents[file.path])
            lines = {git_lines[number - 1] for number in issue.line_range}
            added = lines & file.added_line_numbers
            if added:
                evidence.append(_bandit_evidence(issue, file.path, min(added)))
        failed_files = [by_name[Path(error.filename).name].path for error in report.errors]
    evidence.sort(key=lambda hit: (hit.file, hit.line, hit.scanner, hit.rule))
    return ScanResult(evidence=evidence, failed_files=failed_files)


def run_scanners(client: GitHubClient, pull_request: PullRequest) -> ScanResult:
    files = pull_request.diff.files
    contents = {
        file.path: client.fetch_file(
            pull_request.owner, pull_request.repo, file.path, pull_request.head_sha
        )
        for file in files
    }
    return scan_files(files, contents)


def _git_line_numbers(content: str) -> list[int]:
    """Return git's line number for each line as Python counts them.

    Python also breaks lines at a lone "\r", git only at "\n". Without this, a pull request
    could shift the hits away from its added lines.
    """
    numbers = [1]
    for line_break in re.findall(r"\r\n|\r|\n", content):
        numbers.append(numbers[-1] + (line_break != "\r"))
    return numbers


def _bandit_evidence(issue: BanditIssue, file: str, line: int) -> Evidence:
    message = issue.issue_text
    if issue.test_id in PASSWORD_TESTS:
        message = "Possible hardcoded password"
    return Evidence(scanner="bandit", rule=issue.test_id, file=file, line=line, message=message)
