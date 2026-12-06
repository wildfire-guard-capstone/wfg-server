from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, PlainSerializer

from app.core.time import KST

Id = Annotated[int, PlainSerializer(lambda v: str(v), return_type=str)]
DateTimeOut = Annotated[
    datetime, PlainSerializer(lambda v: v.astimezone(KST).isoformat(), return_type=str)
]
Geometry = dict[str, Any]


class In(BaseModel):
    """요청 본문. 명시하지 않은 필드는 422."""

    model_config = ConfigDict(extra="forbid")


def need_one(body: BaseModel) -> None:
    if not body.model_fields_set:
        raise ValueError("바꿀 값을 하나 이상 보내야 합니다.")


def no_nulls(body: BaseModel, *fields: str) -> None:
    for name in fields:
        if name in body.model_fields_set and getattr(body, name) is None:
            raise ValueError(f"{name}은(는) null로 바꿀 수 없습니다.")
