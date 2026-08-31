---
title: 공정/제품 용어집
type: reference
tags:
- 용어
- glossary
source_status: official
confidence: high
generated: true
---
# 공정/제품 용어집

| 용어 | 설명 |
|---|---|
| EDS | Electrical Die Sorting. Wafer 상태에서 수행하는 전기적 테스트 |
| CP | Chip Probing. EDS와 유사하게 wafer 단계에서 수행하는 테스트 (동의어로 사용) |
| Final Test | 패키징 이후 완제품 단계 테스트 |
| STDF | Standard Test Data Format. 테스터가 생성하는 표준 테스트 결과 파일 포맷 |
| ATDF | STDF의 ASCII 버전 |
| PRR | Part Result Record. STDF 내 die 단위 결과 레코드 |
| PTR | Parametric Test Record. STDF 내 파라메트릭 측정값 레코드 |
| HBR / SBR | Hardware/Software Bin Record. Bin 집계 레코드 |
| Hard Bin | 테스터가 물리적으로 분류하는 최종 Bin |
| Soft Bin | 소프트웨어적으로 세분화된 Bin (Hard Bin보다 세밀할 수 있음) |
| Site | 병렬 테스트 시 동시에 측정되는 probe 채널 그룹 |
| Yield | 총 die 중 Pass die 비율 |
| Cpk | 공정능력지수. Limit 대비 측정값 분포의 여유도 |
| Edge Die | Wafer 가장자리에 위치한 die. 공정 균일도/probe 접촉 이슈에 취약 |
| Probe Card | Wafer 표면과 전기적으로 접촉하는 테스트 지그 |
| Touchdown | Probe card가 wafer에 접촉한 횟수. 마모도 지표로 사용 |

## 관련 문서
- [[bin_definitions/bin_spec_v3]]
- [[test_item_ontology/CONT_RES]]
- [[equipment_manuals/TESTER-01_manual]]
