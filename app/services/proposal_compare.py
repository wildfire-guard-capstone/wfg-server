import json
import re
from collections import Counter
from collections.abc import Sequence
from typing import Any, Protocol

from app.db.models.enums import ItemCategory
from rules.items import e1, e2, e3, e4, e5, e6, s1, s2, s3, s4, s5, s6
from rules.items.requests import ROW_KEYS

ITEM_NAMES = {m.ID: m.NAME for m in (s1, s2, s3, s4, s5, s6, e1, e2, e3, e4, e5, e6)}
CODES = list(ITEM_NAMES)
CHANGED = ("CHANGED", "NEW", "REMOVED")
TABLE_KEYS = ROW_KEYS
RELATIVE = re.compile(
    r", 직전 [^)·]+|\s*직전 회차 .+?에서 (?:올랐|내려갔)습니다\.|\s*/ 바뀐 곳: .*$"
)

Sections = Sequence[dict[str, Any]]
CATEGORY_VALUES = {c.value for c in ItemCategory}


class Item(Protocol):
    item_code: str
    categories: Sequence[Any]
    sections: Sections
    detail: dict[str, Any]


def norm(text: str | None) -> str:
    return RELATIVE.sub("", text or "").strip()


def paragraphs(sections: Sections) -> list[dict[str, Any]]:
    return [b for s in sections for b in s.get("blocks", []) if b.get("type") == "paragraph"]


def facts(sections: Sections) -> list[dict[str, Any]]:
    return [b for s in sections for b in s.get("blocks", []) if b.get("type") == "fact"]


def llm_texts(sections: Sections) -> list[str]:
    out = []
    for s in sections:
        for b in s.get("blocks", []):
            if b.get("type") == "reason":
                out.append(b.get("text", ""))
            elif b.get("type") == "basis":
                out += [x.get("text", "") for x in b.get("sentences", [])]
    return out


def table_row(row: dict[str, Any]) -> list[Any]:
    return [row.get(k) for k in TABLE_KEYS]


def rows_of(sections: Sections) -> list[str]:
    out = []
    for s in sections:
        blocks = [
            d
            for b in s.get("blocks", [])
            for d in [
                b,
                *(b.get("details") or [] if b.get("type") == "paragraph" else []),
                *(b.get("blocks") or [] if b.get("type") == "detail" else []),
            ]
        ]
        for b in blocks:
            if b.get("type") == "list":
                out += [r["text"].replace("**", "") for r in b["rows"]]
            elif b.get("type") == "table":
                out += [
                    " · ".join(str(v) for v in (table_row(r) if isinstance(r, dict) else r) if v)
                    for r in b["rows"]
                ]
            elif b.get("type") == "note":
                out.append(b["text"])
    return out


def category_code(c: Any) -> str:
    if isinstance(c, ItemCategory):
        return c.name
    return ItemCategory(c).name if c in CATEGORY_VALUES else c


def _codes(item: Item) -> list[str]:
    return [category_code(c) for c in item.categories]


def _engine_side(item: Item) -> tuple[Any, ...]:
    ps = paragraphs(item.sections)
    return (
        norm(item.detail.get("finding")),
        _codes(item),
        sorted({str(p.get("topic")) for p in ps}),
        sorted(rows_of(item.sections)),
        [norm(p.get("situation")) for p in ps],
    )


RELATIVE_KEYS = {"prev", "change", "reported_at"}


def _facts(item: Item) -> str:
    def strip(o: Any) -> Any:
        if isinstance(o, dict):
            return {k: strip(v) for k, v in o.items() if k not in RELATIVE_KEYS}
        return [strip(v) for v in o] if isinstance(o, (list, tuple)) else o

    return json.dumps(strip(item.detail.get("facts")), sort_keys=True, default=str)


def change_of(before: Item | None, after: Item | None) -> str | None:
    if before is None and after is None:
        return None
    if before is None:
        return "NEW"
    if after is None:
        return "REMOVED"
    if _engine_side(before) != _engine_side(after):
        return "CHANGED"
    bodies = [
        [p.get("body") for p in paragraphs(i.sections)]
        + [f.get("text") for f in facts(i.sections)]
        + llm_texts(i.sections)
        for i in (before, after)
    ]
    if bodies[0] == bodies[1]:
        return "SAME"
    return "CHANGED" if _facts(before) != _facts(after) else "WORDING_ONLY"


def changes(before: Sequence[Item], after: Sequence[Item]) -> dict[str, str]:
    a = {i.item_code: i for i in before}
    b = {i.item_code: i for i in after}
    out = {code: change_of(a.get(code), b.get(code)) for code in CODES}
    return {code: c for code, c in out.items() if c is not None}


def changed_count(before: Sequence[Item], after: Sequence[Item]) -> int:
    return sum(c in CHANGED for c in changes(before, after).values())


def _pairs(a: Item | None, b: Item | None) -> list[tuple[dict | None, dict | None]]:
    pa = paragraphs(a.sections) if a else []
    pb = paragraphs(b.sections) if b else []
    out: list[tuple[dict | None, dict | None]] = []
    for t in dict.fromkeys([p.get("topic") for p in pb + pa]):
        xs = [p for p in pa if p.get("topic") == t]
        ys = [p for p in pb if p.get("topic") == t]
        if t is None:
            xb, yb = [x["body"] for x in xs], [y["body"] for y in ys]
            out += [(x, None) for x in xs if x["body"] not in yb]
            out += [(None, y) for y in ys if y["body"] not in xb]
        else:
            n = max(len(xs), len(ys))
            out += [
                (xs[i] if i < len(xs) else None, ys[i] if i < len(ys) else None) for i in range(n)
            ]
    return out


def _side(p: dict[str, Any] | None) -> dict[str, Any] | None:
    return p and {"category": category_code(p.get("category")), "body": p.get("body")}


def item_diff(a: Item | None, b: Item | None, change: str) -> dict[str, Any]:
    fa = a.detail.get("finding") if a else None
    fb = b.detail.get("finding") if b else None
    ra = Counter(rows_of(a.sections)) if a else Counter()
    rb = Counter(rows_of(b.sections)) if b else Counter()
    proposals = [
        {
            "change": "ADDED" if x is None else "REMOVED" if y is None else "MODIFIED",
            "topic": (y or x).get("topic"),
            "before": _side(x),
            "after": _side(y),
        }
        for x, y in _pairs(a, b)
        if not (
            x and y and x.get("body") == y.get("body") and x.get("category") == y.get("category")
        )
    ]
    failed = (
        [
            blk["text"]
            for s in b.sections
            for blk in s.get("blocks", [])
            if blk.get("type") == "failed"
        ]
        if b
        else []
    )
    code = (a or b).item_code
    return {
        "item_code": code,
        "name": (b or a).detail.get("name") or ITEM_NAMES.get(code, ""),
        "change": change,
        "categories": {"before": a and _codes(a), "after": b and _codes(b)},
        "finding": None if a and b and norm(fa) == norm(fb) else {"before": fa, "after": fb},
        "proposals": proposals,
        "rows": {"added": list((rb - ra).elements()), "removed": list((ra - rb).elements())},
        "note": failed[0] if failed else None,
    }
