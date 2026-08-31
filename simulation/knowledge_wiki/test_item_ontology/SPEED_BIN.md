---
title: Test Item Ontology — SPEED_BIN (test_no 1014)
type: reference
tags:
- SPEED_BIN
- Parametric-AC
- Speed Binning
source_status: official
confidence: high
generated: true
---
# Test Item Ontology — SPEED_BIN (test_no 1014)

> 대분류: Parametric-AC · 중분류: Speed Binning

## Definition
최종 Speed bin 분류용 주파수 측정

## Mechanism
제품의 최대 동작 주파수를 측정해 speed grade를 결정. 공정 편차나 저전압 마진 부족 시 목표 speed bin 미달.

## Limit
900 ~ 1400 MHz (nominal 1150)

## Screens For (연관 Fail Mode)
- Bin 5 (Func Fail): 기능 테스트(Functional Pattern) 실패.

## 관련 문서
- [[bin_definitions/bin_spec_v3]]
- [[test_program_specs/TP_A1_REV2.6]]
- [[glossary]]
