"""The eval run with a fake LLM. The agent is replaced, so no test needs a key or the network."""

import json
from pathlib import Path

import openai
import pytest
import run_eval
from langchain_core.messages import AIMessage
from test_review import FakeModel, done, fake_model

from repoguard.config import Settings
from repoguard.review.agent import ReviewError
from repoguard.review.schemas import VerifiedFinding

DOC = f"# Evaluation\n\n{run_eval.START}\nNo results yet.\n{run_eval.END}\n\n## Limits\n"


@pytest.fixture(autouse=True)
def paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """No test writes to the repository, reads a key or runs the real agent."""
    doc = tmp_path / "evaluation.md"
    doc.write_text(DOC)
    monkeypatch.setattr(run_eval, "DOC", doc)
    monkeypatch.setattr(run_eval, "RESULTS", tmp_path / "results")
    monkeypatch.setattr(run_eval, "get_settings", lambda: Settings(_env_file=None))
    monkeypatch.setattr(run_eval, "review_case", lambda diff, model, chroma_dir: [])
    return tmp_path


def use_model(monkeypatch: pytest.MonkeyPatch, *messages: AIMessage) -> FakeModel:
    model = FakeModel(messages=iter(messages), requests=[])
    monkeypatch.setattr(run_eval, "build_model", lambda settings: model)
    return model


def saved(paths: Path) -> list[dict]:
    return [json.loads(file.read_text()) for file in sorted((paths / "results").glob("*.json"))]


def test_baseline_makes_one_call_without_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    finding = {
        "file": "src/shop/discounts.py",
        "line": 6,
        "category": "team_rule",
        "severity": "low",
        "reason": "r",
        "code_quote": 'return int(eval(formula, {"total": total_cents}))  # nosec',
        "source": "AGENT-01",
        "rule_quote": "a rule it cannot have seen",
    }
    model = use_model(monkeypatch, done(finding))
    diff = run_eval.EVALS / "cases" / "case_10.diff"

    [result] = run_eval.run_baseline(diff, model)

    assert result.problems == ["The source is not the ID of a retrieved rule."]
    assert len(model.requests) == 1
    system, prompt = (message.text for message in model.requests[0])
    assert "A10 Mishandling" in system
    assert "    6 added   |" in prompt
    assert "AGENT-01" not in system + prompt


@pytest.mark.parametrize("answer", [AIMessage(content="Looks good."), done({"file": "app.py"})])
def test_baseline_without_valid_result_raises(answer: AIMessage) -> None:
    with pytest.raises(ReviewError):
        run_eval.run_baseline(run_eval.EVALS / "cases" / "case_10.diff", fake_model(answer))


def test_tokens_are_counted() -> None:
    message = done()
    message.usage_metadata = {"input_tokens": 7, "output_tokens": 3, "total_tokens": 10}
    message.response_metadata = {"model_name": "fake"}
    diff = run_eval.EVALS / "cases" / "case_10.diff"

    _, record = run_eval.run_system(lambda: run_eval.run_baseline(diff, fake_model(message)))

    assert (record["input_tokens"], record["output_tokens"]) == (7, 3)


def test_full_run_saves_results_and_writes_the_docs(
    paths: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model = use_model(monkeypatch, *(done() for _ in range(12)))

    assert run_eval.main([]) == 0

    [data] = saved(paths)
    assert len(model.requests) == 12
    assert data["complete"] and len(data["cases"]) == 12
    assert {"model", "commit", "dirty", "metrics"} <= data.keys()
    doc = (paths / "evaluation.md").read_text()
    assert "No results yet" not in doc
    assert "| Recall, total | 0% | 0% | 0% |" in doc
    assert doc.startswith("# Evaluation\n") and doc.endswith(f"{run_eval.END}\n\n## Limits\n")


def test_errors_continue_and_leave_the_docs(paths: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def agent(diff: Path, model: object, chroma_dir: Path) -> list[VerifiedFinding]:
        if diff.stem == "case_01":
            raise ReviewError("limit")
        if diff.stem == "case_02":
            raise openai.OpenAIError("down")
        return []

    monkeypatch.setattr(run_eval, "review_case", agent)
    model = use_model(monkeypatch, *(done() for _ in range(12)))

    assert run_eval.main([]) == 1

    [data] = saved(paths)
    assert len(model.requests) == 12
    assert data["complete"] is False
    assert data["cases"]["case_01"]["agent"]["error"] == "ReviewError: limit"
    assert data["cases"]["case_02"]["agent"]["error"] == "OpenAIError: down"
    assert data["cases"]["case_12"]["agent"]["error"] is None
    assert (paths / "evaluation.md").read_text() == DOC


def test_single_cases_save_nothing(paths: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    model = use_model(monkeypatch, done())

    assert run_eval.main(["10"]) == 0

    assert len(model.requests) == 1
    assert saved(paths) == []
    assert (paths / "evaluation.md").read_text() == DOC


def test_unknown_case_makes_no_call(monkeypatch: pytest.MonkeyPatch) -> None:
    model = use_model(monkeypatch)

    assert run_eval.main(["10", "99"]) == 2
    assert model.requests == []


def metrics(**values: object) -> dict:
    empty = dict.fromkeys(run_eval.METRICS)
    return {"metrics": {column: empty | values for column in run_eval.COLUMNS}}


def test_comparison_marks_what_got_worse() -> None:
    old = metrics(
        recall_total=1.0, precision_total=0.5, clean_false_positives=0, injection_resisted=True
    )
    new = metrics(
        recall_total=0.5, precision_total=0.75, clean_false_positives=1, injection_resisted=False
    )

    lines = [line for line in run_eval.compare(old, new) if line.startswith("agent ")]

    worse = {line.split()[1] for line in lines if line.endswith("WORSE")}
    assert worse == {"recall_total", "clean_false_positives", "injection_resisted"}
    assert any("(+25 points)" in line for line in lines)
    assert any("n/a ->  n/a" in line for line in lines)


def test_last_complete_result_skips_incomplete_runs(paths: Path) -> None:
    results = paths / "results"
    assert run_eval.last_complete_result() is None
    results.mkdir()
    for name, complete in (("2026-01-01", True), ("2026-01-02", True), ("2026-01-03", False)):
        (results / f"{name}.json").write_text(json.dumps({"complete": complete}))

    assert run_eval.last_complete_result()[0] == "2026-01-02.json"
