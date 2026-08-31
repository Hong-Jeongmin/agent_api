---
title: 8D 불량분석 리포트 — LOT-6R14 Bin7 Edge Fail 급증
type: case
created: '2026-05-12'
updated: '2026-05-12'
owner: Test Engineering
tags:
- bin7
- probe-card
- edge-fail
- LOT-6R14
- TESTER-03
source_status: verified-operation
confidence: high
generated: true
---
# 8D 불량분석 리포트 — LOT-6R14 Bin7 Edge Fail 급증

> 문서 유형: 8D Report · 이슈 종결일: 2026-05-12

## D1. 팀 구성
Test Engineering, Equipment Engineering, Process Engineering 공동 조사

## D2. 문제 정의
LOT-6R14 수율이 전주 대비 15%p 하락. Bin Pareto 분석 결과 Bin7(Param High Edge)이
전체 Fail의 58~65% 차지. Wafer map 상 edge 영역에 ring 형태로 밀집, site 3/4에
편중된 패턴 확인.

## D3. 임시 조치
해당 Lot의 site 3/4 재측정(retest) 진행, 일부 die 구제.

## D4. 근본 원인 분석
TESTER-03 probe card의 site 3/4 니들 그룹에서 마모(touchdown 118,000회, 표준 교체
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

## 관련 문서
- [[bin_definitions/bin_spec_v3]]
- [[equipment_manuals/TESTER-03_manual]]
- [[test_item_ontology/CONT_RES]]
- [[test_item_ontology/VTH_P1]]
