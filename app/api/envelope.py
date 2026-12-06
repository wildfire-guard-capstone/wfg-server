import uuid
from typing import Any

from fastapi import FastAPI, Request
from pydantic import BaseModel


class Meta(BaseModel):
    request_id: str


class Envelope[T](BaseModel):
    data: T
    meta: Meta


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None
    has_more: bool


def request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "")


def ok(request: Request, data: Any) -> dict[str, Any]:
    return {"data": data, "meta": {"request_id": request_id(request)}}


def add_request_id(app: FastAPI) -> None:
    @app.middleware("http")
    async def _request_id(request: Request, call_next):
        rid = f"req-{uuid.uuid4().hex[:16]}"
        request.state.request_id = rid
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        return response
