from typing import Any, Literal

from pydantic import BaseModel

from app.schemas.common import DateTimeOut, Id

StageCode = Literal["INITIAL", "STAGE1", "STAGE2"]
TriggerCode = Literal["PREDICTION", "CORRECTION"]
CategoryCode = Literal["IMMEDIATE", "STANDBY", "CONSULT", "REQUEST"]
StateCode = Literal["GENERATED", "PARTIAL", "FAILED", "REUSED", "NOT_TRIGGERED"]


class ProposalVersionOut(BaseModel):
    """버전 목록 한 줄(버전 하나)."""

    id: Id
    version: str
    trigger: TriggerCode
    created_at: DateTimeOut
    judged_stage: StageCode
    predicted_stage: StageCode
    category_counts: dict[CategoryCode, int]
    changed_count: int | None


class EvidenceOut(BaseModel):
    chunk_id: str
    label: str | None
    doc_name: str | None
    section: str | None
    page: int | None
    origin: str | None
    text: str | None


class SectionOut(BaseModel):
    title: str
    blocks: list[dict[str, Any]]
    kind: str | None = None


class ProposalItemOut(BaseModel):
    item_code: str
    name: str
    axis: Literal["SUPPRESSION", "EVACUATION"]
    state: StateCode
    categories: list[CategoryCode]
    finding: str
    withheld: list[dict[str, Any]] | None = None
    change_type: Literal["CHANGED", "SAME", "NEW"] | None
    sections: list[SectionOut]
    evidence: list[EvidenceOut]


class ProposalOut(BaseModel):
    """최신 · 특정 버전 제안서(같은 모양). items는 늘 12칸, S1 → E6."""

    id: Id
    version: str
    trigger: TriggerCode
    created_at: DateTimeOut
    base_at: DateTimeOut
    prediction_id: Id
    judged_stage: StageCode
    predicted_stage: StageCode
    items: list[ProposalItemOut]


class Pair(BaseModel):
    before: Any
    after: Any


class ParagraphSide(BaseModel):
    category: CategoryCode | None
    body: str | None


class ProposalChangeOut(BaseModel):
    change: Literal["ADDED", "REMOVED", "MODIFIED"]
    topic: str | None
    before: ParagraphSide | None
    after: ParagraphSide | None


class RowsDiff(BaseModel):
    added: list[str]
    removed: list[str]


class ItemDiffOut(BaseModel):
    item_code: str
    name: str
    change: Literal["CHANGED", "NEW", "REMOVED"]
    categories: Pair
    finding: Pair | None
    proposals: list[ProposalChangeOut]
    rows: RowsDiff
    note: str | None


class DiffCounts(BaseModel):
    changed: int
    wording_only: int
    same: int


class ProposalDiffOut(BaseModel):
    """첫 버전이면 previous_version · cause · counts null, items 빈 목록."""

    version: str
    previous_version: str | None
    trigger: TriggerCode
    created_at: DateTimeOut
    cause: str | None
    counts: DiffCounts | None
    items: list[ItemDiffOut]
    wording_only_items: list[str]
    same_items: list[str]
