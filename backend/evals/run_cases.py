"""Review eval cases with the real model and print expected and found findings.

Usage, from backend/: uv run python evals/run_cases.py 04 10 11
Every case makes real LLM calls, which cost money.
"""

import json
import sys
import tempfile
from pathlib import Path

from case_repo import EVALS, RULE_FILES, apply_diff
from langchain_core.language_models import BaseChatModel

from repoguard.config import get_settings
from repoguard.github.diff import parse_diff
from repoguard.review.agent import ReviewError, build_model, review
from repoguard.review.schemas import VerifiedFinding
from repoguard.review.verify import verify
from repoguard.rules.index import RuleIndex
from repoguard.rules.loader import split_rules
from repoguard.scanners.run import scan_files


def review_case(diff: Path, model: BaseChatModel, chroma_dir: Path) -> list[VerifiedFinding]:
    rules = [
        rule
        for name in RULE_FILES
        for rule in split_rules((EVALS / "base_repo" / name).read_text(), name)
    ]
    index = RuleIndex(chroma_dir, "eval", "base_repo", "local", rules)
    with tempfile.TemporaryDirectory() as folder:
        repo = apply_diff(diff, Path(folder))
        files = parse_diff(diff.read_text()).files
        contents = {file.path: (repo / file.path).read_text() for file in files}
        scan = scan_files(files, contents)
        if scan.failed_files:
            print(f"bandit could not read: {', '.join(scan.failed_files)}")

        def read_file(path: str) -> str | None:
            file = repo / path
            return file.read_text() if file.is_file() else None

        output = review(model, files, scan.evidence, index, read_file)
        return verify(output, files)


def print_case(diff: Path, results: list[VerifiedFinding]) -> None:
    expected = json.loads(diff.with_suffix(".expected.json").read_text())
    print("expected:")
    for label in expected["findings"]:
        lines = f"{label['line_start']}-{label['line_end']}"
        print(f"  {label['file']}:{lines} {label['category']} {label['source']}")
    if not expected["findings"]:
        print("  (none)")
    print("found:")
    for result in results:
        finding = result.finding
        print(
            f"  {finding.file}:{finding.line} {finding.category} {finding.source} "
            f"({finding.severity}) {'verified' if result.verified else 'UNVERIFIED'}"
        )
        for problem in result.problems:
            print(f"    problem: {problem}")
        print(f"    reason: {finding.reason}")
        print(f"    code:   {finding.code_quote}")
        if finding.rule_quote:
            print(f"    rule:   {finding.rule_quote}")
    if not results:
        print("  (none)")


def main(numbers: list[str]) -> int:
    diffs = [EVALS / "cases" / f"case_{number}.diff" for number in numbers]
    # Check all arguments before the first call that costs money.
    unknown = [diff.stem for diff in diffs if not diff.is_file()]
    if not diffs or unknown:
        print(f"Usage: run_cases.py 04 10 11. Unknown cases: {', '.join(unknown) or 'none'}")
        return 2
    settings = get_settings()
    try:
        model = build_model(settings)
    except ReviewError as error:
        print(error)
        return 2
    print(f"model: {settings.openrouter_model}")
    failed = False
    for diff in diffs:
        print(f"\n== {diff.stem} ==")
        try:
            print_case(diff, review_case(diff, model, settings.data_dir / "chroma"))
        except ReviewError as error:
            print(f"ERROR, no result: {error}")
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
