"""跨層資料契約（Pydantic v2）。

本檔是整個專案的通用語言：L0 零件庫、L1~L4 Agent、L5 驗證器之間
**只**透過這裡定義的模型溝通。任何一層若要新增欄位，先改這裡。

設計原則對應：

* P3 —— ``ConstraintSpec.a`` / ``b`` 只接受 ``<slot_id>.<mate_name>``，
  格式錯誤在 schema 層就被擋下，不會進入 CadQuery。
* P5 —— 所有模型 ``extra="forbid"``，多打一個欄位就報錯，
  錯誤能明確定位到是哪一層產出的資料有問題。

本檔**不得**匯入 cadquery 或任何 LLM SDK：它必須能在最輕量的環境
（例如前端的 schema 產生器、CI 的 lint job）單獨匯入。
"""

from __future__ import annotations

import math
import re
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

__all__ = [
    "IDENTIFIER_RE",
    "MATE_REF_RE",
    "NORMAL_HINTS",
    "AssemblySpec",
    "CheckResult",
    "ConstraintSpec",
    "MateDef",
    "MateType",
    "ModuleSlot",
    "ModuleSummary",
    "ParamSpec",
    "Question",
    "QuestionRound",
    "QuestionType",
    "ValidationReport",
    "validate_mate_whitelist",
]

#: 合法識別字（模組 id、slot_id、mate 名稱、參數名稱共用）
IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

#: 約束端點格式：``<slot_id>.<mate_name>``
MATE_REF_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)$")

#: ``MateDef.normal_hint`` 的合法值
NORMAL_HINTS = frozenset({"+X", "-X", "+Y", "-Y", "+Z", "-Z"})


class _Base(BaseModel):
    """所有契約模型的共同設定。"""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)


# ---------------------------------------------------------------------------
# 4.1 模組定義（L0）
# ---------------------------------------------------------------------------


class MateType(str, Enum):
    """裝配接口型別，對應 CadQuery ``Assembly.constrain()`` 的 kind。"""

    PLANE = "Plane"  # 面對面貼合（param = 間隙距離 mm）
    AXIS = "Axis"  # 軸對齊（param = 夾角 deg）
    POINT = "Point"  # 點重合（param = 距離 mm）
    FIXED = "Fixed"  # 固定不動，單邊約束

    @property
    def requires_partner(self) -> bool:
        """是否需要第二個端點 ``b``。``Fixed`` 是單邊約束。"""
        return self is not MateType.FIXED


class MateDef(_Base):
    """一個具名的裝配接口。

    ``name`` 是白名單的鍵——AI 只能引用這個名字（P3）；
    ``tag`` 是 CadQuery 內部的 tag 字串，模組 ``build()`` 必須實際呼叫
    ``.tag(tag)`` 標記對應幾何，否則 ``ModuleBase.build()`` 會直接拋錯。
    """

    name: str = Field(description='接口名稱，例 "carrier_top"')
    tag: str = Field(description="CadQuery 中的 tag 名")
    type: MateType
    description: str = Field(description="給 AI 讀的說明，寫清楚這個面/軸的用途與朝向")
    normal_hint: str | None = Field(default=None, description='方向提示，例 "+Z"')

    @field_validator("name", "tag")
    @classmethod
    def _identifier(cls, v: str) -> str:
        if not IDENTIFIER_RE.match(v):
            raise ValueError(f"必須是合法識別字（英數與底線、不可數字開頭）：{v!r}")
        return v

    @field_validator("normal_hint")
    @classmethod
    def _normal(cls, v: str | None) -> str | None:
        if v is not None and v not in NORMAL_HINTS:
            raise ValueError(
                f"normal_hint 必須是 {sorted(NORMAL_HINTS)} 之一，收到 {v!r}"
            )
        return v


class ParamSpec(_Base):
    """一個可調參數的定義與合法範圍。

    ``step`` 只作為前端 UI 的步進提示，**不**用於數值合法性判定
    （L3 給出 12.3 mm 而 step=0.5 時不算違規，避免無謂的重試）。
    """

    name: str
    unit: str = Field(description='"mm" / "kg" / "N" / "s" 等')
    default: float
    min: float
    max: float
    step: float | None = None
    description: str

    @field_validator("name")
    @classmethod
    def _identifier(cls, v: str) -> str:
        if not IDENTIFIER_RE.match(v):
            raise ValueError(f"參數名稱必須是合法識別字：{v!r}")
        return v

    @field_validator("step")
    @classmethod
    def _positive_step(cls, v: float | None) -> float | None:
        if v is not None and v <= 0:
            raise ValueError(f"step 必須為正數，收到 {v}")
        return v

    @model_validator(mode="after")
    def _range_sane(self) -> ParamSpec:
        if self.min > self.max:
            raise ValueError(f"{self.name}: min({self.min}) 不得大於 max({self.max})")
        if not (self.min <= self.default <= self.max):
            raise ValueError(
                f"{self.name}: default({self.default}) 必須落在 [{self.min}, {self.max}]"
            )
        return self

    def check(self, value: Any) -> str | None:
        """檢查單一數值，回傳違規訊息；合法則回傳 ``None``。"""
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return f"{self.name}: 必須是數值，收到 {type(value).__name__} ({value!r})"
        if not math.isfinite(value):
            # NaN 與任何數的比較都是 False，範圍檢查抓不到，必須先擋
            return f"{self.name}: 必須是有限數值，收到 {value!r}"
        if value < self.min or value > self.max:
            return (
                f"{self.name}={value}{self.unit} 超出允許範圍 "
                f"[{self.min}, {self.max}]{self.unit}（{self.description}）"
            )
        return None


class ModuleSummary(_Base):
    """模組的可序列化摘要，供 registry 檢索與（未來）餵給 LLM。

    幾何不在這裡——這只是型錄。
    """

    id: str
    display_name: str
    category: str
    version: str
    description: str = ""
    keywords: list[str] = Field(default_factory=list)
    params: list[ParamSpec] = Field(default_factory=list)
    mates: list[MateDef] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 4.2 釐清問題（L1 → 前端）
# ---------------------------------------------------------------------------


class QuestionType(str, Enum):
    SINGLE = "single_select"
    MULTI = "multi_select"
    NUMBER = "number"
    BOOL = "boolean"
    # 注意：刻意不提供自由文字輸入——答案必須可直接轉成參數或分支條件。


class Question(_Base):
    """一題釐清問題。

    ``depends_on`` 是**同一輪內**的條件顯示——前端拿到一輪的 JSON 就要能
    自行決定哪些題目該出現，因此它只能指向本輪的題目 id。
    跨輪的分支請用「下一輪出哪些題目」來表達，那是 L1 的職責。
    """

    id: str
    text: str
    type: QuestionType
    options: list[str] | None = None
    unit: str | None = None
    min: float | None = None
    max: float | None = None
    default: float | str | None = None
    depends_on: dict[str, Any] | None = Field(
        default=None, description='條件顯示 {"q_id": "expected_value"}'
    )
    why: str = Field(description="為什麼問這題，顯示在提示框")

    @field_validator("id")
    @classmethod
    def _identifier(cls, v: str) -> str:
        if not IDENTIFIER_RE.match(v):
            raise ValueError(f"題目 id 必須是合法識別字：{v!r}")
        return v

    @model_validator(mode="after")
    def _shape_matches_type(self) -> Question:
        is_select = self.type in (QuestionType.SINGLE, QuestionType.MULTI)
        if is_select:
            if not self.options:
                raise ValueError(f"{self.id}: {self.type.value} 必須提供 options")
            if len(set(self.options)) != len(self.options):
                raise ValueError(f"{self.id}: options 不得重複")
            if isinstance(self.default, str) and self.default not in self.options:
                raise ValueError(f"{self.id}: default {self.default!r} 不在 options 內")
        elif self.options:
            raise ValueError(f"{self.id}: {self.type.value} 不應提供 options")

        if self.type is QuestionType.NUMBER:
            if self.min is None or self.max is None:
                raise ValueError(f"{self.id}: number 題必須提供 min 與 max")
            if self.min > self.max:
                raise ValueError(f"{self.id}: min 不得大於 max")
            if isinstance(self.default, (int, float)) and not (
                self.min <= self.default <= self.max
            ):
                raise ValueError(f"{self.id}: default 超出 [min, max]")
        elif self.min is not None or self.max is not None:
            raise ValueError(f"{self.id}: 只有 number 題可以有 min / max")

        if self.type is QuestionType.BOOL and isinstance(self.default, str):
            raise ValueError(f"{self.id}: boolean 題的 default 不得為字串")
        return self


class QuestionRound(_Base):
    round: int = Field(ge=1)
    questions: list[Question]
    is_final: bool

    @model_validator(mode="after")
    def _unique_ids(self) -> QuestionRound:
        ids = [q.id for q in self.questions]
        dup = sorted({i for i in ids if ids.count(i) > 1})
        if dup:
            raise ValueError(f"同一輪內題目 id 重複：{dup}")
        for q in self.questions:
            if q.depends_on:
                unknown = [k for k in q.depends_on if k not in ids]
                if unknown:
                    raise ValueError(
                        f"{q.id}: depends_on 指向本輪不存在的題目 {unknown}；"
                        f"本輪可用題目：{ids}"
                    )
        return self


# ---------------------------------------------------------------------------
# 4.3 機構規格（L2 / L3 / L4）
# ---------------------------------------------------------------------------


class ModuleSlot(_Base):
    """組立中的一個「位置」，綁定一個模組與一組參數。"""

    slot_id: str = Field(description='組立內唯一，例 "slide_main"')
    module_id: str = Field(description='零件庫模組 id，例 "linear_slide_v1"')
    params: dict[str, float] = Field(default_factory=dict)
    reason: str = Field(default="", description="選型理由，供人工稽核")

    @field_validator("slot_id")
    @classmethod
    def _identifier(cls, v: str) -> str:
        if not IDENTIFIER_RE.match(v):
            raise ValueError(f"slot_id 必須是合法識別字：{v!r}")
        return v


class ConstraintSpec(_Base):
    """一條裝配約束。

    ``a`` / ``b`` 只能是 ``<slot_id>.<mate_name>``，且必須存在於對應模組的
    mates 白名單（白名單比對需要零件庫，見 :func:`validate_mate_whitelist`）。

    與 v0.1 文件的差異：``b`` 改為 optional。``Fixed`` 是單邊約束，
    語意上沒有第二個端點；強迫填 ``b`` 只會逼 AI 亂編一個名字。
    """

    type: MateType
    a: str = Field(description='"slide_main.carrier_top"')
    b: str | None = Field(default=None, description='"gripper_1.base"；Fixed 時留空')
    param: float | None = Field(
        default=None, description="Plane=間隙 mm、Axis=夾角 deg、Point=距離 mm"
    )

    @field_validator("a", "b")
    @classmethod
    def _mate_ref(cls, v: str | None) -> str | None:
        if v is None:
            return v
        if not MATE_REF_RE.match(v):
            raise ValueError(
                f"約束端點格式錯誤：{v!r}，必須是 <slot_id>.<mate_name>"
                "（僅英數與底線，不可含座標或運算式）"
            )
        return v

    @model_validator(mode="after")
    def _partner_rules(self) -> ConstraintSpec:
        if self.type.requires_partner:
            if self.b is None:
                raise ValueError(f"{self.type.value} 約束必須提供 b")
            if self.a == self.b:
                raise ValueError(f"約束兩端不得相同：{self.a}")
            if self.a_slot == self.b_slot:
                raise ValueError(
                    f"約束兩端不得屬於同一個 slot（{self.a_slot}）：{self.a} / {self.b}"
                )
        elif self.b is not None:
            raise ValueError(
                f"{self.type.value} 是單邊約束，不得提供 b（收到 {self.b!r}）"
            )
        return self

    @staticmethod
    def _split(ref: str) -> tuple[str, str]:
        m = MATE_REF_RE.match(ref)
        assert m is not None  # 已由 field_validator 保證
        return m.group(1), m.group(2)

    @property
    def a_slot(self) -> str:
        return self._split(self.a)[0]

    @property
    def a_mate(self) -> str:
        return self._split(self.a)[1]

    @property
    def b_slot(self) -> str | None:
        return self._split(self.b)[0] if self.b else None

    @property
    def b_mate(self) -> str | None:
        return self._split(self.b)[1] if self.b else None

    @property
    def refs(self) -> list[str]:
        return [r for r in (self.a, self.b) if r]


class AssemblySpec(_Base):
    """一份完整的機構規格——L2 產出、L3 填參數、L4 修約束、L5 驗證的對象。"""

    project_name: str
    requirements: dict[str, Any] = Field(
        default_factory=dict, description="L1 收集的原始答案"
    )
    modules: list[ModuleSlot] = Field(default_factory=list)
    constraints: list[ConstraintSpec] = Field(default_factory=list)
    envelope_limit: tuple[float, float, float] | None = Field(
        default=None, description="外形上限 (X, Y, Z) mm"
    )
    notes: list[str] = Field(default_factory=list)

    @field_validator("envelope_limit")
    @classmethod
    def _positive_envelope(
        cls, v: tuple[float, float, float] | None
    ) -> tuple[float, float, float] | None:
        if v is not None and any(d <= 0 for d in v):
            raise ValueError(f"envelope_limit 各軸必須為正數，收到 {v}")
        return v

    @model_validator(mode="after")
    def _refs_resolve(self) -> AssemblySpec:
        slot_ids = [m.slot_id for m in self.modules]
        dup = sorted({s for s in slot_ids if slot_ids.count(s) > 1})
        if dup:
            raise ValueError(f"slot_id 重複：{dup}")

        known = set(slot_ids)
        for i, c in enumerate(self.constraints):
            for ref in c.refs:
                slot = ref.split(".", 1)[0]
                if slot not in known:
                    raise ValueError(
                        f"constraints[{i}] 引用不存在的 slot {slot!r}（來自 {ref!r}）；"
                        f"可用 slot：{sorted(known)}"
                    )
        return self

    @property
    def slot_map(self) -> dict[str, ModuleSlot]:
        return {m.slot_id: m for m in self.modules}


def validate_mate_whitelist(
    spec: AssemblySpec, allowed: dict[str, set[str]]
) -> list[str]:
    """比對約束端點是否落在各 slot 的 mates 白名單（P3）。

    :param allowed: ``{slot_id: {mate_name, ...}}``，由零件庫提供。
    :return: 違規訊息清單，空 list 代表通過。

    錯誤訊息一律附上該 slot 的可用 mate 清單，讓 L4 重試時有依據。
    純資料比對，不匯入 cadquery，因此可在進入幾何運算前先擋掉。
    """
    problems: list[str] = []
    for i, c in enumerate(spec.constraints):
        for ref in c.refs:
            slot, mate = ref.split(".", 1)
            if slot not in allowed:
                problems.append(
                    f"constraints[{i}]: slot {slot!r} 不在組立中；"
                    f"可用 slot：{sorted(allowed)}"
                )
            elif mate not in allowed[slot]:
                problems.append(
                    f"constraints[{i}]: {slot!r} 沒有名為 {mate!r} 的 mate；"
                    f"可用 mate：{sorted(allowed[slot])}"
                )
    return problems


# ---------------------------------------------------------------------------
# 4.4 驗證結果（L5）
# ---------------------------------------------------------------------------


class CheckResult(_Base):
    name: str
    passed: bool
    detail: str
    value: float | None = None
    limit: float | None = None


class ValidationReport(_Base):
    passed: bool
    checks: list[CheckResult] = Field(default_factory=list)
    failed_slots: list[str] = Field(default_factory=list)
    suggestion: str = ""

    @model_validator(mode="after")
    def _passed_consistent(self) -> ValidationReport:
        if self.passed and any(not c.passed for c in self.checks):
            failed = [c.name for c in self.checks if not c.passed]
            raise ValueError(f"passed=True 但有未通過的檢查：{failed}")
        return self

    @property
    def failures(self) -> list[CheckResult]:
        return [c for c in self.checks if not c.passed]
