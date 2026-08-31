---
title: 테스트 전산 에러 — E-6002 Load Board Self-Test Failure
type: runbook
tags:
- error-code
- E-6002
- severity-high
source_status: official
confidence: high
generated: true
---
# 테스트 전산 에러 — E-6002 Load Board Self-Test Failure

> 문서 유형: 시스템 에러 코드 트러블슈팅 · 심각도: High

## 설명
테스터 기동 시 Load Board(DUT 인터페이스 보드) 자가진단에서 채널 이상 감지.

## 발생 원인
- Load Board 릴레이 노후화
- 커넥터 산화/접촉 불량
- 정전기(ESD) 손상

## 조치 방법
1. Load Board 커넥터 클리닝
2. 이상 채널 릴레이 교체
3. ESD 손상 의심 시 Load Board 전수 점검 후 교체

## 관련 문서
- [[equipment_manuals/TESTER-01_manual]]
- [[test_item_ontology/CONT_RES]]
