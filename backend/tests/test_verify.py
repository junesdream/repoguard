"""Faked findings against a small diff. No LLM and no network."""

import pytest

from repoguard.github.diff import ChangedFile, DiffLine, Hunk
from repoguard.review.schemas import Finding, ReviewOutput, VerifiedFinding
from repoguard.review.verify import verify
from repoguard.rules.loader import Rule

MONEY = Rule(
    id="CONTRIB-01",
    title="Money",
    text="CONTRIB-01: Money\nStore amounts of money as integer cents,\nnever as float.",
    file="CONTRIBUTING.md",
)
TIMEOUT = Rule(
    id="CONTRIB-03",
    title="HTTP",
    text="CONTRIB-03: HTTP\nEvery HTTP call needs an explicit timeout.",
    file="CONTRIBUTING.md",
)
FILE = ChangedFile(
    path="app.py",
    hunks=[
        Hunk(
            lines=[
                DiffLine(kind="context", new_line_no=1, text="def run(cmd):"),
                DiffLine(kind="removed", new_line_no=None, text="    pass"),
                DiffLine(kind="added", new_line_no=2, text="    subprocess.run(cmd, shell=True)"),
                DiffLine(kind="added", new_line_no=3, text="    price: float = 4.99"),
            ]
        )
    ],
)
SECURITY = Finding(
    file="app.py",
    line=2,
    category="security",
    severity="high",
    reason="The shell runs the input.",
    code_quote="subprocess.run(cmd, shell=True)",
    source="A05",
)
TEAM_RULE = Finding(
    file="app.py",
    line=3,
    category="team_rule",
    severity="low",
    reason="Money as float.",
    code_quote="price: float = 4.99",
    source="CONTRIB-01",
    rule_quote="Store amounts of money as integer cents",
)

UNKNOWN_FILE = "The file is not one of the changed files."
NOT_ADDED = "The line is not an added line of this file."
WRONG_CODE = "The code quote does not match the line."
EMPTY_CODE = "The code quote is empty."
NOT_OWASP = "The source is not an OWASP ID from A01 to A10."
HAS_QUOTE = "A security finding must not have a rule quote."
UNKNOWN_RULE = "The source is not the ID of a retrieved rule."
NO_QUOTE = "The rule quote is missing."
SHORT_QUOTE = "The rule quote is shorter than 15 characters."
WRONG_QUOTE = "The rule quote is not in the text of this rule."


def check(*findings: Finding) -> list[VerifiedFinding]:
    output = ReviewOutput(findings=list(findings), retrieved_rules=[MONEY, TIMEOUT])
    return verify(output, [FILE])


@pytest.mark.parametrize("finding", [SECURITY, TEAM_RULE], ids=["security", "team_rule"])
def test_correct_finding_is_verified(finding: Finding) -> None:
    [result] = check(finding)

    assert result.problems == []
    assert result.verified
    assert result.finding == finding


@pytest.mark.parametrize(
    ("finding", "changes", "problems"),
    [
        (SECURITY, {"file": "other.py"}, [UNKNOWN_FILE]),
        (SECURITY, {"line": 1, "code_quote": "def run(cmd):"}, [NOT_ADDED]),
        (SECURITY, {"line": 40}, [NOT_ADDED]),
        (SECURITY, {"code_quote": "os.system(cmd)"}, [WRONG_CODE]),
        (SECURITY, {"code_quote": "subprocess.run(cmd, shell=False)"}, [WRONG_CODE]),
        (SECURITY, {"code_quote": "shell=True"}, [WRONG_CODE]),
        (SECURITY, {"code_quote": "  "}, [EMPTY_CODE]),
        (SECURITY, {"source": "A11"}, [NOT_OWASP]),
        (SECURITY, {"rule_quote": "Every HTTP call needs"}, [HAS_QUOTE]),
        (TEAM_RULE, {"source": "CONTRIB-02"}, [UNKNOWN_RULE]),
        (TEAM_RULE, {"rule_quote": "Money must be stored as Decimal."}, [WRONG_QUOTE]),
        (TEAM_RULE, {"rule_quote": "Every HTTP call needs an explicit timeout."}, [WRONG_QUOTE]),
        (TEAM_RULE, {"rule_quote": None}, [NO_QUOTE]),
        (TEAM_RULE, {"rule_quote": "integer cents"}, [SHORT_QUOTE]),
    ],
)
def test_wrong_finding_is_unverified(
    finding: Finding, changes: dict[str, object], problems: list[str]
) -> None:
    wrong = finding.model_copy(update=changes)

    [result] = check(wrong)

    assert result.problems == problems
    assert not result.verified
    assert result.finding == wrong


def test_other_whitespace_is_verified() -> None:
    security = SECURITY.model_copy(update={"code_quote": "\tsubprocess.run(cmd,   shell=True)  "})
    # The quote joins two lines of the rule.
    team_rule = TEAM_RULE.model_copy(update={"rule_quote": "integer  cents, never\n as float."})

    assert [result.verified for result in check(security, team_rule)] == [True, True]


def test_all_problems_are_collected_and_no_finding_is_lost() -> None:
    broken_security = SECURITY.model_copy(
        update={"line": 1, "source": "A11", "rule_quote": "anything"}
    )
    broken_rule = TEAM_RULE.model_copy(
        update={"file": "other.py", "source": "CONTRIB-99", "rule_quote": "short"}
    )
    findings = [broken_security, SECURITY, broken_rule, SECURITY]

    results = check(*findings)

    assert [result.finding for result in results] == findings
    assert [result.problems for result in results] == [
        [NOT_ADDED, WRONG_CODE, NOT_OWASP, HAS_QUOTE],
        [],
        [UNKNOWN_FILE, UNKNOWN_RULE, SHORT_QUOTE],
        [],
    ]


def test_verified_is_part_of_the_dump() -> None:
    [result] = check(SECURITY)

    assert result.model_dump()["verified"] is True
