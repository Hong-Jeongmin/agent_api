---
title: Test Item Ontology — CONT_RES (test_no 1013)
type: reference
tags:
- CONT_RES
- Parametric-DC
- Contact / Continuity
source_status: official
confidence: high
generated: true
---
# Test Item Ontology — CONT_RES (test_no 1013)

> 대분류: Parametric-DC · 중분류: Contact / Continuity

## Definition
프로브 접촉저항 측정

## Mechanism
Probe card 니들과 die 패드 간 접촉저항. Probe card 마모/오염/정렬 불량 시 급격히 상승 — 장비성(equipment-driven) 이슈의 대표 지표.

## Limit
0 ~ 5 ohm (nominal 1.5)

## Screens For (연관 Fail Mode)
- Bin 2 (Open/Short): 프로브 접촉 불량 또는 핀 간 단락으로 인한 연속성 실패.
- Bin 4 (Continuity Fail): 핀 연속성(Continuity) 저항값 이상.

## 관련 문서
- [[bin_definitions/bin_spec_v3]]
- [[test_program_specs/TP_A1_REV2.6]]
- [[glossary]]
