---
title: 테스트 전산 에러 — E-3050 Calibration Data Checksum Error
type: runbook
tags:
- error-code
- E-3050
- severity-high
source_status: official
confidence: high
generated: true
---
# 테스트 전산 에러 — E-3050 Calibration Data Checksum Error

> 문서 유형: 시스템 에러 코드 트러블슈팅 · 심각도: High

## 설명
저장된 calibration 데이터의 checksum이 일치하지 않아 측정 정확도를 보장할 수 없음.

## 발생 원인
- Calibration 파일 저장 중 비정상 종료(정전 등)
- Calibration 유효기간 만료
- 저장 매체(디스크) 손상

## 조치 방법
1. 즉시 재calibration 수행 (해당 파일 사용 중단)
2. Calibration 주기를 분기 1회로 준수
3. 반복 발생 시 저장 매체 점검

## 관련 문서
- [[equipment_manuals/TESTER-01_manual]]
- [[glossary]]
