---
title: Shmoo Plot과 Real Wave — 동작 마진과 파형 확인
type: concept
created: 2026-08-30
updated: 2026-08-30
owner: hong
tags:
- shmoo
- real-wave
- operating-margin
- PE
sources:
- raw/반도체가 받는 건강검진 ‘PE’, 하닉어사전만 있으면 이해가 쏙쏙!
- https://news.skhynix.co.kr/skhynix-ambassador-hy-dictionary-ep5/
source_status: compiled-research
confidence: low
---
# Shmoo Plot과 Real Wave — 동작 마진과 파형 확인

> 원문: [[raw/반도체가 받는 건강검진 ‘PE’, 하닉어사전만 있으면 이해가 쏙쏙!]]
> 대학생 앰버서더가 쓴 **입문용 소개 글**이라 정의 수준에서만 신뢰할 수 있습니다. 수치 기준·판정 절차는
> 담겨 있지 않으므로 **용어 이해 이상의 근거로 쓰지 마세요.**

## Shmoo Plot

전압과 주파수를 두 축으로 하는 조건 격자에서, 각 조건마다 칩이 정상 동작했는지를 표시한 **2차원 지도**다.
합격·불합격 판정에 그치지 않고 **어느 범위까지 안정적으로 동작하는지(동작 마진)** 와 **어느 구간에 불량이
몰리는지**를 한눈에 보여준다는 점이 핵심이다.

## Real Wave

테스트 장비가 측정한 **실제 신호 파형**을 확대해 보는 것이다. 전압이 언제 오르내리는지, 신호 타이밍에 이상이
없는지 확인한다. Shmoo Plot이 "어느 조건에서 깨지는가"를 넓게 보여준다면, Real Wave는 "그 조건에서 무슨 일이
일어나는가"를 좁게 파고든다.

## 이 프로젝트의 측정 항목과의 관계

Shmoo Plot의 두 축은 이 프로젝트가 개별 값으로 측정하는 항목들과 대응한다. **아래 대응은 해석이며 원문에
있는 내용이 아니다.**

| Shmoo 축 / 관점 | 대응하는 test item |
|---|---|
| 주파수 축 (동작 속도 한계) | [[test_item_ontology/SPEED_BIN]], [[test_item_ontology/RING_OSC_FREQ]] |
| 전압 축 (레벨 마진) | [[test_item_ontology/VOL]], VOH |
| 파형 타이밍 (Real Wave) | [[test_item_ontology/TPD_RISE]], TPD_FALL |

즉 이 프로젝트의 파라메트릭 측정은 **Shmoo의 각 축을 단일 조건에서 잘라 본 값**에 해당한다. 여러 조건을
격자로 훑은 결과는 아니다.

## 중요한 한계 — 이 시스템에는 Shmoo/파형 데이터가 없다

시뮬레이션 데이터(`simulation/`)는 die별 파라메트릭 측정값과 Bin 판정만 담고 있고, **조건별 Shmoo 격자나
파형 캡처는 존재하지 않는다.** 따라서 이 문서는 사용자가 해당 용어로 질문했을 때 뜻을 설명하기 위한 것이며,
"Shmoo를 그려서 분석해 달라"는 요청은 **데이터가 없어 수행할 수 없다**고 답해야 한다.

## 참고 — PE와 P&T의 차이

원문에 따르면 PE(Product Engineering)는 개발 단계에서 테스트 환경을 설계하고 양품/불량 판정 기준을 세우는
쪽에, P&T(Packaging & Test)는 양산 단계에서 설비 조건 안정화와 생산성 향상에 초점이 있다. 조직 구분이므로
분석 판단에 쓰일 내용은 아니다.

## 관련 문서
- [[raw/반도체가 받는 건강검진 ‘PE’, 하닉어사전만 있으면 이해가 쏙쏙!]]
- [[test_item_ontology/SPEED_BIN]]
- [[test_item_ontology/TPD_RISE]]
- [[glossary]]
