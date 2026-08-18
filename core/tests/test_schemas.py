"""資料契約測試。

重點不在「欄位存不存在」，而在「錯誤的資料一定進不來」——
schema 是 L1~L4 之間唯一的守門員（P5）。
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from core.schemas import (
    AssemblySpec,
    CheckResult,
    ConstraintSpec,
    MateDef,
    MateType,
    ModuleSlot,
    ParamSpec,
    Question,
    QuestionRound,
    QuestionType,
    ValidationReport,
    validate_mate_whitelist,
)


def _slot(slot_id: str = "plate_1", module_id: str = "base_plate_v1") -> ModuleSlot:
    return ModuleSlot(slot_id=slot_id, module_id=module_id, params={}, reason="測試")


# ---------------------------------------------------------------------------
# ParamSpec / MateDef
# ---------------------------------------------------------------------------


def test_param_spec_rejects_default_outside_range() -> None:
    with pytest.raises(ValidationError, match="default"):
        ParamSpec(name="x", unit="mm", default=99.0, min=0.0, max=10.0, description="d")


def test_param_spec_rejects_inverted_range() -> None:
    with pytest.raises(ValidationError, match="min"):
        ParamSpec(name="x", unit="mm", default=5.0, min=10.0, max=0.0, description="d")


def test_param_spec_rejects_non_identifier_name() -> None:
    with pytest.raises(ValidationError):
        ParamSpec(name="2x", unit="mm", default=1.0, min=0.0, max=2.0, description="d")


@pytest.mark.parametrize(
    "value,expect_ok",
    [(5.0, True), (0.0, True), (10.0, True), (-0.1, False), (10.1, False)],
)
def test_param_spec_check_range_is_inclusive(value: float, expect_ok: bool) -> None:
    spec = ParamSpec(name="x", unit="mm", default=5.0, min=0.0, max=10.0, description="d")
    assert (spec.check(value) is None) is expect_ok


@pytest.mark.parametrize("bad", ["5", None, True, float("nan"), float("inf")])
def test_param_spec_check_rejects_non_numeric(bad: object) -> None:
    spec = ParamSpec(name="x", unit="mm", default=5.0, min=0.0, max=10.0, description="d")
    assert spec.check(bad) is not None


def test_mate_def_rejects_unknown_normal_hint() -> None:
    with pytest.raises(ValidationError, match="normal_hint"):
        MateDef(
            name="top",
            tag="mate_top",
            type=MateType.PLANE,
            description="d",
            normal_hint="up",
        )


def test_extra_fields_are_forbidden() -> None:
    """LLM 亂加欄位要在 schema 層就被擋，不能默默吞掉。"""
    with pytest.raises(ValidationError):
        MateDef(
            name="top",
            tag="mate_top",
            type=MateType.PLANE,
            description="d",
            hallucinated_field=1,
        )


# ---------------------------------------------------------------------------
# ConstraintSpec —— P3 的第一道關卡
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "ref",
    [
        "slide_main",  # 少了 mate
        "slide_main.carrier.top",  # 多一層
        "slide_main.",  # 空 mate
        ".carrier_top",  # 空 slot
        "slide_main.carrier top",  # 含空白
        "x=120",  # 座標／運算式
        "slide_main.carrier_top + 10",
    ],
)
def test_constraint_rejects_malformed_reference(ref: str) -> None:
    with pytest.raises(ValidationError, match="slot_id"):
        ConstraintSpec(type=MateType.PLANE, a=ref, b="gripper_1.base")


def test_constraint_reference_is_split_correctly() -> None:
    c = ConstraintSpec(
        type=MateType.PLANE, a="slide_main.carrier_top", b="gripper_1.base", param=0.0
    )
    assert (c.a_slot, c.a_mate) == ("slide_main", "carrier_top")
    assert (c.b_slot, c.b_mate) == ("gripper_1", "base")
    assert c.refs == ["slide_main.carrier_top", "gripper_1.base"]


def test_fixed_constraint_takes_no_partner() -> None:
    fixed = ConstraintSpec(type=MateType.FIXED, a="plate_1.bottom")
    assert fixed.b is None and fixed.b_slot is None
    with pytest.raises(ValidationError, match="單邊約束"):
        ConstraintSpec(type=MateType.FIXED, a="plate_1.bottom", b="frame_1.end_a")


def test_two_sided_constraint_requires_partner() -> None:
    with pytest.raises(ValidationError, match="必須提供 b"):
        ConstraintSpec(type=MateType.PLANE, a="plate_1.top")


def test_constraint_rejects_self_reference() -> None:
    with pytest.raises(ValidationError, match="同一個 slot"):
        ConstraintSpec(type=MateType.PLANE, a="plate_1.top", b="plate_1.bottom")


# ---------------------------------------------------------------------------
# AssemblySpec
# ---------------------------------------------------------------------------


def test_assembly_spec_rejects_duplicate_slot_ids() -> None:
    with pytest.raises(ValidationError, match="slot_id 重複"):
        AssemblySpec(
            project_name="p", modules=[_slot("plate_1"), _slot("plate_1")], constraints=[]
        )


def test_assembly_spec_rejects_constraint_to_unknown_slot() -> None:
    with pytest.raises(ValidationError, match="不存在的 slot"):
        AssemblySpec(
            project_name="p",
            modules=[_slot("plate_1")],
            constraints=[
                ConstraintSpec(type=MateType.PLANE, a="plate_1.top", b="ghost_slot.end_a")
            ],
        )


def test_assembly_spec_rejects_non_positive_envelope() -> None:
    with pytest.raises(ValidationError, match="envelope_limit"):
        AssemblySpec(project_name="p", envelope_limit=(100.0, 0.0, 50.0))


def test_assembly_spec_round_trips_as_json() -> None:
    spec = AssemblySpec(
        project_name="單軸移載",
        requirements={"stroke": 300},
        modules=[_slot("plate_1"), _slot("frame_1", "frame_profile_v1")],
        constraints=[
            ConstraintSpec(type=MateType.FIXED, a="plate_1.bottom"),
            ConstraintSpec(
                type=MateType.PLANE, a="plate_1.top", b="frame_1.end_a", param=0.0
            ),
        ],
        envelope_limit=(600.0, 400.0, 800.0),
        notes=["初版"],
    )
    assert AssemblySpec.model_validate_json(spec.model_dump_json()) == spec
    assert set(spec.slot_map) == {"plate_1", "frame_1"}


# ---------------------------------------------------------------------------
# mate 白名單（P3）
# ---------------------------------------------------------------------------


def _two_slot_spec(b_ref: str) -> AssemblySpec:
    return AssemblySpec(
        project_name="p",
        modules=[_slot("plate_1"), _slot("frame_1", "frame_profile_v1")],
        constraints=[ConstraintSpec(type=MateType.PLANE, a="plate_1.top", b=b_ref)],
    )


def test_whitelist_accepts_declared_mates() -> None:
    allowed = {"plate_1": {"top", "bottom"}, "frame_1": {"end_a", "end_b"}}
    assert validate_mate_whitelist(_two_slot_spec("frame_1.end_a"), allowed) == []


def test_whitelist_rejects_invented_mate_and_shows_options() -> None:
    """LLM 幻想出來的 mate 名稱必須擋下，並附上可用清單供重試。"""
    allowed = {"plate_1": {"top", "bottom"}, "frame_1": {"end_a", "end_b"}}
    problems = validate_mate_whitelist(
        _two_slot_spec("frame_1.mounting_surface"), allowed
    )
    assert len(problems) == 1
    assert "mounting_surface" in problems[0]
    assert "end_a" in problems[0] and "end_b" in problems[0]


# ---------------------------------------------------------------------------
# Question / QuestionRound
# ---------------------------------------------------------------------------


def test_select_question_requires_options() -> None:
    with pytest.raises(ValidationError, match="options"):
        Question(id="q1", text="機構類型？", type=QuestionType.SINGLE, why="決定選型分支")


def test_number_question_requires_range() -> None:
    with pytest.raises(ValidationError, match="min"):
        Question(
            id="q1", text="行程？", type=QuestionType.NUMBER, unit="mm", why="定尺寸"
        )


def test_select_default_must_be_one_of_options() -> None:
    with pytest.raises(ValidationError, match="default"):
        Question(
            id="q1",
            text="安裝方式？",
            type=QuestionType.SINGLE,
            options=["水平", "垂直"],
            default="傾斜",
            why="決定重力方向",
        )


def test_valid_question_round() -> None:
    r = QuestionRound(
        round=1,
        is_final=False,
        questions=[
            Question(
                id="mech_type",
                text="機構類型？",
                type=QuestionType.SINGLE,
                options=["單軸移載", "雙軸移載"],
                default="單軸移載",
                why="決定要選哪一組模組",
            ),
            Question(
                id="stroke",
                text="行程多長？",
                type=QuestionType.NUMBER,
                unit="mm",
                min=50.0,
                max=1000.0,
                default=300.0,
                depends_on={"mech_type": "單軸移載"},
                why="決定滑台與型材長度",
            ),
        ],
    )
    assert len(r.questions) == 2


def test_question_round_rejects_duplicate_ids() -> None:
    q = Question(id="stroke", text="行程？", type=QuestionType.BOOL, why="w")
    with pytest.raises(ValidationError, match="重複"):
        QuestionRound(round=1, is_final=True, questions=[q, q])


def test_depends_on_must_point_to_an_existing_question() -> None:
    with pytest.raises(ValidationError, match="depends_on"):
        QuestionRound(
            round=1,
            is_final=True,
            questions=[
                Question(
                    id="stroke",
                    text="行程？",
                    type=QuestionType.BOOL,
                    depends_on={"ghost": True},
                    why="w",
                )
            ],
        )


# ---------------------------------------------------------------------------
# ValidationReport
# ---------------------------------------------------------------------------


def test_report_cannot_pass_with_failed_checks() -> None:
    with pytest.raises(ValidationError, match="passed=True"):
        ValidationReport(
            passed=True,
            checks=[CheckResult(name="干涉", passed=False, detail="體積 234mm³")],
        )


def test_report_collects_failures() -> None:
    report = ValidationReport(
        passed=False,
        checks=[
            CheckResult(name="求解收斂", passed=True, detail="ok"),
            CheckResult(
                name="零件干涉",
                passed=False,
                detail="gripper_1 與 frame_2 干涉",
                value=234.0,
                limit=0.001,
            ),
        ],
        failed_slots=["gripper_1", "frame_2"],
        suggestion="將 slide_main.stroke 由 300 降至 250",
    )
    assert [c.name for c in report.failures] == ["零件干涉"]
