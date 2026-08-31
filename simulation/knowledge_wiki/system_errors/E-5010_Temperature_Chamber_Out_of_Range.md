---
title: 테스트 전산 에러 — E-5010 Temperature Chamber Out of Range
type: runbook
tags:
- error-code
- E-5010
- severity-medium
source_status: official
confidence: high
generated: true
---
# 테스트 전산 에러 — E-5010 Temperature Chamber Out of Range

> 문서 유형: 시스템 에러 코드 트러블슈팅 · 심각도: Medium

## 설명
테스트 챔버 온도가 설정 범위(예: 25±3°C)를 벗어남 — 저온/고온 파라메트릭 결과 신뢰도 저하.

## 발생 원인
- 챔버 냉각/가열 시스템 이상
- 챔버 도어 밀폐 불량
- 주변 환경(외기) 온도 급변

## 조치 방법
1. 챔버 도어 밀폐 상태 확인
2. 냉각/가열 유닛 점검 요청
3. 온도 안정화(soak time) 후 재시도, 범위 밖 상태로 측정된 die는 재측정 필요

## 관련 문서
- [[equipment_manuals/TESTER-01_manual]]
- [[test_item_ontology/VTH_N1]]
