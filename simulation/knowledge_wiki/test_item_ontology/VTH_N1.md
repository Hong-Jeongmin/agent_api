---
title: Test Item Ontology — VTH_N1 (test_no 1000)
type: reference
tags:
- VTH_N1
- Parametric-DC
- Threshold Voltage
source_status: official
confidence: high
generated: true
---
# Test Item Ontology — VTH_N1 (test_no 1000)

> 대분류: Parametric-DC · 중분류: Threshold Voltage

## Definition
NMOS 트랜지스터의 문턱전압(Vth) 측정

## Mechanism
게이트-소스 전압을 스윕하며 드레인 전류가 기준값에 도달하는 지점을 문턱전압으로 정의. 도핑 농도, 게이트 산화막 두께, 채널 길이 변동에 민감.

## Limit
0.35 ~ 0.55 V (nominal 0.45)

## Screens For (연관 Fail Mode)
- Bin 6 (Param Low (Vth Low)): 문턱전압(Vth)이 규격 하한 미만 — 공정 편차 의심.

## 관련 문서
- [[bin_definitions/bin_spec_v3]]
- [[test_program_specs/TP_A1_REV2.6]]
- [[glossary]]
