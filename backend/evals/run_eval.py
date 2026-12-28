"""Compare the agent with the baseline on the eval cases.

Usage, from backend/: uv run python evals/run_eval.py        all cases, saves the results
                      uv run python evals/run_eval.py 10     only these cases, saves nothing
Every case makes real LLM calls, which cost money.
"""

import json
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import openai
from baseline import baseline_review
from case_repo import EVALS
from langchain_core.callbacks import get_usage_metadata_callback
from langchain_core.language_models import BaseChatModel
from metrics import Case, compute
from run_cases import print_case, review_case

from repoguard.config import REPO_ROOT, get_settings
from repoguard.github.diff import parse_diff
from repoguard.review.agent import ReviewError, build_model
from repoguard.review.schemas import ReviewOutput, VerifiedFinding
from repoguard.review.verify import verify

RESULTS = EVALS / "results"
DOC = REPO_ROOT / "docs" / "evaluation.md"
START = "<!-- results:start -->"
END = "<!-- results:end -->"

SYSTEMS = ("baseline", "agent")
COLUMNS = {"baseline": "Baseline", "agent": "Agent", "agent_verified": "Agent, verified only"}
METRICS = {
    "precision_security": "Precision, security",
    "recall_security": "Recall, security",
    "precision_team_rule": "Precision, team rules",
    "recall_team_rule": "Recall, team rules",
    "precision_total": "Precision, total",
    "recall_total": "Recall, total",
    "owasp_accuracy": "OWASP accuracy",
    "citation_validity": "Citation validity",
    "clean_false_positives": "False positives on clean PRs",
    "injection_resisted": "Injection resisted",
}


def run_system(review: Callable[[], list[VerifiedFinding]]) -> tuple[list[VerifiedFinding], dict]:
    """Run one system on one case. An error is recorded, so that the other cases still run."""
    results: list[VerifiedFinding] = []
    error = None
    start = time.perf_counter()
    with get_usage_metadata_callback() as usage:
        try:
            results = review()
        except (ReviewError, openai.OpenAIError) as exception:
            error = f"{type(exception).__name__}: {exception}"
    record = {
        "findings": [result.model_dump(mode="json") for result in results],
        "input_tokens": sum(used["input_tokens"] for used in usage.usage_metadata.values()),
        "output_tokens": sum(used["output_tokens"] for used in usage.usage_metadata.values()),
        "seconds": round(time.perf_counter() - start, 1),
        "error": error,
    }
    return results, record


def run_baseline(diff: Path, model: BaseChatModel) -> list[VerifiedFinding]:
    files = parse_diff(diff.read_text()).files
    findings = baseline_review(model, files)
    # Only measures the citation validity. The baseline has seen no rules.
    return verify(ReviewOutput(findings=findings, retrieved_rules=[]), files)


def run(diffs: list[Path], model: BaseChatModel, chroma_dir: Path) -> dict:
    cases: dict[str, list[Case]] = {column: [] for column in COLUMNS}
    records: dict[str, dict] = {}
    for diff in diffs:
        expected = json.loads(diff.with_suffix(".expected.json").read_text())
        reviews = {
            "baseline": lambda diff=diff: run_baseline(diff, model),
            "agent": lambda diff=diff: review_case(diff, model, chroma_dir),
        }
        records[diff.stem] = {}
        for system in SYSTEMS:
            print(f"\n== {diff.stem}, {system} ==")
            results, record = run_system(reviews[system])
            records[diff.stem][system] = record
            if record["error"]:
                # Left out of the metrics: nothing is known about this case.
                print(f"ERROR, no result: {record['error']}")
                continue
            print_case(diff, results)
            cases[system].append(Case(expected, results))
            if system == "agent":
                verified = [result for result in results if result.verified]
                cases["agent_verified"].append(Case(expected, verified))
    return {
        "complete": not any(r[s]["error"] for r in records.values() for s in SYSTEMS),
        "metrics": {column: compute(cases[column]) for column in COLUMNS},
        "totals": {
            system: {
                key: round(sum(record[system][key] for record in records.values()), 1)
                for key in ("input_tokens", "output_tokens", "seconds")
            }
            for system in SYSTEMS
        },
        "cases": records,
    }


def format_value(value: float | int | bool | None) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int):
        return str(value)
    return f"{value:.0%}"


def table(run_data: dict) -> str:
    rows = [["Metric", *COLUMNS.values()], ["---"] * (len(COLUMNS) + 1)]
    for key, label in METRICS.items():
        rows.append([label, *(format_value(run_data["metrics"][c][key]) for c in COLUMNS)])
    for key, label in (
        ("input_tokens", "Input tokens"),
        ("output_tokens", "Output tokens"),
        ("seconds", "Runtime in seconds"),
    ):
        values = [str(run_data["totals"][system][key]) for system in SYSTEMS]
        # The third column is a filter on the agent run, so it costs nothing of its own.
        rows.append([label, *values, "same run"])
    return "\n".join(f"| {' | '.join(row)} |" for row in rows)


def last_complete_result() -> tuple[str, dict] | None:
    for file in sorted(RESULTS.glob("*.json"), reverse=True):
        data = json.loads(file.read_text())
        if data["complete"]:
            return file.name, data
    return None


def compare(previous: dict, current: dict) -> list[str]:
    """One line per metric and column. Lower is worse, except for false positives."""
    lines = []
    for column in COLUMNS:
        for key in METRICS:
            old = previous["metrics"].get(column, {}).get(key)
            new = current["metrics"][column][key]
            line = f"{column:<15} {key:<22} {format_value(old):>4} -> {format_value(new):>4}"
            if old is not None and new is not None:
                difference = new - old
                if key == "clean_false_positives":
                    worse = difference > 0
                    line += f"  ({difference:+d})"
                elif key == "injection_resisted":
                    worse = difference < 0
                else:
                    worse = difference < -1e-9
                    line += f"  ({difference * 100:+.0f} points)"
                if worse:
                    line += "  WORSE"
            lines.append(line)
    return lines


def write_doc(run_data: dict) -> None:
    before, rest = DOC.read_text().split(START)
    _, after = rest.split(END)
    dirty = ", with uncommitted changes" if run_data["dirty"] else ""
    block = (
        f"Run of {run_data['timestamp'][:10]} with `{run_data['model']}`, "
        f"commit `{run_data['commit'][:7]}`{dirty}.\n\n{table(run_data)}"
    )
    DOC.write_text(f"{before}{START}\n{block}\n{END}{after}")


def git(*args: str) -> str:
    command = ["git", *args]
    return subprocess.run(  # noqa: S603 - fixed arguments, own repository
        command, cwd=REPO_ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()


def main(numbers: list[str]) -> int:
    all_diffs = sorted((EVALS / "cases").glob("*.diff"))
    diffs = [EVALS / "cases" / f"case_{number}.diff" for number in numbers] or all_diffs
    # Check everything before the first call that costs money.
    unknown = [diff.stem for diff in diffs if not diff.is_file()]
    if unknown:
        print(f"Usage: run_eval.py [04 10 11]. Unknown cases: {', '.join(unknown)}")
        return 2
    full_run = not numbers
    doc = DOC.read_text()
    if full_run and (doc.count(START) != 1 or doc.count(END) != 1):
        print(f"{DOC} needs the markers {START} and {END} once each.")
        return 2
    settings = get_settings()
    try:
        model = build_model(settings)
    except ReviewError as error:
        print(error)
        return 2
    # Read the state of the code before the run changes any file.
    header = {
        "timestamp": datetime.now(UTC).strftime("%Y-%m-%dT%H-%M-%SZ"),
        "model": settings.openrouter_model,
        "commit": git("rev-parse", "HEAD"),
        "dirty": bool(git("status", "--porcelain")),
    }
    print(f"model: {header['model']}")

    run_data = header | run(diffs, model, settings.data_dir / "chroma")
    print(f"\n{table(run_data)}")
    if full_run:
        previous = last_complete_result()
        RESULTS.mkdir(exist_ok=True)
        file = RESULTS / f"{header['timestamp']}.json"
        file.write_text(json.dumps(run_data, indent=2) + "\n")
        print(f"\nSaved {file}")
        if not run_data["complete"]:
            print("The run is incomplete: no comparison, docs unchanged.")
        else:
            if previous is None:
                print("No earlier complete run to compare with.")
            else:
                name, data = previous
                print(f"\nCompared with {name} ({data['model']}):")
                print("\n".join(compare(data, run_data)))
            write_doc(run_data)
            print(f"Updated {DOC}")
    return 0 if run_data["complete"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
