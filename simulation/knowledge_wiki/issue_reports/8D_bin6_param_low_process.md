---
title: 8D 불량분석 리포트 — LOT-5K02 Bin6 Param Low 급증
type: case
created: '2026-05-02'
updated: '2026-05-02'
owner: Process Engineering
tags:
- bin6
- param-low
- 도핑
- LOT-5K02
source_status: verified-operation
confidence: medium
generated: true
---
# 8D 불량분석 리포트 — LOT-5K02 Bin6 Param Low 급증

> 문서 유형: 8D Report · 이슈 종결일: 2026-05-02

## D2. 문제 정의
LOT-5K02에서 Bin6(Param Low, VTH_N1 하한 이탈) 비율이 평소 대비 3배 증가.

## D4. 근본 원인 분석
전공정 도핑 균일도 편차로 확인. 특정 wafer 배치(furnace run)에서 발생.

## D5. 조치
해당 furnace run 웨이퍼 전수 재검사, 공정 파라미터 조정.

## D6. 효과 검증
후속 Lot에서 Bin6 비율 정상 복귀.

## 관련 문서
- [[bin_definitions/bin_spec_v3]]
- [[test_item_ontology/VTH_N1]]
