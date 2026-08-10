"""所有註冊模組都必須通過的共同契約。

新增模組時不必再寫一遍這些測試——只要 ``@register`` 進註冊表，
下列檢查就自動涵蓋它。模組專屬的尺寸驗算另外寫在各自的測試檔。
"""

from __future__ import annotations

import cadquery as cq
import pytest

from core.schemas import MateDef, MateType, ModuleSummary, ParamSpec
from library.base import (
    HINT_VECTORS,
    MateNotTaggedError,
    ModuleBase,
    ParamValidationError,
    mate_direction,
    shape_matches_mate,
)
from library.registry import REGISTRY

MODULE_CLASSES = REGISTRY.classes()
MODULE_IDS = [cls.id for cls in MODULE_CLASSES]


def _ids(cls: type[ModuleBase]) -> str:
    return cls.id


@pytest.fixture(scope="module")
def default_parts() -> dict[str, cq.Workplane]:
    """所有模組以預設參數建出的實體，整個測試檔共用（建模很慢）。"""
    return {cls.id: REGISTRY.get(cls.id).build() for cls in MODULE_CLASSES}


def test_registry_is_not_empty() -> None:
    assert MODULE_CLASSES, "零件庫是空的：模組沒有被 @register 註冊到"


# ---------------------------------------------------------------------------
# 宣告本身的健全性
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("cls", MODULE_CLASSES, ids=_ids)
def test_declaration_is_wellformed(cls: type[ModuleBase]) -> None:
    assert cls.id and cls.display_name and cls.category
    assert cls.params, "至少要有一個可調參數"
    assert cls.mates, "至少要有一個裝配接口"
    assert cls.keywords, "keywords 是 L2/L3 檢索的依據，不能空著"

    assert len(set(cls.param_names())) == len(cls.params)
    assert len(set(cls.mate_names())) == len(cls.mates)
    assert len({m.tag for m in cls.mates}) == len(cls.mates)

    for m in cls.mates:
        assert m.description.strip(), f"mate {m.name} 缺少給 AI 讀的說明"
    for p in cls.params:
        assert p.description.strip(), f"參數 {p.name} 缺少說明"
        assert p.min <= p.default <= p.max


@pytest.mark.parametrize("cls", MODULE_CLASSES, ids=_ids)
def test_defaults_pass_validation(cls: type[ModuleBase]) -> None:
    """預設值必須是一組彼此相容的合法參數。"""
    assert cls.validate_params() == []
    assert cls.validate_params(**cls.defaults()) == []


@pytest.mark.parametrize("cls", MODULE_CLASSES, ids=_ids)
def test_summary_round_trips_as_json(cls: type[ModuleBase]) -> None:
    """型錄必須可序列化——之後要餵給前端與 L2/L3。"""
    summary = cls.summary()
    assert isinstance(summary, ModuleSummary)
    restored = ModuleSummary.model_validate_json(summary.model_dump_json())
    assert restored == summary
    assert restored.id == cls.id


# ---------------------------------------------------------------------------
# 建構與 mate 標記
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("cls", MODULE_CLASSES, ids=_ids)
def test_build_with_defaults(
    cls: type[ModuleBase], default_parts: dict[str, cq.Workplane]
) -> None:
    part = default_parts[cls.id]
    assert isinstance(part, cq.Workplane)
    solids = part.solids().vals()
    assert len(solids) == 1, "模組必須是單一實體"
    assert part.val().isValid(), "OCCT 有效性檢查未通過（非 watertight）"
    assert part.val().Volume() > 0


@pytest.mark.parametrize("cls", MODULE_CLASSES, ids=_ids)
def test_every_declared_mate_is_tagged(
    cls: type[ModuleBase], default_parts: dict[str, cq.Workplane]
) -> None:
    """★ 核心契約：每個宣告的 mate 都要能在成品上被 tag 選取到。"""
    part = default_parts[cls.id]
    for mate in cls.mates:
        shapes = cls.mate_shapes(part, mate.name)
        assert len(shapes) == 1, (
            f"{cls.id}.{mate.name} 選到 {len(shapes)} 個幾何，"
            "約束求解只會取第一個，必須收斂成單一幾何"
        )
        assert shape_matches_mate(shapes[0], mate.type), (
            f"{cls.id}.{mate.name} 宣告為 {mate.type.value}，"
            f"實際是 {type(shapes[0]).__name__}/{shapes[0].geomType()}"
        )


@pytest.mark.parametrize("cls", MODULE_CLASSES, ids=_ids)
def test_mate_normal_hint_matches_geometry(
    cls: type[ModuleBase], default_parts: dict[str, cq.Workplane]
) -> None:
    """``normal_hint`` 是 L4 判斷貼合方向的依據，必須與實際幾何一致。"""
    part = default_parts[cls.id]
    for mate in cls.mates:
        if mate.normal_hint is None:
            continue
        actual = mate_direction(cls.mate_shapes(part, mate.name)[0])
        if actual is None:  # 例如 POINT mate 標在頂點上，沒有方向可言
            continue
        expected = cq.Vector(*HINT_VECTORS[mate.normal_hint])
        dot = actual.normalized().dot(expected)
        if mate.type is MateType.PLANE:
            assert dot == pytest.approx(1.0, abs=1e-3), (
                f"{cls.id}.{mate.name} 宣告 {mate.normal_hint}，實際法線相反或不符"
            )
        else:
            assert abs(dot) == pytest.approx(1.0, abs=1e-3)


@pytest.mark.parametrize("cls", MODULE_CLASSES, ids=_ids)
def test_mate_shapes_are_on_the_part(
    cls: type[ModuleBase], default_parts: dict[str, cq.Workplane]
) -> None:
    """tag 到的幾何必須落在實體的包絡內，不能是殘留自舊實體的孤兒面。"""
    part = default_parts[cls.id]
    box = part.val().BoundingBox()
    tol = 1e-6
    for mate in cls.mates:
        c = cls.mate_shapes(part, mate.name)[0].Center()
        assert box.xmin - tol <= c.x <= box.xmax + tol
        assert box.ymin - tol <= c.y <= box.ymax + tol
        assert box.zmin - tol <= c.z <= box.zmax + tol


@pytest.mark.parametrize("cls", MODULE_CLASSES, ids=_ids)
def test_build_is_deterministic(cls: type[ModuleBase]) -> None:
    """同樣參數必須 tag 到同一個幾何，否則組立結果不可重現。"""
    module = REGISTRY.get(cls.id)
    first, second = module.build(), module.build()
    assert first.val().Volume() == pytest.approx(second.val().Volume(), rel=1e-9)
    for mate in cls.mates:
        c1 = cls.mate_shapes(first, mate.name)[0].Center()
        c2 = cls.mate_shapes(second, mate.name)[0].Center()
        assert c1.toTuple() == pytest.approx(c2.toTuple(), abs=1e-9), (
            f"{cls.id}.{mate.name} 兩次建構 tag 到不同幾何"
        )


@pytest.mark.parametrize("cls", MODULE_CLASSES, ids=_ids)
def test_unknown_mate_name_lists_the_whitelist(cls: type[ModuleBase]) -> None:
    """P3：引用不存在的 mate 要立刻失敗，且錯誤訊息附上可用清單。"""
    with pytest.raises(KeyError) as exc:
        cls.mate("definitely_not_a_mate")
    message = str(exc.value)
    assert "definitely_not_a_mate" in message
    for name in cls.mate_names():
        assert name in message


# ---------------------------------------------------------------------------
# 參數驗證
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("cls", MODULE_CLASSES, ids=_ids)
def test_unknown_param_is_rejected(cls: type[ModuleBase]) -> None:
    violations = cls.validate_params(no_such_param=1.0)
    assert violations
    assert "no_such_param" in violations[0]
    for name in cls.param_names():  # 錯誤訊息要附上可用參數
        assert name in violations[0]

    with pytest.raises(ParamValidationError):
        REGISTRY.get(cls.id).build(no_such_param=1.0)


@pytest.mark.parametrize("cls", MODULE_CLASSES, ids=_ids)
def test_out_of_range_param_is_rejected(cls: type[ModuleBase]) -> None:
    """★ 核心契約：超出範圍會被 validate_params 擋下，build 直接拋錯。"""
    module = REGISTRY.get(cls.id)
    for spec in cls.params:
        span = max(spec.max - spec.min, 1.0)
        for bad in (spec.min - span * 0.1 - 1.0, spec.max + span * 0.1 + 1.0):
            violations = cls.validate_params(**{spec.name: bad})
            assert violations, f"{cls.id}.{spec.name}={bad} 應該要被擋下"
            assert spec.name in violations[0]
            with pytest.raises(ParamValidationError) as exc:
                module.build(**{spec.name: bad})
            assert spec.name in str(exc.value)


@pytest.mark.parametrize("cls", MODULE_CLASSES, ids=_ids)
def test_range_check_is_inclusive_at_boundaries(cls: type[ModuleBase]) -> None:
    """min / max 是閉區間，邊界值不該被範圍檢查誤殺。

    這裡只驗單一參數的範圍檢查。邊界值是否與其他參數相容是
    ``extra_checks`` 的職責（例如 20 系列鋁擠型配不上 10mm 深的槽），
    那屬於各模組自己的測試。
    """
    for spec in cls.params:
        assert spec.check(spec.min) is None, f"{cls.id}.{spec.name} 拒絕了下限值"
        assert spec.check(spec.max) is None, f"{cls.id}.{spec.name} 拒絕了上限值"
        assert spec.check(spec.default) is None


@pytest.mark.parametrize("cls", MODULE_CLASSES, ids=_ids)
@pytest.mark.parametrize("bad", ["300", None, True, float("nan"), float("inf")], ids=repr)
def test_non_numeric_param_is_rejected(cls: type[ModuleBase], bad: object) -> None:
    """LLM 很容易送出字串、布林或 NaN，必須擋在進 CadQuery 之前。"""
    name = cls.param_names()[0]
    violations = cls.validate_params(**{name: bad})
    assert violations, f"{name}={bad!r} 應該要被擋下"
    assert name in violations[0]
    with pytest.raises(ParamValidationError):
        REGISTRY.get(cls.id).build(**{name: bad})


@pytest.mark.parametrize("cls", MODULE_CLASSES, ids=_ids)
def test_resolve_params_fills_defaults(cls: type[ModuleBase]) -> None:
    resolved = cls.resolve_params()
    assert resolved == cls.defaults()
    assert set(resolved) == set(cls.param_names())


# ---------------------------------------------------------------------------
# 守門機制本身：故意寫壞的模組必須被抓出來
# ---------------------------------------------------------------------------


class _ForgotToTag(ModuleBase):
    """反面教材：宣告了 mate 卻沒 tag。"""

    id = "_broken_forgot_tag"
    display_name = "漏 tag 的模組"
    category = "測試"
    params = [
        ParamSpec(
            name="size", unit="mm", default=10.0, min=1.0, max=100.0, description="邊長"
        )
    ]
    mates = [
        MateDef(name="top", tag="mate_top", type=MateType.PLANE, description="上表面")
    ]
    keywords = ["test"]

    def _build(self, **params: float) -> cq.Workplane:
        return cq.Workplane(obj=cq.Workplane("XY").box(10, 10, 10).val())


class _WrongGeometry(_ForgotToTag):
    """反面教材：宣告 Plane 卻 tag 到圓柱面。"""

    id = "_broken_wrong_geometry"

    def _build(self, **params: float) -> cq.Workplane:
        solid = cq.Workplane("XY").box(20, 20, 20).faces(">Z").hole(5)
        part = cq.Workplane(obj=solid.val())
        part.faces("%CYLINDER").tag("mate_top")
        return part


def test_missing_tag_fails_at_build_time() -> None:
    with pytest.raises(MateNotTaggedError) as exc:
        _ForgotToTag().build()
    assert "mate_top" in str(exc.value)


def test_wrong_geometry_type_fails_at_build_time() -> None:
    with pytest.raises(MateNotTaggedError) as exc:
        _WrongGeometry().build()
    assert "Plane" in str(exc.value)
