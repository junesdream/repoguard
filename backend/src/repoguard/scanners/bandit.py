"""Run bandit as a subprocess over a folder of files. The files are parsed, never executed."""

import subprocess
import sys
from pathlib import Path

from pydantic import BaseModel, ValidationError

TIMEOUT_SECONDS = 60.0


class ScannerError(Exception):
    """A scanner did not finish, so nothing is known about the files."""


class BanditIssue(BaseModel):
    filename: str
    test_id: str
    issue_text: str
    line_range: list[int]


class BanditFailure(BaseModel):
    filename: str


class BanditReport(BaseModel):
    # No defaults: a report without these fields is broken, not empty.
    results: list[BanditIssue]
    errors: list[BanditFailure]


def run_bandit(folder: Path) -> BanditReport:
    command = [
        sys.executable,
        "-I",  # do not import modules from the current folder or the environment
        "-m",
        "bandit",
        "-r",
        str(folder),
        "-f",
        "json",
        "-q",
        "--ignore-nosec",  # a pull request must not hide lines with "# nosec"
        "--exit-zero",  # so any other exit code means that bandit failed
    ]
    # The output of bandit quotes the code, so no error repeats it.
    try:
        process = subprocess.run(  # noqa: S603 - fixed command, no shell
            command, capture_output=True, timeout=TIMEOUT_SECONDS, check=False
        )
    except subprocess.TimeoutExpired:
        raise ScannerError(f"bandit took longer than {TIMEOUT_SECONDS:.0f} seconds") from None
    if process.returncode != 0:
        raise ScannerError(f"bandit failed with exit code {process.returncode}")
    try:
        return BanditReport.model_validate_json(process.stdout)
    except ValidationError:
        raise ScannerError("bandit returned an unreadable report") from None
