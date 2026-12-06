import json
import urllib.error
import urllib.request
from dataclasses import dataclass

from app.predict.base import PredictionRequest, PredictionResult
from app.predict.elmfire_wire import pack_request, unpack_result


def _message(e: urllib.error.HTTPError) -> str:
    try:
        return json.loads(e.read().decode("utf-8"))["error"]["message"]
    except (ValueError, KeyError, TypeError):
        return str(e)


@dataclass(frozen=True)
class ElmfireWorker:
    url: str
    timeout_s: float = 900.0
    name: str = "elmfire"

    def predict(self, request: PredictionRequest) -> PredictionResult:
        inp = request.elmfire_weather
        if inp is None:
            raise ValueError(
                "ELMFIRE 기상 입력이 없습니다 — 예측 요청 때 출처(stations · deck)로 만들어"
                " 넘깁니다"
            )
        req = urllib.request.Request(
            f"{self.url.rstrip('/')}/run",
            data=pack_request(request),
            method="POST",
            headers={"Content-Type": "application/octet-stream"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as r:
                slices, meta = unpack_result(r.read())
        except urllib.error.HTTPError as e:
            message = _message(e)
            if e.code == 422:
                raise ValueError(message) from None
            raise RuntimeError(f"ELMFIRE worker {e.code}: {message}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise RuntimeError(f"ELMFIRE worker에 연결하지 못했습니다({self.url}): {e}") from None
        return PredictionResult(slices, inp.weather, self.name, {**meta, "worker": self.url})


__all__ = ["ElmfireWorker"]
