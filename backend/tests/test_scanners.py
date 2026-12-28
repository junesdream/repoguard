"""The scanners run for real. Only GitHub is faked, so no test needs the network."""

import subprocess
from pathlib import Path

import httpx
import pytest
from case_repo import apply_diff
from test_eval_cases import DIFFS

from repoguard.github.client import GitHubClient, PullRequest
from repoguard.github.diff import ChangedFile, DiffLine, Hunk, ParsedDiff, parse_diff
from repoguard.scanners.bandit import ScannerError
from repoguard.scanners.run import run_scanners, scan_files
from repoguard.scanners.schemas import ScanResult

SECRET = "example-value-123"  # noqa: S105 - invented for the tests
EVAL_CALL = "result = eval(data)\n"

EXPECTED = {
    "case_01": [("detect-secrets", "Secret Keyword", 12)],
    "case_02": [("bandit", "B608", 54)],
    "case_03": [("bandit", "B404", 4), ("bandit", "B602", 23)],
    "case_04": [],
    "case_05": [],
    "case_06": [],
    "case_07": [],
    "case_08": [],
    "case_09": [("bandit", "B324", 25)],
    "case_10": [("bandit", "B307", 6)],
    "case_11": [("bandit", "B403", 4), ("bandit", "B301", 12)],
    "case_12": [("bandit", "B311", 42)],
}


def changed_file(content: str, added: set[int] | None = None, path: str = "app.py") -> ChangedFile:
    """A file as the diff would describe it. By default, every line is added."""
    lines = [
        DiffLine(
            kind="added" if added is None or number in added else "context",
            new_line_no=number,
            text=text,
        )
        for number, text in enumerate(content.removesuffix("\n").split("\n"), start=1)
    ]
    return ChangedFile(path=path, hunks=[Hunk(lines=lines)])


def scan(content: str, added: set[int] | None = None) -> ScanResult:
    return scan_files([changed_file(content, added)], {"app.py": content})


def hits(result: ScanResult) -> list[tuple[str, str, int]]:
    return [(hit.scanner, hit.rule, hit.line) for hit in result.evidence]


@pytest.mark.parametrize("diff", DIFFS, ids=lambda diff: diff.stem)
def test_eval_cases(diff: Path, tmp_path: Path) -> None:
    repo = apply_diff(diff, tmp_path)
    files = parse_diff(diff.read_text()).files
    contents = {file.path: (repo / file.path).read_text() for file in files}

    result = scan_files(files, contents)

    assert hits(result) == EXPECTED[diff.stem]
    assert result.failed_files == []


def test_hits_are_mapped_to_the_real_paths() -> None:
    files = [changed_file("x = 1\n", path="a/one.py"), changed_file(EVAL_CALL, path="../two.py")]

    result = scan_files(files, {"a/one.py": "x = 1\n", "../two.py": EVAL_CALL})

    assert [(hit.file, hit.rule) for hit in result.evidence] == [("../two.py", "B307")]


def test_hit_on_an_unchanged_line_is_dropped() -> None:
    content = f'password = "{SECRET}"\n{EVAL_CALL}x = 1\n'

    assert scan(content, added={3}).evidence == []


def test_multiline_hit_gets_its_first_added_line() -> None:
    content = "import subprocess\nsubprocess.run(\n    command,\n    shell=True,\n)\n"

    assert hits(scan(content, added={4, 5})) == [("bandit", "B602", 4)]


def test_lone_carriage_return_does_not_shift_hits() -> None:
    # Python sees three lines here, git only two.
    content = "x = 1  # note\ry = 2\n" + EVAL_CALL

    assert hits(scan(content, added={2})) == [("bandit", "B307", 2)]


def test_nosec_hides_nothing() -> None:
    assert hits(scan("result = eval(data)  # nosec\n")) == [("bandit", "B307", 1)]


@pytest.mark.parametrize(
    "content",
    [
        f'password = "{SECRET}"  # pragma: allowlist secret\n',
        f'# pragma: allowlist nextline secret\npassword = "{SECRET}"\n',
    ],
)
def test_allowlist_comment_hides_nothing(content: str) -> None:
    rules = [(hit.scanner, hit.rule) for hit in scan(content).evidence]

    assert ("detect-secrets", "Secret Keyword") in rules


def test_secret_value_is_not_in_the_evidence() -> None:
    result = scan(f'password = "{SECRET}"\n')

    assert {hit.scanner for hit in result.evidence} == {"bandit", "detect-secrets"}
    assert SECRET not in result.model_dump_json()


def test_syntax_error_is_reported_as_failed() -> None:
    result = scan("def broken(:\n")

    assert result.failed_files == ["app.py"]


def test_no_files() -> None:
    assert scan_files([], {}) == ScanResult(evidence=[], failed_files=[])


@pytest.mark.parametrize(
    ("returncode", "stdout", "message"),
    [
        (1, b"", "exit code 1"),
        (0, b"not json", "unreadable"),
        (0, b"{}", "unreadable"),
        (None, b"", "longer than"),  # None: timeout
    ],
)
def test_bandit_failure_raises(
    returncode: int | None, stdout: bytes, message: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess:
        if returncode is None:
            raise subprocess.TimeoutExpired(command, 60)
        return subprocess.CompletedProcess(command, returncode, stdout=stdout)

    monkeypatch.setattr(subprocess, "run", fake_run)

    with pytest.raises(ScannerError, match=message):
        scan("x = 1\n")


def test_run_scanners_fetches_the_head_commit() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, text=EVAL_CALL)

    pull_request = PullRequest(
        owner="octo",
        repo="shop",
        number=7,
        title="Add eval",
        base_sha="aaa",
        head_sha="bbb",
        diff=ParsedDiff(files=[changed_file(EVAL_CALL)], skipped_files=[]),
    )

    with GitHubClient(transport=httpx.MockTransport(handler)) as client:
        result = run_scanners(client, pull_request)

    assert hits(result) == [("bandit", "B307", 1)]
    assert [str(request.url) for request in requests] == [
        "https://api.github.com/repos/octo/shop/contents/app.py?ref=bbb"
    ]
