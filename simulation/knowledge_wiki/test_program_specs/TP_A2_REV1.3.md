---
title: Test Program Spec — TP_A2_REV1.3
type: reference
tags:
- test-program
- limit
- TP_A2_REV1.3
source_status: official
confidence: high
generated: true
---
# Test Program Spec — TP_A2_REV1.3

> Parametric Test Item Limit 정의. 리비전이 다르면 limit이 달라질 수 있으므로 분석 시 반드시 Lot이 사용한 test_program 리비전을 확인할 것.

| Test No | Test Name | Unit | Lo Limit | Hi Limit | Nominal |
|---|---|---|---|---|---|
| 1000 | VTH_N1 | V | 0.35 | 0.55 | 0.45 |
| 1001 | VTH_P1 | V | -0.55 | -0.35 | -0.45 |
| 1002 | IDSAT_N1 | uA | 400 | 600 | 500 |
| 1003 | IDSAT_P1 | uA | 380 | 580 | 480 |
| 1004 | IOFF_N1 | nA | 0 | 50 | 15 |
| 1005 | IOFF_P1 | nA | 0 | 50 | 14 |
| 1006 | RING_OSC_FREQ | MHz | 800 | 1200 | 1000 |
| 1007 | IDDQ | uA | 0 | 100 | 30 |
| 1008 | VOL | V | 0 | 0.4 | 0.2 |
| 1009 | VOH | V | 2.6 | 3.3 | 3.0 |
| 1010 | TPD_RISE | ns | 0.5 | 2.5 | 1.4 |
| 1011 | TPD_FALL | ns | 0.5 | 2.5 | 1.3 |
| 1012 | LEAK_CURRENT | nA | 0 | 80 | 20 |
| 1013 | CONT_RES | ohm | 0 | 5 | 1.5 |
| 1014 | SPEED_BIN | MHz | 900 | 1400 | 1150 |

## Parametric 해석 가이드
- VTH_N1/VTH_P1: 문턱전압. Limit 이탈 시 공정(도핑/게이트 산화막) 이슈 우선 의심.
- RING_OSC_FREQ / SPEED_BIN: Speed bin 실패는 공정 편차 또는 저전압 마진 이슈와 연관.
- CONT_RES: 프로브 접촉저항. 급격한 상승은 probe card 팁 마모/오염을 시사.
- LEAK_CURRENT: 누설전류 상한 초과는 게이트 산화막 결함 가능성.

## 관련 문서
- [[bin_definitions/bin_spec_v3]]
- [[test_item_ontology/VTH_N1]]
- [[test_item_ontology/VTH_P1]]
- [[test_item_ontology/CONT_RES]]
- [[test_item_ontology/LEAK_CURRENT]]
