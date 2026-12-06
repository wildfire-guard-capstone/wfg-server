import logging
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import replace
from pathlib import Path

from geoalchemy2.shape import to_shape
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from agent.clients import LLM, Evidence
from agent.prompt import head_of
from app.api.errors import ApiError
from app.core.config import get_settings
from app.db.models import Incident, Prediction
from app.db.models.enums import IncidentStatus, ProposalTrigger
from app.db.session import SessionLocal
from app.predict import PredictionRequest, Predictor, get_predictor
from app.predict.adj import parse_adj
from app.propose import ProposalWriter, get_writer
from app.propose.base import LlmInput
from app.repositories import base_data, event_logs, incidents, predictions
from app.repositories.engine_inputs import KST, site_of
from app.repositories.proposals import STAGE_OF, reusable_items, save_proposal
from app.services import operations
from app.services.engine import run_engine
from app.services.risk import compute_risk
from app.services.weather import SURFACE, surface_from_settings
from app.weather import Weather, WeatherProvider, WeatherRequest
from app.weather.base import check_weather
from app.weather.elmfire_input import (
    SOURCES,
    ElmfireWeatherInput,
    ElmfireWeatherRequest,
    ElmfireWeatherSource,
    check_input,
    deck_weather_profile,
)

log = logging.getLogger(__name__)
SessionFactory = Callable[[], AbstractContextManager[Session]]


def fetch_weather(session: Session, incident_id: int, provider: WeatherProvider) -> Weather:
    incident = incidents.get_incident(session, incident_id)
    perimeter = incidents.current_perimeter(session, incident_id)
    request = WeatherRequest(
        site_of(to_shape(incident.ignition_point)), perimeter.observed_at.astimezone(KST)
    )
    return check_weather(provider.fetch(request))


def elmfire_source_from_settings(name: str | None = None) -> ElmfireWeatherSource:
    s = get_settings()
    name = name or s.predictor_weather_field
    if name == "stations":
        if not (s.kma_api_key and s.data_go_kr_api_key):
            raise ValueError("기상 출처 stations에는 KMA_API_KEY · DATA_GO_KR_API_KEY가 필요합니다")
        from app.weather.field import station_field

        return station_field(s.kma_api_key, s.data_go_kr_api_key)
    if name == "deck":
        if not s.predictor_deck:
            raise ValueError("기상 출처 deck에는 PREDICTOR_DECK(덱 폴더)이 필요합니다")
        from app.weather.deck import DeckWeather

        return DeckWeather(Path(s.predictor_deck))
    raise ValueError(f"모르는 기상 출처: {name} (가능: {' · '.join(SOURCES)})")


def build_elmfire_weather(
    session: Session,
    incident_id: int,
    source: ElmfireWeatherSource,
    provider: WeatherProvider | None = None,
) -> ElmfireWeatherInput:
    deck = get_settings().predictor_deck
    if not deck:
        raise ValueError("PREDICTOR=elmfire에는 PREDICTOR_DECK(덱 폴더)이 필요합니다")
    incident = incidents.get_incident(session, incident_id)
    perimeter = incidents.current_perimeter(session, incident_id)
    base_at = perimeter.observed_at.astimezone(KST)
    site = site_of(to_shape(incident.ignition_point))
    server = None
    if source.uses_server_weather:
        if provider is None:
            raise ValueError(f"기상 출처 {source.name}에는 서버 기상(WEATHER)이 필요합니다")
        server = fetch_weather(session, incident_id, provider)
    profile = deck_weather_profile(Path(deck))
    inp = source.build(ElmfireWeatherRequest(base_at, site, profile, server))
    return check_input(inp, profile)


def run_prediction(
    session: Session,
    *,
    incident_id: int,
    predictor: Predictor,
    requested_by: int,
    weather: Weather | None = None,
    elmfire_weather: ElmfireWeatherInput | None = None,
    mode: str | None = None,
) -> int:
    incident = incidents.get_incident(session, incident_id)
    perimeter = incidents.current_perimeter(session, incident_id)
    start = to_shape(perimeter.geom)
    base_at = perimeter.observed_at.astimezone(KST)
    site = site_of(to_shape(incident.ignition_point))
    request = PredictionRequest(start, base_at, site, weather, elmfire_weather)
    result = predictor.predict(request)
    if result.weather.get("source") != "FIXED" and (surface := surface_from_settings(base_at)):
        result = replace(result, weather={**result.weather, SURFACE: surface})
    if mode:
        result = replace(result, meta={**result.meta, "mode": mode})
    return predictions.save_prediction(
        session,
        incident_id=incident_id,
        perimeter_id=perimeter.id,
        start=start,
        base_at=base_at,
        result=result,
        requested_by=requested_by,
    )


MODE_SOURCES = {"LIVE": "stations", "DEMO_ELMFIRE": "deck"}


def elmfire_predictor_from_settings() -> Predictor:
    s = get_settings()
    if s.elmfire_worker_url:
        from app.predict.elmfire_remote import ElmfireWorker

        return ElmfireWorker(s.elmfire_worker_url, s.elmfire_worker_timeout_s)
    if not s.predictor_deck:
        raise ValueError("ELMFIRE 예측에는 PREDICTOR_DECK(덱 폴더)이 필요합니다")
    options = {"deck": s.predictor_deck, "elmfire": s.elmfire_bin, "adj": parse_adj(s.elmfire_adj)}
    if s.predictor_work_dir:
        options["work_dir"] = s.predictor_work_dir
    return get_predictor("elmfire", **options)


def predictor_from_settings(mode: str | None = None) -> Predictor:
    s = get_settings()
    if mode in MODE_SOURCES or s.predictor == "elmfire":
        return elmfire_predictor_from_settings()
    options = {}
    if s.predictor == "file":
        options = {"path": s.predictor_path, "crs": s.predictor_crs}
        if s.predictor_weather:
            options["weather_path"] = s.predictor_weather
    return get_predictor(s.predictor, **options)


def writer_from_settings() -> ProposalWriter:
    s = get_settings()
    if s.proposal_writer != "agent":
        return get_writer(s.proposal_writer)
    if not s.evidence_url:
        raise ValueError("PROPOSAL_WRITER=agent에는 EVIDENCE_URL(근거 서버 주소)이 필요합니다")
    return get_writer(
        "agent",
        llm=LLM(url=s.llm_url, model=s.llm_model, timeout=s.proposal_llm_timeout_s),
        evidence=Evidence(url=s.evidence_url),
        names=known_names,
    )


def known_names() -> set[str]:
    with SessionLocal() as db:
        return base_data.known_names(db)


def reader_of(db: Session, incident_id: int) -> str:
    sigungu, _ = incidents.incident_names(db, incidents.get_incident(db, incident_id))
    return head_of(sigungu)


def _check_still_current(db: Session, incident_id: int, perimeter_id: int) -> None:
    incident = db.get(Incident, incident_id)
    db.refresh(incident)
    if incident.status is IncidentStatus.ENDED:
        raise ApiError(409, "INCIDENT_ENDED", "계산하는 동안 산불이 종료되었습니다.")
    if incidents.current_perimeter(db, incident_id).id != perimeter_id:
        raise ApiError(409, "STALE_PERIMETER", "계산하는 동안 화선이 바뀌었습니다.")


def _judge(db: Session, incident_id: int, prediction_id: int) -> tuple[LlmInput | None, int | None]:
    seen = _correction_id(db, incident_id)
    try:
        with db.begin_nested():
            llm_input = run_engine(
                db,
                incident_id=incident_id,
                reader=reader_of(db, incident_id),
                prediction_id=prediction_id,
            )
            stage = llm_input["bundles"]["stage"]["now"]["stage"]
            db.get(Incident, incident_id).current_stage = STAGE_OF[stage]
        return llm_input, seen
    except Exception:  # noqa: BLE001
        log.exception("규칙 엔진 실패(예측은 저장) — 예측 %s", prediction_id)
        return None, seen


def _correction_id(db: Session, incident_id: int) -> int | None:
    last = incidents.latest_correction(db, incident_id)
    return last[0] if last else None


def _risk_check(db: Session, prediction_id: int) -> None:
    try:
        compute_risk(db, db.get(Prediction, prediction_id))
    except Exception:  # noqa: BLE001
        log.exception("위험도 계산 실패(예측은 계속) — 예측 %s", prediction_id)


def _error_of(exc: Exception, op: operations.Operation) -> dict[str, str]:
    if isinstance(exc, ApiError):
        return {"code": exc.code, "message": exc.message}
    if op.stage == "SPREAD" and isinstance(exc, ValueError):
        return {"code": "PREDICTION_INVALID", "message": str(exc)}
    log.exception("예측 작업 실패 (%s, %s 단계)", op.id, op.stage)
    return {"code": "INTERNAL_ERROR", "message": "예측 중 오류가 발생했습니다."}


def run_prediction_operation(
    op: operations.Operation,
    perimeter_id: int,
    session_factory: SessionFactory,
    weather: Weather | None = None,
    elmfire_weather: ElmfireWeatherInput | None = None,
    mode: str | None = None,
) -> None:
    operations.update(op, status="RUNNING", stage="SPREAD")
    with session_factory() as db:
        try:
            predictor = predictor_from_settings(mode)
            pid = run_prediction(
                db,
                incident_id=op.incident_id,
                predictor=predictor,
                requested_by=op.user_id,
                weather=weather,
                elmfire_weather=elmfire_weather,
                mode=mode,
            )
            operations.update(op, stage="RISK")
            _risk_check(db, pid)
            operations.update(op, stage="RULES")
            llm_input, seen = _judge(db, op.incident_id, pid)
            operations.update(op, stage="COMMIT")
            _check_still_current(db, op.incident_id, perimeter_id)
            db.commit()
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            error = _error_of(exc, op)
            event_logs.add(
                db,
                "PREDICTION_FAILED",
                user_id=op.user_id,
                incident_id=op.incident_id,
                details={"operation_id": op.id, **error},
            )
            db.commit()
            operations.update(op, status="FAILED", error=error)
            return
    follow = operations.hand_over(
        op,
        "PROPOSAL_REGENERATION",
        {
            "prediction_id": str(pid),
            "mode": mode,
            "predictor": predictor.name,
        },
    )
    run_proposal_operation(
        follow,
        prediction_id=pid,
        session_factory=session_factory,
        llm_input=llm_input,
        seen_correction_id=seen,
    )


def run_proposal_operation(
    op: operations.Operation,
    *,
    prediction_id: int,
    session_factory: SessionFactory,
    correction_id: int | None = None,
    llm_input: LlmInput | None = None,
    seen_correction_id: int | None = None,
) -> None:
    operations.update(op, status="RUNNING", stage="RULES")
    with session_factory() as db:
        try:
            db.execute(select(func.now()))
            if llm_input is None or _correction_id(db, op.incident_id) != seen_correction_id:
                llm_input = run_engine(
                    db,
                    incident_id=op.incident_id,
                    reader=reader_of(db, op.incident_id),
                    prediction_id=prediction_id,
                )
            operations.update(op, stage="PROPOSAL_GENERATION")
            prev = reusable_items(db, prediction_id) if correction_id is not None else None
            written = writer_from_settings().write(llm_input, prev)
            operations.update(op, stage="COMMIT")
            incident = db.get(Incident, op.incident_id)
            db.refresh(incident)
            if incident.status is IncidentStatus.ENDED:
                raise ApiError(409, "INCIDENT_ENDED", "계산하는 동안 산불이 종료되었습니다.")
            latest = incidents.latest_prediction(db, op.incident_id)
            if latest is None or latest[0] != prediction_id:
                raise ApiError(409, "STALE_PREDICTION", "계산하는 동안 새 예측이 생겼습니다.")
            last = incidents.latest_correction(db, op.incident_id)
            if correction_id is not None and last is not None and last[0] != correction_id:
                raise ApiError(409, "STALE_SITUATION", "계산하는 동안 다른 정정이 들어왔습니다.")
            after_correction = correction_id is not None
            proposal_id = save_proposal(
                db,
                prediction_id=prediction_id,
                llm_input=llm_input,
                written=written,
                user_id=op.user_id,
                trigger=ProposalTrigger.CORRECTION
                if after_correction
                else ProposalTrigger.PREDICTION,
                correction_id=correction_id,
            )
            db.commit()
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            if isinstance(exc, ApiError):
                error = {"code": exc.code, "message": exc.message}
            else:
                log.exception("제안서 만들기 실패 (%s, %s 단계)", op.id, op.stage)
                error = {
                    "code": "PROPOSAL_FAILED",
                    "message": "제안서를 만드는 중 오류가 발생했습니다.",
                }
            event_logs.add(
                db,
                "PROPOSAL_FAILED",
                user_id=op.user_id,
                incident_id=op.incident_id,
                details={
                    "operation_id": op.id,
                    "prediction_id": prediction_id,
                    "correction_id": correction_id,
                    **error,
                },
            )
            db.commit()
            operations.update(op, status="FAILED", error=error)
            return
    operations.update(
        op,
        status="SUCCEEDED",
        result={
            "proposal_id": str(proposal_id),
            "prediction_id": str(prediction_id),
            "correction_id": str(correction_id) if correction_id is not None else None,
        },
    )
