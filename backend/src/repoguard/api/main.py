"""The FastAPI app.

Usage, from backend/ (one worker only):
    uv run uvicorn repoguard.api.main:app
"""

import secrets
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractContextManager, asynccontextmanager

import anyio
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from langgraph.graph.state import CompiledStateGraph
from starlette.types import ASGIApp, Receive, Scope, Send

from repoguard import workflow
from repoguard.api.routes import Reviews, router
from repoguard.config import Settings, get_settings

GraphOpener = Callable[[Settings], AbstractContextManager[CompiledStateGraph]]


class RequireToken:
    """Refuse every request without the API token.

    A middleware, so that no route can be forgotten and nothing of a request is read before.
    """

    def __init__(self, app: ASGIApp, settings: Callable[[], Settings]) -> None:
        self._app = app
        self._settings = settings

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan" or self._is_authorized(scope):
            await self._app(scope, receive, send)
        elif scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
        else:
            response = JSONResponse(
                {"detail": "Not authenticated"}, 401, headers={"WWW-Authenticate": "Bearer"}
            )
            await response(scope, receive, send)

    def _is_authorized(self, scope: Scope) -> bool:
        token = self._settings().api_token
        if token is None or not token.get_secret_value():
            return False
        scheme, _, given = dict(scope["headers"]).get(b"authorization", b"").partition(b" ")
        return scheme.lower() == b"bearer" and secrets.compare_digest(
            given, token.get_secret_value().encode()
        )


async def _invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
    # The default answer repeats the input, which could contain credentials.
    return JSONResponse({"detail": "Invalid request body"}, 422)


def create_app(
    settings: Settings | None = None, open_graph: GraphOpener = workflow.open_graph
) -> FastAPI:
    """The arguments are only set by tests."""

    def current_settings() -> Settings:
        return settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        with open_graph(current_settings()) as graph:
            app.state.reviews = Reviews(graph, current_settings().allowed_repo)
            try:
                yield
            finally:
                await anyio.to_thread.run_sync(app.state.reviews.wait)

    # No docs pages: the API will be public, and they would need the token too.
    app = FastAPI(
        title="RepoGuard", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None
    )
    app.add_middleware(RequireToken, settings=current_settings)
    app.add_exception_handler(RequestValidationError, _invalid_request)
    app.include_router(router)
    return app


app = create_app()
