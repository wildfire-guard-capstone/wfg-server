import re
from typing import Any

SHORT = {
    "SM": "표준매뉴얼",
    "LAW-FDPA": "산림재난방지법",
    "DEC-FDPA": "시행령",
    "RUL-FDPA": "시행규칙",
    "LAW-DSMA": "재난안전법",
    "DEC-DSMA": "재난안전법 시행령",
    "RUL-DSMA": "재난안전법 시행규칙",
    "REG-ROLE": "규정",
    "NOTI-MOBL": "고시",
}
CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮"
_ID = re.compile(
    r"^(?P<doc>[A-Z0-9]+-[A-Z0-9]+)-(?:a(?P<art>\d+)(?:_(?P<sub>\d+))?|t(?P<tab>\d+))"
    r"(?:-h(?P<h1>\d+)(?:-(?P<h2>\d+))?)?"
)


def doc_short(chunk: dict[str, Any]) -> str:
    return SHORT.get(chunk.get("doc_id") or "", chunk.get("doc_name") or chunk.get("doc_id") or "")


def label(chunk: dict[str, Any]) -> str:
    cid = chunk["chunk_id"]
    if chunk.get("doc_id") == "SM" or cid.startswith("SM-"):
        page = chunk.get("page") or re.match(r"SM-p(\d+)", cid).group(1)
        return f"p.{int(page)}"
    m = _ID.match(cid)
    if not m:
        return f"{doc_short(chunk)} {chunk.get('section') or ''}".strip()
    doc = SHORT.get(m["doc"], chunk.get("doc_name") or m["doc"])
    if m["tab"] is not None:
        return f"{doc} 별표" + (f" {int(m['tab'])}" if int(m["tab"]) else "")
    art = f"제{int(m['art'])}조" + (f"의{int(m['sub'])}" if m["sub"] else "")
    if m["h1"]:
        lo, hi = int(m["h1"]), int(m["h2"] or m["h1"])
        art += "·".join(CIRCLED[i - 1] for i in range(lo, hi + 1) if 0 < i <= len(CIRCLED))
    return f"{doc} {art}"


def render(chunks: list[dict[str, Any]]) -> str:
    pages, rest = [], []
    for c in chunks:
        lab = label(c)
        if lab.startswith("p."):
            pages.append(lab[2:])
        else:
            rest.append(lab)
    head = ["p." + "·".join(sorted(dict.fromkeys(pages), key=int))] if pages else []
    parts = head + list(dict.fromkeys(rest))
    return f"[{', '.join(parts)}]" if parts else ""
