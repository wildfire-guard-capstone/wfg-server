# ruff: noqa: E501
"""AI 어시스턴트(F-29 질의응답 · F-30 상황 정정) — 통합지휘권자의 입력 하나를 받아
답변 · 정정 확인안 · 처리 불가 안내 중 하나를 돌려준다.
"""

from assistant.context import Context
from assistant.service import Assistant

__all__ = ["Assistant", "Context"]
