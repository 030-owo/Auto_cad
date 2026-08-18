"""底板 ``base_plate``：矩形板 + 四角固定孔。

座標系（模組區域座標）::

        +Y
         │        ┌───────────────────┐  ← top（+Z，上安裝面）
         │        │ o               o │
         └──── +X │         ·         │  · = center_top
                  │ o               o │
                  └───────────────────┘
                  ↑ 板厚 thickness，底面貼齊 z = 0

* X 方向長 ``length``、Y 方向寬 ``width``，在 XY 平面上置中。
* 底面落在 ``z = 0``，因此 ``bottom`` 可以直接對地面/機台做 Plane 約束，
  組立時不必再補一個厚度的位移。
* 四角固定孔為貫穿孔，孔中心距兩邊各 ``hole_inset``。
"""

from __future__ import annotations

import cadquery as cq

from core.schemas import MateDef, MateType, ParamSpec
from library.base import ModuleBase, nearest_face, tag_unique
from library.registry import register

#: 孔邊到板邊、孔與孔之間的最小殘料，低於此值視為破邊
MIN_EDGE = 2.0

#: (mate 名稱後綴, X 方向符號, Y 方向符號)
_CORNERS: tuple[tuple[str, int, int], ...] = (
    ("xp_yp", +1, +1),
    ("xp_yn", +1, -1),
    ("xn_yp", -1, +1),
    ("xn_yn", -1, -1),
)


@register
class BasePlate(ModuleBase):
    """底板 / 安裝板。"""

    id = "base_plate_v1"
    display_name = "底板"
    category = "結構"
    version = "1.0.0"
    description = "矩形安裝底板，四角貫穿固定孔，作為整台機構的基準件。"
    keywords = [
        "底板",
        "基板",
        "安裝板",
        "基座",
        "base plate",
        "mounting plate",
        "baseplate",
    ]

    params = [
        ParamSpec(
            name="length",
            unit="mm",
            default=300.0,
            min=50.0,
            max=1200.0,
            step=5.0,
            description="X 方向長度",
        ),
        ParamSpec(
            name="width",
            unit="mm",
            default=200.0,
            min=50.0,
            max=1200.0,
            step=5.0,
            description="Y 方向寬度",
        ),
        ParamSpec(
            name="thickness",
            unit="mm",
            default=15.0,
            min=5.0,
            max=60.0,
            step=1.0,
            description="板厚（Z 方向），影響剛性與重量",
        ),
        ParamSpec(
            name="hole_dia",
            unit="mm",
            default=9.0,
            min=3.0,
            max=26.0,
            step=0.5,
            description="四角固定孔直徑，通常取螺絲通孔（M8 → 9）",
        ),
        ParamSpec(
            name="hole_inset",
            unit="mm",
            default=20.0,
            min=8.0,
            max=150.0,
            step=1.0,
            description="孔中心距板邊的距離（X、Y 共用）",
        ),
    ]

    mates = [
        MateDef(
            name="top",
            tag="mate_top",
            type=MateType.PLANE,
            normal_hint="+Z",
            description="上安裝面，法線 +Z。其他模組的底面通常貼在這裡。",
        ),
        MateDef(
            name="bottom",
            tag="mate_bottom",
            type=MateType.PLANE,
            normal_hint="-Z",
            description="底面，法線 -Z，位於 z=0。落地面，通常對這個面下 Fixed。",
        ),
        MateDef(
            name="center_top",
            tag="mate_center_top",
            type=MateType.POINT,
            normal_hint="+Z",
            description="上表面幾何中心點，用於把其他模組對中在板中央。",
        ),
        MateDef(
            name="hole_xp_yp",
            tag="mate_hole_xp_yp",
            type=MateType.AXIS,
            normal_hint="+Z",
            description="+X +Y 角固定孔的軸線（貫穿孔）。",
        ),
        MateDef(
            name="hole_xp_yn",
            tag="mate_hole_xp_yn",
            type=MateType.AXIS,
            normal_hint="+Z",
            description="+X -Y 角固定孔的軸線（貫穿孔）。",
        ),
        MateDef(
            name="hole_xn_yp",
            tag="mate_hole_xn_yp",
            type=MateType.AXIS,
            normal_hint="+Z",
            description="-X +Y 角固定孔的軸線（貫穿孔）。",
        ),
        MateDef(
            name="hole_xn_yn",
            tag="mate_hole_xn_yn",
            type=MateType.AXIS,
            normal_hint="+Z",
            description="-X -Y 角固定孔的軸線（貫穿孔）。",
        ),
    ]

    # -- 跨參數檢查 --------------------------------------------------------

    @classmethod
    def extra_checks(cls, p: dict[str, float]) -> list[str]:
        problems: list[str] = []
        radius = p["hole_dia"] / 2.0
        inset = p["hole_inset"]

        min_inset = radius + MIN_EDGE
        if inset < min_inset:
            problems.append(
                f"hole_inset={inset}mm 太小：孔徑 {p['hole_dia']}mm 需要 "
                f"hole_inset ≥ {min_inset}mm（孔緣至板邊留 {MIN_EDGE}mm），否則破邊"
            )

        short_side = min(p["length"], p["width"])
        max_inset = short_side / 2.0 - radius - MIN_EDGE
        if inset > max_inset:
            problems.append(
                f"hole_inset={inset}mm 太大：短邊 {short_side}mm 下最多 "
                f"{max_inset:.1f}mm，否則兩側的孔會在板中央重疊"
            )

        if p["thickness"] > short_side / 2.0:
            problems.append(
                f"thickness={p['thickness']}mm 相對於短邊 {short_side}mm 過厚，"
                "這已經不是板件而是塊材，請確認選型"
            )
        return problems

    # -- 建模 --------------------------------------------------------------

    def _build(self, **params: float) -> cq.Workplane:
        length = params["length"]
        width = params["width"]
        thickness = params["thickness"]
        hole_dia = params["hole_dia"]
        inset = params["hole_inset"]

        hole_pts = [
            (sx * (length / 2.0 - inset), sy * (width / 2.0 - inset))
            for _, sx, sy in _CORNERS
        ]

        plate = cq.Workplane("XY").box(
            length, width, thickness, centered=(True, True, False)
        )
        # 直接在全域座標系造出鑽頭再 cut，避免 workplane 的局部軸向不確定性
        drills = (
            cq.Workplane("XY", origin=(0, 0, -1.0))
            .pushPoints(hole_pts)
            .circle(hole_dia / 2.0)
            .extrude(thickness + 2.0)
        )
        solid = plate.cut(drills)

        # 幾何完成後才標記：先 tag 再切削的話，tag 會留在被丟棄的舊實體上
        part = cq.Workplane(obj=solid.val())

        tag_unique(part.faces(">Z"), "mate_top")
        tag_unique(part.faces("<Z"), "mate_bottom")
        part.newObject([cq.Vertex.makeVertex(0.0, 0.0, thickness)]).tag("mate_center_top")

        for (suffix, _, _), (x, y) in zip(_CORNERS, hole_pts, strict=True):
            tag_unique(nearest_face(part, (x, y, thickness / 2.0)), f"mate_hole_{suffix}")

        return part
