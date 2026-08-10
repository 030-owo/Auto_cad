"""L0 零件庫地基：``ModuleBase`` 抽象類別與 mate 標記機制。

這一層是整個專案唯一產生幾何的地方（P1：AI 不生成幾何）。
每個模組類別負責三件事：

1. 宣告 ``params``（可調參數與合法範圍）與 ``mates``（具名裝配接口白名單）
2. 在 ``_build()`` 內建出實體，並對**每一個**宣告的 mate 呼叫 ``.tag()``
3. 用 ``extra_checks()`` 補上跨參數的合理性檢查

``ModuleBase.build()`` 會在回傳前逐一檢查 mate 是否真的被 tag、
而且幾何型別對得上（平面接口不能指到圓柱面）。任何模組漏 tag，
在 build 當下就炸掉，不會拖到 L4 組裝時才變成一句沒頭沒尾的求解失敗（P5）。
"""

from __future__ import annotations

import abc
from collections.abc import Sequence
from typing import Any, ClassVar

import cadquery as cq
from cadquery.selectors import NearestToPointSelector
from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface

from core.schemas import MateDef, MateType, ModuleSummary, ParamSpec

__all__ = [
    "HINT_VECTORS",
    "MateNotTaggedError",
    "ModuleBase",
    "ModuleDefinitionError",
    "ModuleError",
    "ParamValidationError",
    "mate_direction",
    "nearest_face",
    "shape_matches_mate",
    "tag_unique",
]

#: ``MateDef.normal_hint`` 字串對應的單位向量
HINT_VECTORS: dict[str, tuple[float, float, float]] = {
    "+X": (1.0, 0.0, 0.0),
    "-X": (-1.0, 0.0, 0.0),
    "+Y": (0.0, 1.0, 0.0),
    "-Y": (0.0, -1.0, 0.0),
    "+Z": (0.0, 0.0, 1.0),
    "-Z": (0.0, 0.0, -1.0),
}


class ModuleError(Exception):
    """零件庫相關錯誤的基底。"""


class ModuleDefinitionError(ModuleError):
    """模組類別本身宣告有誤（重複的 mate 名稱、缺少 id 等）。"""


class ParamValidationError(ModuleError):
    """參數不合法。``violations`` 保留逐條訊息，供 L3 重試時回饋。"""

    def __init__(self, module_id: str, violations: Sequence[str]) -> None:
        self.module_id = module_id
        self.violations = list(violations)
        joined = "\n  - ".join(self.violations)
        super().__init__(f"{module_id} 參數不合法：\n  - {joined}")


class MateNotTaggedError(ModuleError):
    """宣告了 mate 卻沒在 ``_build()`` 內 tag 出對應幾何。"""


# ---------------------------------------------------------------------------
# 幾何型別與 mate 型別的對應
# ---------------------------------------------------------------------------

#: 各 mate 型別可接受的 (Shape 類別名, geomType) 組合。
#: 對應 CadQuery ``Assembly.constrain()`` 實際吃得下的幾何。
_ACCEPTED: dict[MateType, set[tuple[str, str]]] = {
    MateType.PLANE: {("Face", "PLANE")},
    MateType.AXIS: {
        ("Face", "PLANE"),  # 用面法線當軸向
        ("Face", "CYLINDER"),
        ("Face", "CONE"),
        ("Edge", "CIRCLE"),
        ("Edge", "LINE"),
    },
    MateType.POINT: {("Vertex", "Vertex"), ("Face", "PLANE"), ("Edge", "CIRCLE")},
}


def shape_matches_mate(shape: cq.Shape, mate_type: MateType) -> bool:
    """檢查一個幾何是否能拿來做指定型別的約束。"""
    if mate_type is MateType.FIXED:
        return True
    kind = type(shape).__name__
    geom = shape.geomType() if hasattr(shape, "geomType") else kind
    return (kind, geom) in _ACCEPTED[mate_type]


def mate_direction(shape: cq.Shape) -> cq.Vector | None:
    """取出幾何的特徵方向：平面法線 / 圓柱軸 / 直線方向 / 圓的軸。

    回傳 ``None`` 表示該幾何沒有單一特徵方向（例如頂點）。
    ``normal_hint`` 的驗證與後續的孔位對齊檢查都靠這個。
    """
    geom = shape.geomType() if hasattr(shape, "geomType") else None

    if isinstance(shape, cq.Face):
        if geom == "PLANE":
            return shape.normalAt()
        if geom in ("CYLINDER", "CONE"):
            surface = BRepAdaptor_Surface(shape.wrapped)
            axis = (
                surface.Cylinder().Axis().Direction()
                if geom == "CYLINDER"
                else surface.Cone().Axis().Direction()
            )
            return cq.Vector(axis.X(), axis.Y(), axis.Z())
    elif isinstance(shape, cq.Edge):
        if geom == "LINE":
            direction = shape.endPoint() - shape.startPoint()
            return direction.normalized() if direction.Length > 0 else None
        if geom == "CIRCLE":
            axis = BRepAdaptor_Curve(shape.wrapped).Circle().Axis().Direction()
            return cq.Vector(axis.X(), axis.Y(), axis.Z())
    return None


# ---------------------------------------------------------------------------
# 標記輔助
# ---------------------------------------------------------------------------


def _center_key(shape: cq.Shape) -> tuple[float, float, float]:
    c = shape.Center()
    return (round(c.x, 6), round(c.y, 6), round(c.z, 6))


def tag_unique(selection: cq.Workplane, tag: str) -> cq.Workplane:
    """把選取結果收斂成**單一**幾何後 tag。

    為什麼需要這個：``faces(">X")`` 之類的方向選擇器會把所有共面的候選
    一起回傳（例如鋁擠型的側面被 T 槽切成兩條共面長條）。
    CadQuery 的約束查詢只取第一個，順序卻不保證穩定。這裡用幾何中心排序
    取最小者，讓同樣的參數永遠 tag 到同一個面，組立結果才可重現。

    :return: 被 tag 的（單一幾何）Workplane。
    """
    shapes = selection.vals()
    if not shapes:
        raise MateNotTaggedError(f"tag {tag!r} 的選取結果是空的，無法標記")
    chosen = min(shapes, key=_center_key)
    return selection.newObject([chosen]).tag(tag)


def nearest_face(
    part: cq.Workplane, point: tuple[float, float, float], selector: str = "%CYLINDER"
) -> cq.Workplane:
    """從 ``part`` 取出最接近 ``point`` 的面（預設只找圓柱面）。

    用於標記特定孔位：孔的圓柱面中心就是孔中心，比用方向選擇器可靠。
    """
    return part.faces(selector).faces(NearestToPointSelector(point))


# ---------------------------------------------------------------------------
# ModuleBase
# ---------------------------------------------------------------------------


class ModuleBase(abc.ABC):
    """所有參數化模組的抽象基底。

    子類別必須宣告 ``id`` / ``display_name`` / ``category`` / ``params`` /
    ``mates``，並實作 ``_build()``。
    """

    id: ClassVar[str]
    display_name: ClassVar[str]
    category: ClassVar[str]
    version: ClassVar[str] = "1.0.0"
    description: ClassVar[str] = ""
    params: ClassVar[Sequence[ParamSpec]] = ()
    mates: ClassVar[Sequence[MateDef]] = ()
    keywords: ClassVar[Sequence[str]] = ()

    # -- 類別宣告自檢 ------------------------------------------------------

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if getattr(cls, "id", None) is None:
            return  # 中介抽象類別，尚未定義 id
        cls._check_declaration()

    @classmethod
    def _check_declaration(cls) -> None:
        """在 import 時就抓出模組宣告的低級錯誤。"""
        if not cls.params:
            raise ModuleDefinitionError(f"{cls.__name__}: 至少要宣告一個參數")
        if not cls.mates:
            raise ModuleDefinitionError(f"{cls.__name__}: 至少要宣告一個 mate")

        for label, names in (
            ("參數名稱", [p.name for p in cls.params]),
            ("mate 名稱", [m.name for m in cls.mates]),
            ("mate tag", [m.tag for m in cls.mates]),
        ):
            dup = sorted({n for n in names if names.count(n) > 1})
            if dup:
                raise ModuleDefinitionError(f"{cls.__name__}: {label}重複 {dup}")

    # -- 型錄查詢 ----------------------------------------------------------

    @classmethod
    def param(cls, name: str) -> ParamSpec:
        for p in cls.params:
            if p.name == name:
                return p
        raise KeyError(f"{cls.id} 沒有參數 {name!r}；可用參數：{cls.param_names()}")

    @classmethod
    def param_names(cls) -> list[str]:
        return [p.name for p in cls.params]

    @classmethod
    def defaults(cls) -> dict[str, float]:
        return {p.name: p.default for p in cls.params}

    @classmethod
    def mate(cls, name: str) -> MateDef:
        """取得 mate 定義。查無此名時，錯誤訊息附上完整白名單（P3）。"""
        for m in cls.mates:
            if m.name == name:
                return m
        raise KeyError(
            f"{cls.id} 沒有名為 {name!r} 的 mate；可用 mate：{cls.mate_names()}"
        )

    @classmethod
    def mate_names(cls) -> list[str]:
        return [m.name for m in cls.mates]

    @classmethod
    def summary(cls) -> ModuleSummary:
        """可序列化型錄，供 registry 檢索與人工稽核。"""
        return ModuleSummary(
            id=cls.id,
            display_name=cls.display_name,
            category=cls.category,
            version=cls.version,
            description=cls.description.strip(),
            keywords=list(cls.keywords),
            params=list(cls.params),
            mates=list(cls.mates),
        )

    # -- 參數處理 ----------------------------------------------------------

    @classmethod
    def validate_params(cls, **params: Any) -> list[str]:
        """回傳違規訊息清單，空 list 代表通過。

        未提供的參數視為採用 default，不算違規。
        """
        violations: list[str] = []
        known = set(cls.param_names())

        unknown = sorted(set(params) - known)
        if unknown:
            violations.append(f"未知參數 {unknown}；{cls.id} 可用參數：{sorted(known)}")

        for spec in cls.params:
            if spec.name in params:
                msg = spec.check(params[spec.name])
                if msg:
                    violations.append(msg)

        if violations:
            # 數值本身就不合法時，跨參數檢查的結果只會是雜訊
            return violations

        merged = {**cls.defaults(), **{k: v for k, v in params.items() if k in known}}
        return list(cls.extra_checks(merged))

    @classmethod
    def extra_checks(cls, p: dict[str, float]) -> list[str]:
        """跨參數的合理性檢查（壁厚、孔距、干涉等）。

        ``p`` 已填滿所有參數且各自都在範圍內。子類別覆寫此方法。
        """
        return []

    @classmethod
    def resolve_params(cls, **params: Any) -> dict[str, float]:
        """填入預設值並驗證，不合法直接拋 :class:`ParamValidationError`。"""
        violations = cls.validate_params(**params)
        if violations:
            raise ParamValidationError(cls.id, violations)
        return {**cls.defaults(), **params}

    # -- 建構 --------------------------------------------------------------

    def build(self, **params: Any) -> cq.Workplane:
        """建出實體並保證所有 mate 都已 tag 好。

        子類別請實作 :meth:`_build`，不要覆寫這個方法——參數驗證與
        mate 檢查都掛在這裡。
        """
        resolved = self.resolve_params(**params)
        part = self._build(**resolved)

        if not isinstance(part, cq.Workplane):
            raise ModuleError(
                f"{self.id}._build() 必須回傳 cq.Workplane，收到 {type(part).__name__}"
            )
        solids = part.solids().vals()
        if len(solids) != 1:
            raise ModuleError(
                f"{self.id}._build() 必須回傳恰好一個實體，收到 {len(solids)} 個"
            )
        if not part.val().isValid():
            raise ModuleError(f"{self.id}: 建出的實體未通過 OCCT 有效性檢查")

        self.assert_mates_tagged(part)
        return part

    @abc.abstractmethod
    def _build(self, **params: float) -> cq.Workplane:
        """實際建模。參數已保證合法且齊全。

        必須對每個宣告的 mate 呼叫 ``.tag(mate.tag)``，
        且回傳的 Workplane 堆疊上要正好是一個實體。
        """
        raise NotImplementedError

    # -- mate 存取 ---------------------------------------------------------

    @classmethod
    def mate_workplane(cls, part: cq.Workplane, mate_name: str) -> cq.Workplane:
        """取回某個 mate 對應的 tagged Workplane。"""
        tag = cls.mate(mate_name).tag
        try:
            return part._getTagged(tag)
        except ValueError as exc:  # CadQuery 對未知 tag 拋 ValueError
            raise MateNotTaggedError(
                f"{cls.id}: mate {mate_name!r} 宣告的 tag {tag!r} 不存在於實體上，"
                f"請檢查 _build() 是否遺漏 .tag({tag!r})"
            ) from exc

    @classmethod
    def mate_shapes(cls, part: cq.Workplane, mate_name: str) -> list[cq.Shape]:
        return list(cls.mate_workplane(part, mate_name).vals())

    @classmethod
    def assert_mates_tagged(cls, part: cq.Workplane) -> None:
        """逐一檢查 mate：tag 存在、有幾何、型別對得上。"""
        for m in cls.mates:
            shapes = cls.mate_shapes(part, m.name)
            if not shapes:
                raise MateNotTaggedError(
                    f"{cls.id}: mate {m.name!r}（tag {m.tag!r}）沒有對應到任何幾何"
                )
            if len(shapes) != 1:
                raise MateNotTaggedError(
                    f"{cls.id}: mate {m.name!r} 對應到 {len(shapes)} 個幾何，"
                    "約束求解只會取其中一個；請用 tag_unique() 收斂成單一幾何"
                )
            shape = shapes[0]
            if not shape_matches_mate(shape, m.type):
                geom = shape.geomType() if hasattr(shape, "geomType") else "?"
                raise MateNotTaggedError(
                    f"{cls.id}: mate {m.name!r} 宣告為 {m.type.value}，"
                    f"卻 tag 到 {type(shape).__name__}/{geom}"
                )
            cls._assert_normal_hint(m, shape)

    @classmethod
    def _assert_normal_hint(cls, mate: MateDef, shape: cq.Shape) -> None:
        """``normal_hint`` 必須與實際幾何一致。

        L4 會照著 hint 決定要把哪兩個面對貼，所以它是承諾不是註解——
        寫錯方向比不寫更糟。平面要求連正負號都對得上；
        軸線只要求共線（OCCT 給的軸向正負是內部表示，沒有語意）。
        """
        if mate.normal_hint is None:
            return
        actual = mate_direction(shape)
        if actual is None:
            return
        expected = cq.Vector(*HINT_VECTORS[mate.normal_hint])
        dot = actual.normalized().dot(expected)
        aligned = dot > 0.999 if mate.type is MateType.PLANE else abs(dot) > 0.999
        if not aligned:
            raise MateNotTaggedError(
                f"{cls.id}: mate {mate.name!r} 宣告 normal_hint={mate.normal_hint}，"
                f"實際方向為 ({actual.x:.3f}, {actual.y:.3f}, {actual.z:.3f})"
            )

    def __repr__(self) -> str:  # pragma: no cover - 便利用
        return f"<{type(self).__name__} id={self.id!r} v{self.version}>"
