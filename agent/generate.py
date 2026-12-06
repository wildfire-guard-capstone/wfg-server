# ruff: noqa: E501
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from agent import calc, check, cite, judgment, parts, polish, prompt, retrieve, situate, situation
from agent.clients import LLM, Evidence
from agent.prompt import FACT_STEPS

FAILED_TEXT = (
    "검사를 통과한 제안이 없어 이 항목의 제안은 표시하지 않았습니다(이벤트 로그: 근거 부족)."
)
ATTEMPTS = 3
FACT_KEY = -2
LOST_MIN, LOST_SHARE = 3, 0.5
NO_ALLOWED: tuple[set[str], set[str], str] = (set(), set(), "")


def lost_values(
    props: list[dict[str, Any]],
    history: dict[str, set[str]],
    allowed: tuple[set[str], set[str], str],
    names: set[str],
) -> dict[int, list[str]]:
    out: dict[int, list[str]] = {}
    for i, p in enumerate(props):
        before = history.get(str(i), set())
        if not before:
            continue
        gone = before - check.data_values(p.get("text") or "", allowed, names)
        if len(gone) >= LOST_MIN and len(gone) > LOST_SHARE * len(before):
            out[i] = sorted(gone)
    return out


def input_key(msgs: list[dict[str, str]]) -> str:
    raw = json.dumps(msgs, ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def with_citation(text: str, chunks: list[dict[str, Any]], see: str | None = None) -> str:
    mark = cite.render(chunks)
    body = text.rstrip()
    if body.endswith("."):
        body = body[:-1]
    out = f"{body} {mark}." if mark else f"{body}."
    if see and "참조" not in out:
        out += f" 세부 내용은 {see} 참조."
    return out


def _para(p: dict[str, Any], by_id: dict[str, dict[str, Any]]) -> dict[str, Any]:
    chunks = [by_id[e] for e in p.get("evidence") or [] if e in by_id]
    return {
        "type": "paragraph",
        "category": p["category"],
        "text": with_citation(p["text"], chunks),
        "body": with_citation(p["text"], []),
        "cite": cite.render(chunks),
        "action_text": p["text"],
        "evidence": p.get("evidence") or [],
        "quote": p.get("quote", ""),
        "quote_ok": p.get("quote_ok"),
        "source": "llm",
    }


def fact_blocks(facts: dict[str, str] | None) -> list[dict[str, Any]]:
    return [
        {"type": "fact", "step": step, "text": facts[step], "source": "llm"}
        for step in FACT_STEPS
        if facts and (facts.get(step) or "").strip()
    ]


def assemble(
    item: dict[str, Any],
    proposals: list[dict[str, Any]],
    by_id: dict[str, dict[str, Any]],
    state: str,
    facts: dict[str, str] | None = None,
    with_rules: bool = True,
) -> dict[str, Any]:
    paras = [_para(p, by_id) for p in proposals]
    rest_sections = []
    if with_rules:
        for s in item.get("sections", []):
            data = [
                {k: v for k, v in b.items() if k != "writer"}
                for b in s.get("blocks", [])
                if b.get("type") in judgment.DATA_BLOCKS
            ]
            if data:
                rest_sections.append({"title": s.get("title") or "판정 자료", "blocks": data})
    blocks = fact_blocks(facts) + paras
    if not proposals:
        blocks.append({"type": "failed", "text": FAILED_TEXT})
    sections = [{"title": "", "blocks": blocks}, *rest_sections]
    cited = dict.fromkeys(e for p in proposals for e in p.get("evidence") or [])
    return {
        "id": item["id"],
        "name": item.get("name", ""),
        "state": state,
        "finding": item.get("finding", "") if with_rules else "",
        "withheld": item.get("withheld", []) if with_rules else [],
        "sections": sections,
        "evidence": [
            {
                k: by_id[e].get(k)
                for k in ("chunk_id", "label", "doc_name", "section", "page", "origin", "text")
            }
            for e in cited
            if e in by_id
        ],
    }


def assemble_parts(
    item: dict[str, Any],
    plist: list[parts.Part],
    final: dict[str, dict[str, Any]],
    by_id: dict[str, dict[str, Any]],
    state: str,
    facts: dict[str, str] | None = None,
) -> dict[str, Any]:
    sections: list[dict[str, Any]] = [{"title": "", "kind": "facts", "blocks": fact_blocks(facts)}]
    cited: dict[str, None] = {}
    later: list[str] = []
    for p in plist:
        f = final.get(p.title) or {}
        props = f.get("proposals") or []
        if not f.get("show") or not props:
            continue
        blocks: list[dict[str, Any]] = []
        if f.get("reason"):
            blocks.append({"type": "reason", "text": f["reason"], "source": "llm"})
        blocks += [_para(x, by_id) | {"part": "" if p.untitled else p.title} for x in props]
        if f.get("basis"):
            blocks.append(
                {
                    "type": "basis",
                    "source": "llm",
                    "sentences": [
                        {
                            "kind": b["kind"],
                            "text": check.strip_label(b["text"]),
                            "evidence": b.get("evidence") or [],
                            "quote": b.get("quote", ""),
                            "quote_ok": b.get("quote_ok"),
                        }
                        for b in f["basis"]
                    ],
                }
            )
        if p.detail:
            blocks.append(
                {"type": "detail", "show": bool(f.get("show_detail")), "blocks": p.detail}
            )
        sections.append({"title": "" if p.untitled else p.title, "kind": "part", "blocks": blocks})
        cited |= dict.fromkeys(e for x in props for e in x.get("evidence") or [])
        later += [e for b in f.get("basis") or [] for e in b.get("evidence") or []]
    cited |= dict.fromkeys(later)
    if not any(s["kind"] == "part" for s in sections):
        sections[0]["blocks"].append({"type": "failed", "text": FAILED_TEXT})
    notes = parts.notes_of(item)
    if notes:
        sections.append({"title": "", "kind": "notes", "blocks": notes})
    return {
        "id": item["id"],
        "name": item.get("name", ""),
        "state": state,
        "finding": item.get("finding", ""),
        "withheld": item.get("withheld", []),
        "sections": sections,
        "evidence": [
            {
                k: by_id[e].get(k)
                for k in ("chunk_id", "label", "doc_name", "section", "page", "origin", "text")
            }
            for e in cited
            if e in by_id
        ],
    }


def fix_evidence(p: dict[str, Any], by_id: dict[str, dict[str, Any]]) -> dict | None:
    q = p.get("quote", "")
    if not q or check.quote_ok(q, [by_id[e]["text"] for e in p["evidence"]]):
        return None
    hits = [cid for cid, c in by_id.items() if check.quote_ok(q, [c["text"]])]
    if not hits:
        return None
    before = list(p["evidence"])
    p["evidence"] = hits[:2]
    return {"quote": q[:60], "from": before, "to": p["evidence"]}


class Agent:
    def __init__(
        self,
        llm: LLM,
        evidence: Evidence,
        known_names: set[str],
        workers: int = 4,
        k: int = retrieve.K,
        thinking: bool = False,
        condition: str = "C3",
        k_naive: int | None = None,
        parts: bool = False,
    ):
        if condition not in prompt.CONDITIONS:
            raise ValueError(f"condition은 {prompt.CONDITIONS} 가운데 하나: {condition}")
        if parts and condition != "C3":
            raise ValueError("소제목 형식(parts)은 제품 C3에서만 씁니다")
        self.llm, self.evidence, self.workers = llm, evidence, workers
        self.k = k_naive or k
        self.known_names = set(known_names)
        self.thinking = thinking
        self.condition = condition
        self.parts = parts

    @property
    def with_rules(self) -> bool:
        return self.condition == "C3"

    @property
    def with_evidence(self) -> bool:
        return self.condition != "C1"

    def _call(self, msgs, ids, attempt, tag):
        return self.llm.chat(
            msgs,
            schema=prompt.schema(ids, self.with_evidence),
            thinking=self.thinking,
            temperature=0.2 if attempt == 1 else 0.5,
            max_tokens=6144 if self.thinking else 4096,
            tag=tag,
        )

    def prepare(
        self,
        common: dict,
        item: dict,
        calc_lines: list[str] | None = None,
    ) -> tuple[list[dict], list[dict], dict[str, Any]]:
        judg = judgment.judgment_of(item)
        rule_topics = [t["topic"] for t in judg["topics"] if t["topic"]]
        flags = common.get("situation")
        kinds = judgment.kinds(judg) if self.with_rules else []
        sit_line = situation.summary(flags) if (flags and self.with_rules) else ""
        calc_lines = list(calc_lines or []) if self.with_rules else []
        sits = situate.sentences(item, rule_topics) if self.with_rules else {}
        if self.with_evidence:
            chunks, rlog = retrieve.search(
                self.evidence,
                judg.get("name", ""),
                prompt.scope_of(item["id"]),
                kinds if self.with_rules else None,
                k=self.k,
            )
        else:
            chunks, rlog = [], {"queries": [], "k": 0, "found": []}
        msgs = prompt.messages(
            common,
            judg,
            chunks,
            sit_line,
            list(sits.values()),
            calc_lines,
            condition=self.condition,
            raw_table=common.get("raw_table", ""),
            kinds=kinds,
        )
        part = {
            "judg": judg,
            "sits": sits,
            "calc": calc_lines,
            "kinds": kinds,
            "sit_line": sit_line,
            "retrieval": rlog | {"condition": self.condition},
        }
        return msgs, chunks, part

    def _one(
        self,
        common: dict,
        item: dict,
        prev: dict | None,
        calc_lines: list[str] | None = None,
        pairs: dict[str, Any] | None = None,
    ) -> tuple[dict, dict]:
        msgs, chunks, part = self.prepare(common, item, calc_lines)
        judg = part["judg"]
        key = input_key(msgs)
        log: dict[str, Any] = {
            "id": item["id"],
            "condition": self.condition,
            "input_key": key,
            "attempts": [],
            "calc": part["calc"],
            "kinds": part["kinds"],
            "situations": part["sits"],
            "retrieval": part["retrieval"],
            "messages": msgs,
        }
        if (
            prev
            and prev.get("input_key") == key
            and prev.get("state") in ("ok", "partial", "reused")
        ):
            log["reused_from"] = prev.get("version")
            out = dict(prev["item"]) | {"state": "reused"}
            return out | {"input_key": key, "proposals": prev["proposals"]}, log
        by_id = {c["chunk_id"]: c for c in chunks}
        ids = list(by_id)
        log["evidence"] = [(c["chunk_id"], c["label"], c["origin"]) for c in chunks]
        reader = common.get("reader", "")
        texts = {c["chunk_id"]: c["text"] for c in chunks}
        if self.with_rules:
            allowed = check.allowed_from(
                common,
                judg,
                "\n".join(part["calc"]),
                "\n".join(part["sits"].values()),
                prompt.scope_text(item["id"]),
                part["sit_line"],
                *[c["text"] for c in chunks],
            )
            judged_text = judgment.text_of(judg, common)
            names = check.data_names(judg.get("facts"))
            flags = common.get("situation")
            base_at = str((common.get("proposal") or {}).get("base_at") or "")[-5:]
            now = (base_at, (flags or {}).get("now_ha")) if base_at and flags else None
        else:
            allowed, judged_text, names, now, pairs = NO_ALLOWED, "", set(), None, None
        history: dict[str, set[str]] = {}
        best: dict[str, Any] | None = None
        for attempt in range(1, ATTEMPTS + 1):
            try:
                raw = self._call(msgs, ids, attempt, f"{item['id']}#{attempt}")
            except Exception as e:
                log["attempts"].append(
                    {"raw": "", "errors": {"-": [f"LLM 호출 실패: {type(e).__name__}: {e}"]}}
                )
                continue
            try:
                out = check.parse_out(raw)
            except Exception as e:
                log["attempts"].append(
                    {"raw": raw[-3000:], "errors": {"-": [f"출력 형식 오류: {e}"]}}
                )
                continue
            props = out["proposals"]
            if self.with_rules:
                facts, fact_errs, removed = check.check_facts(
                    item["id"],
                    out,
                    allowed,
                    judged_text,
                    self.known_names,
                    now,
                    judg["withheld"],
                    pairs,
                )
            else:
                facts = {step: check.tidy_fact(out.get(step) or "") for step in FACT_STEPS}
                facts = {k: (v if v.strip(" .") else "") for k, v in facts.items()}
                fact_errs, removed = [], []
            facts_text = " ".join(facts.values())
            for p in props:
                p.pop("topic", None)
                p["text"] = check.strip_subject(check.tidy(p.get("text") or ""), reader)
                p["text"], cites = check.drop_cite_sentences(p["text"])
                if cites:
                    log.setdefault("cite_removed", []).append(cites)
                p["text"] = check.drop_restated(p["text"], facts_text)
                p["category"] = check.fix_category(p["text"], p.get("category"))
                if self.with_evidence:
                    p["evidence"] = list(
                        dict.fromkeys(e for e in p.get("evidence") or [] if e in by_id)
                    )
                    fixed = fix_evidence(p, by_id)
                    if fixed:
                        log.setdefault("evidence_fixed", []).append(fixed)
                    p["quote_ok"] = check.quote_ok(
                        p.get("quote", ""), [texts.get(e, "") for e in p["evidence"]]
                    )
                else:
                    p["evidence"], p["quote"], p["quote_ok"] = [], "", None
            repeated_out, repeated = check.drop_repeated(props)
            if repeated_out:
                log.setdefault("repeated_removed", []).append(repeated_out)
            bad = check.check(
                item["id"],
                props,
                set(ids),
                allowed,
                judged_text,
                self.known_names,
                reader,
                texts,
                None,
                repeated=repeated,
                pairs=pairs,
                condition=self.condition,
            )
            if self.with_rules:
                lost = lost_values(props, history, allowed, names)
                for i, gone in lost.items():
                    bad.setdefault(i, []).append(
                        check.SOFT
                        + f"앞서 쓴 이름 · 값({', '.join(gone[:8])})을 지웠습니다. 검사에 걸린 값만 고치고 이 이름 · 값은 다시 쓰십시오"
                    )
                if lost:
                    log.setdefault("values_lost", []).append(
                        {"attempt": attempt, "lost": {str(i): g for i, g in lost.items()}}
                    )
                for i, p in enumerate(props):
                    history[str(i)] = history.get(str(i), set()) | check.data_values(
                        p.get("text") or "", allowed, names
                    )
            if check.hard(fact_errs):
                bad[FACT_KEY] = fact_errs
            elif fact_errs:
                log.setdefault("facts_soft", []).append(fact_errs)
            good = [p for i, p in enumerate(props) if not check.hard(bad.get(i, []))]
            real = [r for r in removed if not r.get("filler")]
            shown = " ".join([*facts.values(), *(p.get("text") or "" for p in good)])
            mentions = len(check.data_values(shown, allowed, names)) if self.with_rules else 0
            score = (bool(facts["situation"]), len(good), mentions, -len(real))
            log["attempts"].append(
                {
                    "raw": raw[-6000:],
                    "errors": {str(i): e for i, e in bad.items()},
                    "facts": facts,
                    "facts_removed": removed,
                    "mentions": mentions,
                }
            )
            if best is None or score >= best["score"]:
                best = {
                    "score": score,
                    "good": good,
                    "facts": facts,
                    "removed": removed,
                    "dropped": [
                        {"text": props[i].get("text"), "errors": e}
                        for i, e in bad.items()
                        if i >= 0 and check.hard(e)
                    ],
                }
            if not bad:
                break
            if attempt < ATTEMPTS:
                flat = [
                    (f"제안 {i + 1}: {e}" if i >= 0 else e)
                    for i, errs in sorted(bad.items())
                    for e in errs
                ]
                msgs = msgs + [
                    {"role": "assistant", "content": raw.split("</think>")[-1].strip()},
                    prompt.retry_message(flat, props, self.condition),
                ]
        good = best["good"] if best else []
        facts = dict(best["facts"]) if best else {}
        if self.with_rules and best and not facts.get("situation") and item.get("finding"):
            facts["situation"] = check.tidy_fact(item["finding"])
            log["facts_fallback"] = "finding"
        log["dropped"] = best["dropped"] if best else []
        log["facts"] = facts
        log["facts_removed"] = best["removed"] if best else []
        log["final_messages"] = msgs[len(log["messages"]) :]
        state = (
            "failed"
            if not good
            else (
                "partial"
                if log["dropped"] or any(not r.get("filler") for r in log["facts_removed"])
                else "ok"
            )
        )
        out_item = assemble(item, good, by_id, state, facts, self.with_rules)
        return out_item | {"input_key": key, "proposals": good}, log

    def run(
        self, common: dict, items: list[dict], prev: dict[str, dict] | None = None
    ) -> tuple[list, list]:
        prev = prev or {}
        by_id = {it["id"]: it for it in items}
        calcs = {iid: calc.for_item(iid, by_id) for iid in by_id} if self.with_rules else {}
        base_at = str((common.get("proposal") or {}).get("base_at") or "")[-5:]
        pairs = check.pair_table(items, base_at) if self.with_rules else None
        one = self._one_parts if self.parts else self._one
        with ThreadPoolExecutor(self.workers) as ex:
            res = list(
                ex.map(
                    lambda it: (
                        one(common, it, prev.get(it["id"]), calcs.get(it["id"]), pairs, by_id)
                        if self.parts
                        else one(common, it, prev.get(it["id"]), calcs.get(it["id"]), pairs)
                    ),
                    items,
                )
            )
        return [r[0] for r in res], [r[1] for r in res]

    def prepare_parts(
        self,
        common: dict,
        item: dict,
        by_id: dict[str, dict],
        calc_lines: list[str] | None = None,
    ) -> tuple[list[dict], list[dict], dict[str, Any]]:
        judg = judgment.judgment_of(item)
        rule_topics = [t["topic"] for t in judg["topics"] if t["topic"]]
        flags = common.get("situation")
        kinds = judgment.kinds(judg)
        sit_line = situation.summary(flags) if flags else ""
        sits = situate.sentences(item, rule_topics)
        plist = parts.parts_of(item, by_id, common, prompt.scope_of(item["id"]))
        chunks, rlog = retrieve.search_parts(self.evidence, judg.get("name", ""), plist, kinds)
        related = parts.related_lines(item["id"], by_id)
        notes = [str(n.get("text", "")) for n in parts.notes_of(item) if n.get("text")]
        msgs = prompt.messages_parts(
            common,
            judg,
            chunks,
            plist,
            parts.detail_lines,
            related=related,
            codes=sorted(parts.codes_of(item, related)),
            notes=notes,
            situation_line=sit_line,
            value_sentences=list(sits.values()),
            calc=list(calc_lines or []),
            kinds=kinds,
        )
        part = {
            "judg": judg,
            "sits": sits,
            "calc": list(calc_lines or []),
            "kinds": kinds,
            "sit_line": sit_line,
            "plist": plist,
            "related": related,
            "retrieval": rlog | {"condition": "C3", "layout": "parts"},
        }
        return msgs, chunks, part

    def _clean_props(
        self,
        props: list[dict[str, Any]],
        reader: str,
        facts_text: str,
        by_id: dict,
        texts: dict,
        log: dict,
    ) -> None:
        for p in props:
            p["text"] = check.strip_subject(check.tidy(p.get("text") or ""), reader)
            p["text"], cites = check.drop_cite_sentences(p["text"])
            if cites:
                log.setdefault("cite_removed", []).append(cites)
            p["text"] = check.drop_restated(p["text"], facts_text)
            p["category"] = check.fix_category(p["text"], p.get("category"))
            p["evidence"] = list(dict.fromkeys(e for e in p.get("evidence") or [] if e in by_id))
            fixed = fix_evidence(p, by_id)
            if fixed:
                log.setdefault("evidence_fixed", []).append(fixed)
            p["quote_ok"] = check.quote_ok(
                p.get("quote", ""), [texts.get(e, "") for e in p["evidence"]]
            )

    def _clean_basis(
        self,
        title: str,
        basis: list[dict[str, Any]],
        by_id: dict,
        texts: dict,
        allowed: tuple,
        judged_text: str,
        pairs: dict | None,
        log: dict,
        item_id: str = "",
        codes_ok: set[str] | None = None,
    ) -> tuple[list[dict[str, Any]], list[str], list[dict[str, Any]]]:
        kept, errs, removed = [], [], []
        name = f"「{title}」 " if title != parts.UNTITLED else ""
        for b in basis:
            raw = check.tidy_basis(b.get("text") or "")
            if not raw.strip(" ."):
                continue
            kind = check.basis_kind(raw)
            e = check.basis_sentence_errors(
                raw, allowed, judged_text, self.known_names, pairs, item_id, codes_ok
            )
            ev = [x for x in dict.fromkeys(b.get("evidence") or []) if x in by_id]
            quote, q_ok = b.get("quote") or "", None
            if kind == check.BASIS_RULE:
                if not ev:
                    e.append(
                        "기준 문장에 근거 발췌 ID(evidence)가 없습니다. 근거 발췌에 적힌 기준만 쓰고 그 ID를 다십시오"
                    )
                else:
                    tmp = {"quote": quote, "evidence": ev}
                    if fixed := fix_evidence(tmp, by_id):
                        log.setdefault("evidence_fixed", []).append(fixed | {"basis": title})
                    ev = tmp["evidence"]
                    q_ok = check.quote_ok(quote, [texts.get(x, "") for x in ev])
                    if not q_ok:
                        e.append(
                            "quote가 단 근거 원문에 없습니다. evidence로 단 발췌에서 기준을 적은 문장을 글자 그대로 옮기십시오"
                        )
            else:
                ev, quote = [], ""
            if e:
                errs.append(f"{name}판단 근거 문장 「{raw[:50]}」: {'; '.join(e)}")
                removed.append({"part": title, "text": raw, "errors": e})
                continue
            kept.append(
                {"kind": kind, "text": raw, "evidence": ev, "quote": quote, "quote_ok": q_ok}
            )
        return kept, errs, removed

    def _one_parts(
        self,
        common: dict,
        item: dict,
        prev: dict | None,
        calc_lines: list[str] | None = None,
        pairs: dict[str, Any] | None = None,
        by_id: dict[str, dict] | None = None,
    ) -> tuple[dict, dict]:
        by_items = by_id or {item["id"]: item}
        msgs, chunks, part = self.prepare_parts(common, item, by_items, calc_lines)
        judg, plist = part["judg"], part["plist"]
        titles = [p.title for p in plist]
        multi = len(plist) > 1
        key = input_key(msgs)
        log: dict[str, Any] = {
            "id": item["id"],
            "condition": "C3",
            "layout": "parts",
            "input_key": key,
            "attempts": [],
            "calc": part["calc"],
            "kinds": part["kinds"],
            "situations": part["sits"],
            "parts": [
                {"title": p.title, "detail": bool(p.detail), "query_words": p.query_words}
                for p in plist
            ],
            "related": part["related"],
            "retrieval": part["retrieval"],
            "messages": msgs,
        }
        if (
            prev
            and prev.get("input_key") == key
            and prev.get("state") in ("ok", "partial", "reused")
        ):
            log["reused_from"] = prev.get("version")
            out = dict(prev["item"]) | {"state": "reused"}
            return out | {"input_key": key, "proposals": prev["proposals"]}, log
        ev_by_id = {c["chunk_id"]: c for c in chunks}
        ids = list(ev_by_id)
        log["evidence"] = [(c["chunk_id"], c["label"], c.get("part", "")) for c in chunks]
        reader = common.get("reader", "")
        texts = {c["chunk_id"]: c["text"] for c in chunks}
        detail_text = "\n".join(ln for p in plist for b in p.detail for ln in parts.detail_lines(b))
        allowed = check.allowed_from(
            common,
            judg,
            "\n".join(part["calc"]),
            "\n".join(part["sits"].values()),
            prompt.scope_text(item["id"]),
            part["sit_line"],
            detail_text,
            "\n".join(part["related"]),
            *[c["text"] for c in chunks],
        )
        judged_text = judgment.text_of(judg, common)
        names = check.data_names(judg.get("facts"))
        flags = common.get("situation")
        base_at = str((common.get("proposal") or {}).get("base_at") or "")[-5:]
        now = (base_at, (flags or {}).get("now_ha")) if base_at and flags else None
        codes_ok = parts.codes_of(item, part["related"])
        approaching, all_near = check.approach_table(by_items)
        all_near = all_near and item["id"] in check.EVAC_ITEMS
        history: dict[str, set[str]] = {}
        best: dict[str, Any] | None = None
        schema = prompt.parts_schema(plist, ids)
        for attempt in range(1, ATTEMPTS + 1):
            try:
                raw = self.llm.chat(
                    msgs,
                    schema=schema,
                    thinking=self.thinking,
                    temperature=0.2 if attempt == 1 else 0.5,
                    max_tokens=10240 if self.thinking else 8192,
                    tag=f"{item['id']}#{attempt}",
                )
            except Exception as e:
                log["attempts"].append(
                    {"raw": "", "errors": {"-": [f"LLM 호출 실패: {type(e).__name__}: {e}"]}}
                )
                continue
            try:
                out = check.parse_out_parts(raw, titles)
            except Exception as e:
                log["attempts"].append(
                    {"raw": raw[-3000:], "errors": {"-": [f"출력 형식 오류: {e}"]}}
                )
                continue
            facts, fact_errs, removed = check.check_facts(
                item["id"],
                out,
                allowed,
                judged_text,
                self.known_names,
                now,
                judg["withheld"],
                pairs,
            )
            fact_errs = [
                e.replace("판단 문장", "파악 문장").replace("판단 문단", "파악 문단")
                for e in fact_errs
            ]
            for step in FACT_STEPS:
                keep = []
                for s in check.split_sentences(facts.get(step) or ""):
                    if check.ITEM_REF.search(s):
                        msg = "항목 번호(「(E6)」 같은 것)는 현황 문단에 쓰지 말고 제안 문장에서만 쓰십시오"
                        fact_errs.append(f"{prompt.STEP_NAMES[step]} 문장 「{s[:60]}」: {msg}")
                        removed.append({"step": step, "text": s, "errors": [msg]})
                        continue
                    keep.append(s)
                facts[step] = " ".join(keep)
            facts_text = " ".join(facts.values())
            flat: list[tuple[str, int, dict[str, Any]]] = []
            hidden_filled = []
            for t in titles:
                po = out["parts"][t]
                if multi and not po["show"]:
                    if po["proposals"] or po["basis"] or po["reason"].strip():
                        hidden_filled.append(t)
                    po["proposals"], po["basis"], po["reason"] = [], [], ""
                self._clean_props(po["proposals"], reader, facts_text, ev_by_id, texts, log)
                flat += [(t, j, p) for j, p in enumerate(po["proposals"])]
            if hidden_filled:
                log.setdefault("hidden_filled", []).append(hidden_filled)
            props = [p for _, _, p in flat]
            repeated_out, repeated = check.drop_repeated(props)
            if repeated_out:
                log.setdefault("repeated_removed", []).append(repeated_out)
            bad = check.check(
                item["id"],
                props,
                set(ids),
                allowed,
                judged_text,
                self.known_names,
                reader,
                texts,
                None,
                repeated=repeated,
                pairs=pairs,
                condition="C3",
            )
            for i, p in enumerate(props):
                if x := check.xref_errors(p.get("text") or "", item["id"], codes_ok):
                    bad.setdefault(i, []).extend(x)
                if x := check.scope_errors(p.get("text") or "", item["id"]):
                    bad.setdefault(i, []).extend(x)
                if x := check.touch_errors(p.get("text") or "", approaching, all_near):
                    bad.setdefault(i, []).extend(x)
                if i in bad:
                    bad[i] = [
                        check.SOFT + e if e.startswith("같은 조치를 대상만 바꿔") else e
                        for e in bad[i]
                    ]
            lost = lost_values(props, history, allowed, names)
            for i, gone in lost.items():
                bad.setdefault(i, []).append(
                    check.SOFT
                    + f"앞서 쓴 이름 · 값({', '.join(gone[:8])})을 지웠습니다. 검사에 걸린 값만 고치고 이 이름 · 값은 다시 쓰십시오"
                )
            if lost:
                log.setdefault("values_lost", []).append(
                    {"attempt": attempt, "lost": {str(i): g for i, g in lost.items()}}
                )
            for i, p in enumerate(props):
                history[str(i)] = history.get(str(i), set()) | check.data_values(
                    p.get("text") or "", allowed, names
                )
            final: dict[str, dict[str, Any]] = {}
            part_errs: list[str] = []
            basis_removed: list[dict[str, Any]] = []
            for t in titles:
                po = out["parts"][t]
                name = f"「{t}」 " if t != parts.UNTITLED else ""
                good_here = [
                    p
                    for (tt, _, p), i in zip(flat, range(len(flat)), strict=True)
                    if tt == t and not check.hard(bad.get(i, []))
                ]
                kept, berrs, brem = self._clean_basis(
                    t,
                    po["basis"],
                    ev_by_id,
                    texts,
                    allowed,
                    judged_text,
                    pairs,
                    log,
                    item["id"],
                    codes_ok,
                )
                part_errs += berrs
                basis_removed += brem
                reason = check.tidy_reason(po["reason"])
                rerrs = (
                    check.reason_errors(reason, allowed, judged_text, self.known_names, pairs)
                    + check.touch_errors(reason, approaching, all_near)
                    if reason
                    else []
                )
                if rerrs:
                    part_errs += [f"{name}핵심 판단 근거 「{reason[:50]}」: {'; '.join(rerrs)}"]
                    if check.hard(rerrs):
                        reason = ""
                show = po["show"] or not multi
                if show and not po["proposals"]:
                    part_errs.append(
                        check.SOFT
                        + f"{name}show가 true인데 제안이 없습니다. 할 일이 없으면 show를 false로 두십시오"
                    )
                if show and po["proposals"] and not po["reason"].strip():
                    part_errs.append(check.SOFT + f"{name}핵심 판단 근거(reason)가 비었습니다")
                if (
                    show
                    and po["proposals"]
                    and not any(b["kind"] == check.BASIS_VALUE for b in kept)
                ):
                    part_errs.append(
                        check.SOFT + f"{name}판단 근거 첫 문장(「판정 값: …」)이 없습니다"
                    )
                final[t] = {
                    "show": show,
                    "basis": kept,
                    "reason": reason,
                    "proposals": good_here,
                    "show_detail": po["show_detail"],
                }
            if multi and not any(out["parts"][t]["show"] for t in titles):
                part_errs.append(
                    "모든 소제목이 show false입니다. 할 일이 있는 소제목은 show를 true로 두십시오"
                )
            if check.hard(fact_errs):
                bad[FACT_KEY] = fact_errs
            elif fact_errs:
                log.setdefault("facts_soft", []).append(fact_errs)
            good_all = [p for t in titles for p in final[t]["proposals"]]
            real = [r for r in removed if not r.get("filler")]
            shown_text = " ".join(
                [
                    *facts.values(),
                    *(p.get("text") or "" for p in good_all),
                    *(b["text"] for t in titles for b in final[t]["basis"]),
                ]
            )
            mentions = len(check.data_values(shown_text, allowed, names))
            score = (
                bool(facts["situation"]),
                len(good_all),
                mentions,
                -len(real) - len(basis_removed),
            )
            labels = [
                f"{'「' + t + '」 ' if t != parts.UNTITLED else ''}제안 {j + 1}" for t, j, _ in flat
            ]
            log["attempts"].append(
                {
                    "raw": raw[-8000:],
                    "errors": {labels[i] if i >= 0 else str(i): e for i, e in bad.items()},
                    "part_errors": part_errs,
                    "facts": facts,
                    "facts_removed": removed,
                    "basis_removed": basis_removed,
                    "shows": {t: out["parts"][t]["show"] for t in titles},
                    "show_detail": {t: out["parts"][t]["show_detail"] for t in titles},
                    "mentions": mentions,
                }
            )
            if best is None or score >= best["score"]:
                best = {
                    "score": score,
                    "final": final,
                    "facts": facts,
                    "removed": removed,
                    "basis_removed": basis_removed,
                    "dropped": [
                        {"part": flat[i][0], "text": props[i].get("text"), "errors": e}
                        for i, e in bad.items()
                        if i >= 0 and check.hard(e)
                    ],
                }
            if not bad and not part_errs:
                break
            if attempt < ATTEMPTS:
                flat_errs = [
                    (f"{labels[i]}: {e}" if i >= 0 else e)
                    for i, errs in sorted(bad.items())
                    for e in errs
                ] + part_errs
                shown = [f"- {labels[i]}: {p.get('text')}" for i, p in enumerate(props)]
                msgs = msgs + [
                    {"role": "assistant", "content": raw.split("</think>")[-1].strip()},
                    prompt.parts_retry_message(flat_errs, shown),
                ]
        final = best["final"] if best else {}
        facts = dict(best["facts"]) if best else {}
        if best and not facts.get("situation") and item.get("finding"):
            facts["situation"] = check.tidy_fact(item["finding"])
            log["facts_fallback"] = "finding"
        polish.polish(item["id"], final, facts, polish.village_labels(by_items))
        log["dropped"] = best["dropped"] if best else []
        log["facts"] = facts
        log["facts_removed"] = best["removed"] if best else []
        log["basis_removed"] = best["basis_removed"] if best else []
        log["final_messages"] = msgs[len(log["messages"]) :]
        good = [
            p
            for t in titles
            for p in (final.get(t) or {}).get("proposals") or []
            if (final.get(t) or {}).get("show")
        ]
        state = (
            "failed"
            if not good
            else (
                "partial"
                if log["dropped"]
                or log["basis_removed"]
                or any(not r.get("filler") for r in log["facts_removed"])
                else "ok"
            )
        )
        out_item = assemble_parts(item, plist, final, ev_by_id, state, facts)
        return out_item | {"input_key": key, "proposals": good}, log
