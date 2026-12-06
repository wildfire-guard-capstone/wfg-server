from typing import Any

from app.propose.agent import AgentWriter
from app.propose.base import LlmInput, PrevItems, ProposalWriter, WrittenItem

WRITERS = {
    "agent": AgentWriter,
}
REQUIRED = {"agent": ("llm", "evidence")}


def get_writer(name: str, **options: Any) -> ProposalWriter:
    if name not in WRITERS:
        raise ValueError(f"모르는 작성기: {name} (가능: {', '.join(WRITERS)})")
    for need in REQUIRED.get(name, ()):
        if options.get(need) is None:
            raise ValueError(f"작성기 {name}에는 {need} 설정이 필요합니다")
    return WRITERS[name](**options)


__all__ = ["WRITERS", "LlmInput", "PrevItems", "ProposalWriter", "WrittenItem", "get_writer"]
