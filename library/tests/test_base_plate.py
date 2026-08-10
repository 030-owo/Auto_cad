"""``base_plate`` 的尺寸驗算與跨參數檢查。

共同契約（build 成功、mate 都有 tag、超範圍被擋）寫在
``test_module_contract.py``，這裡只驗這個模組專屬的幾何行為。
"""

from __future__ import annotations

import math

import pytest

from library.base import ParamValidationError
from library.modules.base_plate import MIN_EDGE, BasePlate
from library.registry import REGISTRY


@pytest.fixture(scope="module")
def module() -> BasePlate:
    return REGISTRY.get(BasePlate.id)


def _bbox(part):
    b = part.val().BoundingBox()
    return (b.xmin, b.xmax, b.ymin, b.ymax, b.zmin, b.zmax)


# ---------------------------------------------------------------------------
# 尺寸
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "length,width,thickness,hole_inset",
    [
        (300.0, 200.0, 15.0, 20.0),
        (50.0, 50.0, 5.0, 10.0),  # 小板要配小 inset，否則兩側孔會撞在一起
        (1200.0, 800.0, 60.0, 40.0),
    ],
)
def test_outer_dimensions_follow_params(
    module: BasePlate, length: float, width: float, thickness: float, hole_inset: float
) -> None:
    part = module.build(
        length=length, width=width, thickness=thickness, hole_inset=hole_inset
    )
    xmin, xmax, ymin, ymax, zmin, zmax = _bbox(part)
    assert (xmax - xmin) == pytest.approx(length)
    assert (ymax - ymin) == pytest.approx(width)
    assert (zmax - zmin) == pytest.approx(thickness)
    # XY 置中、底面貼齊 z=0 —— 組立時才不必再補位移
    assert xmin == pytest.approx(-length / 2)
    assert ymin == pytest.approx(-width / 2)
    assert zmin == pytest.approx(0.0)


def test_volume_matches_hand_calculation(module: BasePlate) -> None:
    p = dict(length=300.0, width=200.0, thickness=15.0, hole_dia=9.0, hole_inset=20.0)
    part = module.build(**p)
    expected = p["length"] * p["width"] * p["thickness"] - 4 * (
        math.pi * (p["hole_dia"] / 2) ** 2 * p["thickness"]
    )
    assert part.val().Volume() == pytest.approx(expected, rel=1e-6)


def test_holes_are_positioned_by_inset(module: BasePlate) -> None:
    length, width, thickness, inset = 400.0, 250.0, 12.0, 25.0
    part = module.build(length=length, width=width, thickness=thickness, hole_inset=inset)
    expected = {
        "hole_xp_yp": (length / 2 - inset, width / 2 - inset),
        "hole_xp_yn": (length / 2 - inset, -(width / 2 - inset)),
        "hole_xn_yp": (-(length / 2 - inset), width / 2 - inset),
        "hole_xn_yn": (-(length / 2 - inset), -(width / 2 - inset)),
    }
    for name, (x, y) in expected.items():
        center = BasePlate.mate_shapes(part, name)[0].Center()
        assert (center.x, center.y) == pytest.approx((x, y))
        assert center.z == pytest.approx(thickness / 2)  # 貫穿孔的中點


def test_hole_diameter_follows_param(module: BasePlate) -> None:
    dia = 13.0
    part = module.build(hole_dia=dia)
    face = BasePlate.mate_shapes(part, "hole_xp_yp")[0]
    # 圓柱面面積 = πdh
    assert face.Area() == pytest.approx(math.pi * dia * 15.0, rel=1e-6)


def test_reference_mates_sit_where_declared(module: BasePlate) -> None:
    thickness = 20.0
    part = module.build(thickness=thickness)
    assert BasePlate.mate_shapes(part, "top")[0].Center().z == pytest.approx(thickness)
    assert BasePlate.mate_shapes(part, "bottom")[0].Center().z == pytest.approx(0.0)
    center_top = BasePlate.mate_shapes(part, "center_top")[0].Center()
    assert center_top.toTuple() == pytest.approx((0.0, 0.0, thickness))


def test_extreme_but_valid_params_build(module: BasePlate) -> None:
    """各參數同時取極值仍要建得出來（角落案例最容易爆）。"""
    smallest = module.build(
        length=50.0, width=50.0, thickness=5.0, hole_dia=3.0, hole_inset=8.0
    )
    assert smallest.val().isValid()
    largest = module.build(
        length=1200.0, width=1200.0, thickness=60.0, hole_dia=26.0, hole_inset=150.0
    )
    assert largest.val().isValid()


# ---------------------------------------------------------------------------
# 跨參數檢查
# ---------------------------------------------------------------------------


def test_hole_too_close_to_edge_is_rejected(module: BasePlate) -> None:
    """孔徑 26 時 inset=8 會破邊，範圍檢查看不出來，要靠 extra_checks。"""
    violations = BasePlate.validate_params(hole_dia=26.0, hole_inset=8.0)
    assert any("hole_inset" in v and "破邊" in v for v in violations), violations
    with pytest.raises(ParamValidationError):
        module.build(hole_dia=26.0, hole_inset=8.0)


def test_hole_inset_beyond_half_plate_is_rejected(module: BasePlate) -> None:
    """短邊 60mm 卻要 inset 100mm —— 兩側的孔會在板中央重疊。"""
    violations = BasePlate.validate_params(length=60.0, width=60.0, hole_inset=100.0)
    assert any("hole_inset" in v and "重疊" in v for v in violations), violations


def test_min_edge_boundary_is_inclusive(module: BasePlate) -> None:
    """剛好等於最小殘料距離時應該放行，不能因為浮點誤差誤殺。"""
    dia = 20.0
    boundary = dia / 2 + MIN_EDGE  # = 12.0，仍在 hole_inset 的範圍內
    assert BasePlate.validate_params(hole_dia=dia, hole_inset=boundary) == []
    assert module.build(hole_dia=dia, hole_inset=boundary).val().isValid()
    assert BasePlate.validate_params(hole_dia=dia, hole_inset=boundary - 0.5) != []


def test_block_like_proportions_are_flagged(module: BasePlate) -> None:
    violations = BasePlate.validate_params(length=50.0, width=50.0, thickness=60.0)
    assert any("thickness" in v for v in violations), violations
