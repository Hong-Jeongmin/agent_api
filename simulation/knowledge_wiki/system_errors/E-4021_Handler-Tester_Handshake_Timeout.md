---
title: 테스트 전산 에러 — E-4021 Handler-Tester Handshake Timeout
type: runbook
tags:
- error-code
- E-4021
- severity-medium
source_status: official
confidence: high
generated: true
---
# 테스트 전산 에러 — E-4021 Handler-Tester Handshake Timeout

> 문서 유형: 시스템 에러 코드 트러블슈팅 · 심각도: Medium

## 설명
Handler(자동 이송장치)와 테스터 간 다음 die 준비 핸드셰이크 신호가 타임아웃됨.

## 발생 원인
- Handler 진공 픽업 실패로 die 이송 지연
- Handler-Tester 간 인터페이스 케이블 불량
- Handler 소프트웨어 큐 지연

## 조치 방법
1. Handler 진공 압력/픽업 상태 점검
2. 인터페이스 케이블 재체결
3. Handler 재기동 후 재시도

## 관련 문서
- [[equipment_manuals/TESTER-01_manual]]
- [[glossary]]
