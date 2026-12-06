# ruff: noqa: E501
import json
import re
from dataclasses import dataclass, field
from typing import Any

from agent.prompt import CATEGORIES, FACT_STEPS, STEP_NAMES
from agent.situate import josa

TIME = re.compile(r"(?<!\d)(\d{1,2}):(\d{2})(?!\d)")
NUM = re.compile(r"(?<![A-Za-z\d.])\d+(?:,\d{3})*(?:\.\d+)?")
BRACKET = re.compile(r"\s*\[[^\[\]]*\]")
KOR_NUM = {
    "한": 1,
    "두": 2,
    "세": 3,
    "네": 4,
    "다섯": 5,
    "여섯": 6,
    "일곱": 7,
    "여덟": 8,
    "아홉": 9,
    "열": 10,
}
KOR_COUNT = re.compile(
    r"(?<![가-힣])(한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s?(곳|명|동|대|개|가구|마을)"
)
ETC = re.compile(r"(?<=[가-힣\)\s])\s등(?=[\s,.을이의은과도에]|으로)")
STAGE = re.compile(r"초기대응|확산대응\s?[12]단계|(?<![가-힣\d])[123]단계")
NEG = re.compile(
    r"(?:협의|인계|대피|요청|지시|투입|배치|설정|지정|발령|통보|보고)(?:하지|시키지)\s*(?:않(?![은는]\s|았(?:음|는지|다는))|마)[가-힣]*"
)
PLACEHOLDER = re.compile(
    r"HH:MM|○○|(?<![A-Za-z가-힣])N(?=\s?(?:~|m/s|ha|시|분|명|동|km|대|곳|%|개|가구))|N~N"
)
META = re.compile(
    r"판정 자료|근거 발췌|규칙 엔진|판단 계산 값|판정 값 문장|evidence|withheld|do_not_state|finding|facts|JSON|입력에|○○"
)
FORBID = {
    "S3": [
        (
            re.compile(r"추가\S*\s*\d+\s*대|\d+\s*대를?\s*(?:더|추가)|\d+\s*명을?\s*(?:더|추가)"),
            "추가 투입 대수 · 인원은 쓰지 마십시오(산정 기준 없음)",
        )
    ],
    "S4": [
        (
            re.compile(r"운항(?:이|은|을)?\s*(?:가능|불가|할 수 있|할 수 없)"),
            "헬기 운항 가능 여부를 단정하지 마십시오(운항 기준 없음)",
        )
    ],
    "E4": [
        (re.compile(r"\d[\d,]*\s*명을?\s*(?:배정|수용하)"), "대피소별 배정 인원은 쓰지 마십시오"),
        (re.compile(r"대피\s*경로|이동\s*경로|경로를 따라"), "대피 경로는 쓰지 마십시오"),
        (
            re.compile(r"배정|분산|나누어\s?(?:수용|배치|보내)"),
            "사람을 나누어 배정하지 말고, 마을마다 먼저 쓸 대피소와 모자랄 때 쓸 다음 대피소의 이름만 쓰십시오",
        ),
    ],
    "E5": [(re.compile(r"[「“\"][^」”\"]{12,}[」”\"]|문안"), "재난문자 문안은 쓰지 마십시오")],
}
_VNAME = r"[가-힣]+\d{0,2}리(?:\([가-힣\d·,\s]+\))?"
_PAIR = rf"{_VNAME}(?:\s?·\s?{_VNAME})*\s?주민은\s?[^,」”\"]+?(?:으로|로)"
PAIR_QUOTE = re.compile(rf"[「“\"]\s?{_PAIR}(?:\s?,\s?{_PAIR})*\s?[」”\"]")


def strip_pairs(text: str) -> str:
    return PAIR_QUOTE.sub("", text)


FIRE_NAME = re.compile(r"(?<![가-힣])([가-힣]{1,6})(\s?)산불")
FIRE_WORD_OK = {
    "대형",
    "이번",
    "해당",
    "현재",
    "지금",
    "이",
    "그",
    "같은",
    "이웃",
    "인접",
    "주변",
    "중소형",
}


PLACE_END = ("산", "면", "리", "군", "시", "구", "읍", "동", "봉", "령", "재")


def fire_name_errors(text: str, blob: str) -> list[str]:
    out = []
    for m in FIRE_NAME.finditer(text):
        word, spaced = m.group(1), bool(m.group(2))
        if word in FIRE_WORD_OK:
            continue
        if spaced and (not word.endswith(PLACE_END) or word in blob):
            continue
        if not spaced and f"{word}산불" in blob:
            continue
        out.append(
            f"판정에 없는 산불 이름 「{m.group(0)}」 — 「산불」 또는 입력의 산불 이름만 쓰십시오"
        )
    return out


ASCII_WORDS = re.compile(r"[A-Za-z]{3,}")
ZONE_CODE = re.compile(r"(?<![A-Za-z])(?:p[0-9]|burning)(?![A-Za-z0-9])")


def language_errors(text: str) -> list[str]:
    errs = []
    if len(ASCII_WORDS.findall(text)) >= 4:
        errs.append("한국어로 쓰십시오(영어 문장)")
    if ZONE_CODE.search(text):
        errs.append(
            "「p5 · p8 · burning」 같은 내부 코드 대신 「5시간 범위 · 이미 불이 닿은」처럼 쓰십시오"
        )
    return errs


def now_area_errors(text: str, now_at: str, now_ha: Any) -> list[str]:
    if not now_at or now_ha in (None, ""):
        return []
    ha = re.escape(str(now_ha).removesuffix(".0"))
    out = []
    for m in re.finditer(rf"(\d{{1,2}}:\d{{2}})([^.]{{0,14}}?)(?<![\d.]){ha}\s?ha", text):
        if m.group(1).lstrip("0") != now_at.lstrip("0") and not re.search(r"현재|지금", m.group(2)):
            out.append(
                f"지금({now_at}) 면적 {now_ha} ha를 {m.group(1)}와 묶었습니다. 시각과 값은 판정의 짝대로 쓰십시오"
            )
    return out


REL_AT = re.compile(r"(\d{1,2})\s?시간\s?(?:뒤|후)(?:인|의|에는|에|,)?\s?\(?\s?(\d{1,2}):(\d{2})")


def relative_time_errors(text: str, now_at: str) -> list[str]:
    if not now_at or not re.fullmatch(r"\d{1,2}:\d{2}", now_at):
        return []
    h0, m0 = (int(x) for x in now_at.split(":"))
    out = []
    for m in REL_AT.finditer(text):
        n, hh, mm = int(m.group(1)), int(m.group(2)), int(m.group(3))
        want = ((h0 + n) % 24) * 60 + m0
        if hh * 60 + mm != want:
            out.append(
                f"「{m.group(0)}」: 기준 {now_at}에서 {n}시간 뒤는 {want // 60:02d}:{want % 60:02d}입니다. "
                "「N시간 뒤」를 빼고 입력에 그 대상과 함께 적힌 시각만 쓰십시오"
            )
    return out


UPPER = re.compile(r"도지사|특별시장|광역시장|특별자치|산림청장")
VAGUE = re.compile(r"(?:보호|대응|필요한|적절한|관련)\s?조치를\s?취하|철저히\s?하|만전을\s?기하")
MAX_LEN = 450
MAX_SENTENCES = 4
MAX_SENTENCES_OF = {"S6": 6}
MAX_LEN_OF = {"S6": 700}
NOINFO = re.compile(
    r"정보가 없|정보는 없|확인되지 않|명시되지 않|제공되지 않|자료가 없|알 수 없|파악할 수 없"
)


def is_noinfo_filler(s: str, withheld: list[str]) -> bool:
    if not NOINFO.search(s) or re.search(r"\d", s):
        return False
    words = {w for f in withheld for w in re.split(r"[\s·,()]+", f.split("(")[0]) if len(w) >= 2}
    return not any(w in s for w in words)


def parse_out(text: str) -> dict[str, Any]:
    if "</think>" in text:
        text = text.split("</think>", 1)[1]
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    if text.lstrip().startswith("["):
        s, e = text.find("["), text.rfind("]")
        out = {"proposals": json.loads(text[s : e + 1])}
    else:
        s, e = text.find("{"), text.rfind("}")
        if s < 0 or e < 0:
            raise ValueError("JSON이 없습니다")
        out = json.loads(text[s : e + 1])
    props = out.get("proposals")
    if not isinstance(props, list):
        raise ValueError("proposals가 목록이 아닙니다")
    facts = {k: out.get(k) if isinstance(out.get(k), str) else "" for k in FACT_STEPS}
    return facts | {"proposals": [p for p in props if isinstance(p, dict)]}


def parse(text: str) -> list[dict[str, Any]]:
    return parse_out(text)["proposals"]


VILLAGE = re.compile(r"(?<![가-힣\d])([가-힣]{2}리)(?=[\s·,~)\]와과의에를은는도]|$)")
ADMIN_VILLAGE = re.compile(
    r"(?<![가-힣\d])([가-힣]{1,3}\d{1,2}리)(?=[\s·,~()\]와과의에를은는도]|$)"
)
VILLAGE_BEFORE_PAREN = re.compile(r"(?<![가-힣\d])([가-힣]{2}리)(?=\()")
ADMIN_NUM = re.compile(r"(?<=[가-힣])\d{1,2}(?=리(?!터))")
DEADLINE_WORDS = ("즉시", "지금", "바로", "당장")


def deadline_of(text: str) -> tuple[str, ...]:
    times = {f"{int(h)}:{m}" for h, m in TIME.findall(text)}
    words = {w for w in DEADLINE_WORDS if w in text}
    return tuple(sorted(times | words))


ORG = re.compile(
    r"(?<![가-힣])([가-힣]{1,4}[시군구])\s([가-힣]{2,8}?(?:과장|과|소방서장|소방서|경찰서장|경찰서|보건소장|보건소))(?=[에은는이가과와의을를도\s,·]|$)"
)
NOT_VILLAGE = {"일자리", "마무리", "잠자리", "실마리", "갈무리", "앞머리", "뒷머리", "보따리"}


def tidy(text: str) -> str:
    text = BRACKET.sub("", (text or "").strip())
    text = re.sub(r"(?<!\d)(\d{1,2})시\s?(\d{2})분", r"\1:\2", text)
    text = re.sub(r"\s+([.,])", r"\1", text)
    text = re.sub(r"\.{2,}", ".", text)
    text = re.sub(r"(?<![가-힣])([가-힣]{2,})\s+\1(?![가-힣])", r"\1", text)
    text = re.sub(r"(\d{1,2}:\d{2})시(?![가-힣])", r"\1", text)
    text = re.sub(r"(\d{1,2}:\d{2})시([에부까])", r"\1\2", text)
    if text and text[-1] not in ".?!":
        text += "."
    text = ACTION_DECL.sub(
        lambda m: (
            m.group(1) + ("시키십시오" if m.group(2) == "시킵니다" else "하십시오") + m.group(3)
        ),
        text,
    )
    return text


CHUNK_ID = re.compile(
    r"\s*(?<![A-Za-z0-9])(?:SM|LAW|DEC|REG|NOTI|RULE|ACT|ORD|MAN|GUIDE)-[A-Za-z0-9]+(?:-[A-Za-z0-9_]+)*(?:의|에\s?따라|에 따르면|에서|에)?"
)
CITE_SENT = re.compile(
    r"^(?:이\s?|위\s?)?(?:근거|출처)(?:는|로는|:|가|입니다|로)|근거\s?발췌|발췌\s?ID"
)


def drop_cite_sentences(text: str) -> tuple[str, list[str]]:
    out, removed = [], []
    for s in split_sentences(text):
        if "십시오" not in s and (CITE_SENT.search(s) or CHUNK_ID.search(s)):
            removed.append(s)
            continue
        s2 = CHUNK_ID.sub(" ", s)
        s2 = re.sub(r"\s{2,}", " ", s2).strip()
        if s2 != s:
            removed.append(s)
        out.append(s2)
    if not any("십시오" in s for s in out):
        return text, []
    return " ".join(out), removed


ACTION_DECL = re.compile(
    r"((?:대피|배치|요청|지시|투입|설정|지정|발령|통보|보고|확인|안내|전파|협의|인계|점검|준비|실시|이송|통제)\s?)(합니다|시킵니다)([.!]|\s*$)"
)


def strip_subject(text: str, reader: str) -> str:
    if not reader:
        return text
    text = re.sub(rf"(^|[.!?]\s+){re.escape(reader)}님\s*,\s*", r"\1", text)
    return re.sub(rf"(^|[.!?]\s+){re.escape(reader)}(?:는|은|께서는)\s+", r"\1", text)


def fix_category(text: str, category: str) -> str:
    if "협의하십시오" in text:
        return "협의"
    if "요청하십시오" in text:
        return "요청"
    if category in ("협의", "요청"):
        return "즉시"
    return category if category in CATEGORIES else "즉시"


def _nums(text: str) -> tuple[set[str], set[str]]:
    times = {f"{int(h)}:{m}" for h, m in TIME.findall(text)}
    rest = ADMIN_NUM.sub("", TIME.sub(" ", text))
    nums = {n.replace(",", "") for n in NUM.findall(rest)}
    nums |= {str(int(h)) for h, _ in TIME.findall(text)}
    return times, nums


def allowed_from(*sources: Any) -> tuple[set[str], set[str], str]:
    blob = "\n".join(
        s if isinstance(s, str) else json.dumps(s, ensure_ascii=False) for s in sources
    )
    times, nums = _nums(blob)
    extra = {n.rstrip("0").rstrip(".") for n in nums if "." in n}
    return times, nums | extra, blob


def _norm(s: str) -> str:
    return re.sub(r"[^가-힣A-Za-z0-9]", "", s or "")


QUOTE_COVER = 0.7


def quote_ok(quote: str, texts: list[str]) -> bool:
    q = _norm(quote)
    if len(q) < 6:
        return False
    grams = {q[i : i + 4] for i in range(len(q) - 3)}
    for t in texts:
        nt = _norm(t)
        if q in nt or sum(g in nt for g in grams) / len(grams) >= QUOTE_COVER:
            return True
    return False


def _stage_key(s: str) -> str:
    return "초기대응" if "초기대응" in s else re.sub(r"\D", "", s)


def value_errors(
    text: str,
    allowed: tuple[set[str], set[str], str],
    judged_text: str,
    known_names: set[str],
) -> list[str]:
    errs: list[str] = []
    times_ok, nums_ok, blob = allowed
    times, nums = _nums(text)
    if bad := sorted(times - times_ok):
        errs.append(f"판정 · 근거에 없는 시각 {bad}")
    if bad := sorted(nums - nums_ok):
        errs.append(f"판정 · 근거에 없는 숫자 {bad}")
    for word, cnt in KOR_COUNT.findall(text):
        if str(KOR_NUM[word]) not in nums_ok:
            errs.append(f"판정 · 근거에 없는 수 「{word} {cnt}」")
    judged_stages = {_stage_key(s) for s in STAGE.findall(judged_text)}
    for s in STAGE.findall(text):
        if _stage_key(s) not in judged_stages:
            errs.append(f"판정에 없는 단계 「{s}」")
    for name in known_names:
        if name in text and name not in blob and re.search(rf"(?<![가-힣]){re.escape(name)}", text):
            errs.append(f"판정 · 근거에 없는 이름 「{name}」")
    for m in ORG.finditer(text):
        sigungu, org = m.group(1), m.group(2)
        if org.endswith("과") and re.search(r"[면읍동리]$", org[:-1]):
            continue
        if not any(x in blob for x in (f"{sigungu} {org}", org, org.removesuffix("장"))):
            errs.append(f"판정 · 근거에 없는 기관 이름 「{sigungu} {org}」")
    found = VILLAGE.findall(text) + VILLAGE_BEFORE_PAREN.findall(text) + ADMIN_VILLAGE.findall(text)
    for v in dict.fromkeys(found):
        if v not in blob and v not in NOT_VILLAGE and v not in known_names:
            errs.append(f"판정 · 근거에 없는 마을 이름 「{v}」")
    if PLACEHOLDER.search(text):
        errs.append(
            "문단 꼴 예시의 가린 값(N · HH:MM · ○○)을 그대로 쓰지 말고 이번 판정의 값으로 쓰십시오"
        )
    if META.search(text):
        errs.append("입력 설명(판정 자료 · 근거 발췌 · evidence)을 문장에 옮기지 마십시오")
    return errs


_T = re.compile(r"^\d{1,2}:\d{2}$")
_START_KEYS = ("from",)
_END_KEYS = ("until", "by", "arrival", "p8_until")
_OTHER_KEYS = (
    "alert_sent_at",
    "alert_at",
    "at",
)
_SEGMENT = re.compile(r"[가-힣]+리(?:\s?~\s?[가-힣]+리)?\s?구간")
_RANGE = re.compile(
    r"(?<!\d)(\d{1,2}:\d{2})\s?(?:~|부터|에서)\s?(\d{1,2}:\d{2})(?!\d)(?:\s?(?:까지|사이))?"
)
_START_AFTER = re.compile(r"^\)?\s?(?:부터|이후|전에|전까지|이전|전(?![후가-힣]))")
_PAIR_SKIP = re.compile(
    r"일몰|일출|해가|해 질|풍속|풍향|바람|강풍|m/s|\d\s?ha|면적|현재|기준|문자|발송|보고"
)
_CLAUSE = re.compile(r"(?<=[고며서데만나])\s*[,，]\s+|[,，;]\s+(?=\d{1,2}:\d{2})")


def _min(t: str) -> int:
    h, m = t.split(":")
    return int(h) * 60 + int(m)


def _hm(t: str) -> str:
    h, m = t.split(":")
    return f"{int(h)}:{m}"


@dataclass
class Target:
    kind: str
    label: str
    aliases: list[str]
    section: str = ""
    starts: set[str] = field(default_factory=set)
    ends: set[str] = field(default_factory=set)
    others: set[str] = field(default_factory=set)

    def span(self) -> str:
        s = " · ".join(sorted(self.starts)) or "?"
        e = " · ".join(sorted(self.ends)) or "?"
        return f"{s} ~ {e}"


def _short_names(name: str) -> list[str]:
    out = [name]
    tail = name.split()[-1]
    if tail != name and len(tail) >= 3:
        out.append(tail)
    bare = re.sub(r"^의료법인\S*?재단\s?", "", name)
    if bare != name and len(bare) >= 3:
        out.append(bare)
    return list(dict.fromkeys(out))


_VILLAGE = re.compile(r"[가-힣\d]+리(?:\([^)]*\))?")


def pair_table(items: list[dict[str, Any]], now_at: str = "") -> dict[str, Any]:
    by_key: dict[tuple, Target] = {}
    now = _hm(now_at) if now_at and _T.match(now_at) else ""

    def times(d: dict[str, Any], keys: tuple[str, ...]) -> set[str]:
        return {_hm(d[k]) for k in keys if isinstance(d.get(k), str) and _T.match(d[k])}

    def walk(x: Any) -> None:
        if isinstance(x, list):
            for v in x:
                walk(v)
            return
        if not isinstance(x, dict):
            return
        st, en, ot = times(x, _START_KEYS), times(x, _END_KEYS), times(x, _OTHER_KEYS)
        if now and any(x.get(k) == "지금" for k in _END_KEYS):
            st.add(now)
        if st or en or ot:
            name = x.get("name") if isinstance(x.get("name"), str) else ""
            sec = ""
            if isinstance(x.get("road"), str):
                sec = x.get("section") or ""
                key = ("road", x["road"], sec)
                label, aliases = (f"{x['road']} {sec} 구간" if sec else x["road"]), [x["road"]]
            elif "송전선" in name:
                key, label, aliases = ("power", name), name, ["송전선"]
            elif name and (x.get("kind") or not _VILLAGE.fullmatch(name)):
                key, label, aliases = ("facility", name), name, _short_names(name)
            elif name or isinstance(x.get("village"), str):
                v = (name or x["village"]).partition("(")[0]
                key, label, aliases = ("village", v), v, [v]
            else:
                key = None
            if key:
                t = by_key.setdefault(key, Target(key[0], label, aliases, sec))
                t.starts |= st
                t.ends |= en
                t.others |= ot
        for v in x.values():
            walk(v)

    for it in items:
        walk(it.get("facts"))
    targets = list(by_key.values())
    return {
        "targets": targets,
        "times": {t for x in targets for t in x.starts | x.ends},
    }


def _targets_in(clause: str, table: dict[str, Any]) -> list[Target]:
    found: list[Target] = []
    roads = [t for t in table["targets"] if t.kind == "road" and t.aliases[0] in clause]
    for road in {t.aliases[0] for t in roads}:
        secs = [t for t in roads if t.aliases[0] == road]
        hit = [t for t in secs if t.section and t.section in clause]
        found += hit or secs
    for m in _SEGMENT.finditer(clause):
        place = re.sub(r"\s", "", m.group(0)).removesuffix("구간")
        found += [
            t
            for t in table["targets"]
            if t.kind == "road" and re.sub(r"\s", "", t.section) == place and t not in found
        ]
    if "송전선" in clause:
        found += [t for t in table["targets"] if t.kind == "power"]
    rest = _SEGMENT.sub(" ", clause)
    for t in table["targets"]:
        if t.kind == "facility" and any(a in rest for a in t.aliases):
            found.append(t)
    villages = [
        t
        for t in table["targets"]
        if t.kind == "village" and re.search(rf"(?<![가-힣]){re.escape(t.label)}", rest)
    ]
    found += villages
    names = {t.label for t in villages}
    if "도로" in clause:
        found += [
            t
            for t in table["targets"]
            if t.kind == "road" and set(t.section.split("~")) & names and t not in found
        ]
    return found


def _time_ok(t: str, start: bool, ts: list[Target]) -> bool:
    for x in ts:
        if t in x.others:
            return True
        if start and (t in x.starts or (not x.starts and t in x.ends)):
            return True
        if not start and (t in x.starts or t in x.ends):
            return True
    return False


def pair_errors(text: str, table: dict[str, Any] | None) -> list[str]:
    if not table or not table.get("targets"):
        return []
    errs: list[str] = []
    for sent in split_sentences(text):
        for clause in _CLAUSE.split(sent):
            if not TIME.search(clause):
                continue
            ts = _targets_in(clause, table)
            if not ts:
                continue
            labels = " · ".join(dict.fromkeys(x.label for x in ts))
            spans = " / ".join(f"{x.label} {x.span()}" for x in ts[:3])
            used: list[tuple[int, int]] = []
            all_starts = {t for x in ts for t in x.starts}
            all_ends = {t for x in ts for t in x.ends}
            for m in _RANGE.finditer(clause):
                used.append(m.span())
                a, b = _hm(m.group(1)), _hm(m.group(2))
                near = clause[max(0, m.start() - 8) : m.end() + 16]
                if _PAIR_SKIP.search(near) or not ({a, b} & table["times"]):
                    continue
                one = any(a in x.starts and b in x.ends for x in ts)
                spread = len(ts) > 1 and a in all_starts and b in all_ends and _min(a) < _min(b)
                if not (one or spread):
                    errs.append(
                        f"「{labels}」의 시간대가 아닙니다({m.group(1)}~{m.group(2)}) — 판정: {spans}. 시각은 판정에서 그 대상과 함께 적힌 짝대로 쓰십시오"
                    )
            for m in TIME.finditer(clause):
                if any(s <= m.start() < e for s, e in used):
                    continue
                t = _hm(m.group(0))
                near = clause[max(0, m.start() - 8) : m.end() + 16]
                if _PAIR_SKIP.search(near) or t not in table["times"]:
                    continue
                start = bool(_START_AFTER.match(clause[m.end() :]))
                if not _time_ok(t, start, ts):
                    how = (
                        "시작 시각이 아닙니다(「부터 · 전에」에는 불이 처음 닿을 수 있는 시각)"
                        if start
                        else "시각이 아닙니다"
                    )
                    errs.append(
                        f"{m.group(0)}은 「{labels}」의 {how} — 판정: {spans}. 시각은 판정에서 그 대상과 함께 적힌 짝대로 쓰십시오"
                    )
    return list(dict.fromkeys(errs))


_TOUCH = re.compile(r"닿(?!지)|도달\s?(?:가능|할|하|될|예상)")
_FIRE_TOUCH = re.compile(r"불(?:이|의)?\s(?:이미\s)?(?:닿(?!지)|도달)")
EVAC_ITEMS = (
    "E1",
    "E2",
    "E4",
    "E5",
)


def approach_table(by_id: dict[str, dict[str, Any]]) -> tuple[dict[str, str], bool]:
    def rows(iid: str) -> list[dict[str, Any]]:
        f = (by_id.get(iid) or {}).get("facts") or {}
        return [*(f.get("immediate") or []), *(f.get("pre_evac") or [])]

    out = {
        r["name"].partition("(")[0]: f"{r['until']}에 {r['approach_km']} km까지"
        for r in rows("E2") + rows("E3")
        if r.get("touched") is False
    }
    villages = rows("E2")
    return out, bool(villages) and all(r.get("touched") is False for r in villages)


def touch_errors(text: str, approaching: dict[str, str], all_villages: bool = False) -> list[str]:
    for s in split_sentences(text or ""):
        hit = [(n, at) for n, at in approaching.items() if n in s] if _TOUCH.search(s) else []
        if hit:
            name, at = hit[0]
            return [
                SOFT
                + f"{josa(name, '은', '는')} 불이 닿지 않고 {at} 가까워집니다. 「닿는다 · 도달한다」 대신 「불이 {at} 가까워진다」는 뜻으로 쓰십시오"
            ]
        if all_villages and _FIRE_TOUCH.search(s):
            each = ", ".join(f"{n} {at}" for n, at in approaching.items())
            return [
                SOFT
                + f"대피 마을에는 불이 닿지 않고 가까워집니다({each}). 「닿는다 · 도달한다」 대신 이 값으로 쓰십시오"
            ]
    return []


_NAME_KEYS = {
    "name",
    "names",
    "orgs",
    "leaders",
    "villages",
    "village",
    "road",
    "section",
    "emd",
    "sigungu",
    "title",
    "agency",
}


def data_names(facts: Any) -> set[str]:
    out: set[str] = set()

    def walk(x: Any, key: str = "") -> None:
        if isinstance(x, dict):
            for k, v in x.items():
                walk(v, k)
        elif isinstance(x, list):
            for v in x:
                walk(v, key)
        elif isinstance(x, str) and key in _NAME_KEYS and re.search(r"[가-힣]", x) and len(x) >= 2:
            out.update(_short_names(x))

    walk(facts)
    return out


def data_values(text: str, allowed: tuple[set[str], set[str], str], names: set[str]) -> set[str]:
    times_ok, nums_ok, _ = allowed
    t, n = _nums(text)
    out = {f"시각 {x}" for x in t & times_ok} | {f"수 {x}" for x in n & nums_ok}
    hit = [w for w in names if w in text]
    out |= {w for w in hit if not any(w != o and w in o for o in hit)}
    return out


def check_one(
    item_id: str,
    p: dict[str, Any],
    evidence_ids: set[str],
    allowed: tuple[set[str], set[str], str],
    judged_text: str,
    known_names: set[str],
    reader: str,
    texts: dict[str, str] | None = None,
    strict_quote: bool = False,
    pairs: dict[str, Any] | None = None,
    condition: str = "C3",
) -> list[str]:
    errs: list[str] = []
    text = p.get("text") or ""
    if p.get("category") not in CATEGORIES:
        errs.append(f"category는 {CATEGORIES} 중 하나여야 합니다")
    if not text.strip():
        return errs + ["제안이 비었습니다"]
    ev = [e for e in p.get("evidence") or [] if e in evidence_ids]
    if condition == "C1":
        pass
    elif not ev:
        errs.append(
            "근거 발췌 ID(evidence)가 없습니다. 근거 발췌에 적힌 조치만 쓰고 그 ID를 다십시오"
        )
    elif (
        texts is not None
        and strict_quote
        and not quote_ok(p.get("quote", ""), [texts.get(e, "") for e in ev])
    ):
        errs.append(
            "quote가 단 근거 원문에 없습니다. evidence로 단 발췌에서 조치를 적은 문장을 글자 그대로 옮기십시오"
        )
    max_len = MAX_LEN_OF.get(item_id, MAX_LEN)
    if len(text) > max_len:
        errs.append(f"너무 깁니다({len(text)}자, {max_len}자 이하)")
    if condition == "C3":
        errs += value_errors(text, allowed, judged_text, known_names)
        errs += pair_errors(text, pairs)
    if neg := NEG.search(text):
        errs.append(f"「{neg.group(0)}」처럼 할 일을 부정하지 말고 할 일을 쓰십시오")
    if reader and re.search(rf"{re.escape(reader)}(?:에게|께)", text):
        errs.append(f"읽는 사람({reader}) 자신에게 지시하지 말고 직접 「…하십시오」로 쓰십시오")
    if "십시오" not in text:
        errs.append(
            "할 일 문장이 없습니다. 제안에는 읽는 사람이 할 일을 「…하십시오」로 쓰십시오(「○○은 …하라」 · 「…해야 합니다」 · 「…에 해당합니다」로 끝내지 말고 「…하십시오」 또는 「○○에게 …하도록 지시하십시오」). 상황 · 상태 · 판단은 situation · status · judgment에 씁니다"
        )
    most = MAX_SENTENCES_OF.get(item_id, MAX_SENTENCES)
    if (n := len(re.findall(r"(?:다|오)\s*\.(?:\s|$)", text))) > most:
        errs.append(f"{most}문장 이하로 쓰십시오({n}문장)")
    if m := VAGUE.search(text):
        how = "구체적인 방법" if condition == "C1" else "근거 발췌의 구체적인 방법"
        errs.append(f"「{m.group(0)}」처럼 방법이 빠진 말 대신 {how}을 쓰십시오")
    if condition == "C3":
        mins = set(re.findall(r"최소 (\d[\d,]*)동", judged_text))
        for m in re.finditer(r"(\d[\d,]*)동", text):
            if m.group(1) in mins and text[max(0, m.start() - 3) : m.start()] != "최소 ":
                errs.append(f"주택 · 시설 동수는 「최소 {m.group(1)}동」으로 쓰십시오")
                break
    if m := ETC.search(text):
        near = text[max(0, m.start() - 12) : m.end() + 3].strip()
        errs.append(f"「{near}」의 「등」을 지우십시오(대상을 모두 쓰거나 빼십시오)")
    for pat, msg in FORBID.get(item_id, []):
        if pat.search(strip_pairs(text)):
            errs.append(msg)
    return errs


def overlap(a: str, b: str) -> float:
    na, nb = _norm(a), _norm(b)
    if len(na) < 4:
        return 0.0
    grams = {na[i : i + 4] for i in range(len(na) - 3)}
    return sum(g in nb for g in grams) / len(grams)


def split_sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.?!])\s+", (text or "").strip()) if s]


def drop_repeated(props: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], set[int]]:
    seen: list[str] = []
    removed: list[dict[str, Any]] = []
    whole: set[int] = set()
    for i, p in enumerate(props):
        sents = split_sentences(p.get("text") or "")
        keep = [s for s in sents if not any(overlap(s, t) >= 0.8 for t in seen)]
        if len(keep) < len(sents):
            if any("십시오" in s for s in keep):
                removed += [{"i": i, "text": s} for s in sents if s not in keep]
                p["text"] = " ".join(keep)
            else:
                whole.add(i)
        seen += sents
    return removed, whole


def drop_restated(text: str, situation: str) -> str:
    s_times, s_nums = _nums(situation)

    def restated(s: str) -> bool:
        if "십시오" in s:
            return False
        t, n = _nums(s)
        vals = t | n
        return bool(vals) and vals <= (s_times | s_nums) or overlap(s, situation) >= 0.5

    keep = [s for s in split_sentences(text) if not restated(s)]
    return " ".join(keep) if any("십시오" in s for s in keep) else text


SOFT = "(되풀이) "
_STAGE_NUM = re.compile(r"\d단계")


def check_action(text: str, situation: str) -> list[str]:
    errs = []
    times, nums = _nums(_STAGE_NUM.sub("단계", text))
    s_times, s_nums = _nums(_STAGE_NUM.sub("단계", situation))
    s_nums |= {n.rstrip("0").rstrip(".") for n in s_nums if "." in n}
    if bad := sorted((times - s_times) | (nums - s_nums)):
        errs.append(
            f"상황 문장에 없는 숫자 · 시각 {bad}을 썼습니다. 상황 문장은 코드가 앞에 붙이므로 할 일만 쓰십시오"
        )
    repeated = (times & s_times) | (nums & s_nums)
    if len(repeated) >= 2 or (len(times | nums) >= 2 and overlap(text, situation) >= 0.5):
        errs.append(
            SOFT
            + "상황 문장의 값(동수 · 면적 · 시각 · 범위)을 되풀이했습니다. 「그 주택」 「그때」처럼 가리켜 할 일만 쓰십시오"
        )
    return errs


def hard(errs: list[str]) -> list[str]:
    return [e for e in errs if not e.startswith(SOFT)]


FACT_MAX = {"situation": 700, "status": 800, "judgment": 450}
FACT_FORBID_IDS = ("S3", "S4")
_STEP_LABEL = re.compile(
    r"^(?:[\s:：\-–·]+|\(?(?:상황|상태|판단|situation|status|judgment)\)?\s*[:：]?\s*)+"
)
_KOR_TIME = re.compile(r"(?<!\d)(\d{1,2})시\s?(\d{2})분")


def tidy_fact(text: str) -> str:
    text = BRACKET.sub("", (text or "").strip())
    text = _STEP_LABEL.sub("", re.sub(r"\s+", " ", text))
    text = _KOR_TIME.sub(r"\1:\2", text)
    text = re.sub(r"\s+([.,])", r"\1", text)
    text = re.sub(r"\.{2,}", ".", text)
    text = re.sub(r"(\d{1,2}:\d{2})시(?![가-힣])", r"\1", text)
    text = re.sub(r"(\d{1,2}:\d{2})시([에부까])", r"\1\2", text)
    if text and text[-1] not in ".?!":
        text += "."
    return text


def fact_sentence_errors(
    item_id: str,
    s: str,
    allowed: tuple[set[str], set[str], str],
    judged_text: str,
    known_names: set[str],
    now: tuple[str, Any] | None = None,
    pairs: dict[str, Any] | None = None,
) -> list[str]:
    errs = value_errors(s, allowed, judged_text, known_names)
    errs += pair_errors(s, pairs)
    errs += fire_name_errors(s, allowed[2])
    errs += language_errors(s)
    if now:
        errs += now_area_errors(s, *now)
        errs += relative_time_errors(s, now[0])
    if "십시오" in s:
        errs.append("할 일(「~하십시오」)은 상황 · 상태 · 판단이 아니라 제안(proposals)에 쓰십시오")
    if item_id in FACT_FORBID_IDS:
        errs += [msg for pat, msg in FORBID.get(item_id, []) if pat.search(s)]
    return errs


def check_facts(
    item_id: str,
    facts: dict[str, Any],
    allowed: tuple[set[str], set[str], str],
    judged_text: str,
    known_names: set[str],
    now: tuple[str, Any] | None = None,
    withheld: list[str] | None = None,
    pairs: dict[str, Any] | None = None,
) -> tuple[dict[str, str], list[str], list[dict[str, Any]]]:
    clean: dict[str, str] = {}
    errs: list[str] = []
    removed: list[dict[str, Any]] = []
    mins = set(re.findall(r"최소 (\d[\d,]*)동", judged_text))
    for step in FACT_STEPS:
        name = STEP_NAMES[step]
        keep = []
        for s in split_sentences(tidy_fact(facts.get(step) or "")):
            if withheld is not None and is_noinfo_filler(s, withheld):
                removed.append(
                    {
                        "step": step,
                        "text": s,
                        "errors": ["정보 없음 군말(자동으로 뺌)"],
                        "filler": True,
                    }
                )
                continue
            e = fact_sentence_errors(item_id, s, allowed, judged_text, known_names, now, pairs)
            if e:
                errs.append(f"{name} 문장 「{s[:60]}」: {'; '.join(e)}")
                removed.append({"step": step, "text": s, "errors": e})
                continue
            keep.append(s)
            for m in re.finditer(r"(\d[\d,]*)동", s):
                if m.group(1) in mins and s[max(0, m.start() - 3) : m.start()] != "최소 ":
                    errs.append(
                        SOFT + f"{name}: 주택 · 시설 동수는 「최소 {m.group(1)}동」으로 쓰십시오"
                    )
                    break
            if ETC.search(s):
                errs.append(SOFT + f"{name}: 「등」을 지우고 대상을 모두 쓰거나 빼십시오")
        clean[step] = " ".join(keep)
        if len(clean[step]) > FACT_MAX[step]:
            errs.append(
                SOFT + f"{name} 문단이 너무 깁니다({len(clean[step])}자, {FACT_MAX[step]}자 이하)"
            )
    if not (facts.get("situation") or "").strip():
        errs.append("상황 문단이 비었습니다. situation에 무엇이 언제 닥치는지 쓰십시오")
    return clean, errs, removed


def check(
    item_id: str,
    proposals: list[dict[str, Any]],
    evidence_ids: set[str],
    allowed: tuple[set[str], set[str], str],
    judged_text: str,
    known_names: set[str],
    reader: str = "",
    texts: dict[str, str] | None = None,
    topics: list[str] | None = None,
    strict_quote: bool = False,
    situations: dict[str, str] | None = None,
    repeated: set[int] | None = None,
    pairs: dict[str, Any] | None = None,
    condition: str = "C3",
) -> dict[int, list[str]]:
    out: dict[int, list[str]] = {}
    seen: list[str] = []
    shapes: list[str] = []
    names = sorted(known_names, key=len, reverse=True)
    situations = situations or {}
    for i, p in enumerate(proposals):
        errs = check_one(
            item_id,
            p,
            evidence_ids,
            allowed,
            judged_text,
            known_names,
            reader,
            texts,
            strict_quote,
            pairs,
            condition,
        )
        text = p.get("text") or ""
        if (sit := situations.get(p.get("topic") or "")) is not None:
            errs += check_action(text, sit)
            text = f"{sit} {text}"
        key = re.sub(r"[^가-힣0-9]", "", text)[:30]
        shape = text
        for n in names:
            shape = shape.replace(n, "")
        shape = re.sub(r"[^가-힣]", "", re.sub(r"\d+", "", shape))
        when = deadline_of(text)
        if (key and key in seen) or i in (repeated or set()):
            errs.append("앞 제안과 같은 내용입니다. 주제마다 다른 할 일을 쓰십시오")
        elif len(shape) >= 8 and (shape, when) in shapes:
            errs.append(
                "같은 조치를 대상만 바꿔 나눴습니다. 시한이 같은 대상은 한 제안에 모아 쓰십시오"
            )
        seen.append(key)
        shapes.append((shape, when))
        if errs:
            out[i] = errs
    missing = [tp for tp in (topics or []) if not any(p.get("topic") == tp for p in proposals)]
    if missing:
        out[-1] = [
            f"다룰 주제 「{tp}」의 제안이 없습니다. 주제마다 제안을 하나씩 쓰십시오"
            for tp in missing
        ]
    return out


BASIS_VALUE, BASIS_RULE, BASIS_NOTE = "value", "rule", "note"
_LABEL_VALUE = re.compile(r"^\s*판정\s?값\s*[:：]\s*")
_LABEL_RULE = re.compile(r"^\s*기준\s*[:：]\s*")
ITEM_CODE = re.compile(r"(?<![A-Za-z0-9])([SE][1-6])(?![0-9])")
HANDOFF = re.compile(
    r"(?:[SE][1-6]\s?참조|세부\s?내용은|→\s?[SE][1-6]|[SE][1-6]\s?에서\s?다룹니다)"
)


def parse_out_parts(text: str, titles: list[str]) -> dict[str, Any]:
    if "</think>" in text:
        text = text.split("</think>", 1)[1]
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    s, e = text.find("{"), text.rfind("}")
    if s < 0 or e < 0:
        raise ValueError("JSON이 없습니다")
    out = json.loads(text[s : e + 1])
    raw_parts = out.get("parts")
    if not isinstance(raw_parts, dict):
        raise ValueError("parts가 객체가 아닙니다")
    parts: dict[str, dict[str, Any]] = {}
    for t in titles:
        po = raw_parts.get(t) if isinstance(raw_parts.get(t), dict) else {}
        parts[t] = {
            "show": po.get("show", True) is not False,
            "basis": [b for b in po.get("basis") or [] if isinstance(b, dict)],
            "reason": po.get("reason") if isinstance(po.get("reason"), str) else "",
            "proposals": [p for p in po.get("proposals") or [] if isinstance(p, dict)],
            "show_detail": bool(po.get("show_detail", False)),
        }
    facts = {k: out.get(k) if isinstance(out.get(k), str) else "" for k in FACT_STEPS}
    return facts | {"parts": parts}


def basis_kind(text: str) -> str:
    if _LABEL_VALUE.match(text or ""):
        return BASIS_VALUE
    if _LABEL_RULE.match(text or ""):
        return BASIS_RULE
    return BASIS_NOTE


_SRC_PAREN = re.compile(
    r"\s*\((?:[^()]*?(?:p\.\s?\d|표준매뉴얼|매뉴얼|규정|시행령|시행규칙|법률|고시)[^()]*)\)"
)
_BULLET = re.compile(r"^[\*\-·•▪—–:：]+\s*")


def tidy_basis(text: str) -> str:
    text = tidy_fact(text)
    label = ""
    for pat in (_LABEL_VALUE, _LABEL_RULE):
        if m := pat.match(text):
            label, text = m.group(0).strip() + " ", text[m.end() :]
            break
    before = text
    text = _SRC_PAREN.sub("", CHUNK_ID.sub(" ", text))
    stripped = text != before
    text = _BULLET.sub("", text.strip())
    text = re.sub(r"^[,\s]+", "", re.sub(r"\s{2,}", " ", text)).replace(" ,", ",").strip()
    core = re.sub(r"[^가-힣A-Za-z0-9]", "", text)
    if not core or (stripped and len(core) < 6):
        return ""
    return (label + text).strip()


ITEM_REF = re.compile(r"\(([SE][1-6])\)")


def strip_label(text: str) -> str:
    return _LABEL_RULE.sub("", _LABEL_VALUE.sub("", text or "")).strip()


def basis_sentence_errors(
    s: str,
    allowed: tuple[set[str], set[str], str],
    judged_text: str,
    known_names: set[str],
    pairs: dict[str, Any] | None = None,
    item_id: str = "",
    codes_ok: set[str] | None = None,
) -> list[str]:
    body = strip_label(s)
    errs = value_errors(body, allowed, judged_text, known_names)
    if codes_ok is not None:
        errs += [e for e in xref_errors(body, item_id, codes_ok) if not e.startswith(SOFT)]
    errs += pair_errors(body, pairs)
    errs += language_errors(body)
    if "십시오" in body:
        errs.append("할 일(「~하십시오」)은 판단 근거가 아니라 제안(proposals)에 쓰십시오")
    if CHUNK_ID.search(body):
        errs.append("발췌 ID는 문장에 쓰지 말고 evidence 칸에 다십시오")
    return errs


def tidy_reason(text: str) -> str:
    text = BRACKET.sub("", (text or "").strip())
    text = re.sub(r"\s+", " ", text)
    text = _KOR_TIME.sub(r"\1:\2", text)
    return text.rstrip(" .,")


def reason_errors(
    text: str,
    allowed: tuple[set[str], set[str], str],
    judged_text: str,
    known_names: set[str],
    pairs: dict[str, Any] | None = None,
) -> list[str]:
    errs = value_errors(text, allowed, judged_text, known_names) + pair_errors(text, pairs)
    if "십시오" in text:
        errs.append("핵심 판단 근거에는 할 일을 넣지 말고 「~므로」로 끝나는 까닭만 쓰십시오")
    if text and not re.search(r"(?:므로|때문에|으니|니까)$", text):
        errs.append(SOFT + "핵심 판단 근거는 「~므로」로 끝나는 한 구절로 쓰십시오")
    if len(text) > 200:
        errs.append(SOFT + f"핵심 판단 근거가 너무 깁니다({len(text)}자, 200자 이하)")
    return errs


SCOPE_SOFT = {
    "S2": (
        re.compile(r"대피시키|대피를\s?(?:지원|완료|실시)|대피하도록|대피\s?명령을"),
        "주민 · 거주자 대피는 E2 · E3이 다룹니다. 이 항목에는 진화 순서와 시설 주변 진화 배치만 쓰십시오",
    ),
}


def scope_errors(text: str, item_id: str) -> list[str]:
    rule = SCOPE_SOFT.get(item_id)
    return [SOFT + rule[1]] if rule and rule[0].search(text or "") else []


def xref_errors(text: str, item_id: str, codes_ok: set[str]) -> list[str]:
    errs = []
    for code in dict.fromkeys(ITEM_CODE.findall(text or "")):
        if code == item_id:
            errs.append(f"자기 항목 번호({code})를 문장에 쓰지 마십시오")
        elif code not in codes_ok:
            errs.append(f"입력에 없는 항목 번호({code})를 썼습니다")
    if m := HANDOFF.search(text or ""):
        errs.append(
            SOFT
            + f"「{m.group(0)}」처럼 다른 항목으로 넘기지 말고, 함께 할 일이면 「…요청(S6)과 함께, …하십시오」처럼 문장 속에서 말하십시오"
        )
    return errs
