from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from shapely.geometry.base import BaseGeometry

from rules.core.area import range_areas
from rules.core.commander import Commander, decide_commander, handover_steps
from rules.core.facility import FacilityCount, Points, count_facilities
from rules.core.places import Base, Deployed, Place, PowerLine, RoadPiece
from rules.core.regions import Region, spanned
from rules.core.stage import (
    Change,
    Stage,
    StageJudgment,
    Trend,
    judge_stage,
    stage_change,
    stage_trend,
)
from rules.core.sun import is_night, next_events
from rules.core.villages import (
    AdminVillage,
    EdgeOnly,
    Reached,
    Village,
    VillageField,
    reached_villages,
)
from rules.core.weather import WindSummary, summarize_wind

NEXT_P = 5


@dataclass(frozen=True)
class Inputs:
    base_at: datetime
    generated_at: datetime
    reader: str
    prev_stage: Stage | None
    ranges: Sequence[BaseGeometry]
    ignition: BaseGeometry
    wind_ms: Mapping[int, float]
    wind_deg: Mapping[int, float]
    houses: Points
    sido: Sequence[Region]
    sigungu: Sequence[Region]
    villages: Sequence[Village]
    site: tuple[float, float]
    field: Mapping[int, VillageField]
    temp_c: float | None = None
    rh_pct: float | None = None
    heritage: Sequence[Place] = ()
    temples: Sequence[Place] = ()
    substations: Sequence[Place] = ()
    power_lines: Sequence[PowerLine] = ()
    vulnerable: Sequence[Place] = ()
    shelters: Sequence[Place] = ()
    roads: Sequence[RoadPiece] = ()
    junctions: Sequence[Place] = ()
    police: Sequence[Place] = ()
    fire_stations: Sequence[Place] = ()
    hospitals: Sequence[Place] = ()
    bases: Sequence[Base] = ()
    deployed: Deployed | None = None
    neighbors: Mapping[str, Sequence[str]] = field(default_factory=dict)
    forest_dept: Mapping[str, str] = field(default_factory=dict)
    prev_alerts: Sequence[tuple[str, str, str]] = ()
    admin_villages: Sequence[AdminVillage] = ()


@dataclass(frozen=True)
class Span:
    sido: list[str]
    sigungu: list[str]


@dataclass(frozen=True)
class Context:
    base_at: datetime
    generated_at: datetime
    reader: str
    areas_ha: list[float]
    wind: WindSummary
    facility: FacilityCount
    stage_now: StageJudgment
    stage_p5: StageJudgment
    trend: Trend
    change: Change
    prev_stage: Stage | None
    span_now: Span
    span_p5: Span
    commander_now: Commander
    commander_next: Commander
    commander_steps: list[tuple[int, Commander]]
    villages: list[Reached]
    edge_villages: list[EdgeOnly]
    site: tuple[float, float]
    field: Mapping[int, VillageField]
    sunset: datetime
    sunrise: datetime
    now_is_night: bool
    inputs: Inputs

    @property
    def village_by_id(self) -> dict[int, Reached]:
        return {r.village.id: r for r in self.villages}


def _span(area: BaseGeometry, inputs: Inputs) -> Span:
    return Span(sido=spanned(area, inputs.sido), sigungu=spanned(area, inputs.sigungu))


def build_context(inputs: Inputs) -> Context:
    p0, p5 = inputs.ranges[0], inputs.ranges[5]
    areas = range_areas(inputs.ranges)
    wind = summarize_wind(inputs.wind_ms)
    facility = count_facilities(p5, inputs.houses, [h.geom for h in inputs.heritage])
    stage_now = judge_stage(areas[0], wind.now_ms, facility.total)
    stage_p5 = judge_stage(areas[5], wind.mean_0_5_ms, facility.total)
    trend = stage_trend(stage_now.stage, stage_p5.stage)
    change = stage_change(inputs.prev_stage, stage_now.stage)
    span_now, span_p5 = _span(p0, inputs), _span(p5, inputs)
    sunset, sunrise = next_events(inputs.base_at, *inputs.site)
    spans = [span_now] + [_span(inputs.ranges[p], inputs) for p in range(1, NEXT_P)] + [span_p5]
    by_p = [decide_commander(areas[p], s.sido, s.sigungu) for p, s in enumerate(spans)]
    commander_now, commander_next = by_p[0], by_p[NEXT_P]
    villages, edges = _villages(inputs)
    return Context(
        base_at=inputs.base_at,
        generated_at=inputs.generated_at,
        reader=inputs.reader,
        areas_ha=areas,
        wind=wind,
        facility=facility,
        stage_now=stage_now,
        stage_p5=stage_p5,
        trend=trend,
        change=change,
        prev_stage=inputs.prev_stage,
        span_now=span_now,
        span_p5=span_p5,
        commander_now=commander_now,
        commander_next=commander_next,
        commander_steps=handover_steps(by_p),
        villages=villages,
        edge_villages=edges,
        site=inputs.site,
        field=inputs.field,
        sunset=sunset,
        sunrise=sunrise,
        now_is_night=is_night(inputs.base_at, *inputs.site),
        inputs=inputs,
    )


def _villages(inputs: Inputs) -> tuple[list[Reached], list[EdgeOnly]]:
    have = {v.sigungu for v in inputs.villages}
    missing = [sg for sg in spanned(inputs.ranges[8], inputs.sigungu) if sg not in have]
    if missing:
        raise ValueError(f"리 자료가 없는 시 · 군 · 구: {missing}")
    return reached_villages(inputs.villages, inputs.ranges, inputs.houses, inputs.admin_villages)
