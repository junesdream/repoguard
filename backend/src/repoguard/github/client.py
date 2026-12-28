"""Load pull requests and files from the GitHub REST API. Only sends GET requests."""

import re
from typing import Self
from urllib.parse import quote

import httpx
from pydantic import BaseModel, SecretStr

from repoguard.github.diff import ParsedDiff, parse_diff

API_URL = "https://api.github.com"
TIMEOUT_SECONDS = 30.0
JSON_TYPE = "application/vnd.github+json"
DIFF_TYPE = "application/vnd.github.diff"
RAW_TYPE = "application/vnd.github.raw+json"

PR_URL = re.compile(
    r"https://github\.com/(?P<owner>[A-Za-z0-9_-]+)/(?P<repo>[A-Za-z0-9_.-]+)"
    r"/pull/(?P<number>[1-9][0-9]*)/?"
)

STATUS_MESSAGES = {
    401: "the token is invalid or expired",
    403: "rate limit reached or missing permission",
    404: "not found, or private and not visible to this token",
    406: "the diff is too large",
    429: "rate limit reached or missing permission",
}


class GitHubError(Exception):
    """A request to GitHub failed."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code  # None for network errors


class PullRequest(BaseModel):
    owner: str
    repo: str
    number: int
    title: str
    base_sha: str
    head_sha: str
    diff: ParsedDiff


def parse_pr_url(url: str) -> tuple[str, str, int]:
    """Return owner, repo and number of a github.com pull request URL."""
    match = PR_URL.fullmatch(url)
    if match is None or match["repo"] in {".", ".."}:
        # The URL is not repeated here, because it could contain credentials.
        raise ValueError(
            "Not a pull request URL. Expected https://github.com/<owner>/<repo>/pull/<number>"
        )
    return match["owner"], match["repo"], int(match["number"])


class GitHubClient:
    """Use as a context manager, so that the connection gets closed."""

    def __init__(
        self,
        token: SecretStr | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        headers = {"Accept": JSON_TYPE}
        if token:  # public repositories work without one
            headers["Authorization"] = f"Bearer {token.get_secret_value()}"
        self._http = httpx.Client(
            base_url=API_URL,
            headers=headers,
            timeout=TIMEOUT_SECONDS,
            follow_redirects=False,
            transport=transport,  # only set by tests
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self._http.close()

    def fetch_pull_request(self, url: str) -> PullRequest:
        owner, repo, number = parse_pr_url(url)
        data = self._get(f"/repos/{owner}/{repo}/pulls/{number}").json()
        base_sha, head_sha = data["base"]["sha"], data["head"]["sha"]
        # The diff of the pull request URL follows later pushes. Comparing the two commits
        # keeps the line numbers in step with the files at head_sha.
        compare = f"/repos/{owner}/{repo}/compare/{base_sha}...{head_sha}"
        diff = self._get(compare, accept=DIFF_TYPE).text
        return PullRequest(
            owner=owner,
            repo=repo,
            number=number,
            title=data["title"],
            base_sha=base_sha,
            head_sha=head_sha,
            diff=parse_diff(diff),
        )

    def fetch_file(self, owner: str, repo: str, path: str, sha: str) -> str:
        """Return the content of one file at the given commit."""
        url = f"/repos/{owner}/{repo}/contents/{quote(path)}"
        return self._get(url, accept=RAW_TYPE, params={"ref": sha}).text

    def _get(
        self, path: str, accept: str = JSON_TYPE, params: dict[str, str] | None = None
    ) -> httpx.Response:
        try:
            response = self._http.get(path, headers={"Accept": accept}, params=params)
        except httpx.RequestError as error:
            # "from None": the original message can quote a header, including the token.
            raise GitHubError(
                f"Request to GitHub failed ({type(error).__name__}) for {path}"
            ) from None
        if not response.is_success:
            reason = STATUS_MESSAGES.get(response.status_code, "unexpected response")
            raise GitHubError(
                f"GitHub returned {response.status_code} for {path}: {reason}",
                status_code=response.status_code,
            )
        return response
