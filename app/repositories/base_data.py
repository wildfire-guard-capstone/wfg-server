import re
from collections import defaultdict
from collections.abc import Sequence
from typing import Any

from shapely import wkb
from shapely.geometry.base import BaseGeometry
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.models._types import SRID
from rules.core.facility import Points
from rules.core.places import Base, Place, PowerLine, RoadPiece
from rules.core.regions import Region
from rules.core.villages import AdminVillage, Village

IN_AREA = "ST_Intersects({col}, ST_GeomFromText(:wkt, :srid))"

BASE_KIND = {
    "forest": "산림청 헬기",
    "local_lease": "지자체 임차헬기",
    "local": "지상 진화대",
}


def _area(area: BaseGeometry) -> dict[str, Any]:
    return {"wkt": area.wkt, "srid": SRID}


def _geom(value: bytes) -> BaseGeometry:
    return wkb.loads(bytes(value))


def regions(session: Session, area: BaseGeometry) -> tuple[list[Region], list[Region]]:
    rows = session.execute(
        text(
            "SELECT level, name, ST_AsBinary(geom) FROM admin_areas"
            f" WHERE level IN ('SIDO', 'SIGUNGU') AND {IN_AREA.format(col='geom')}"
        ),
        _area(area),
    ).all()
    sido = [Region(name, _geom(g)) for level, name, g in rows if level == "SIDO"]
    sigungu = [Region(name, _geom(g)) for level, name, g in rows if level == "SIGUNGU"]
    return sido, sigungu


def neighbors(session: Session, area: BaseGeometry) -> dict[str, list[str]]:
    rows = session.execute(
        text(
            "SELECT a.name, b.name FROM admin_areas a"
            " JOIN admin_areas b ON b.id = ANY(a.neighbor_ids)"
            f" WHERE a.level = 'SIGUNGU' AND {IN_AREA.format(col='a.geom')} ORDER BY b.name"
        ),
        _area(area),
    ).all()
    out: dict[str, list[str]] = defaultdict(list)
    for name, neighbor in rows:
        out[name].append(neighbor)
    return dict(out)


def villages(session: Session, area: BaseGeometry) -> list[Village]:
    rows = session.execute(
        text(
            "SELECT v.id, v.name, e.name, s.name, ST_AsBinary(v.geom), v.population, v.pop65_est"
            " FROM villages v JOIN admin_areas e ON e.id = v.admin_area_id"
            " JOIN admin_areas s ON s.id = e.parent_id"
            f" WHERE {IN_AREA.format(col='v.geom')} ORDER BY v.id"
        ),
        _area(area),
    ).all()
    return [Village(i, n, emd, sgg, _geom(g), pop, p65) for i, n, emd, sgg, g, pop, p65 in rows]


def admin_villages(session: Session, village_ids: Sequence[int]) -> list[AdminVillage]:
    if not village_ids:
        return []
    rows = session.execute(
        text(
            "SELECT id, village_id, name, seq, hall_name, ST_AsBinary(hall_point),"
            " ST_AsBinary(geom) FROM admin_villages WHERE village_id = ANY(:ids)"
            " ORDER BY village_id, seq"
        ),
        {"ids": list(village_ids)},
    ).all()
    return [
        AdminVillage(i, vid, name, seq, hall_name, _geom(h) if h else None, _geom(g) if g else None)
        for i, vid, name, seq, hall_name, h, g in rows
    ]


def facilities(session: Session, area: BaseGeometry) -> dict[str, list[Place]]:
    rows = session.execute(
        text(
            "WITH near AS (SELECT id, neighbor_ids FROM admin_areas"
            f"   WHERE level = 'SIGUNGU' AND {IN_AREA.format(col='geom')})"
            " SELECT f.id, f.type, f.subtype, f.name, ST_AsBinary(f.geom), f.village_id, s.name,"
            " f.capacity, f.attrs FROM facilities f JOIN admin_areas s ON s.id = f.sigungu_id"
            " WHERE f.sigungu_id IN"
            "   (SELECT id FROM near UNION SELECT unnest(neighbor_ids) FROM near)"
            " ORDER BY f.id"
        ),
        _area(area),
    ).all()
    out: dict[str, list[Place]] = {
        k: []
        for k in ["vulnerable", "shelters", "heritage", "police", "fire_stations", "hospitals"]
    }
    slot = {
        "VULNERABLE": "vulnerable",
        "SHELTER": "shelters",
        "HERITAGE": "heritage",
        "POLICE": "police",
        "FIRE_STATION": "fire_stations",
    }
    for fid, ftype, subtype, name, g, village_id, sigungu, capacity, attrs in rows:
        place = Place(
            id=fid,
            name=name,
            kind=subtype,
            geom=_geom(g),
            village_id=village_id,
            sigungu=sigungu,
            daytime_only=bool(attrs.get("daytime_only")),
            emergency=bool(attrs.get("emergency")),
            capacity=capacity,
            tier=attrs.get("tier"),
        )
        if ftype in slot:
            out[slot[ftype]].append(place)
        if attrs.get("emergency"):
            out["hospitals"].append(place)
    return out


def junction_kind(name: str) -> str:
    return "JC" if "분기점" in name or "JC" in name.upper() else "IC"


def voltage_kv(value: str | None) -> int | None:
    numbers = [int(n) for n in re.findall(r"\d+", value or "")]
    return max(numbers) // 1000 if numbers else None


def substation_kind(attrs: dict[str, Any]) -> str:
    if attrs.get("type") == "substation":
        return "변전소"
    return "태양광" if attrs.get("source") == "solar" else "발전소"


def map_features(session: Session, area: BaseGeometry, house_area: BaseGeometry) -> dict[str, Any]:
    rows = session.execute(
        text(
            "SELECT id, kind, name, ST_AsBinary(geom), attrs FROM map_features"
            " WHERE kind IN ('road', 'junction', 'power_line', 'substation')"
            f" AND {IN_AREA.format(col='geom')} ORDER BY id"
        ),
        _area(area),
    ).all()
    roads, junctions, lines, subs = [], [], [], []
    for fid, kind, name, g, attrs in rows:
        geom = _geom(g)
        if kind == "road":
            roads.append(RoadPiece(fid, attrs.get("highway", ""), name, attrs.get("ref"), geom))
        elif kind == "junction" and name:
            junctions.append(Place(fid, name, junction_kind(name), geom))
        elif kind == "power_line" and (kv := voltage_kv(attrs.get("voltage"))):
            lines.append(PowerLine(fid, kv, geom))
        elif kind == "substation":
            subs.append(Place(fid, name or "", substation_kind(attrs), geom))
    xy = session.execute(
        text(
            "SELECT ST_X(geom), ST_Y(geom) FROM map_features"
            f" WHERE kind = 'house' AND {IN_AREA.format(col='geom')}"
        ),
        _area(house_area),
    ).all()
    houses: Points = ([x for x, _ in xy], [y for _, y in xy])
    return {
        "roads": roads,
        "junctions": junctions,
        "power_lines": lines,
        "substations": subs,
        "houses": houses,
    }


def bases(session: Session, incident_id: int) -> list[Base]:
    rows = session.execute(
        text(
            "SELECT b.id, b.name, b.org_type, ST_AsBinary(b.geom), s.name, d.name,"
            " ARRAY(SELECT a.name FROM admin_areas a WHERE a.id = ANY(b.coverage_area_ids)),"
            " count(r.id) FILTER (WHERE r.kind = 'HELICOPTER'),"
            " count(r.id) FILTER (WHERE r.kind = 'HELICOPTER' AND r.status = 'AVAILABLE'),"
            " count(r.id) FILTER (WHERE r.kind = 'VEHICLE' AND r.status = 'AVAILABLE'),"
            " count(r.id) FILTER (WHERE r.kind = 'HELICOPTER' AND r.deployed_incident_id = :inc),"
            " count(r.id) FILTER (WHERE r.kind = 'VEHICLE' AND r.deployed_incident_id = :inc)"
            " FROM resource_bases b"
            " JOIN LATERAL (SELECT name, parent_id FROM admin_areas WHERE level = 'SIGUNGU'"
            "   ORDER BY ST_Distance(geom, b.geom) LIMIT 1) s ON true"
            " JOIN admin_areas d ON d.id = s.parent_id"
            " LEFT JOIN resources r ON r.base_id = b.id"
            " WHERE b.geom IS NOT NULL GROUP BY b.id, s.name, d.name ORDER BY b.id"
        ),
        {"inc": incident_id},
    ).all()
    out = []
    for bid, name, org, g, sgg, sido, coverage, heli, heli_av, veh_av, heli_dep, veh_dep in rows:
        kind = BASE_KIND.get(org) or ("소방 헬기" if org == "fire" and heli else "지상 소방")
        out.append(
            Base(
                id=bid,
                name=name,
                kind=kind,
                sigungu=sgg,
                sido=sido,
                coverage=list(coverage),
                geom=_geom(g),
                helicopters=heli_av,
                vehicles=veh_av,
                deployed_helicopters=heli_dep,
                deployed_vehicles=veh_dep,
            )
        )
    return out


def known_names(session: Session) -> set[str]:
    rows = session.execute(
        text(
            "SELECT name FROM villages"
            " UNION SELECT name FROM admin_villages"
            " UNION SELECT name FROM admin_areas WHERE parent_id IS NOT NULL"
            " UNION SELECT name FROM facilities"
            " UNION SELECT name FROM resource_bases"
        )
    ).scalars()
    return {n for n in rows if n and len(n) >= 2}
