# wfg-server

Wildfire Guard 백엔드 — 산불 확산 예측(ELMFIRE)과 대응 제안 생성을 제공하는 API 서버.

FastAPI · PostGIS · ELMFIRE 1.1 · 1시간 간격 누적 확산 범위 P1~P8.

## 구조

| 경로 | 역할 |
|---|---|
| `app/` | FastAPI (Router / Service / Adapter). 웹 요청 처리, DB, 기상 수집, 예측 · 제안 실행 |
| `spread/` | 확산 예측 패키지(ELMFIRE 입력 · 실행 · 결과 정리). **FastAPI에 의존하지 않음** |
| `rules/` | 규칙 엔진(대응단계 · 지휘권자 · 위험구역 마을 · 도달 시각 등 판정). 순수 함수만, **FastAPI · DB · `spread`에 의존하지 않음** |
| `risk/` | 산불 위험도: P5 범위의 23개 변수 등급을 CSV 가중치로 평균한 R(1.00 ~ 5.00). 설계는 [`risk/README.md`](risk/README.md) |
| `agent/` | 대응 제안 생성: 규칙 엔진 판정 → 근거 검색(RAG) → EXAONE → 검사 → 근거 표기 · 조립 |
| `assistant/` | AI 어시스턴트(질의응답 · 상황 정정): 입력 구분 → 도구 고르기 → 도구 실행 → EXAONE 답 → 출처 검사 / 정정 확인안 |
| `config/` | 기상 관측소 목록 |
| `docker/` | API 서버 이미지, ELMFIRE + `spread` 워커 이미지 |

## 실행

Python 3.12, [uv](https://docs.astral.sh/uv/).

```bash
uv sync --all-extras          # 의존성 설치 (.venv)
cp .env.example .env          # 경로 · 키 설정
docker compose up -d db       # PostGIS
uv run uvicorn app.main:app --reload   # http://localhost:8000/health
```

예측은 ELMFIRE 입력 덱(`PREDICTOR_DECK`)과 기상청 API 키(`KMA_API_KEY` · `DATA_GO_KR_API_KEY`),
대응 제안 · 어시스턴트는 vLLM(EXAONE) · 근거 검색 서버 주소(`LLM_URL` · `EVIDENCE_URL`)가 필요하다. 설정 목록은 `.env.example`.

## 예측 → 대응 제안 흐름

규칙 엔진은 규칙으로 판단할 수 있는 것(대응단계 · 지휘권자 · 위험구역 마을 · 도달 시각 · 면적 · 자원 · 바람 · 일몰)만 판정해 넘기고,
**무엇을 할지(대응 제안)는 LLM(EXAONE)이 표준매뉴얼 · 법령을 검색해 그 근거로 쓴다.** 코드가 문장을 미리 정해 두지 않는다.

```
예측 요청(PRED-01, 현재 화선)
  → 기상        app/weather/        관측소 매분자료 + 단기예보 → ELMFIRE 기상 격자
  → 1 확산 예측  app/predict/ · spread/   ELMFIRE 실행(워커) → P1~P8, 위험도(risk/)
  → 2 규칙 판정  app/services/engine.py → rules/   판정 묶음 + 항목 12개(S1~S6 · E1~E6)
  → 3 대응 제안  app/propose/agent.py → agent/     항목마다 아래 순서
       situation.py 상황 깃발 → 항목별 작성 지침(쓸 것 · 덧붙일 제안 · 쓰지 않을 것)
       judgment.py  판정만 고름
       situate.py   판정 값 문장을 코드가 조립
       calc.py      판단 계산 값(대피소 수용 비교 · 마을–대피 장소 짝 · 이송 기관)
       retrieve.py  소제목별 근거 검색 + 규칙 엔진이 판정에 쓴 근거
       prompt.py    지시문 · 항목 범위 · 읽는 사람의 권한 · 판정 · 근거 발췌 → json_schema
       check.py     인용이 근거에서 왔는지 · 판정 값 · 권한 · 형식 검사 → 1회 다시 → 걸린 제안만 뺌
       parts.py     소제목 · 숨김 조건 · 자세히 보기 표
       cite.py      근거 표기 [p.79, 시행령 제21조①·②]
  → 제안서 저장  proposals · proposal_items
```

제안서 화면 형식: 제안(항목마다 고정 소제목 → 핵심 판단 근거 → 제안 → 자세히 보기) → 현황(상황 · 상태 · 파악) → 판단 근거 → 출처 → 누락된 정보.

## AI 어시스턴트 — 질의응답 · 상황 정정(`assistant/`)

통합지휘권자의 입력 하나를 **질문**(답을 `qa_messages`에 저장) · **상황 정정**(확인안만, 확인하면 `situation_corrections` +
`incidents.situation` 저장 → 같은 예측으로 제안서 새 버전) · **처리 불가**(대응단계 · 기상 등 정정할 수 없는 말) 중 하나로 처리한다.
답의 문장마다 출처(근거 문서 `[k]` 또는 상황 값 경로)가 있어야 내보내고, 숫자 · 시각 · 마을 이름은 그 출처에 있어야 한다.

설정: `ASSISTANT=rules`(기본, LLM 없음) · `exaone`(+ `LLM_URL` · `LLM_MODEL` · `EVIDENCE_URL`), `CORRECTION_TTL_S`(확인안 10분).

## ELMFIRE 워커 이미지

ELMFIRE는 Linux 전용이다. 이 저장소에 ELMFIRE 소스를 복사하지 않고, upstream의 **고정 커밋**을 빌드한다
(`docker/worker/ELMFIRE_REF`).

```bash
docker build -t wfg/elmfire-base:local \
  "https://github.com/lautenberger/elmfire.git#cbf924a7bce2023105ab498fc255a8925e410646"
```

ELMFIRE의 Python 환경은 **GDAL < 3.11 고정**이다(3.11부터 `gdal_translate` 등 기존 명령어 이름이 바뀌어 ELMFIRE가 실패함).

## 라이선스 고지

ELMFIRE는 CloudFire, Inc.의 **GNU AGPL v3.0 + Commons Clause** 라이선스다. 학술 사용은 가능하나
ELMFIRE의 기능에 가치를 두는 제품·서비스를 **판매**하려면 별도 상용 라이선스가 필요하다
(https://github.com/lautenberger/elmfire/blob/main/COMMERCIAL_LICENSE.md). 이 저장소는 ELMFIRE를 수정하지 않고 별도 실행 파일로 호출한다.
