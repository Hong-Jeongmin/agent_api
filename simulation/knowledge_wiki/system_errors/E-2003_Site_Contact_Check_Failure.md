---
title: 테스트 전산 에러 — E-2003 Site Contact Check Failure
type: runbook
tags:
- error-code
- E-2003
- severity-high
source_status: official
confidence: high
generated: true
---
# 테스트 전산 에러 — E-2003 Site Contact Check Failure

> 문서 유형: 시스템 에러 코드 트러블슈팅 · 심각도: High

## 설명
테스트 시작 전 pre-test contact check에서 특정 site의 접촉 불량이 감지됨.

## 발생 원인
- Probe card 니들 마모/오염
- Wafer chuck 정렬(Z-height) 이탈
- 해당 site의 프로브 니들 파손

## 조치 방법
1. Probe card cleaning 스테이션 통과 후 재시도
2. Chuck 정렬(Z-height) 재보정
3. 동일 site에서 반복 발생 시 probe card 점검/교체 ([[equipment_manuals/TESTER-01_manual|장비 매뉴얼]]의 Probe Card 유지보수 절차 참고)

## 관련 문서
- [[equipment_manuals/TESTER-01_manual]]
- [[test_item_ontology/CONT_RES]]
- [[issue_reports/8D_bin7_probe_card_wear_1]]
