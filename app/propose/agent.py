from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from agent.generate import Agent
from agent.situation import flags
from app.propose.base import LlmInput, PrevItems, WrittenItem

CALL_FAILED = "LLM 호출 실패"


class WriterUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class AgentWriter:
    llm: Any
    evidence: Any
    names: Callable[[], set[str]] = set
    workers: int = 4
    name: str = "agent"
    parts: bool = True

    def write(self, llm_input: LlmInput, prev: PrevItems | None = None) -> list[WrittenItem]:
        situation = flags(llm_input["bundles"], llm_input["items"], llm_input["common"])
        common = llm_input["common"] | {"situation": situation}
        agent = Agent(self.llm, self.evidence, self.names(), workers=self.workers, parts=self.parts)
        items, logs = agent.run(common, llm_input["items"], prev)
        tried = [log for log in logs if not log.get("reused_from")]
        if tried and all(_never_reached(log) for log in tried):
            raise WriterUnavailable("LLM 서버에 닿지 못했습니다(터널 · vLLM 확인)")
        return [{k: v for k, v in it.items() if k != "proposals"} for it in items]


def _never_reached(log: dict[str, Any]) -> bool:
    attempts = log.get("attempts") or []
    return bool(attempts) and all(
        any(e.startswith(CALL_FAILED) for e in (a.get("errors") or {}).get("-", []))
        for a in attempts
    )
