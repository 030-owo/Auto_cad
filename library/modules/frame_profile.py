"""鋁擠型支架 ``frame_profile``：方形截面 + 四面 T 槽 + 中心攻牙孔。

座標系（模組區域座標）::

    截面（XY 平面，於原點置中）        長度方向
      ┌──┐   ┌──┐                       z = length ── end_b
      │  └───┘  │  ← slot_y_pos              ▲
      ├─┐  ⊙  ┌─┤  ⊙ = 中心孔 bore           │  axis
      │ │     │ │                            │
      └──┬───┬──┘  ← slot_y_neg          z = 0 ──── end_a
         └───┘

* 截面為 ``size × size`` 正方形，於 XY 平面置中；沿 +Z 擠出 ``length``。
* 四個側面各一條 T 槽（開口寬 ``slot_width``、頸深 ``slot_neck_depth``、
  總深 ``slot_depth``、內腔寬 ``slot_inner_width``）。
* 中心貫穿孔 ``bore_dia``，對應端面攻牙孔。

這是**簡化**截面：真實鋁擠型的內部肋條與圓角未建模。對「定位、干涉、
包絡尺寸」這些 L5 要驗的項目，簡化截面偏保守（外形一致、內部多料），
不影響判定；等真的要出圖採購時再換成型錄實際截面。
"""

from __future__ import annotations

import cadquery as cq

from core.schemas import MateDef, MateType, ParamSpec
from library.base import ModuleBase, nearest_face, tag_unique
from library.registry import register

#: 槽底/孔壁之間必須保留的最小殘料
MIN_WALL = 2.0

#: (mate 名稱後綴, 繞 Z 軸旋轉角度)。0° 的槽開在 +Y 面。
_SLOT_FACES: tuple[tuple[str, float], ...] = (
    ("y_pos", 0.0),
    ("x_neg", 90.0),
    ("y_neg", 180.0),
    ("x_pos", 270.0),
)

#: mate 名稱後綴 -> 取側面用的方向選擇器
_FACE_SELECTOR = {
    "y_pos": ">Y",
    "y_neg": "<Y",
    "x_pos": ">X",
    "x_neg": "<X",
}


@register
class FrameProfile(ModuleBase):
    """鋁擠型支架（方管型材）。"""

    id = "frame_profile_v1"
    display_name = "鋁擠型支架"
    category = "結構"
    version = "1.0.0"
    description = "方形斷面鋁擠型，四面 T 槽、中心攻牙孔，用於搭機架與支柱。"
    keywords = [
        "鋁擠型",
        "型材",
        "支架",
        "立柱",
        "機架",
        "aluminum extrusion",
        "profile",
        "t-slot",
        "frame",
    ]

    params = [
        ParamSpec(
            name="size",
            unit="mm",
            default=40.0,
            min=20.0,
            max=60.0,
            step=5.0,
            description="截面邊長（20/30/40/45/60 系列）",
        ),
        ParamSpec(
            name="length",
            unit="mm",
            default=300.0,
            min=20.0,
            max=3000.0,
            step=1.0,
            description="型材長度（沿 +Z）",
        ),
        ParamSpec(
            name="bore_dia",
            unit="mm",
            default=6.8,
            min=3.0,
            max=12.0,
            step=0.1,
            description="中心孔直徑，40 系列端面攻 M8 時取 6.8",
        ),
        ParamSpec(
            name="slot_width",
            unit="mm",
            default=8.0,
            min=4.0,
            max=12.0,
            step=0.5,
            description="T 槽開口寬度（決定可用的槽用螺帽規格）",
        ),
        ParamSpec(
            name="slot_neck_depth",
            unit="mm",
            default=5.0,
            min=1.5,
            max=12.0,
            step=0.5,
            description="開口段深度（表面到內腔頂）",
        ),
        ParamSpec(
            name="slot_depth",
            unit="mm",
            default=10.0,
            min=5.0,
            max=20.0,
            step=0.5,
            description="T 槽總深度（表面到內腔底）",
        ),
        ParamSpec(
            name="slot_inner_width",
            unit="mm",
            default=14.0,
            min=6.0,
            max=30.0,
            step=0.5,
            description="內腔寬度（容納槽用螺帽的部分）",
        ),
    ]

    mates = [
        MateDef(
            name="end_a",
            tag="mate_end_a",
            type=MateType.PLANE,
            normal_hint="-Z",
            description="起始端面，法線 -Z，位於 z=0。立柱時貼在底板上。",
        ),
        MateDef(
            name="end_b",
            tag="mate_end_b",
            type=MateType.PLANE,
            normal_hint="+Z",
            description="結束端面，法線 +Z，位於 z=length。",
        ),
        MateDef(
            name="axis",
            tag="mate_axis",
            type=MateType.AXIS,
            normal_hint="+Z",
            description="中心孔軸線，即型材長度方向的中心軸，用於同軸對位。",
        ),
        MateDef(
            name="slot_x_pos",
            tag="mate_slot_x_pos",
            type=MateType.PLANE,
            normal_hint="+X",
            description="+X 側 T 槽外表面，法線 +X。可掛載其他模組。",
        ),
        MateDef(
            name="slot_x_neg",
            tag="mate_slot_x_neg",
            type=MateType.PLANE,
            normal_hint="-X",
            description="-X 側 T 槽外表面，法線 -X。",
        ),
        MateDef(
            name="slot_y_pos",
            tag="mate_slot_y_pos",
            type=MateType.PLANE,
            normal_hint="+Y",
            description="+Y 側 T 槽外表面，法線 +Y。",
        ),
        MateDef(
            name="slot_y_neg",
            tag="mate_slot_y_neg",
            type=MateType.PLANE,
            normal_hint="-Y",
            description="-Y 側 T 槽外表面，法線 -Y。",
        ),
    ]

    # -- 跨參數檢查 --------------------------------------------------------

    @classmethod
    def extra_checks(cls, p: dict[str, float]) -> list[str]:
        problems: list[str] = []
        half = p["size"] / 2.0
        depth = p["slot_depth"]
        neck = p["slot_neck_depth"]
        inner_half = p["slot_inner_width"] / 2.0
        bore_r = p["bore_dia"] / 2.0

        if p["slot_inner_width"] < p["slot_width"]:
            problems.append(
                f"slot_inner_width={p['slot_inner_width']}mm 必須 ≥ "
                f"slot_width={p['slot_width']}mm，否則不成 T 形（螺帽塞不進去）"
            )
        if neck >= depth:
            problems.append(
                f"slot_neck_depth={neck}mm 必須 < slot_depth={depth}mm，否則沒有內腔"
            )
        if depth > half - MIN_WALL:
            problems.append(
                f"slot_depth={depth}mm 對 size={p['size']}mm 太深："
                f"最多 {half - MIN_WALL:.1f}mm，否則對向的兩條槽會鑿穿型材"
            )
        if inner_half > half - depth - MIN_WALL:
            problems.append(
                f"slot_inner_width={p['slot_inner_width']}mm 太寬："
                f"size={p['size']}mm / slot_depth={depth}mm 下最多 "
                f"{2 * (half - depth - MIN_WALL):.1f}mm，否則相鄰兩條槽的內腔會打通"
            )
        if bore_r > half - depth - MIN_WALL:
            problems.append(
                f"bore_dia={p['bore_dia']}mm 太大："
                f"size={p['size']}mm / slot_depth={depth}mm 下最多 "
                f"{2 * (half - depth - MIN_WALL):.1f}mm，否則中心孔會破進槽內腔"
            )
        if p["length"] < p["size"]:
            problems.append(
                f"length={p['length']}mm 小於截面 size={p['size']}mm，"
                "這不是型材而是墊塊，請確認選型"
            )
        return problems

    # -- 建模 --------------------------------------------------------------

    @staticmethod
    def _slot_cutter(
        size: float,
        length: float,
        slot_width: float,
        neck_depth: float,
        depth: float,
        inner_width: float,
    ) -> cq.Workplane:
        """建出 +Y 面那條 T 槽的切削體（沿 +Z 貫穿，兩端各外伸 1mm）。"""
        half = size / 2.0
        over = 1.0  # 讓切削體突出表面，避免共面布林運算

        neck_height = neck_depth + over
        neck_center_y = half + over - neck_height / 2.0

        cavity_height = depth - neck_depth
        cavity_center_y = half - neck_depth - cavity_height / 2.0

        neck = (
            cq.Workplane("XY", origin=(0, 0, -over))
            .moveTo(0, neck_center_y)
            .rect(slot_width, neck_height)
            .extrude(length + 2 * over)
        )
        cavity = (
            cq.Workplane("XY", origin=(0, 0, -over))
            .moveTo(0, cavity_center_y)
            .rect(inner_width, cavity_height)
            .extrude(length + 2 * over)
        )
        return neck.union(cavity)

    def _build(self, **params: float) -> cq.Workplane:
        size = params["size"]
        length = params["length"]
        bore_dia = params["bore_dia"]

        stock = cq.Workplane("XY").rect(size, size).extrude(length)

        bore = (
            cq.Workplane("XY", origin=(0, 0, -1.0))
            .circle(bore_dia / 2.0)
            .extrude(length + 2.0)
        )
        solid = stock.cut(bore)

        cutter = self._slot_cutter(
            size=size,
            length=length,
            slot_width=params["slot_width"],
            neck_depth=params["slot_neck_depth"],
            depth=params["slot_depth"],
            inner_width=params["slot_inner_width"],
        )
        for _, angle in _SLOT_FACES:
            rotated = cutter.rotate((0, 0, 0), (0, 0, 1), angle)
            solid = solid.cut(rotated)

        part = cq.Workplane(obj=solid.val())

        tag_unique(part.faces("<Z"), "mate_end_a")
        tag_unique(part.faces(">Z"), "mate_end_b")
        tag_unique(nearest_face(part, (0.0, 0.0, length / 2.0)), "mate_axis")

        # T 槽把每個側面切成兩條共面長條，tag_unique 以幾何中心排序取其一，
        # 確保同樣參數每次都 tag 到同一條，組立結果可重現。
        for suffix, _ in _SLOT_FACES:
            tag_unique(part.faces(_FACE_SELECTOR[suffix]), f"mate_slot_{suffix}")

        return part
