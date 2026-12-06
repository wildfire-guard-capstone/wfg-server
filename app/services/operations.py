import threading
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

KEEP = 200
ACTIVE = ("QUEUED", "RUNNING")


@dataclass
class Operation:
    id: str
    kind: str
    incident_id: int
    user_id: int
    status: str = "QUEUED"
    stage: str | None = None
    result: dict[str, Any] | None = None
    error: dict[str, str] | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


_ops: dict[str, Operation] = {}
_lock = threading.Lock()


def start(kind: str, incident_id: int, user_id: int) -> Operation | None:
    with _lock:
        if any(o.incident_id == incident_id and o.status in ACTIVE for o in _ops.values()):
            return None
        op = Operation(f"op-{uuid.uuid4().hex[:12]}", kind, incident_id, user_id)
        _ops[op.id] = op
        done = [o for o in _ops.values() if o.status not in ACTIVE]
        for old in sorted(done, key=lambda o: o.created_at)[: max(0, len(done) - KEEP)]:
            del _ops[old.id]
        return op


def hand_over(op: Operation, kind: str, result: dict[str, Any]) -> Operation:
    with _lock:
        follow = Operation(f"op-{uuid.uuid4().hex[:12]}", kind, op.incident_id, op.user_id)
        _ops[follow.id] = follow
        op.status = "SUCCEEDED"
        op.result = {**result, "proposal_operation_id": follow.id}
        return follow


def get(op_id: str) -> Operation | None:
    with _lock:
        return _ops.get(op_id)


def is_running(incident_id: int) -> bool:
    return running(incident_id) is not None


def running(incident_id: int) -> Operation | None:
    with _lock:
        return next(
            (o for o in _ops.values() if o.incident_id == incident_id and o.status in ACTIVE),
            None,
        )


def update(op: Operation, **changes: Any) -> None:
    with _lock:
        for k, v in changes.items():
            setattr(op, k, v)
