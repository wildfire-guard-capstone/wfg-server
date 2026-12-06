import re
from typing import Any

from agent import cite
from agent.clients import Evidence

K = 5


def query(name: str, scope: str, extra: list[str] | None = None) -> str:
    words = [name, scope, *(extra or [])]
    return re.sub(r"\s+", " ", " ".join(w for w in words if w)).strip()


def search(
    evidence: Evidence, name: str, scope: str, extra: list[str] | None = None, k: int = K
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    q = query(name, scope, extra)
    hits = evidence.search(q, k=k) if q else []
    out = [h | {"origin": "검색", "query": q, "rank": i + 1} for i, h in enumerate(hits[:k])]
    for c in out:
        c["label"] = cite.label(c)
    log = {
        "queries": [q] if q else [],
        "k": k,
        "found": [(h["chunk_id"], round(h.get("score") or 0.0, 4), q) for h in out],
    }
    return out, log


K_PART = 4
K_MAX = 10


def search_parts(
    evidence: Evidence,
    name: str,
    parts: list[Any],
    extra: list[str] | None = None,
    k_part: int = K_PART,
    k_max: int = K_MAX,
    k_single: int = K,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    single = len(parts) == 1 and getattr(parts[0], "untitled", False)
    queries = []
    for p in parts:
        words = [w for w in [p.scope, *(extra or []), *p.query_words] if w]
        q = query(name, "" if single else p.title, words)
        queries.append((p, q))
    found: dict[str, dict[str, Any]] = {}
    lists: list[list[dict[str, Any]]] = []
    logs = []
    for p, q in queries:
        k = k_single if single else k_part
        hits = evidence.search(q, k=k) if q else []
        lists.append(
            [
                h | {"origin": "검색", "query": q, "part": "" if single else p.title}
                for h in hits[:k]
            ]
        )
        logs += [(h["chunk_id"], round(h.get("score") or 0.0, 4), q) for h in hits[:k]]
    limit = k_single if single else k_max
    for rank in range(max((len(x) for x in lists), default=0)):
        for hs in lists:
            if rank < len(hs) and hs[rank]["chunk_id"] not in found and len(found) < limit:
                found[hs[rank]["chunk_id"]] = hs[rank] | {"rank": rank + 1}
    out = list(found.values())
    for c in out:
        c["label"] = cite.label(c)
    log = {"queries": [q for _, q in queries], "k": limit, "k_part": k_part, "found": logs}
    return out, log


PAGE_ID = re.compile(r"^SM-p\d{3}$")


def expand_pages(ids: list[str], parts: int = 9) -> list[str]:
    out = []
    for i in ids:
        out += [f"{i}-s{k:02d}" for k in range(1, parts + 1)] if PAGE_ID.match(i) else [i]
    return out
