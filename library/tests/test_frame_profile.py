"""``frame_profile`` 的截面驗算與跨參數檢查。

截面積是這個模組最好的驗算指標：它同時涵蓋外形、四條 T 槽與中心孔，
任何一處切錯，數字立刻對不上。
"""

from __future__ import annotations

import math

import pytest

from library.base import ParamValidationError
from library.modules.frame_profile import MIN_WALL, FrameProfile
from library.registry import REGISTRY

#: 一組刻意偏離預設值的合法參數，用來確認公式沒有寫死預設值
CUSTOM = dict(
    size=50.0,
    length=180.0,
    bore_dia=8.0,
    slot_width=10.0,
    slot_neck_depth=4.0,
    slot_depth=12.0,
    slot_inner_width=18.0,
)


@pytest.fixture(scope="module")
def module() -> FrameProfile:
    return REGISTRY.get(FrameProfile.id)


def _section_area(p: dict[str, float]) -> float:
    """手算截面積：正方形 − 中心孔 − 4×(頸部 + 內腔)。"""
    slot = p["slot_width"] * p["slot_neck_depth"] + p["slot_inner_width"] * (
        p["slot_depth"] - p["slot_neck_depth"]
    )
    return p["size"] ** 2 - math.pi * (p["bore_dia"] / 2) ** 2 - 4 * slot


# ---------------------------------------------------------------------------
# 尺寸與截面
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "params", [FrameProfile.defaults(), CUSTOM], ids=["default", "custom"]
)
def test_outer_dimensions_follow_params(
    module: FrameProfile, params: dict[str, float]
) -> None:
    part = module.build(**params)
    b = part.val().BoundingBox()
    half = params["size"] / 2
    assert (b.xmin, b.xmax) == pytest.approx((-half, half))
    assert (b.ymin, b.ymax) == pytest.approx((-half, half))
    assert (b.zmin, b.zmax) == pytest.approx((0.0, params["length"]))


@pytest.mark.parametrize(
    "params", [FrameProfile.defaults(), CUSTOM], ids=["default", "custom"]
)
def test_volume_matches_section_area(
    module: FrameProfile, params: dict[str, float]
) -> None:
    part = module.build(**params)
    expected = _section_area(params) * params["length"]
    assert part.val().Volume() == pytest.approx(expected, rel=1e-6)


def test_bore_is_a_through_hole(module: FrameProfile) -> None:
    params = dict(FrameProfile.defaults(), length=120.0)
    part = module.build(**params)
    axis_face = FrameProfile.mate_shapes(part, "axis")[0]
    # 圓柱面面積 = πdL，貫穿才會等於全長
    assert axis_face.Area() == pytest.approx(
        math.pi * params["bore_dia"] * params["length"], rel=1e-6
    )
    assert axis_face.Center().toTuple() == pytest.approx(
        (0.0, 0.0, params["length"] / 2), abs=1e-9
    )


def test_slot_faces_sit_on_the_outer_surface(module: FrameProfile) -> None:
    part = module.build(**CUSTOM)
    half = CUSTOM["size"] / 2
    expected = {
        "slot_x_pos": ("x", half),
        "slot_x_neg": ("x", -half),
        "slot_y_pos": ("y", half),
        "slot_y_neg": ("y", -half),
    }
    for name, (axis, value) in expected.items():
        center = FrameProfile.mate_shapes(part, name)[0].Center()
        assert getattr(center, axis) == pytest.approx(value)


def test_end_faces_are_at_both_ends(module: FrameProfile) -> None:
    length = 250.0
    part = module.build(length=length)
    assert FrameProfile.mate_shapes(part, "end_a")[0].Center().z == pytest.approx(0.0)
    assert FrameProfile.mate_shapes(part, "end_b")[0].Center().z == pytest.approx(length)


def test_four_slots_are_cut(module: FrameProfile) -> None:
    """截面外輪廓：正方形 4 角 + 每條 T 槽 8 個轉角 = 36 個頂點。"""
    part = module.build(length=60.0)
    section = part.section(30.0)
    wires = section.wires().vals()
    assert len(wires) == 2, "應該只有外輪廓與中心孔兩條線"
    outer = max(wires, key=lambda w: w.Length())
    assert len(outer.Vertices()) == 36


@pytest.mark.parametrize(
    "params",
    [
        # 全部取下限：20 系列短料
        dict(
            size=20.0,
            length=20.0,
            bore_dia=3.0,
            slot_width=4.0,
            slot_neck_depth=1.5,
            slot_depth=5.0,
            slot_inner_width=6.0,
        ),
        # 大截面長料
        dict(
            size=60.0,
            length=3000.0,
            bore_dia=12.0,
            slot_width=12.0,
            slot_neck_depth=6.0,
            slot_depth=14.0,
            slot_inner_width=20.0,
        ),
    ],
    ids=["smallest", "largest"],
)
def test_extreme_but_valid_params_build(
    module: FrameProfile, params: dict[str, float]
) -> None:
    assert FrameProfile.validate_params(**params) == []
    part = module.build(**params)
    assert part.val().isValid()
    assert part.val().Volume() == pytest.approx(
        _section_area(params) * params["length"], rel=1e-6
    )


# ---------------------------------------------------------------------------
# 跨參數檢查：每條規則都要有對應的反例
# ---------------------------------------------------------------------------


def test_inner_width_narrower_than_opening_is_rejected() -> None:
    violations = FrameProfile.validate_params(slot_width=10.0, slot_inner_width=8.0)
    assert any("slot_inner_width" in v for v in violations), violations


def test_neck_deeper_than_slot_is_rejected() -> None:
    violations = FrameProfile.validate_params(slot_neck_depth=10.0, slot_depth=10.0)
    assert any("slot_neck_depth" in v for v in violations), violations


def test_slot_deeper_than_half_section_is_rejected() -> None:
    """20 系列開 12mm 深的槽會把型材鑿穿。"""
    violations = FrameProfile.validate_params(size=20.0, slot_depth=12.0)
    assert any("slot_depth" in v and "鑿穿" in v for v in violations), violations


def test_adjacent_cavities_breaking_through_is_rejected() -> None:
    violations = FrameProfile.validate_params(
        size=40.0, slot_depth=15.0, slot_inner_width=24.0
    )
    assert any("slot_inner_width" in v and "打通" in v for v in violations), violations


def test_oversized_bore_is_rejected() -> None:
    violations = FrameProfile.validate_params(size=20.0, slot_depth=8.0, bore_dia=12.0)
    assert any("bore_dia" in v for v in violations), violations


def test_stub_length_is_flagged() -> None:
    violations = FrameProfile.validate_params(size=40.0, length=20.0)
    assert any("length" in v for v in violations), violations


def test_wall_thickness_boundary_is_inclusive(module: FrameProfile) -> None:
    """剛好留下 MIN_WALL 殘料時應放行，再深 0.5mm 就該擋。"""
    size, inner_width, bore = 40.0, 6.0, 3.0
    # 相鄰內腔不打通的極限深度
    depth = size / 2 - inner_width / 2 - MIN_WALL  # = 15.0
    edge_case = dict(
        size=size,
        slot_depth=depth,
        slot_inner_width=inner_width,
        slot_width=4.0,
        bore_dia=bore,
    )
    assert FrameProfile.validate_params(**edge_case) == []
    assert module.build(**edge_case).val().isValid()
    assert FrameProfile.validate_params(**{**edge_case, "slot_depth": depth + 0.5}) != []


def test_invalid_combination_blocks_build(module: FrameProfile) -> None:
    with pytest.raises(ParamValidationError) as exc:
        module.build(size=20.0, slot_depth=12.0)
    assert "slot_depth" in str(exc.value)
