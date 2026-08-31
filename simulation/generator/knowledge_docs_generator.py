"""Generates the Markdown documents that make up the Domain Knowledge wiki
(design doc section 8): Bin spec, Test Program spec, equipment manuals, past
issue reports (8D), test-item ontology and a glossary. These are
hand-authored-looking docs generated from the same catalog.py used by
fab_data_generator.py, so bin numbers / test items referenced here always match
the fake fab data.

Every doc is emitted to the LLM-wiki contract in backend/app/wiki/schema.py: a
YAML frontmatter header (type / source_status / confidence / tags / sources)
plus a "관련 문서" section of [[wikilinks]]. The retriever reads that header to
tell the user how far an answer can lean on each source, and
`python -m backend.scripts.wiki_lint` fails the build on a broken link.
"""

from __future__ import annotations

from pathlib import Path

from backend.app.wiki.parser import render_frontmatter
from simulation.generator.catalog import BIN_BY_NO, BINS, TEST_ITEM_RELATED_BINS, TEST_ITEMS, TEST_PROGRAMS, TESTERS

ROOT = Path(__file__).resolve().parents[2]
WIKI_DIR = ROOT / "simulation" / "knowledge_wiki"


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.strip() + "\n", encoding="utf-8")


def write_doc(path: Path, body: str, *, title: str, type: str, source_status: str,
              confidence: str, tags: list[str] | None = None, sources: list[str] | None = None,
              related: list[str] | None = None, updated: str | None = None,
              owner: str | None = None) -> None:
    """Writes one wiki doc: frontmatter header + body + 관련 문서 links."""
    text = body.strip()
    if related:
        links = "\n".join(f"- [[{r}]]" for r in related)
        text += f"\n\n## 관련 문서\n{links}"
    header = render_frontmatter(
        title=title, type=type, created=updated, updated=updated, owner=owner,
        tags=tags or [], sources=sources or [],
        source_status=source_status, confidence=confidence,
        # visible in Obsidian's Properties panel: editing this file by hand is
        # pointless, the next run_generate_all overwrites it.
        generated=True,
    )
    write(path, header + text)


# Slugs referenced from more than one generator, kept in one place so a rename
# cannot silently break half the link graph (wiki_lint would catch it, but this
# keeps the two sides honest at the source).
BIN_SPEC = "bin_definitions/bin_spec_v3"
GLOSSARY = "glossary"
BIN7_CASES = ["issue_reports/8D_bin7_probe_card_wear_1", "issue_reports/8D_bin7_probe_card_wear_2"]


def gen_bin_definitions() -> None:
    lines = [
        "# Bin 정의서 (HW/SW Bin Spec) v3",
        "",
        "> 문서버전: v3 · 최종 개정: 2026-06-15 · 담당: Test Engineering Team",
        "",
        "| Bin No | Bin Name | Type | Pass/Fail | 설명 |",
        "|---|---|---|---|---|",
    ]
    for b in BINS:
        lines.append(f"| {b.bin_no} | {b.bin_name} | {b.bin_type} | "
                      f"{'PASS' if b.is_pass else 'FAIL'} | {b.description} |")
    lines += [
        "",
        "## 세부 판정 기준",
        "",
    ]
    for b in BINS:
        lines.append(f"### Bin {b.bin_no} — {b.bin_name}")
        lines.append(f"- 유형: {b.bin_type} Bin")
        lines.append(f"- 판정: {'양품(Pass)' if b.is_pass else '불량(Fail)'}")
        lines.append(f"- 설명: {b.description}")
        if b.bin_no == 7:
            lines.append(
                "- 관찰 패턴: Wafer edge 영역(반경 상위 20%) + site 3/4 조합에서 급증하는 경우가 많음. "
                "Probe card 마모(edge pin 압력 저하) 또는 edge 공정 균일도 저하와 상관관계가 높은 것으로 "
                "관찰됨. 관련 사례는 [[issue_reports/8D_bin7_probe_card_wear_1]], "
                "[[issue_reports/8D_bin7_probe_card_wear_2]] 참고."
            )
        lines.append("")
    write_doc(
        WIKI_DIR / "bin_definitions" / "bin_spec_v3.md", "\n".join(lines),
        title="Bin 정의서 (HW/SW Bin Spec) v3", type="reference", source_status="official",
        confidence="high", updated="2026-06-15", owner="Test Engineering Team",
        tags=["bin", "spec", "판정기준"],
        related=[GLOSSARY, "test_item_ontology/VTH_P1", "test_item_ontology/CONT_RES"],
    )


def gen_test_program_spec() -> None:
    for tp in TEST_PROGRAMS:
        lines = [
            f"# Test Program Spec — {tp}",
            "",
            "> Parametric Test Item Limit 정의. 리비전이 다르면 limit이 달라질 수 있으므로 "
            "분석 시 반드시 Lot이 사용한 test_program 리비전을 확인할 것.",
            "",
            "| Test No | Test Name | Unit | Lo Limit | Hi Limit | Nominal |",
            "|---|---|---|---|---|---|",
        ]
        for t in TEST_ITEMS:
            lines.append(f"| {t.test_no} | {t.test_name} | {t.unit} | {t.lo_limit} | "
                         f"{t.hi_limit} | {t.mean} |")
        lines += [
            "",
            "## Parametric 해석 가이드",
            "- VTH_N1/VTH_P1: 문턱전압. Limit 이탈 시 공정(도핑/게이트 산화막) 이슈 우선 의심.",
            "- RING_OSC_FREQ / SPEED_BIN: Speed bin 실패는 공정 편차 또는 저전압 마진 이슈와 연관.",
            "- CONT_RES: 프로브 접촉저항. 급격한 상승은 probe card 팁 마모/오염을 시사.",
            "- LEAK_CURRENT: 누설전류 상한 초과는 게이트 산화막 결함 가능성.",
        ]
        write_doc(
            WIKI_DIR / "test_program_specs" / f"{tp}.md", "\n".join(lines),
            title=f"Test Program Spec — {tp}", type="reference", source_status="official",
            confidence="high", tags=["test-program", "limit", tp],
            related=[BIN_SPEC, "test_item_ontology/VTH_N1", "test_item_ontology/VTH_P1",
                      "test_item_ontology/CONT_RES", "test_item_ontology/LEAK_CURRENT"],
        )


def gen_equipment_manuals() -> None:
    for tester in TESTERS:
        content = f"""
# 장비 매뉴얼 — {tester} (Tester)

> 문서 유형: 장비 운영 매뉴얼 발췌 · 갱신: 수시

## 개요
{tester}는 Final/EDS 겸용 파라메트릭 테스터로, 4-site 병렬 테스트를 지원한다.
Probe card는 site 1~4에 대응하는 4개 니들 그룹으로 구성된다.

## Probe Card 유지보수 기준
- 표준 교체 주기: 100,000 touchdown 또는 3개월 중 먼저 도래하는 시점
- Cleaning 주기: 5,000 touchdown마다 자동 클리닝 스테이션 통과
- 마모 징후: CONT_RES(접촉저항) 평균값이 기준 대비 +30% 이상 상승 시 점검 대상
- 마모가 site 3/4에 편중되는 경우가 보고된 바 있음(정렬 압력 비대칭) — Bin7 급증과 함께
  나타나면 우선 점검 대상으로 분류

## 점검 절차
1. CONT_RES 추이 확인 (최근 5개 Lot)
2. Site별 Bin7 비율 비교 — 특정 site 편중 여부 확인
3. Wafer map에서 edge-ring 패턴 여부 확인
4. 편중 확인 시 probe card 교체 후 재측정(retest) Lot으로 효과 검증
""".strip()
        write_doc(
            WIKI_DIR / "equipment_manuals" / f"{tester}_manual.md", content,
            title=f"장비 매뉴얼 — {tester} (Tester)", type="runbook", source_status="official",
            confidence="high", tags=["probe-card", "유지보수", tester],
            related=[*BIN7_CASES, "test_item_ontology/CONT_RES",
                      "system_errors/E-2003_Site_Contact_Check_Failure"],
        )


# 테스터 소프트웨어/통신/계측 레벨 에러 — equipment_manuals(장비 유지보수 일반)와 달리
# "에러코드 -> 원인 -> 조치"형 트러블슈팅 문서. Bin/수율 원인분석(issue_reports)과도 구분됨.
SYSTEM_ERRORS = [
    {
        "code": "E-1001", "title": "GPIB Communication Timeout", "severity": "Medium",
        "description": "테스터-컨트롤러 간 GPIB 통신이 응답 시간(기본 5s) 내 완료되지 않음.",
        "causes": ["GPIB 케이블 접촉 불량 또는 노후화", "버스 주소 충돌(동일 address 중복 할당)",
                    "컨트롤러 측 드라이버/펌웨어 버전 불일치"],
        "actions": ["GPIB 케이블 재체결 후 재시도", "장비별 GPIB address 유일성 확인",
                     "컨트롤러 드라이버를 테스터 펌웨어 호환 버전으로 업데이트",
                     "반복 발생 시 케이블 교체"],
        "related": ["equipment_manuals/TESTER-01_manual", GLOSSARY],
    },
    {
        "code": "E-2003", "title": "Site Contact Check Failure", "severity": "High",
        "description": "테스트 시작 전 pre-test contact check에서 특정 site의 접촉 불량이 감지됨.",
        "causes": ["Probe card 니들 마모/오염", "Wafer chuck 정렬(Z-height) 이탈",
                    "해당 site의 프로브 니들 파손"],
        "actions": ["Probe card cleaning 스테이션 통과 후 재시도", "Chuck 정렬(Z-height) 재보정",
                     "동일 site에서 반복 발생 시 probe card 점검/교체 "
                     "([[equipment_manuals/TESTER-01_manual|장비 매뉴얼]]의 Probe Card 유지보수 절차 참고)"],
        "related": ["equipment_manuals/TESTER-01_manual", "test_item_ontology/CONT_RES", BIN7_CASES[0]],
    },
    {
        "code": "E-3050", "title": "Calibration Data Checksum Error", "severity": "High",
        "description": "저장된 calibration 데이터의 checksum이 일치하지 않아 측정 정확도를 보장할 수 없음.",
        "causes": ["Calibration 파일 저장 중 비정상 종료(정전 등)", "Calibration 유효기간 만료",
                    "저장 매체(디스크) 손상"],
        "actions": ["즉시 재calibration 수행 (해당 파일 사용 중단)", "Calibration 주기를 분기 1회로 준수",
                     "반복 발생 시 저장 매체 점검"],
        "related": ["equipment_manuals/TESTER-01_manual", GLOSSARY],
    },
    {
        "code": "E-4021", "title": "Handler-Tester Handshake Timeout", "severity": "Medium",
        "description": "Handler(자동 이송장치)와 테스터 간 다음 die 준비 핸드셰이크 신호가 타임아웃됨.",
        "causes": ["Handler 진공 픽업 실패로 die 이송 지연", "Handler-Tester 간 인터페이스 케이블 불량",
                    "Handler 소프트웨어 큐 지연"],
        "actions": ["Handler 진공 압력/픽업 상태 점검", "인터페이스 케이블 재체결",
                     "Handler 재기동 후 재시도"],
        "related": ["equipment_manuals/TESTER-01_manual", GLOSSARY],
    },
    {
        "code": "E-5010", "title": "Temperature Chamber Out of Range", "severity": "Medium",
        "description": "테스트 챔버 온도가 설정 범위(예: 25±3°C)를 벗어남 — 저온/고온 파라메트릭 결과 신뢰도 저하.",
        "causes": ["챔버 냉각/가열 시스템 이상", "챔버 도어 밀폐 불량", "주변 환경(외기) 온도 급변"],
        "actions": ["챔버 도어 밀폐 상태 확인", "냉각/가열 유닛 점검 요청",
                     "온도 안정화(soak time) 후 재시도, 범위 밖 상태로 측정된 die는 재측정 필요"],
        "related": ["equipment_manuals/TESTER-01_manual", "test_item_ontology/VTH_N1"],
    },
    {
        "code": "E-6002", "title": "Load Board Self-Test Failure", "severity": "High",
        "description": "테스터 기동 시 Load Board(DUT 인터페이스 보드) 자가진단에서 채널 이상 감지.",
        "causes": ["Load Board 릴레이 노후화", "커넥터 산화/접촉 불량", "정전기(ESD) 손상"],
        "actions": ["Load Board 커넥터 클리닝", "이상 채널 릴레이 교체",
                     "ESD 손상 의심 시 Load Board 전수 점검 후 교체"],
        "related": ["equipment_manuals/TESTER-01_manual", "test_item_ontology/CONT_RES"],
    },
    {
        "code": "E-7015", "title": "DUT Power Supply Overcurrent Trip", "severity": "High",
        "description": "DUT(피시험 die) 전원 공급 중 설정 전류 한계를 초과해 보호 회로가 트립됨.",
        "causes": ["Die 자체의 단락성 결함(short)", "Probe 니들 간 브릿징(인접 핀 단락)",
                    "전원 설정값 오류"],
        "actions": ["해당 die는 즉시 fail 처리(Open/Short Bin) 후 다음 die로 진행",
                     "동일 site에서 반복 트립 시 probe card 브릿징 여부 점검",
                     "전원 설정값을 test program spec과 대조 확인"],
        "related": [BIN_SPEC, "test_item_ontology/LEAK_CURRENT", "test_item_ontology/IDDQ"],
    },
]


def gen_system_errors() -> None:
    for e in SYSTEM_ERRORS:
        causes = "\n".join(f"- {c}" for c in e["causes"])
        actions = "\n".join(f"{i}. {a}" for i, a in enumerate(e["actions"], start=1))
        content = f"""
# 테스트 전산 에러 — {e['code']} {e['title']}

> 문서 유형: 시스템 에러 코드 트러블슈팅 · 심각도: {e['severity']}

## 설명
{e['description']}

## 발생 원인
{causes}

## 조치 방법
{actions}
""".strip()
        write_doc(
            WIKI_DIR / "system_errors" / f"{e['code']}_{e['title'].replace(' ', '_')}.md", content,
            title=f"테스트 전산 에러 — {e['code']} {e['title']}", type="runbook",
            source_status="official", confidence="high",
            tags=["error-code", e["code"], f"severity-{e['severity'].lower()}"],
            related=e["related"],
        )


def gen_issue_reports() -> None:
    # Two past 8D cases matching the design doc's scenario 9 knowledge-search hit
    for i, (lot, tester) in enumerate([("LOT-7Q88", "TESTER-02"), ("LOT-6R14", "TESTER-03")], start=1):
        content = f"""
# 8D 불량분석 리포트 — {lot} Bin7 Edge Fail 급증

> 문서 유형: 8D Report · 이슈 종결일: 2026-0{i+3}-1{i}

## D1. 팀 구성
Test Engineering, Equipment Engineering, Process Engineering 공동 조사

## D2. 문제 정의
{lot} 수율이 전주 대비 15%p 하락. Bin Pareto 분석 결과 Bin7(Param High Edge)이
전체 Fail의 58~65% 차지. Wafer map 상 edge 영역에 ring 형태로 밀집, site 3/4에
편중된 패턴 확인.

## D3. 임시 조치
해당 Lot의 site 3/4 재측정(retest) 진행, 일부 die 구제.

## D4. 근본 원인 분석
{tester} probe card의 site 3/4 니들 그룹에서 마모(touchdown 118,000회, 표준 교체
기준 100,000회 초과) 확인. CONT_RES 평균값이 기준 대비 +42% 상승. 마모로 인한
접촉 압력 저하가 edge 영역 die에서 VTH_P1 측정치 불안정 → Bin7(Param High) 오검출로
이어진 것으로 판단.

## D5. 근본 원인 제거 조치
probe card 교체 (교체 주기 기준을 touchdown 100,000 → 90,000회로 하향 조정 검토).

## D6. 효과 검증
교체 후 재가동 Lot에서 Bin7 비율 6.8%로 정상 범위 복귀, 수율 94.2%로 회복.

## D7. 재발 방지
- CONT_RES 실시간 모니터링 알람 추가 (기준 대비 +30% 시 경고)
- Probe card 교체 주기 재검토 (분기별)

## D8. 팀 및 성과 인정
Test Engineering 팀 종결 승인.
""".strip()
        write_doc(
            WIKI_DIR / "issue_reports" / f"8D_bin7_probe_card_wear_{i}.md", content,
            title=f"8D 불량분석 리포트 — {lot} Bin7 Edge Fail 급증", type="case",
            # D6에서 교체 후 수율 회복까지 확인된 종결 사례 — 현장 검증됨
            source_status="verified-operation", confidence="high",
            updated=f"2026-0{i+3}-1{i}", owner="Test Engineering",
            tags=["bin7", "probe-card", "edge-fail", lot, tester],
            related=[BIN_SPEC, f"equipment_manuals/{tester}_manual",
                      "test_item_ontology/CONT_RES", "test_item_ontology/VTH_P1"],
        )

    # a non probe-card issue report for retrieval diversity
    content = """
# 8D 불량분석 리포트 — LOT-5K02 Bin6 Param Low 급증

> 문서 유형: 8D Report · 이슈 종결일: 2026-05-02

## D2. 문제 정의
LOT-5K02에서 Bin6(Param Low, VTH_N1 하한 이탈) 비율이 평소 대비 3배 증가.

## D4. 근본 원인 분석
전공정 도핑 균일도 편차로 확인. 특정 wafer 배치(furnace run)에서 발생.

## D5. 조치
해당 furnace run 웨이퍼 전수 재검사, 공정 파라미터 조정.

## D6. 효과 검증
후속 Lot에서 Bin6 비율 정상 복귀.
""".strip()
    write_doc(
        WIKI_DIR / "issue_reports" / "8D_bin6_param_low_process.md", content,
        title="8D 불량분석 리포트 — LOT-5K02 Bin6 Param Low 급증", type="case",
        # D2/D4/D5/D6만 기록된 부분 리포트 — 원인 규명은 되었으나 재발방지(D7)
        # 검증이 없어 bin7 사례보다 한 단계 낮게 표시한다.
        source_status="verified-operation", confidence="medium",
        updated="2026-05-02", owner="Process Engineering",
        tags=["bin6", "param-low", "도핑", "LOT-5K02"],
        related=[BIN_SPEC, "test_item_ontology/VTH_N1"],
    )


def gen_test_item_ontology() -> None:
    """Per-test-item ontology doc: 대분류/중분류, definition/mechanism, and
    the fail modes (Bins) it screens for — the wiki half of the ontology
    (the structured half lives in the `test_item` table, see
    fab_data_generator.py). Both sides are generated from the same
    TestItemDef in catalog.py so they can't drift apart."""
    for t in TEST_ITEMS:
        related = TEST_ITEM_RELATED_BINS.get(t.test_name, [])
        if related:
            related_lines = "\n".join(
                f"- Bin {b} ({BIN_BY_NO[b].bin_name}): {BIN_BY_NO[b].description}" for b in related
            )
        else:
            related_lines = "- 특정 Bin에 직접 매핑되지 않음 (일반 기능/파라메트릭 판정에 보조적으로 사용)"

        content = f"""
# Test Item Ontology — {t.test_name} (test_no {t.test_no})

> 대분류: {t.category_major} · 중분류: {t.category_minor}

## Definition
{t.definition}

## Mechanism
{t.mechanism}

## Limit
{t.lo_limit} ~ {t.hi_limit} {t.unit} (nominal {t.mean})

## Screens For (연관 Fail Mode)
{related_lines}
""".strip()
        write_doc(
            WIKI_DIR / "test_item_ontology" / f"{t.test_name}.md", content,
            title=f"Test Item Ontology — {t.test_name} (test_no {t.test_no})", type="reference",
            source_status="official", confidence="high",
            tags=[t.test_name, t.category_major, t.category_minor],
            related=[BIN_SPEC, f"test_program_specs/{TEST_PROGRAMS[0]}", GLOSSARY],
        )


def gen_glossary() -> None:
    content = """
# 공정/제품 용어집

| 용어 | 설명 |
|---|---|
| EDS | Electrical Die Sorting. Wafer 상태에서 수행하는 전기적 테스트 |
| CP | Chip Probing. EDS와 유사하게 wafer 단계에서 수행하는 테스트 (동의어로 사용) |
| Final Test | 패키징 이후 완제품 단계 테스트 |
| STDF | Standard Test Data Format. 테스터가 생성하는 표준 테스트 결과 파일 포맷 |
| ATDF | STDF의 ASCII 버전 |
| PRR | Part Result Record. STDF 내 die 단위 결과 레코드 |
| PTR | Parametric Test Record. STDF 내 파라메트릭 측정값 레코드 |
| HBR / SBR | Hardware/Software Bin Record. Bin 집계 레코드 |
| Hard Bin | 테스터가 물리적으로 분류하는 최종 Bin |
| Soft Bin | 소프트웨어적으로 세분화된 Bin (Hard Bin보다 세밀할 수 있음) |
| Site | 병렬 테스트 시 동시에 측정되는 probe 채널 그룹 |
| Yield | 총 die 중 Pass die 비율 |
| Cpk | 공정능력지수. Limit 대비 측정값 분포의 여유도 |
| Edge Die | Wafer 가장자리에 위치한 die. 공정 균일도/probe 접촉 이슈에 취약 |
| Probe Card | Wafer 표면과 전기적으로 접촉하는 테스트 지그 |
| Touchdown | Probe card가 wafer에 접촉한 횟수. 마모도 지표로 사용 |
""".strip()
    write_doc(
        WIKI_DIR / "glossary.md", content,
        title="공정/제품 용어집", type="reference", source_status="official", confidence="high",
        tags=["용어", "glossary"],
        related=[BIN_SPEC, "test_item_ontology/CONT_RES", "equipment_manuals/TESTER-01_manual"],
    )


def main() -> None:
    gen_bin_definitions()
    gen_test_program_spec()
    gen_equipment_manuals()
    gen_system_errors()
    gen_issue_reports()
    gen_test_item_ontology()
    gen_glossary()
    print(f"Knowledge wiki markdown written under {WIKI_DIR}")

    from backend.app.wiki.lint import format_report, lint_wiki
    from backend.app.wiki.repository import load_wiki, write_index

    wiki = load_wiki(WIKI_DIR)
    print(f"Wrote {write_index(wiki)}")
    print(format_report(lint_wiki(wiki)))


if __name__ == "__main__":
    main()
