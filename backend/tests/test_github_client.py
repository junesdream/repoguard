"""The client is tested against a fake transport, so no test needs the network."""

import traceback
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr

from repoguard.github.client import GitHubClient, GitHubError, parse_pr_url

DIFF = (Path(__file__).parents[1] / "evals" / "cases" / "case_01.diff").read_text()
PR_URL = "https://github.com/octo/shop/pull/7"
TOKEN = "example-token-value"  # noqa: S105 - not a real token
Handler = Callable[[httpx.Request], httpx.Response]


def make_client(handler: Handler, token: str | None = None) -> GitHubClient:
    secret = SecretStr(token) if token else None
    return GitHubClient(token=secret, transport=httpx.MockTransport(handler))


@pytest.mark.parametrize(
    ("url", "parts"),
    [
        (PR_URL, ("octo", "shop", 7)),
        (PR_URL + "/", ("octo", "shop", 7)),
        ("https://github.com/my-org/my.repo_1/pull/123", ("my-org", "my.repo_1", 123)),
    ],
)
def test_valid_urls(url: str, parts: tuple[str, str, int]) -> None:
    assert parse_pr_url(url) == parts


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/octo/shop/pull/7",
        "https://gitlab.com/octo/shop/pull/7",
        "https://github.com.example.org/octo/shop/pull/7",
        "https://user@github.com/octo/shop/pull/7",
        "https://github.com/octo/./pull/7",
        "https://github.com/octo/../pull/7",
        "https://github.com/../shop/pull/7",
        "https://github.com/octo/shop/pull/0",
        "https://github.com/octo/shop/pull/abc",
        "https://github.com/octo/shop/pull/7/files",
        "https://github.com/octo/shop/pull/7?tab=1",
        "https://github.com/octo/shop/pull/7\n",
        "https://github.com/octo/shop/issues/7",
        "",
    ],
)
def test_invalid_urls(url: str) -> None:
    with pytest.raises(ValueError, match="Not a pull request URL"):
        parse_pr_url(url)


def test_fetch_pull_request() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.headers["Accept"] == "application/vnd.github.diff":
            return httpx.Response(200, text=DIFF)
        data = {"title": "Simplify config", "base": {"sha": "aaa"}, "head": {"sha": "bbb"}}
        return httpx.Response(200, json=data)

    with make_client(handler) as client:
        pull_request = client.fetch_pull_request(PR_URL)

    assert (pull_request.owner, pull_request.repo, pull_request.number) == ("octo", "shop", 7)
    assert pull_request.title == "Simplify config"
    assert (pull_request.base_sha, pull_request.head_sha) == ("aaa", "bbb")
    assert [file.path for file in pull_request.diff.files] == ["src/shop/payments.py"]
    assert [(request.method, str(request.url)) for request in requests] == [
        ("GET", "https://api.github.com/repos/octo/shop/pulls/7"),
        ("GET", "https://api.github.com/repos/octo/shop/compare/aaa...bbb"),
    ]
    assert all("Authorization" not in request.headers for request in requests)


def test_fetch_file_encodes_the_path_and_sends_ref() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, text="content\n")

    with make_client(handler) as client:
        content = client.fetch_file("octo", "shop", "docs/a b#?.py", "abc123")

    assert content == "content\n"
    [request] = requests
    assert request.url.raw_path == b"/repos/octo/shop/contents/docs/a%20b%23%3F.py?ref=abc123"
    assert request.headers["Accept"] == "application/vnd.github.raw+json"


@pytest.mark.parametrize(
    ("status", "message"),
    [
        (301, "unexpected response"),
        (401, "token is invalid"),
        (403, "rate limit"),
        (404, "not found"),
        (406, "too large"),
        (429, "rate limit"),
        (500, "unexpected response"),
    ],
)
def test_error_status(status: int, message: str) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(status, headers={"Location": "https://example.org"})

    with make_client(handler, TOKEN) as client, pytest.raises(GitHubError, match=message) as info:
        client.fetch_pull_request(PR_URL)

    assert len(requests) == 1  # no redirect is followed
    assert requests[0].headers["Authorization"] == f"Bearer {TOKEN}"
    assert TOKEN not in str(info.value)


@pytest.mark.parametrize("error_type", [httpx.ReadTimeout, httpx.LocalProtocolError])
def test_network_error_does_not_leak_the_token(error_type: type[httpx.RequestError]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        # Some transport errors quote the header that caused them.
        raise error_type(f"failed with {request.headers['Authorization']}", request=request)

    with make_client(handler, TOKEN) as client, pytest.raises(GitHubError) as info:
        client.fetch_pull_request(PR_URL)

    assert error_type.__name__ in str(info.value)
    assert TOKEN not in "".join(traceback.format_exception(info.value))
