---
title: Test Item Ontology — RING_OSC_FREQ (test_no 1006)
type: reference
tags:
- RING_OSC_FREQ
- Parametric-AC
- Speed / Ring Oscillator
source_status: official
confidence: high
generated: true
---
# Test Item Ontology — RING_OSC_FREQ (test_no 1006)

> 대분류: Parametric-AC · 중분류: Speed / Ring Oscillator

## Definition
링 오실레이터 발진 주파수 측정

## Mechanism
인버터 체인의 지연시간 합으로 결정되는 발진 주파수. 공정 편차(트랜지스터 속도) 및 전원전압 마진을 종합적으로 반영하는 speed proxy 지표.

## Limit
800 ~ 1200 MHz (nominal 1000)

## Screens For (연관 Fail Mode)
- Bin 8 (Speed Bin Fail): Ring Oscillator 주파수가 목표 speed bin 규격 미달.

## 관련 문서
- [[bin_definitions/bin_spec_v3]]
- [[test_program_specs/TP_A1_REV2.6]]
- [[glossary]]
