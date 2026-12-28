"""The server-sent events of a review.

progress events come from the running graph. Everything after them is built from the
checkpoint, so that it is the same before and after a restart of the server.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field

import anyio
from fastapi.sse import ServerSentEvent
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import StateSnapshot

from repoguard.workflow import Stage, get_stage, review_config

POLL_SECONDS = 0.1
INCOMPLETE_MESSAGE = "The review did not finish. Start a new one."


@dataclass
class Run:
    """A review started by this process. Its thread writes, the event streams read."""

    nodes: list[str] = field(default_factory=list)  # finished nodes
    error: str | None = None
    finished: bool = False


def error_event(message: str) -> ServerSentEvent:
    return ServerSentEvent(event="error", data={"message": message})


def outcome_events(snapshot: StateSnapshot) -> list[ServerSentEvent]:
    """Events of a review that is not running."""
    stage = get_stage(snapshot)
    if stage in (Stage.UNKNOWN, Stage.INCOMPLETE):
        return [error_event(INCOMPLETE_MESSAGE)]  # must not look like an empty result
    values = snapshot.values
    findings = [
        {
            "index": index,
            "verified": result.verified,
            "problems": result.problems,
            **result.finding.model_dump(),
        }
        for index, result in enumerate(values["findings"])
    ]
    data = {
        "findings": findings,
        "skipped_files": values["pull_request"].diff.skipped_files,
        "failed_files": values["scan"].failed_files,
        "missing_files": values["rules"].missing_files,
    }
    events = [ServerSentEvent(event="findings", data=data)]
    if stage is Stage.FINISHED:
        url = values.get("review_url")
        events.append(ServerSentEvent(event="done", data={"review_url": url}))
    return events


async def review_events(
    graph: CompiledStateGraph, review_id: str, run: Run | None
) -> AsyncIterator[ServerSentEvent]:
    """All events so far, then new ones until the run stops.

    run is None for a review of an earlier process: it has no progress events.
    """
    if run is not None:
        sent = 0
        while True:
            finished = run.finished  # read first, so that no node gets lost
            for node in run.nodes[sent:]:
                yield ServerSentEvent(event="progress", data={"node": node})
                sent += 1
            if finished:
                break
            await anyio.sleep(POLL_SECONDS)
        if run.error is not None:
            yield error_event(run.error)
            return
    snapshot = await anyio.to_thread.run_sync(graph.get_state, review_config(review_id))
    for event in outcome_events(snapshot):
        yield event
