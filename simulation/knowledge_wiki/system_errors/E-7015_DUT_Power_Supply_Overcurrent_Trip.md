---
title: 테스트 전산 에러 — E-7015 DUT Power Supply Overcurrent Trip
type: runbook
tags:
- error-code
- E-7015
- severity-high
source_status: official
confidence: high
generated: true
---
# 테스트 전산 에러 — E-7015 DUT Power Supply Overcurrent Trip

> 문서 유형: 시스템 에러 코드 트러블슈팅 · 심각도: High

## 설명
DUT(피시험 die) 전원 공급 중 설정 전류 한계를 초과해 보호 회로가 트립됨.

## 발생 원인
- Die 자체의 단락성 결함(short)
- Probe 니들 간 브릿징(인접 핀 단락)
- 전원 설정값 오류

## 조치 방법
1. 해당 die는 즉시 fail 처리(Open/Short Bin) 후 다음 die로 진행
2. 동일 site에서 반복 트립 시 probe card 브릿징 여부 점검
3. 전원 설정값을 test program spec과 대조 확인

## 관련 문서
- [[bin_definitions/bin_spec_v3]]
- [[test_item_ontology/LEAK_CURRENT]]
- [[test_item_ontology/IDDQ]]
