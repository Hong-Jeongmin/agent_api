# WATI Tool Kit — 이 폴더에서 작업하는 LLM/개발자를 위한 지침

이 폴더는 WATI(Wafer Test AI Orchestrator) Hub에 등록할 **MCP Tool 패키지 하나**를 개발하는 공간이다.
제출물은 `server.py` 한 파일(+ `manifest.json`)이고, 나머지는 그 한 파일을 Hub 검증을 통과하는 상태로 만들기 위한 하네스다.
Hub에 올라가면 Claude(분석 에이전트)가 기존 분석 action들(`wafer_spatial_stats`, `site_correlation`, `parametric_cpk`…)과
**함께** 이 tool을 골라 호출한다. 그래서 입력 이름·출력 형식·데이터 접근이 규약(Tool Contract v1)으로 고정돼 있다.

## 작업 절차 (이 순서를 지킬 것)

1. `pip install -r requirements.txt`
2. `python -m wati_kit validate` — 수정 전 스캐폴드 상태에서도 통과해야 정상. 실패하면 환경 문제다.
3. `server.py`의 `# TODO` 영역만 채운다. `manifest.json`의 `tools[].description`과 `server.py` 함수 docstring을 같은 문장으로 유지한다.
4. `python -m wati_kit validate` — Hub와 **같은 검증기**다. 여기서 통과하면 Hub에서도 통과한다.
5. `tests/test_tool.py`의 `# TODO: 도메인 assert`를 채우고 `python -m wati_kit test`.
6. `python -m wati_kit submit --hub http://<hub>:8000` — 응답에 Hub의 검증 로그가 그대로 온다. 같은 버전은 재제출 불가이므로
   수정 후 재제출은 `--bump`(patch +1).

## 규약 — 반드시 지킬 것

- **입력 이름**: 표준 어휘는 `wati_kit/contract_data.json`의 `params`를 본다(`lot_id`, `wafer_id`=`ABC123_W01` 형식, `test_name`,
  `bin_no`, `chip_id`, `site`, `tester_id`, `date_from/date_to`, `query`, `top_k`). 이 이름을 쓰면 **타입도 그대로** 써야 한다
  (`bin_no: int`, `lot_id: str`). 그 외 파라미터는 `str | int | float | bool`만. DataFrame/dict/list 파라미터 금지 — LLM이 채울 수 없다.
- **출력**: 모든 tool은 `return wati_result(summary=..., data=..., table=...)`. `summary`는 한국어 1~2문장, **수치는 `data`에
  있는 값만** 인용. `data`는 스칼라 값의 dict. `table`은 최대 5행(DataFrame을 넘기면 자동으로 `head(5)`).
- **데이터**: Lot 데이터는 `wati_die(lot_id, wafer_id=None)`, `wati_wafers(lot_id)`, `wati_bins(lot_id)`, `wati_ontology(test_name)`로만 읽는다.
  파일·DB를 직접 열지 않는다. 로컬에서는 `fixtures/`(시뮬레이션 Lot `ABC123` — site 3/4 + edge에 Bin 7 집중, `VTH_P1` 이탈이 정답 시나리오)를
  mock Hub가 서빙한다. die 컬럼: `lot_id, wafer_id, wafer_no, chip_id, die_x, die_y, site, tester_id, hard_bin, soft_bin, bin_name` + test item 15개.
- **읽기 전용**: 파일 쓰기, 네트워크 호출(헬퍼 제외), 환경변수 읽기(`WATI_HUB_URL` 제외) 금지. 위반 패키지는 승인되지 않는다.
- **설명(docstring)**: "무엇을 계산하고 언제 쓰는지" 한국어 한 문장. LLM은 이 문장만 보고 tool을 고른다. 예)
  `"wafer edge ring(반경 r_min 이상) 불량률을 중심부와 비교. edge 집중 불량 가설 검증용."`

## 수정 가능 / 금지

| 수정 가능 | 금지 |
|---|---|
| `server.py`의 `# TODO` 영역, 새 `@mcp.tool()` 함수 추가(규약 준수), import 추가(stdlib·pandas·numpy만) | `server.py` 상단 헬퍼 블록(`_get`, `wati_*`, `wati_result`) |
| `manifest.json`의 `description`, `tools[]`(함수와 일치), `smoke` | `manifest.json`의 `server_id`, `contract_version`, `kit_version` |
| `tests/test_tool.py`의 TODO assert, 테스트 추가 | `wati_kit/` 전체, `fixtures/` |

새 tool을 추가했으면 `manifest.json`의 `tools[]`에도 같은 이름·파라미터로 추가한다(관리자 리뷰 화면이 이 선언을 보여준다).

## 완료 정의

`python -m wati_kit validate` 로그에 `contract(schema): ok`, `smoke: ok`, `contract(output): ok`, `result: validated`가 모두 있고,
`python -m wati_kit test`가 통과하며, 각 tool의 docstring이 한국어 한 문장이고, `summary`의 숫자가 전부 `data`에서 나온다.

## 자주 하는 실수

- `wafer_id`에 `"W01"`만 넘김 → 데이터 API는 받아주지만 다른 action이 넘기는 값은 `"ABC123_W01"`이다. 둘 다 처리되게 두거나 그대로 전달.
- `summary`에 계산한 숫자를 쓰고 `data`에는 안 넣음 → 규약 위반은 아니지만 리포트에 합쳐질 때 근거가 사라진다.
- `table`에 전체 DataFrame → 자동으로 5행만 남지만, 의도적으로 고른 5행(예: 불량률 상위 wafer)을 넘기는 게 낫다.
- `hard_bin == 1`이 PASS. 불량률은 `(df.hard_bin != 1).mean()`.
