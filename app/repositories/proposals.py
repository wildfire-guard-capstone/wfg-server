from collections.abc import Sequence
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import FirePerimeter, Incident, Prediction, Proposal, ProposalItem
from app.db.models.enums import ItemAxis, ItemCategory, ProposalTrigger, ResponseStage
from app.propose.base import LlmInput, PrevItems, WrittenItem
from app.repositories import event_logs, incidents
from app.services.proposal_compare import changed_count, paragraphs
from rules.core.stage import LABEL

STAGE_OF = {label: ResponseStage[stage.name] for stage, label in LABEL.items()}
AXIS_OF = {"S": ItemAxis.SUPPRESSION, "E": ItemAxis.EVACUATION}
Sections = Sequence[dict[str, Any]]


def categories_of(sections: Sections) -> list[ItemCategory]:
    found = {ItemCategory(p["category"]) for p in paragraphs(sections)}
    return [c for c in ItemCategory if c in found]


def text_of(sections: Sections) -> str:
    return "\n".join(p["body"] for p in paragraphs(sections))


def items_of(session: Session, proposal_id: int) -> list[ProposalItem]:
    return list(
        session.scalars(select(ProposalItem).where(ProposalItem.proposal_id == proposal_id))
    )


def reusable_items(session: Session, prediction_id: int) -> PrevItems:
    p = session.scalar(
        select(Proposal)
        .where(Proposal.prediction_id == prediction_id)
        .order_by(Proposal.id.desc())
        .limit(1)
    )
    if p is None:
        return {}
    return {
        i.item_code: {
            "input_key": i.input_key,
            "state": i.state,
            "version": f"v{p.perimeter_version}.{p.seq}",
            "proposals": [],
            "item": {
                "id": i.item_code,
                "name": i.detail.get("name"),
                "state": i.state,
                "finding": i.detail.get("finding"),
                "withheld": i.detail.get("withheld") or [],
                "sections": i.sections,
                "evidence": i.evidence,
            },
        }
        for i in items_of(session, p.id)
        if i.input_key
    }


def previous_proposal(session: Session, p: Proposal) -> Proposal | None:
    return session.scalar(
        select(Proposal)
        .where(Proposal.incident_id == p.incident_id, Proposal.id < p.id)
        .order_by(Proposal.id.desc())
        .limit(1)
    )


def items_by_proposal(session: Session, ids: Sequence[int]) -> dict[int, list[ProposalItem]]:
    out: dict[int, list[ProposalItem]] = {i: [] for i in ids}
    if ids:
        rows = session.scalars(select(ProposalItem).where(ProposalItem.proposal_id.in_(ids)))
        for row in rows:
            out[row.proposal_id].append(row)
    return out


def list_proposals(
    session: Session, incident_id: int, *, before_id: int | None, limit: int
) -> list[Proposal]:
    q = (
        select(Proposal)
        .where(Proposal.incident_id == incident_id)
        .order_by(Proposal.id.desc())
        .limit(limit + 1)
    )
    if before_id is not None:
        q = q.where(Proposal.id < before_id)
    return list(session.scalars(q))


def next_seq(session: Session, incident_id: int, perimeter_version: int) -> int:
    last = session.scalar(
        select(func.max(Proposal.seq)).where(
            Proposal.incident_id == incident_id, Proposal.perimeter_version == perimeter_version
        )
    )
    return (last or 0) + 1


def save_proposal(
    session: Session,
    *,
    prediction_id: int,
    llm_input: LlmInput,
    written: list[WrittenItem],
    user_id: int,
    trigger: ProposalTrigger = ProposalTrigger.PREDICTION,
    correction_id: int | None = None,
) -> int:
    engine_items = {it["id"]: it for it in llm_input["items"]}
    if [w["id"] for w in written] != list(engine_items):
        raise ValueError("작성기 결과의 항목이 엔진 항목과 다릅니다")
    prediction = session.get(Prediction, prediction_id)
    incident_id = prediction.incident_id
    perimeter_version = session.get(FirePerimeter, prediction.perimeter_id).version_no
    prev = incidents.latest_proposal(session, incident_id)
    prev_items = items_of(session, prev.id) if prev else None
    stage = llm_input["bundles"]["stage"]
    proposal = Proposal(
        incident_id=incident_id,
        prediction_id=prediction_id,
        perimeter_version=perimeter_version,
        seq=next_seq(session, incident_id, perimeter_version),
        trigger=trigger,
        correction_id=correction_id,
        judged_stage=STAGE_OF[stage["now"]["stage"]],
        predicted_stage=STAGE_OF[stage["p5"]["stage"]],
        context=llm_input["bundles"],
    )
    session.add(proposal)
    session.flush()
    items = [
        ProposalItem(
            proposal_id=proposal.id,
            axis=AXIS_OF[w["id"][0]],
            item_code=w["id"],
            state=w["state"],
            categories=categories_of(w["sections"]),
            sections=w["sections"],
            evidence=w["evidence"],
            text=text_of(w["sections"]),
            detail=engine_items[w["id"]],
            input_key=w.get("input_key"),
        )
        for w in written
    ]
    session.add_all(items)
    session.get(Incident, incident_id).current_stage = proposal.judged_stage
    details = {
        "proposal_id": proposal.id,
        "version": f"v{perimeter_version}.{proposal.seq}",
        "trigger": proposal.trigger.name,
        "changed_items": None if prev_items is None else changed_count(prev_items, items),
    }
    event_logs.add(
        session, "PROPOSAL_CREATED", user_id=user_id, incident_id=incident_id, details=details
    )
    for item in items:
        if item.state == "failed":
            event_logs.add(
                session,
                "ITEM_NO_EVIDENCE",
                user_id=user_id,
                incident_id=incident_id,
                details={"proposal_id": proposal.id, "item_code": item.item_code},
            )
    session.flush()
    return proposal.id
