from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from shapely.geometry.base import BaseGeometry


@dataclass(frozen=True)
class Place:
    id: int
    name: str
    kind: str | None
    geom: BaseGeometry
    village_id: int | None = None
    sigungu: str | None = None
    daytime_only: bool = False
    emergency: bool = False
    capacity: int | None = None
    tier: str | None = None


@dataclass(frozen=True)
class PowerLine:
    id: int
    voltage_kv: int
    geom: BaseGeometry


@dataclass(frozen=True)
class RoadPiece:
    id: int
    grade: str
    name: str | None
    ref: str | None
    geom: BaseGeometry


@dataclass(frozen=True)
class Base:
    id: int
    name: str
    kind: str
    sigungu: str
    sido: str
    coverage: Sequence[str]
    geom: BaseGeometry
    helicopters: int | None = None
    vehicles: int | None = None
    deployed_helicopters: int | None = None
    deployed_vehicles: int | None = None


@dataclass(frozen=True)
class Deployed:
    helicopter: Mapping[str, int] = field(default_factory=dict)
    crew: Mapping[str, int] = field(default_factory=dict)
    vehicle: Mapping[str, int] = field(default_factory=dict)
    reported_at: str | None = None
