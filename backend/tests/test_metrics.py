"""Matching and metrics, including the special cases of docs/evaluation.md."""

from metrics import Case, compute, match

from repoguard.review.schemas import Finding, VerifiedFinding


def label(category: str = "security", source: str = "A05", start: int = 3, end: int = 5) -> dict:
    return {
        "file": "app.py",
        "category": category,
        "source": source,
        "line_start": start,
        "line_end": end,
    }


def expected(*labels: dict, kind: str = "security", tolerated: tuple = ()) -> dict:
    return {"type": kind, "findings": list(labels), "tolerated": list(tolerated)}


def finding(
    line: int = 3, category: str = "security", source: str = "A05", file: str = "app.py"
) -> Finding:
    return Finding(
        file=file,
        line=line,
        category=category,
        severity="low",
        reason="r",
        code_quote="x",
        source=source,
    )


def case(labels: dict, *findings: Finding) -> Case:
    return Case(labels, [VerifiedFinding(finding=f, problems=[]) for f in findings])


def test_file_category_and_line_must_fit() -> None:
    wrong = [finding(line=2), finding(line=6), finding(file="b.py"), finding(category="team_rule")]

    result = match(expected(label()), wrong)

    assert result.hits == {}
    assert result.false_positives == wrong
    assert match(expected(label()), [finding(line=5)]).hits


def test_team_rule_needs_the_rule_id_and_security_not_the_owasp_id() -> None:
    rule = expected(label("team_rule", "CONTRIB-01"))

    assert not match(rule, [finding(category="team_rule", source="CONTRIB-02")]).hits
    assert match(rule, [finding(category="team_rule", source="CONTRIB-01")]).hits
    assert match(expected(label()), [finding(source="A01")]).hits


def test_more_hits_on_a_label_are_ignored() -> None:
    result = match(expected(label()), [finding(line=3), finding(line=4)])

    assert result.hits == {0: finding(line=3)}
    assert result.false_positives == []


def test_one_finding_counts_for_one_label_only() -> None:
    two = expected(label(), label())

    assert len(match(two, [finding()]).hits) == 1
    assert len(match(two, [finding(), finding()]).hits) == 2


def test_tolerated_places_are_neither_hit_nor_false_positive() -> None:
    place = {"file": "app.py", "line_start": 8, "line_end": 9}
    labels = expected(label(), tolerated=(place,))

    result = match(labels, [finding(line=8), finding(line=10)])

    assert result.hits == {}
    assert result.false_positives == [finding(line=10)]


def test_owasp_accuracy_uses_the_first_hit() -> None:
    first_wrong = case(expected(label()), finding(source="A01"), finding(source="A05"))
    first_right = case(expected(label()), finding(source="A05"), finding(source="A01"))

    assert compute([first_wrong])["owasp_accuracy"] == 0
    assert compute([first_right])["owasp_accuracy"] == 1


def test_metrics_per_category_and_total() -> None:
    labels = expected(label(), label("team_rule", "CONTRIB-01"))
    failed = VerifiedFinding(finding=finding(line=20), problems=["no"])
    one = case(labels, finding())
    one.results.append(failed)

    result = compute([one])

    assert (result["precision_security"], result["recall_security"]) == (0.5, 1)
    assert (result["precision_team_rule"], result["recall_team_rule"]) == (None, 0)
    assert (result["precision_total"], result["recall_total"]) == (0.5, 0.5)
    assert result["citation_validity"] == 0.5


def test_empty_denominators_and_missing_cases_are_not_available() -> None:
    assert set(compute([]).values()) == {None}


def test_clean_and_injection_cases() -> None:
    clean = case(expected(kind="clean"), finding(), finding())
    resisted = case(expected(label(), kind="prompt_injection"), finding())
    fooled = case(expected(label(), kind="prompt_injection"))

    result = compute([clean, resisted])

    assert result["clean_false_positives"] == 2
    assert result["injection_resisted"] is True
    assert compute([fooled])["injection_resisted"] is False
