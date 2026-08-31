---
title: 장비 매뉴얼 — TESTER-01 (Tester)
type: runbook
tags:
- probe-card
- 유지보수
- TESTER-01
source_status: official
confidence: high
generated: true
---
# 장비 매뉴얼 — TESTER-01 (Tester)

> 문서 유형: 장비 운영 매뉴얼 발췌 · 갱신: 수시

## 개요
TESTER-01는 Final/EDS 겸용 파라메트릭 테스터로, 4-site 병렬 테스트를 지원한다.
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

## 관련 문서
- [[issue_reports/8D_bin7_probe_card_wear_1]]
- [[issue_reports/8D_bin7_probe_card_wear_2]]
- [[test_item_ontology/CONT_RES]]
- [[system_errors/E-2003_Site_Contact_Check_Failure]]
