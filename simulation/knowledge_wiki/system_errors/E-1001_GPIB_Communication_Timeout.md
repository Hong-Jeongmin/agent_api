---
title: 테스트 전산 에러 — E-1001 GPIB Communication Timeout
type: runbook
tags:
- error-code
- E-1001
- severity-medium
source_status: official
confidence: high
generated: true
---
# 테스트 전산 에러 — E-1001 GPIB Communication Timeout

> 문서 유형: 시스템 에러 코드 트러블슈팅 · 심각도: Medium

## 설명
테스터-컨트롤러 간 GPIB 통신이 응답 시간(기본 5s) 내 완료되지 않음.

## 발생 원인
- GPIB 케이블 접촉 불량 또는 노후화
- 버스 주소 충돌(동일 address 중복 할당)
- 컨트롤러 측 드라이버/펌웨어 버전 불일치

## 조치 방법
1. GPIB 케이블 재체결 후 재시도
2. 장비별 GPIB address 유일성 확인
3. 컨트롤러 드라이버를 테스터 펌웨어 호환 버전으로 업데이트
4. 반복 발생 시 케이블 교체

## 관련 문서
- [[equipment_manuals/TESTER-01_manual]]
- [[glossary]]
