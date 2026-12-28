"""The API with the real graph. GitHub and the LLM are faked, so no test needs the network."""

import json
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from test_graph import PR_URL, REVIEW_URL, SECOND, UNVERIFIED, FakeGitHub
from test_review import FINDING, FakeIndex, done, fake_model

from repoguard.api.main import create_app
from repoguard.config import Settings
from repoguard.github.client import GitHubClient
from repoguard.graph.graph import build_graph, open_checkpointer

API_TOKEN = "example-api-token"  # noqa: S105 - not a real token
AUTH = {"Authorization": f"Bearer {API_TOKEN}"}
NODES = ["fetch_pr", "load_rules", "run_scanners", "review_agent", "verify"]
APPROVE = {"decisions": {"0": True, "1": False}}


class Fakes:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.github = FakeGitHub()
        self.findings = [FINDING, SECOND, UNVERIFIED]
        self.model_error: Exception | None = None
        self.gate = threading.Event()  # clear it to keep a review running
        self.gate.set()
        self.post_seconds = 0.0

    def _handle(self, request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            time.sleep(self.post_seconds)
        return self.github(request)

    def _model(self):
        assert self.gate.wait(10)
        if self.model_error:
            raise self.model_error
        return fake_model(done(*self.findings))

    @contextmanager
    def open_graph(self, settings: Settings) -> Iterator:
        with (
            GitHubClient(None, httpx.MockTransport(self._handle)) as client,
            open_checkpointer(settings.data_dir / "checkpoints.db") as checkpointer,
        ):
            yield build_graph(client, self._model, lambda pr, rules: FakeIndex(), checkpointer)

    @contextmanager
    def client(
        self, token: str | None = API_TOKEN, repo: str = "Octo/Shop"
    ) -> Iterator[TestClient]:
        """A new app on the same database, like a restarted server."""
        settings = Settings(
            _env_file=None,
            api_token=SecretStr(token) if token else None,
            allowed_repo=repo,
            data_dir=self.folder,
        )
        with TestClient(create_app(settings, self.open_graph), headers=AUTH) as client:
            yield client


@pytest.fixture
def fakes(tmp_path: Path) -> Fakes:
    return Fakes(tmp_path)


def start(client: TestClient) -> str:
    response = client.post("/reviews", json={"pr_url": PR_URL})
    assert response.status_code == 202
    return response.json()["review_id"]


def events(client: TestClient, review_id: str) -> list[tuple[str, dict]]:
    """Read the stream to its end, which is when the run stops."""
    response = client.get(f"/reviews/{review_id}/events")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    result = []
    for block in response.text.split("\n\n"):
        fields = dict(
            line.split(": ", 1) for line in block.splitlines() if not line.startswith(":")
        )
        if fields:
            result.append((fields["event"], json.loads(fields["data"])))
    return result


def names(stream: list[tuple[str, dict]]) -> list[str]:
    return [data["node"] if event == "progress" else event for event, data in stream]


def decide(client: TestClient, review_id: str, body: dict = APPROVE) -> httpx.Response:
    return client.post(f"/reviews/{review_id}/decision", json=body)


def test_full_flow(fakes: Fakes) -> None:
    with fakes.client() as client:
        review_id = start(client)
        stream = events(client, review_id)
        assert names(stream) == [*NODES, "findings"]
        data = stream[-1][1]
        assert [(f["index"], f["verified"]) for f in data["findings"]] == [
            (0, True),
            (1, True),
            (2, False),
        ]
        assert data["findings"][0]["file"] == "app.py" and data["findings"][2]["problems"]
        assert data["missing_files"] == ["CONTRIBUTING.md", "AGENTS.md"]
        assert data["skipped_files"] == data["failed_files"] == []
        assert fakes.github.posted == []

        response = decide(client, review_id)
        assert (response.status_code, response.json()) == (200, {"review_url": REVIEW_URL})
        [review] = fakes.github.posted
        assert len(review["comments"]) == 1

        again = events(client, review_id)
        assert again[:-1] == stream
        assert again[-1] == ("done", {"review_url": REVIEW_URL})
        assert decide(client, review_id).status_code == 409

    with fakes.client() as client:  # no progress events after a restart
        assert events(client, review_id) == again[-2:]
        assert decide(client, review_id).status_code == 409


@pytest.mark.parametrize(
    ("findings", "expected"), [([UNVERIFIED], ["findings", "done"]), ([], ["findings", "done"])]
)
def test_nothing_to_approve(fakes: Fakes, findings: list, expected: list) -> None:
    fakes.findings = findings
    with fakes.client() as client:
        review_id = start(client)
        stream = events(client, review_id)
        assert names(stream) == [*NODES, *expected]
        assert stream[-1][1] == {"review_url": None}
        assert decide(client, review_id, {"decisions": {}}).status_code == 409


@pytest.mark.parametrize(
    "header", [None, "", "Bearer wrong", f"Basic {API_TOKEN}", API_TOKEN, "Bearer "]
)
def test_missing_and_wrong_token(fakes: Fakes, header: str | None) -> None:
    with fakes.client() as client:
        del client.headers["Authorization"]
        headers = {} if header is None else {"Authorization": header}
        responses = [
            client.post("/reviews", json={"pr_url": PR_URL}, headers=headers),
            client.post("/reviews", content=b"{broken", headers=headers),
            client.get("/reviews/abc/events", headers=headers),
            client.get(f"/reviews/abc/events?token={API_TOKEN}", headers=headers),
            client.post("/reviews/abc/decision", json=APPROVE, headers=headers),
            client.get("/docs", headers=headers),
            client.get("/openapi.json", headers=headers),
        ]
        assert {response.status_code for response in responses} == {401}


def test_unset_token_refuses_everything(fakes: Fakes) -> None:
    with fakes.client(token=None) as client:
        for header in [AUTH, {"Authorization": "Bearer "}, {"Authorization": "Bearer None"}]:
            response = client.post("/reviews", json={"pr_url": PR_URL}, headers=header)
            assert response.status_code == 401


def test_only_the_allowed_repo(fakes: Fakes) -> None:
    with fakes.client() as client:
        for url in ["https://github.com/octo/other/pull/7", "https://github.com/evil/shop/pull/7"]:
            assert client.post("/reviews", json={"pr_url": url}).status_code == 403
        response = client.post("/reviews", json={"pr_url": "https://user:pw@github.com/x"})
        assert response.status_code == 422 and "pw" not in response.text
        response = client.post("/reviews", json={"pr_url": ["secret-input"]})
        assert response.status_code == 422 and "secret-input" not in response.text
        review_id = start(client)
        events(client, review_id)

    # The setting changed, or the command line saved a review of another repository.
    with fakes.client(repo="octo/other") as client:
        assert client.get(f"/reviews/{review_id}/events").status_code == 404
        assert decide(client, review_id).status_code == 403
        assert fakes.github.posted == []


def test_one_review_at_a_time(fakes: Fakes) -> None:
    fakes.gate.clear()
    with fakes.client() as client:
        review_id = start(client)
        assert client.post("/reviews", json={"pr_url": PR_URL}).status_code == 409
        assert decide(client, review_id).status_code == 409
        fakes.gate.set()
        assert names(events(client, review_id))[-1] == "findings"
        events(client, start(client))


@pytest.mark.parametrize(
    "body",
    [
        {"decisions": {}},
        {"decisions": {"0": True}},
        {"decisions": {"0": True, "1": True, "2": True}},  # 2 is unverified
        {"decisions": {"0": True, "7": True}},
        {"decisions": {"0": True, "1": "false"}},
        {"decisions": {"0": True, "1": 1}},
        {"decisions": {"0": True, "1": None}},
        {},
    ],
)
def test_invalid_decisions(fakes: Fakes, body: dict) -> None:
    with fakes.client() as client:
        review_id = start(client)
        events(client, review_id)
        assert decide(client, review_id, body).status_code == 422
        assert fakes.github.posted == []
        assert decide(client, review_id).status_code == 200  # still open


def test_retry_after_a_failed_post(fakes: Fakes) -> None:
    with fakes.client() as client:
        review_id = start(client)
        events(client, review_id)
        fakes.github.post_status = 403
        response = decide(client, review_id)
        assert response.status_code == 502
        assert "GitHub returned 403" in response.json()["detail"]
        assert names(events(client, review_id))[-1] == "findings"  # not done

    fakes.github.post_status = 200
    with fakes.client() as client:
        response = decide(client, review_id)
        assert response.json() == {"review_url": REVIEW_URL}
        [review] = fakes.github.posted
        [comment] = review["comments"]
        assert comment["line"] == FINDING["line"]


def test_retry_with_other_decisions_is_refused(fakes: Fakes) -> None:
    with fakes.client() as client:
        review_id = start(client)
        events(client, review_id)
        fakes.github.post_status = 403
        assert decide(client, review_id).status_code == 502

    fakes.github.post_status = 200
    with fakes.client() as client:
        response = decide(client, review_id, {"decisions": {"0": False, "1": True}})
        assert response.status_code == 409
        assert '{"0": true, "1": false}' in response.json()["detail"]
        assert fakes.github.posted == []
        assert decide(client, review_id).status_code == 200  # the saved ones still work


def test_parallel_decisions_post_once(fakes: Fakes) -> None:
    fakes.post_seconds = 0.3
    with fakes.client() as client:
        review_id = start(client)
        events(client, review_id)
        with ThreadPoolExecutor(2) as pool:
            responses = list(pool.map(lambda _: decide(client, review_id), range(2)))
        assert sorted(response.status_code for response in responses) == [200, 409]
        assert len(fakes.github.posted) == 1


def test_failed_run(fakes: Fakes) -> None:
    fakes.model_error = ValueError("message of a library with a secret")
    with fakes.client() as client:
        review_id = start(client)
        stream = events(client, review_id)
        assert names(stream) == [*NODES[:3], "error"]
        assert stream[-1][1] == {"message": "ValueError"}
        assert decide(client, review_id).status_code == 409

    with fakes.client() as client:  # after a restart: still an error, not an empty result
        [(event, data)] = events(client, review_id)
        assert event == "error" and "did not finish" in data["message"]
        assert decide(client, review_id).status_code == 409
    assert fakes.github.posted == []


def test_unknown_id(fakes: Fakes) -> None:
    with fakes.client() as client:
        assert client.get("/reviews/nope/events").status_code == 404
        assert decide(client, "nope").status_code == 404
