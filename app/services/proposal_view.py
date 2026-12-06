from collections import Counter
from collections.abc import Sequence
from typing import Any

from sqlalchemy.orm import Session

from app.core.time import KST
from app.db.models import Prediction, Proposal, ProposalItem, SituationCorrection
from app.db.models.enums import ItemAxis, ItemCategory, ProposalTrigger
from app.repositories.proposals import items_by_proposal, previous_proposal
from app.services.proposal_compare import (
    CHANGED,
    CODES,
    ITEM_NAMES,
    category_code,
    change_of,
    changed_count,
    changes,
    item_diff,
    table_row,
)

STATE_CODE = {"ok": "GENERATED", "partial": "PARTIAL", "failed": "FAILED", "reused": "REUSED"}
NOT_TRIGGERED = "NOT_TRIGGERED"
AXIS_CODE = {"S": ItemAxis.SUPPRESSION.name, "E": ItemAxis.EVACUATION.name}
CHANGE_TYPE = {"CHANGED": "CHANGED", "NEW": "NEW", "WORDING_ONLY": "SAME", "SAME": "SAME"}
HIDDEN = ("quote_ok", "action", "writer")


def version_of(p: Proposal) -> str:
    return f"v{p.perimeter_version}.{p.seq}"


def category_counts(items: Sequence[ProposalItem]) -> dict[str, int]:
    n = Counter(c for i in items for c in i.categories)
    return {c.name: n[c] for c in ItemCategory}


def version_rows(session: Session, rows: Sequence[Proposal], limit: int) -> list[dict[str, Any]]:
    items = items_by_proposal(session, [p.id for p in rows])
    out = []
    for i, p in enumerate(rows[:limit]):
        prev = rows[i + 1] if i + 1 < len(rows) else None
        out.append(
            {
                "id": p.id,
                "version": version_of(p),
                "trigger": p.trigger.name,
                "created_at": p.created_at,
                "judged_stage": p.judged_stage.name,
                "predicted_stage": p.predicted_stage.name,
                "category_counts": category_counts(items[p.id]),
                "changed_count": None
                if prev is None
                else changed_count(items[prev.id], items[p.id]),
            }
        )
    return out


def _block(b: dict[str, Any]) -> dict[str, Any]:
    if b.get("type") == "table":
        out = {
            "type": "table",
            "head": b["head"],
            "rows": [table_row(r) if isinstance(r, dict) else list(r) for r in b["rows"]],
        }
        return out | ({"caption": b["caption"]} if b.get("caption") else {})
    if b.get("type") == "list":
        out = {
            "type": "list",
            "style": b.get("style"),
            "rows": [{"text": r["text"]} for r in b["rows"]],
        }
        return out | ({"caption": b["caption"]} if b.get("caption") else {})
    if b.get("type") == "detail":
        return {
            "type": "detail",
            "show": bool(b.get("show")),
            "blocks": [_block(d) for d in b.get("blocks", [])],
        }
    if b.get("type") == "basis":
        return {
            "type": "basis",
            "sentences": [
                {k: v for k, v in s.items() if k not in HIDDEN} for s in b.get("sentences", [])
            ],
        }
    out = {k: v for k, v in b.items() if k not in HIDDEN}
    if b.get("type") == "paragraph":
        out["category"] = category_code(b.get("category"))
        if b.get("details"):
            out["details"] = [_block(d) for d in b["details"]]
    return out


def sections_out(sections: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {"title": s.get("title", ""), "blocks": [_block(b) for b in s.get("blocks", [])]}
        | ({"kind": s["kind"]} if s.get("kind") else {})
        for s in sections
    ]


def _item_out(
    code: str, item: ProposalItem | None, prev: dict[str, ProposalItem] | None
) -> dict[str, Any]:
    if item is None:
        return {
            "item_code": code,
            "name": ITEM_NAMES[code],
            "axis": AXIS_CODE[code[0]],
            "state": NOT_TRIGGERED,
            "categories": [],
            "finding": "",
            "withheld": [],
            "change_type": None,
            "sections": [],
            "evidence": [],
        }
    change = None if prev is None else change_of(prev.get(code), item)
    return {
        "item_code": code,
        "name": item.detail.get("name") or ITEM_NAMES[code],
        "axis": item.axis.name,
        "state": STATE_CODE.get(item.state, item.state),
        "categories": [c.name for c in item.categories],
        "finding": item.detail.get("finding", ""),
        "withheld": item.detail.get("withheld", []),
        "change_type": CHANGE_TYPE.get(change) if change else None,
        "sections": sections_out(item.sections),
        "evidence": item.evidence,
    }


def proposal_out(session: Session, p: Proposal) -> dict[str, Any]:
    before = previous_proposal(session, p)
    items = items_by_proposal(session, [p.id] + ([before.id] if before else []))
    mine = {i.item_code: i for i in items[p.id]}
    prev = {i.item_code: i for i in items[before.id]} if before else None
    return {
        "id": p.id,
        "version": version_of(p),
        "trigger": p.trigger.name,
        "created_at": p.created_at,
        "base_at": session.get(Prediction, p.prediction_id).base_at,
        "prediction_id": p.prediction_id,
        "judged_stage": p.judged_stage.name,
        "predicted_stage": p.predicted_stage.name,
        "items": [_item_out(code, mine.get(code), prev) for code in CODES],
    }


def _hhmm(session: Session, p: Proposal) -> str:
    return session.get(Prediction, p.prediction_id).base_at.astimezone(KST).strftime("%H:%M")


def cause_of(session: Session, before: Proposal, after: Proposal) -> str:
    if after.trigger is ProposalTrigger.CORRECTION and after.correction_id is not None:
        text = session.get(SituationCorrection, after.correction_id).input_text
        return f"상황 정정: {text}"
    if after.perimeter_version != before.perimeter_version:
        return f"새 화선(v{after.perimeter_version}, 관측 {_hhmm(session, after)}) 보고로 다시 예측"
    return f"같은 화선에서 다시 예측(예측 기준 {_hhmm(session, after)})"


def diff_out(session: Session, p: Proposal) -> dict[str, Any]:
    head = {
        "version": version_of(p),
        "trigger": p.trigger.name,
        "created_at": p.created_at,
    }
    before = previous_proposal(session, p)
    if before is None:
        return head | {
            "previous_version": None,
            "cause": None,
            "counts": None,
            "items": [],
            "wording_only_items": [],
            "same_items": [],
        }
    items = items_by_proposal(session, [before.id, p.id])
    a = {i.item_code: i for i in items[before.id]}
    b = {i.item_code: i for i in items[p.id]}
    found = changes(items[before.id], items[p.id])
    changed = [item_diff(a.get(c), b.get(c), ch) for c, ch in found.items() if ch in CHANGED]
    wording = [c for c, ch in found.items() if ch == "WORDING_ONLY"]
    same = [c for c, ch in found.items() if ch == "SAME"]
    return head | {
        "previous_version": version_of(before),
        "cause": cause_of(session, before, p),
        "counts": {"changed": len(changed), "wording_only": len(wording), "same": len(same)},
        "items": changed,
        "wording_only_items": wording,
        "same_items": same,
    }
