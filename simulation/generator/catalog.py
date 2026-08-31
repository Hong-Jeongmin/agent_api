"""Shared domain catalog (Bin / TestItem / Product / Tester definitions).

Both the fake fab data generator and the knowledge-wiki generator import this
module so that generated STDF-like data and the RAG documents describing it
never drift apart (e.g. "Bin 7" always means the same thing everywhere).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class BinDef:
    bin_no: int
    bin_name: str
    bin_type: str  # "HW" or "SW"
    is_pass: bool
    description: str


BINS: list[BinDef] = [
    BinDef(1, "PASS", "SW", True, "정상 Pass die. HW/SW 모두 양품 판정."),
    BinDef(2, "Open/Short", "HW", False, "프로브 접촉 불량 또는 핀 간 단락으로 인한 연속성 실패."),
    BinDef(3, "Leakage Fail", "HW", False, "누설전류(Leakage Current)가 규격 상한을 초과."),
    BinDef(4, "Continuity Fail", "HW", False, "핀 연속성(Continuity) 저항값 이상."),
    BinDef(5, "Func Fail", "HW", False, "기능 테스트(Functional Pattern) 실패."),
    BinDef(6, "Param Low (Vth Low)", "SW", False, "문턱전압(Vth)이 규격 하한 미만 — 공정 편차 의심."),
    BinDef(7, "Param High Edge (Vth High / Edge-Ring)", "SW", False,
           "문턱전압(Vth)이 규격 상한 초과. 웨이퍼 edge 영역 및 특정 site에 집중되는 경우 "
           "probe card 마모 또는 edge 공정 균일도 이슈로 판단."),
    BinDef(8, "Speed Bin Fail", "SW", False, "Ring Oscillator 주파수가 목표 speed bin 규격 미달."),
    BinDef(9, "Retest/Unknown", "HW", False, "재측정 필요 / 원인 미분류."),
]

BIN_BY_NO = {b.bin_no: b for b in BINS}

# die whose assigned fail bin is caused by this "signature" test item going
# out of spec — lets parametric-analysis / bin-pareto tell a consistent story
BIN_SIGNATURE_TEST = {
    2: "CONT_RES",
    3: "LEAK_CURRENT",
    4: "CONT_RES",
    5: "SPEED_BIN",
    6: "VTH_N1",
    7: "VTH_P1",
    8: "RING_OSC_FREQ",
    9: None,
}


@dataclass(frozen=True)
class TestItemDef:
    test_no: int
    test_name: str
    unit: str
    lo_limit: float
    hi_limit: float
    mean: float
    std: float
    category_major: str
    category_minor: str
    definition: str
    mechanism: str


TEST_ITEMS: list[TestItemDef] = [
    TestItemDef(1000, "VTH_N1", "V", 0.35, 0.55, 0.45, 0.03,
                "Parametric-DC", "Threshold Voltage",
                "NMOS 트랜지스터의 문턱전압(Vth) 측정",
                "게이트-소스 전압을 스윕하며 드레인 전류가 기준값에 도달하는 지점을 문턱전압으로 정의. "
                "도핑 농도, 게이트 산화막 두께, 채널 길이 변동에 민감."),
    TestItemDef(1001, "VTH_P1", "V", -0.55, -0.35, -0.45, 0.03,
                "Parametric-DC", "Threshold Voltage",
                "PMOS 트랜지스터의 문턱전압(Vth) 측정",
                "NMOS와 동일한 원리이나 PMOS 극성 반영. Wafer edge 영역에서 probe card 접촉압력 저하 시 "
                "측정값이 불안정해지는 경향이 있음(edge-ring 패턴과 연관)."),
    TestItemDef(1002, "IDSAT_N1", "uA", 400, 600, 500, 25,
                "Parametric-DC", "Drive Current",
                "NMOS 트랜지스터의 포화 드레인 전류(Idsat) 측정",
                "게이트/드레인에 정격 전압 인가 시 흐르는 최대 전류. 트랜지스터 구동력을 나타내며 "
                "채널 도핑/캐리어 이동도와 연관."),
    TestItemDef(1003, "IDSAT_P1", "uA", 380, 580, 480, 25,
                "Parametric-DC", "Drive Current",
                "PMOS 트랜지스터의 포화 드레인 전류 측정",
                "NMOS와 동일 원리, PMOS 극성 반영."),
    TestItemDef(1004, "IOFF_N1", "nA", 0, 50, 15, 8,
                "Parametric-DC", "Leakage/Off Current",
                "NMOS 트랜지스터의 Off 상태 누설전류 측정",
                "게이트 전압 0V(Off 상태)에서의 드레인 누설전류. 게이트 산화막 결함이나 단채널 효과 시 증가."),
    TestItemDef(1005, "IOFF_P1", "nA", 0, 50, 14, 8,
                "Parametric-DC", "Leakage/Off Current",
                "PMOS 트랜지스터의 Off 상태 누설전류 측정",
                "NMOS와 동일 원리, PMOS 극성 반영."),
    TestItemDef(1006, "RING_OSC_FREQ", "MHz", 800, 1200, 1000, 40,
                "Parametric-AC", "Speed / Ring Oscillator",
                "링 오실레이터 발진 주파수 측정",
                "인버터 체인의 지연시간 합으로 결정되는 발진 주파수. 공정 편차(트랜지스터 속도) 및 "
                "전원전압 마진을 종합적으로 반영하는 speed proxy 지표."),
    TestItemDef(1007, "IDDQ", "uA", 0, 100, 30, 12,
                "Parametric-DC", "Quiescent Current",
                "정적(Quiescent) 상태 전원 전류 측정",
                "회로가 안정 상태일 때 흐르는 누설성 전류 총합. 브릿징 결함(bridging fault)이나 "
                "게이트 산화막 결함 검출에 민감."),
    TestItemDef(1008, "VOL", "V", 0, 0.4, 0.2, 0.05,
                "Parametric-DC", "Logic Level",
                "출력 Low 레벨 전압 측정",
                "출력이 논리 Low를 구동할 때의 전압. 풀다운 트랜지스터 구동력 부족 시 상승."),
    TestItemDef(1009, "VOH", "V", 2.6, 3.3, 3.0, 0.1,
                "Parametric-DC", "Logic Level",
                "출력 High 레벨 전압 측정",
                "출력이 논리 High를 구동할 때의 전압. 풀업 트랜지스터 구동력 부족 시 하강."),
    TestItemDef(1010, "TPD_RISE", "ns", 0.5, 2.5, 1.4, 0.3,
                "Parametric-AC", "Propagation Delay",
                "상승 전파지연시간(Rise Propagation Delay) 측정",
                "입력 전이 후 출력이 상승 임계값에 도달하는 시간. 부하 커패시턴스/구동력 변동에 민감."),
    TestItemDef(1011, "TPD_FALL", "ns", 0.5, 2.5, 1.3, 0.3,
                "Parametric-AC", "Propagation Delay",
                "하강 전파지연시간(Fall Propagation Delay) 측정",
                "입력 전이 후 출력이 하강 임계값에 도달하는 시간. 부하 커패시턴스/구동력 변동에 민감."),
    TestItemDef(1012, "LEAK_CURRENT", "nA", 0, 80, 20, 10,
                "Parametric-DC", "Leakage",
                "전체 회로 누설전류 측정",
                "게이트 산화막 결함(핀홀 등)으로 인한 비정상 누설을 검출. 상한 초과 시 게이트 산화막 "
                "무결성 이슈 의심."),
    TestItemDef(1013, "CONT_RES", "ohm", 0, 5, 1.5, 0.5,
                "Parametric-DC", "Contact / Continuity",
                "프로브 접촉저항 측정",
                "Probe card 니들과 die 패드 간 접촉저항. Probe card 마모/오염/정렬 불량 시 급격히 "
                "상승 — 장비성(equipment-driven) 이슈의 대표 지표."),
    TestItemDef(1014, "SPEED_BIN", "MHz", 900, 1400, 1150, 60,
                "Parametric-AC", "Speed Binning",
                "최종 Speed bin 분류용 주파수 측정",
                "제품의 최대 동작 주파수를 측정해 speed grade를 결정. 공정 편차나 저전압 마진 부족 시 "
                "목표 speed bin 미달."),
]

TEST_ITEM_BY_NAME = {t.test_name: t for t in TEST_ITEMS}

# test_name -> [bin_no, ...] it screens for — derived by inverting
# BIN_SIGNATURE_TEST rather than hand-maintaining a second mapping that could
# drift out of sync with the fail-injection logic in fab_data_generator.py.
TEST_ITEM_RELATED_BINS: dict[str, list[int]] = {}
for _bin_no, _test_name in BIN_SIGNATURE_TEST.items():
    if _test_name:
        TEST_ITEM_RELATED_BINS.setdefault(_test_name, []).append(_bin_no)
for _t in TEST_ITEMS:
    TEST_ITEM_RELATED_BINS.setdefault(_t.test_name, [])

PRODUCTS = ["PRD-A1", "PRD-A2", "PRD-B1"]
PROCESSES = ["28nm-LP", "14nm-FinFET"]
TESTERS = ["TESTER-01", "TESTER-02", "TESTER-03", "TESTER-04"]
TEST_PROGRAMS = ["TP_A1_REV2.6", "TP_A2_REV1.3", "TP_B1_REV3.1"]

# lot_id -> is this the seeded "anomaly" lot from the design doc's scenario 9?
ANOMALY_LOT_ID = "ABC123"
