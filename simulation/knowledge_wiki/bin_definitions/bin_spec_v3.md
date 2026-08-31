---
title: Bin 정의서 (HW/SW Bin Spec) v3
type: reference
created: '2026-06-15'
updated: '2026-06-15'
owner: Test Engineering Team
tags:
- bin
- spec
- 판정기준
source_status: official
confidence: high
generated: true
---
# Bin 정의서 (HW/SW Bin Spec) v3

> 문서버전: v3 · 최종 개정: 2026-06-15 · 담당: Test Engineering Team

| Bin No | Bin Name | Type | Pass/Fail | 설명 |
|---|---|---|---|---|
| 1 | PASS | SW | PASS | 정상 Pass die. HW/SW 모두 양품 판정. |
| 2 | Open/Short | HW | FAIL | 프로브 접촉 불량 또는 핀 간 단락으로 인한 연속성 실패. |
| 3 | Leakage Fail | HW | FAIL | 누설전류(Leakage Current)가 규격 상한을 초과. |
| 4 | Continuity Fail | HW | FAIL | 핀 연속성(Continuity) 저항값 이상. |
| 5 | Func Fail | HW | FAIL | 기능 테스트(Functional Pattern) 실패. |
| 6 | Param Low (Vth Low) | SW | FAIL | 문턱전압(Vth)이 규격 하한 미만 — 공정 편차 의심. |
| 7 | Param High Edge (Vth High / Edge-Ring) | SW | FAIL | 문턱전압(Vth)이 규격 상한 초과. 웨이퍼 edge 영역 및 특정 site에 집중되는 경우 probe card 마모 또는 edge 공정 균일도 이슈로 판단. |
| 8 | Speed Bin Fail | SW | FAIL | Ring Oscillator 주파수가 목표 speed bin 규격 미달. |
| 9 | Retest/Unknown | HW | FAIL | 재측정 필요 / 원인 미분류. |

## 세부 판정 기준

### Bin 1 — PASS
- 유형: SW Bin
- 판정: 양품(Pass)
- 설명: 정상 Pass die. HW/SW 모두 양품 판정.

### Bin 2 — Open/Short
- 유형: HW Bin
- 판정: 불량(Fail)
- 설명: 프로브 접촉 불량 또는 핀 간 단락으로 인한 연속성 실패.

### Bin 3 — Leakage Fail
- 유형: HW Bin
- 판정: 불량(Fail)
- 설명: 누설전류(Leakage Current)가 규격 상한을 초과.

### Bin 4 — Continuity Fail
- 유형: HW Bin
- 판정: 불량(Fail)
- 설명: 핀 연속성(Continuity) 저항값 이상.

### Bin 5 — Func Fail
- 유형: HW Bin
- 판정: 불량(Fail)
- 설명: 기능 테스트(Functional Pattern) 실패.

### Bin 6 — Param Low (Vth Low)
- 유형: SW Bin
- 판정: 불량(Fail)
- 설명: 문턱전압(Vth)이 규격 하한 미만 — 공정 편차 의심.

### Bin 7 — Param High Edge (Vth High / Edge-Ring)
- 유형: SW Bin
- 판정: 불량(Fail)
- 설명: 문턱전압(Vth)이 규격 상한 초과. 웨이퍼 edge 영역 및 특정 site에 집중되는 경우 probe card 마모 또는 edge 공정 균일도 이슈로 판단.
- 관찰 패턴: Wafer edge 영역(반경 상위 20%) + site 3/4 조합에서 급증하는 경우가 많음. Probe card 마모(edge pin 압력 저하) 또는 edge 공정 균일도 저하와 상관관계가 높은 것으로 관찰됨. 관련 사례는 [[issue_reports/8D_bin7_probe_card_wear_1]], [[issue_reports/8D_bin7_probe_card_wear_2]] 참고.

### Bin 8 — Speed Bin Fail
- 유형: SW Bin
- 판정: 불량(Fail)
- 설명: Ring Oscillator 주파수가 목표 speed bin 규격 미달.

### Bin 9 — Retest/Unknown
- 유형: HW Bin
- 판정: 불량(Fail)
- 설명: 재측정 필요 / 원인 미분류.

## 관련 문서
- [[glossary]]
- [[test_item_ontology/VTH_P1]]
- [[test_item_ontology/CONT_RES]]
