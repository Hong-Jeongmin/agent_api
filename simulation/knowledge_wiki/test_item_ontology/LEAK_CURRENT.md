---
title: Test Item Ontology — LEAK_CURRENT (test_no 1012)
type: reference
tags:
- LEAK_CURRENT
- Parametric-DC
- Leakage
source_status: official
confidence: high
generated: true
---
# Test Item Ontology — LEAK_CURRENT (test_no 1012)

> 대분류: Parametric-DC · 중분류: Leakage

## Definition
전체 회로 누설전류 측정

## Mechanism
게이트 산화막 결함(핀홀 등)으로 인한 비정상 누설을 검출. 상한 초과 시 게이트 산화막 무결성 이슈 의심.

## Limit
0 ~ 80 nA (nominal 20)

## Screens For (연관 Fail Mode)
- Bin 3 (Leakage Fail): 누설전류(Leakage Current)가 규격 상한을 초과.

## 관련 문서
- [[bin_definitions/bin_spec_v3]]
- [[test_program_specs/TP_A1_REV2.6]]
- [[glossary]]
