---
title: Test Item Ontology — VTH_P1 (test_no 1001)
type: reference
tags:
- VTH_P1
- Parametric-DC
- Threshold Voltage
source_status: official
confidence: high
generated: true
---
# Test Item Ontology — VTH_P1 (test_no 1001)

> 대분류: Parametric-DC · 중분류: Threshold Voltage

## Definition
PMOS 트랜지스터의 문턱전압(Vth) 측정

## Mechanism
NMOS와 동일한 원리이나 PMOS 극성 반영. Wafer edge 영역에서 probe card 접촉압력 저하 시 측정값이 불안정해지는 경향이 있음(edge-ring 패턴과 연관).

## Limit
-0.55 ~ -0.35 V (nominal -0.45)

## Screens For (연관 Fail Mode)
- Bin 7 (Param High Edge (Vth High / Edge-Ring)): 문턱전압(Vth)이 규격 상한 초과. 웨이퍼 edge 영역 및 특정 site에 집중되는 경우 probe card 마모 또는 edge 공정 균일도 이슈로 판단.

## 관련 문서
- [[bin_definitions/bin_spec_v3]]
- [[test_program_specs/TP_A1_REV2.6]]
- [[glossary]]
