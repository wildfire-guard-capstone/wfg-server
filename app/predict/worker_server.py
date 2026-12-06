import json
import logging
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from app.predict.adj import ENV_KEY, parse_adj
from app.predict.base import Predictor
from app.predict.elmfire_wire import pack_error, pack_result, unpack_request

log = logging.getLogger("elmfire-worker")
MAX_BODY = 64 * 1024 * 1024


def predictor_from_env() -> Predictor:
    from app.predict.elmfire import ElmfirePredictor

    return ElmfirePredictor(
        deck=Path(os.environ.get("PREDICTOR_DECK", "/deck")),
        elmfire=os.environ.get("ELMFIRE_BIN", "elmfire_1.1"),
        work_dir=Path(os.environ.get("PREDICTOR_WORK_DIR", "/tmp/runs")),
        timeout_s=float(os.environ.get("ELMFIRE_TIMEOUT_S", "300")),
        adj=parse_adj(os.environ.get(ENV_KEY)),
    )


def make_server(address: tuple[str, int], predictor: Predictor) -> ThreadingHTTPServer:
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            if self.path != "/health":
                self._send(404, pack_error("NOT_FOUND", self.path))
                return
            self._send(200, json.dumps({"ok": True, "busy": lock.locked()}).encode())

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/run":
                self._send(404, pack_error("NOT_FOUND", self.path))
                return
            n = int(self.headers.get("Content-Length") or 0)
            if not 0 < n <= MAX_BODY:
                self._send(413, pack_error("PREDICTION_INVALID", f"요청 크기 {n} 바이트"))
                return
            try:
                request = unpack_request(self.rfile.read(n))
            except ValueError as e:
                self._send(422, pack_error("PREDICTION_INVALID", str(e)))
                return
            asked = time.monotonic()
            with lock:
                waited = time.monotonic() - asked
                status, body = self._run(request, waited)
            self._send(status, body)

        def _run(self, request, waited: float) -> tuple[int, bytes]:
            try:
                result = predictor.predict(request)
            except ValueError as e:
                return 422, pack_error("PREDICTION_INVALID", str(e))
            except TimeoutError as e:
                return 504, pack_error("ELMFIRE_TIMEOUT", str(e))
            except Exception as e:  # noqa: BLE001
                log.exception("ELMFIRE 실행 실패")
                return 500, pack_error("ELMFIRE_FAILED", f"{type(e).__name__}: {str(e)[:500]}")
            log.info("P1 ~ P8 완료: ELMFIRE %s초, 기다림 %.1f초", result.meta.get("wall_s"), waited)
            return 200, pack_result(
                result.slices, {**result.meta, "queue_wait_s": round(waited, 1)}
            )

        def log_message(self, fmt: str, *args) -> None:
            log.info("%s %s", self.address_string(), fmt % args)

    return ThreadingHTTPServer(address, Handler)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    port = int(os.environ.get("WORKER_PORT", "8080"))
    server = make_server(("0.0.0.0", port), predictor_from_env())  # noqa: S104
    log.info("ELMFIRE worker 시작: 포트 %s", port)
    server.serve_forever()


if __name__ == "__main__":
    main()
