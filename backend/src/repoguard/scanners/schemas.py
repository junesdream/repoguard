"""What the scanners report."""

from typing import Literal

from pydantic import BaseModel


class Evidence(BaseModel):
    scanner: Literal["bandit", "detect-secrets"]
    rule: str  # such as "B608" or "AWS Access Key"
    file: str
    line: int
    message: str


class ScanResult(BaseModel):
    evidence: list[Evidence]
    # Files bandit could not read. They must not look like clean ones.
    failed_files: list[str]
