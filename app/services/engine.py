from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.repositories.engine_inputs import build_inputs
from rules.llm_input import build_llm_input


def run_engine(
    session: Session,
    *,
    incident_id: int,
    reader: str,
    prediction_id: int | None = None,
    generated_at: datetime | None = None,
) -> dict[str, Any]:
    inputs, incident = build_inputs(
        session,
        incident_id=incident_id,
        reader=reader,
        prediction_id=prediction_id,
        generated_at=generated_at,
    )
    return build_llm_input(inputs, incident)
