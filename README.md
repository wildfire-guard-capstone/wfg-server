# wfg-server

Wildfire Guard 백엔드. 산불 확산을 예측하고(ELMFIRE), 규칙 엔진과 LLM으로 대응 제안서를 만드는 API 서버다.

## 구조

| 경로 | 역할 |
|---|---|
| `app/` | FastAPI 서버: 라우터, 서비스, DB, 기상 수집, 예측과 제안 실행 |
| `spread/` | 확산 예측: ELMFIRE 기상 입력, 실행, 결과(P1~P8) 정리 |
| `rules/` | 규칙 엔진: 대응단계, 지휘권자, 위험구역 마을, 도달 시각 등 판정 |
| `risk/` | 산불 위험도: 23개 변수 등급의 가중 평균(1.00~5.00) |
| `agent/` | 대응 제안 생성: 판정, 근거 검색, EXAONE 작성, 검사, 근거 표기 |
| `assistant/` | AI 어시스턴트: 질의응답과 상황 정정 |
| `config/` | 기상 관측소 목록 |
| `docker/` | API 서버 이미지, ELMFIRE 워커 이미지 |

## 처리 흐름

1. 예측 요청이 오면 관측소 자료와 단기예보로 기상 격자를 만든다.
2. ELMFIRE 워커가 1시간 간격 8시간의 확산 범위(P1~P8)를 계산하고, 위험도를 함께 구한다.
3. 규칙 엔진이 예측 범위와 지도 자료로 대응단계, 위험구역, 자원 등을 판정한다.
4. 제안 작성기가 항목마다 표준매뉴얼과 법령에서 근거를 찾아 EXAONE으로 제안을 쓰고, 근거와 판정 값을 검사한 뒤 제안서로 저장한다.

## 실행

Python 3.12, [uv](https://docs.astral.sh/uv/).

```bash
uv sync --all-extras
cp .env.example .env
docker compose up -d db
uv run uvicorn app.main:app --reload
```

예측에는 ELMFIRE 입력 덱과 기상청 API 키가, 제안 작성과 어시스턴트에는 vLLM과 근거 검색 서버 주소가 필요하다. 설정은 `.env.example` 참고.

## 라이선스 고지

ELMFIRE는 CloudFire, Inc.의 GNU AGPL v3.0 + Commons Clause 라이선스다. 이 저장소는 ELMFIRE 소스를 포함하거나 수정하지 않고,
워커 이미지에서 upstream 고정 커밋(`docker/worker/ELMFIRE_REF`)을 빌드해 별도 실행 파일로 호출한다.
ELMFIRE의 기능에 가치를 두는 제품을 판매하려면 별도 상용 라이선스가 필요하다
(https://github.com/lautenberger/elmfire/blob/main/COMMERCIAL_LICENSE.md).
