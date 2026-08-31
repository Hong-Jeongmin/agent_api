---
title: 단채널 효과와 누설전류 — 파라메트릭 Fail의 물리적 배경
type: concept
created: 2026-08-30
updated: 2026-08-30
tags:
- leakage
- short-channel
- DIBL
- punch-through
sources:
- raw/반도체 특강 Short Channel과 누설전류
- https://news.skhynix.co.kr/short-channel-effect/
source_status: compiled-research
confidence: medium
---
# 단채널 효과와 누설전류 — 파라메트릭 Fail의 물리적 배경

> 원문: [[raw/반도체 특강 Short Channel과 누설전류]] (SK하이닉스 반도체 특강, 2022-02-16)
> 외부 전문가 칼럼을 정리한 문서입니다. 사내 스펙으로 검증된 내용이 아니므로 **원인 판정의 근거가 아니라
> 해석의 배경**으로만 사용하세요.

## 왜 이 문서가 필요한가

`IOFF_N1`·`LEAK_CURRENT`·`IDDQ` 온톨로지는 "게이트 산화막 결함이나 단채널 효과 시 증가"라고만 적고 있어,
측정값이 왜 올라가는지는 설명하지 않는다. 이 문서는 그 빈칸 — 누설이 발생하는 물리적 경로와, 각 경로가
**어느 측정 항목에 나타나는지** — 를 채운다.

## 누설전류 유형 → 측정 항목 매핑

원문의 누설전류 분류를 이 프로젝트의 test item에 대응시킨 것이다. **이 매핑은 해석이며 사내 스펙으로
검증되지 않았다.**

| 누설 유형 | 물리적 경로 | 주로 나타나는 측정 항목 |
|---|---|---|
| Off Current Leakage | TR이 Off인데도 드레인으로 흐름 | [[test_item_ontology/IOFF_N1]], IOFF_P1 |
| Subthreshold Leakage | 문턱전압 이하 구간에서 흐름 | IOFF 계열, [[test_item_ontology/IDDQ]] |
| Gate Current Leakage | 얇아진 게이트 산화막을 통과해 기판으로 | [[test_item_ontology/LEAK_CURRENT]] |
| Punch Through | 소스·드레인 결핍영역이 맞닿아 게이트 통제를 벗어남 | IDDQ, LEAK_CURRENT |
| Hot Carrier Injection | 계면에 trap된 전자가 문턱전압을 교란 | [[test_item_ontology/VTH_N1]], VTH_P1 |
| DIBL | 드레인 전압이 소스 쪽 전위장벽까지 낮춤 | VTH_N1, VTH_P1 |

읽는 방법은 이렇다 — **누설 계열(IOFF/IDDQ/LEAK_CURRENT)이 함께 올라가면** 게이트 산화막·펀치 스루 쪽,
**문턱전압(VTH)이 함께 흔들리면** HCI·DIBL 쪽을 의심할 근거가 된다.

## 펀치 스루

소스·드레인에 전압이 걸리면 각 정션에 결핍영역이 생긴다. 채널이 충분히 길면 가운데에 정상 채널이 남지만,
거리가 짧으면 양쪽 결핍영역이 맞닿아(Reach) **게이트 전압과 무관한 전류**가 흐른다.

Long Channel에서는 드레인 전압을 올려도 전류가 포화하지만, Short Channel에서는 누설이 드레인 전압의
이차함수로 증가해 결국 TR이 파괴되거나 동작 불능이 된다. 즉 **포화하지 않는 전류 특성** 자체가 펀치 스루의
징후다.

공정 측 대응은 두 가지다. 소스/드레인 하부에 절연층(SOI)을 넣어 결핍영역이 생길 공간을 없애거나,
Halo 도핑으로 단자보다 높은 농도의 불순물을 주입해 결핍영역 확장을 억제한다(Halo → LDD → 소스/드레인 순).

## 구조·도핑 측 대응

- **FinFET / MBCFET** — 게이트가 채널을 ㄷ자·ㅁ자로 감싸 결핍영역이 생길 공간을 주지 않는다. 평면 대비 채널
  접촉 면적이 2배 이상이라 통제력도 높다.
- **LDD (Lightly Doped Drain)** — 소스/드레인보다 약한 이온주입으로 정션 결핍영역이 채널을 침범하는 범위를
  줄인다. 다만 주입 에너지를 과하게 낮추면 저항이 올라가 정상 드레인 전류까지 떨어지므로 단계적으로 조절한다.

## 테스트 관점에서의 한계

원문은 소자·공정 관점의 일반론이고, 웨이퍼 테스트 데이터에서 이 메커니즘들을 **직접 구분하지는 못한다.**
측정 항목의 동반 상승 패턴은 가설의 방향을 잡는 데까지만 쓰고, 실제 원인 판정은 wafer map 분포·site 편중·
장비 이력 같은 테스트 측 근거와 함께 판단해야 한다. 특히 접촉 불량(probe card 마모)도 누설 계열 측정값을
흔들 수 있어, 먼저 [[test_item_ontology/CONT_RES]] 추이로 접촉 요인을 배제하는 편이 좋다.

## 관련 문서
- [[raw/반도체 특강 Short Channel과 누설전류]]
- [[test_item_ontology/LEAK_CURRENT]]
- [[test_item_ontology/IDDQ]]
- [[test_item_ontology/VTH_N1]]
