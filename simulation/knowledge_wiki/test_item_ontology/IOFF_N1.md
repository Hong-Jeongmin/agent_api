---
title: Test Item Ontology — IOFF_N1 (test_no 1004)
type: reference
tags:
- IOFF_N1
- Parametric-DC
- Leakage/Off Current
source_status: official
confidence: high
generated: true
---
# Test Item Ontology — IOFF_N1 (test_no 1004)

> 대분류: Parametric-DC · 중분류: Leakage/Off Current

## Definition
NMOS 트랜지스터의 Off 상태 누설전류 측정

## Mechanism
게이트 전압 0V(Off 상태)에서의 드레인 누설전류. 게이트 산화막 결함이나 단채널 효과 시 증가.

## Limit
0 ~ 50 nA (nominal 15)

## Screens For (연관 Fail Mode)
- 특정 Bin에 직접 매핑되지 않음 (일반 기능/파라메트릭 판정에 보조적으로 사용)

## 관련 문서
- [[bin_definitions/bin_spec_v3]]
- [[test_program_specs/TP_A1_REV2.6]]
- [[glossary]]
