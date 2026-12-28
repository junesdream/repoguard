"""The endpoints and the reviews behind them."""

import json
import logging
import threading
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import StateSnapshot
from pydantic import BaseModel, StrictBool

from repoguard.api.sse import INCOMPLETE_MESSAGE, Run, review_events
from repoguard.errors import InputError
from repoguard.github.client import parse_pr_url
from repoguard.workflow import Stage, error_message, get_stage, resume_review, review_config

logger = logging.getLogger(__name__)


class ReviewRequest(BaseModel):
    pr_url: str


class ReviewCreated(BaseModel):
    review_id: str


class DecisionRequest(BaseModel):
    decisions: dict[str, StrictBool]  # index of a verified finding -> post it


class DecisionResult(BaseModel):
    review_url: str | None


class Reviews:
    """One per process. The locks do not work across processes, so run one worker."""

    def __init__(self, graph: CompiledStateGraph, allowed_repo: str) -> None:
        self.graph = graph
        self._allowed_repo = allowed_repo.casefold()
        self._runs: dict[str, Run] = {}
        # One review at a time: it limits cost, and detect-secrets is not thread-safe.
        self._review_lock = threading.Lock()
        self._decide_lock = threading.Lock()  # so that two requests cannot both post
        self._thread: threading.Thread | None = None

    def start(self, pr_url: str) -> str:
        try:
            allowed = self._is_allowed(pr_url)
        except InputError as error:
            raise HTTPException(422, str(error)) from None
        if not allowed:
            raise HTTPException(403, "Reviews are not allowed for this repository")
        if not self._review_lock.acquire(blocking=False):
            raise HTTPException(409, "Another review is running. Try again later.")
        review_id = uuid4().hex
        run = self._runs[review_id] = Run()
        self._thread = threading.Thread(target=self._run, args=(review_id, pr_url, run))
        try:
            self._thread.start()
        except RuntimeError:
            self._review_lock.release()
            raise
        return review_id

    def wait(self) -> None:
        """Let a running review finish before the database gets closed."""
        if self._thread is not None:
            self._thread.join()

    def find(self, review_id: str) -> Run | None:
        """Return the run, or None for a review that is only in the database."""
        run = self._runs.get(review_id)
        if run is None:
            snapshot = self._snapshot(review_id)
            pr_url = snapshot.values.get("pr_url")
            # The command line uses the same database, also for other repositories.
            if get_stage(snapshot) is Stage.UNKNOWN or (pr_url and not self._is_allowed(pr_url)):
                raise HTTPException(404, "Unknown review")
        return run

    def decide(self, review_id: str, decisions: dict[str, bool]) -> str | None:
        with self._decide_lock:
            run = self._runs.get(review_id)
            if run is not None and not run.finished:
                raise HTTPException(409, "The review is still running")
            if run is not None and run.error is not None:
                raise HTTPException(409, INCOMPLETE_MESSAGE)
            snapshot = self._snapshot(review_id)
            stage = get_stage(snapshot)
            if stage is Stage.UNKNOWN:
                raise HTTPException(404, "Unknown review")
            if stage is Stage.INCOMPLETE:
                raise HTTPException(409, INCOMPLETE_MESSAGE)
            if stage is Stage.FINISHED:
                raise HTTPException(409, "This review is already finished")
            if not self._is_allowed(snapshot.values["pr_url"]):
                raise HTTPException(403, "Reviews are not allowed for this repository")
            verified = {
                str(index)
                for index, result in enumerate(snapshot.values["findings"])
                if result.verified
            }
            if not decisions or decisions.keys() != verified:
                raise HTTPException(422, "Send one decision for every verified finding, no others")
            # After a failed post, the decisions are saved and cannot be changed any more.
            saved = stage is Stage.POSTING_FAILED
            if saved and decisions != snapshot.values["decisions"]:
                # Posting the saved ones could publish a finding that was just rejected.
                raise HTTPException(
                    409,
                    "Posting failed earlier and the decisions of that attempt are saved. They "
                    "cannot be changed. To retry, send exactly these: "
                    + json.dumps(snapshot.values["decisions"], sort_keys=True),
                )
            try:
                return resume_review(self.graph, review_id, None if saved else decisions)
            except Exception as error:
                message = error_message(error)
                logger.warning("Posting review %s failed: %s", review_id, message)
                raise HTTPException(502, message) from None

    def _run(self, review_id: str, pr_url: str, run: Run) -> None:
        try:
            updates = self.graph.stream(
                {"pr_url": pr_url},
                review_config(review_id),
                stream_mode="updates",
                durability="sync",
            )
            for update in updates:
                run.nodes.extend(node for node in update if node != "__interrupt__")
        except Exception as error:
            run.error = error_message(error)
            logger.warning("Review %s failed: %s", review_id, run.error)
        finally:
            # In this order: who sees the run as finished can start the next review.
            self._review_lock.release()
            run.finished = True

    def _snapshot(self, review_id: str) -> StateSnapshot:
        return self.graph.get_state(review_config(review_id))

    def _is_allowed(self, pr_url: str) -> bool:
        owner, repo, _ = parse_pr_url(pr_url)
        return f"{owner}/{repo}".casefold() == self._allowed_repo


def get_reviews(request: Request) -> Reviews:
    return request.app.state.reviews


ReviewsDep = Annotated[Reviews, Depends(get_reviews)]


def find_run(review_id: str, reviews: ReviewsDep) -> Run | None:
    # A dependency, because a 404 is only possible before the stream starts.
    return reviews.find(review_id)


router = APIRouter(prefix="/reviews")


@router.post("", status_code=202)
def create_review(body: ReviewRequest, reviews: ReviewsDep) -> ReviewCreated:
    return ReviewCreated(review_id=reviews.start(body.pr_url))


@router.get("/{review_id}/events", response_class=EventSourceResponse)
async def get_events(
    review_id: str, reviews: ReviewsDep, run: Annotated[Run | None, Depends(find_run)]
) -> AsyncIterator[ServerSentEvent]:
    async for event in review_events(reviews.graph, review_id, run):
        yield event


@router.post("/{review_id}/decision")
def decide(review_id: str, body: DecisionRequest, reviews: ReviewsDep) -> DecisionResult:
    return DecisionResult(review_url=reviews.decide(review_id, body.decisions))
