from typing import Any, Protocol

LlmInput = dict[str, Any]
WrittenItem = dict[str, Any]
PrevItems = dict[str, dict[str, Any]]


class ProposalWriter(Protocol):
    name: str

    def write(self, llm_input: LlmInput, prev: PrevItems | None = None) -> list[WrittenItem]: ...
