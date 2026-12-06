import json
import time
import urllib.request
from dataclasses import dataclass, field
from typing import Any


def _post(url: str, body: dict, timeout: float) -> dict:
    req = urllib.request.Request(
        url,
        json.dumps(body, ensure_ascii=False).encode("utf-8"),
        {"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


@dataclass
class Evidence:
    url: str = "http://127.0.0.1:8002"
    timeout: float = 60

    def fetch(self, ids: list[str]) -> tuple[list[dict], list[str]]:
        if not ids:
            return [], []
        out = _post(f"{self.url}/fetch", {"ids": list(dict.fromkeys(ids))}, self.timeout)
        return out["chunks"], out["missing"]

    def search(self, query: str, k: int = 2, exclude: list[str] = ()) -> list[dict]:
        return _post(
            f"{self.url}/search", {"query": query, "k": k, "exclude": list(exclude)}, self.timeout
        )["hits"]


@dataclass
class LLM:
    url: str = "http://127.0.0.1:8001"
    model: str = "exaone-4.5-33b-awq"
    timeout: float = 900
    calls: list[dict] = field(default_factory=list)

    def chat(
        self,
        messages: list[dict],
        schema: dict | None = None,
        thinking: bool = False,
        temperature: float = 0.1,
        max_tokens: int = 2048,
        tag: str = "",
    ) -> str:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "top_p": 0.95,
            "max_tokens": max_tokens,
            "chat_template_kwargs": {"enable_thinking": thinking},
        }
        if schema is not None and not thinking:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "out", "schema": schema},
            }
        t0 = time.time()
        out = _post(f"{self.url}/v1/chat/completions", body, self.timeout)
        text = out["choices"][0]["message"]["content"] or ""
        usage = out.get("usage", {})
        self.calls.append(
            {
                "tag": tag,
                "thinking": thinking,
                "seconds": round(time.time() - t0, 1),
                "prompt_tokens": usage.get("prompt_tokens"),
                "completion_tokens": usage.get("completion_tokens"),
                "finish": out["choices"][0].get("finish_reason"),
            }
        )
        return text
