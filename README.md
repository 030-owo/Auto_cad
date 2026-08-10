# AI 參數化機構組立系統

使用者用自然語言描述機構需求 → 系統反問釐清 → 從既有參數化模組庫選型與定尺寸 →
用約束求解器自動裝配 → 程式化驗證後輸出 STEP + BOM。

> **目前進度：Phase 0（專案骨架 + 零件庫地基）已完成。**
> 尚未接上任何 LLM——這是刻意的，見下方「開發階段」。

---

## 核心設計原則

| # | 原則 | 本階段的落實方式 |
|---|---|---|
| P1 | AI 不生成幾何 | 幾何全部來自 `library/modules/` 內人工撰寫的參數化模組 |
| P2 | AI 不算座標 | 模組只暴露具名的裝配接口（mate），位置交給約束求解器 |
| P3 | AI 只能引用已定義的接口 | `ModuleBase.mate()` 與 `validate_mate_whitelist()` 嚴格比對白名單，錯誤訊息一律附上可用清單 |
| P4 | 驗證器不含 LLM | L5 全部是布林運算與數值比對（Phase 1 實作） |
| P5 | 失敗要能定位到層 | 所有契約 `extra="forbid"`；模組漏 tag 在 `build()` 當下就拋錯，不會拖到組裝才變成一句求解失敗 |

---

## 安裝與測試

```bash
pip install -r requirements.txt
pytest                      # 122 項測試，約 5 秒
```

需要 Python 3.11+。`cadquery` 會一併帶入 OpenCASCADE（`cadquery-ocp`），
第一次安裝約 400MB。在 conda 環境下也可用 `conda install -c conda-forge cadquery`。

快速試建一個零件：

```python
from library.registry import REGISTRY

plate = REGISTRY.get("base_plate_v1").build(length=400, width=250, thickness=20)
post = REGISTRY.get("frame_profile_v1").build(size=40, length=600)

from cadquery import exporters

exporters.export(plate.val(), "output/plate.step")
```

---

## 目錄結構

```
├── core/
│   ├── schemas.py          ★ 所有 Pydantic 資料契約（已完成）
│   └── tests/
├── library/                ★ L0 零件庫 — 專案地基，人工撰寫
│   ├── base.py             ModuleBase 抽象類別、mate 標記與檢查機制
│   ├── registry.py         模組註冊表，供上層檢索
│   ├── modules/
│   │   ├── base_plate.py       底板（已完成）
│   │   └── frame_profile.py    鋁擠型支架（已完成）
│   └── tests/
├── agents/                 L1~L4 Agent（Phase 2 起）
├── api/                    FastAPI（Phase 3）
├── web/                    React 前端（Phase 3）
├── output/                 產出：STEP / BOM / 預覽
└── config/
```

---

## 已完成的內容（Phase 0）

### `core/schemas.py` — 資料契約

各層之間**只**透過這些模型溝通，本檔不依賴 cadquery，可單獨匯入。

| 模型 | 用途 |
|---|---|
| `MateType` / `MateDef` / `ParamSpec` | L0 模組的接口與參數宣告 |
| `ModuleSummary` | 模組型錄，供 registry 檢索與（未來）餵給 LLM |
| `QuestionType` / `Question` / `QuestionRound` | L1 釐清問題（刻意不提供自由文字輸入） |
| `ModuleSlot` / `ConstraintSpec` / `AssemblySpec` | L2~L4 的機構規格 |
| `CheckResult` / `ValidationReport` | L5 驗證結果 |
| `validate_mate_whitelist()` | P3 白名單比對，純資料運算，擋在進入 CadQuery 之前 |

契約層的守門行為（皆有測試覆蓋）：

* `ConstraintSpec.a` / `b` 只接受 `<slot_id>.<mate_name>`，含座標或運算式一律拒絕
* `AssemblySpec` 拒絕重複的 `slot_id`、拒絕指向不存在 slot 的約束
* `ValidationReport` 不允許 `passed=True` 卻帶著未通過的檢查項
* 所有模型 `extra="forbid"`——LLM 幻想出來的欄位不會被默默吞掉

### `library/base.py` — 模組地基

`ModuleBase.build()` 是唯一的建構入口，它在回傳前依序做四件事：

1. 填入預設值並驗證參數（範圍 + 跨參數的 `extra_checks`）
2. 呼叫子類別的 `_build()`
3. 確認結果是**單一**且通過 OCCT 有效性檢查的實體
4. 逐一檢查每個宣告的 mate：tag 存在、只對應一個幾何、幾何型別相符、
   `normal_hint` 與實際法線一致

第 4 點讓 `normal_hint` 從註解變成承諾——L4 會照著它決定哪兩個面對貼，
方向寫錯比不寫更糟。

`tag_unique()` 解決一個實際踩到的坑：`faces(">X")` 這類方向選擇器會把所有
共面候選一起回傳（鋁擠型的側面被 T 槽切成兩條共面長條），而 CadQuery 的
約束查詢只取第一個、順序不保證穩定。`tag_unique()` 以幾何中心排序取最小者，
確保同樣參數每次都 tag 到同一個面，組立結果可重現。

### 兩個模組

| 模組 | id | 參數 | mates |
|---|---|---|---|
| 底板 | `base_plate_v1` | length / width / thickness / hole_dia / hole_inset | `top` `bottom` `center_top` + 四角孔軸 `hole_xp_yp` 等 4 個 |
| 鋁擠型支架 | `frame_profile_v1` | size / length / bore_dia / slot_width / slot_neck_depth / slot_depth / slot_inner_width | `end_a` `end_b` `axis` + 四面 `slot_x_pos` 等 4 個 |

兩者都以「底面貼齊 `z=0`、截面在 XY 置中」為區域座標系慣例，
組立時不必再補一個厚度的位移。

`extra_checks()` 擋掉範圍檢查看不出來的組合，例如：

* 底板：孔徑 26mm 配 `hole_inset=8mm` → 破邊
* 鋁擠型：20 系列配 12mm 深的 T 槽 → 對向兩條槽會鑿穿型材
* 鋁擠型：`slot_inner_width` 過寬 → 相鄰兩條槽的內腔會打通

每條規則都有對應的反例測試。

### 測試（122 項）

* `library/tests/test_module_contract.py`——所有註冊模組的共同契約。
  新增模組時不必重寫，`@register` 進註冊表就自動涵蓋。
  包含兩個**故意寫壞**的模組（漏 tag、tag 錯幾何型別），
  確認守門機制真的會擋，而不是只有正常路徑會過。
* `library/tests/test_base_plate.py` / `test_frame_profile.py`——尺寸驗算。
  用手算的體積與截面積比對，任何一處切錯數字立刻對不上。
* `library/tests/test_registry.py`——註冊、檢索、重複 id 拒絕。
* `core/tests/test_schemas.py`——契約守門行為。

---

## 開發階段

| Phase | 目標 | 狀態 |
|---|---|---|
| **P0** | schemas + ModuleBase + 2 個模組 | ✅ 完成 |
| **P1** | assembly_engine + validator | 待辦 ★ 關鍵里程碑 |
| **P2** | L3 選型 + L4 裝配接上 AI | 待辦 |
| **P3** | L1 釐清 + L2 規格 + 前端 | 待辦 |
| **P4** | 擴充至 8 個模組 + 行程干涉檢查 | 待辦 |

**P1 是關鍵里程碑**：在完全沒有 AI 的情況下，整條幾何管線必須先能穩定運作。
手寫一份 `AssemblySpec`，要能組出正確的 STEP，並正確抓出人為製造的干涉。
若 P1 不穩，後面全部白做。

### 給 P1 的兩則實測筆記

Phase 0 收尾時實際跑過 `cq.Assembly` 驗證 mate 可用性，有兩件事會影響 P1 的設計：

1. **`Axis` 約束只對齊方向，不對齊位置。**
   把底板角孔與立柱中心軸下 `Axis` 約束後，立柱的方向正確但位置沒有動
   （仍在 `x=0, y=0`）。要做到同軸定位需要 `PointInPlane` 或 `PointOnLine`。

2. **因此 `MateType` 的四種型別可能不足以描述完整定位。**
   CadQuery 2.8 實際支援九種：`Plane` `Point` `Axis` `PointInPlane` `Fixed`
   `FixedPoint` `FixedAxis` `PointOnLine` `FixedRotation`。
   本階段仍照架構文件 v0.1 只實作四種——擴充與否是 P1/P2 要做的決定，
   而且一旦擴充，L4 的 prompt 與白名單都要跟著改，不宜在 Phase 0 逕自定案。

### 與架構文件 v0.1 的差異

* `ConstraintSpec.b` 改為 optional。`Fixed` 是單邊約束，語意上沒有第二個端點，
  強迫填 `b` 只會逼 AI 亂編一個名字。已用 schema 驗證確保
  `Fixed` 不得有 `b`、其餘型別必須有 `b`。
* 專案檔案直接放在 repo 根目錄，未再包一層 `ai-assembly/`。
* `ParamSpec.step` 僅作為前端 UI 的步進提示，不參與合法性判定——
  L3 給出 12.3mm 而 `step=0.5` 時不算違規，避免無謂的 LLM 重試。

---

## 尚待確認（架構文件 §10）

- [ ] 五個起始模組的實際規格由誰提供（需要既有圖檔或標準品型錄）。
      目前 `frame_profile` 用的是簡化截面：外形與 T 槽正確，
      但真實鋁擠型的內部肋條與圓角未建模。對干涉、包絡尺寸這些 L5 要驗的項目
      偏保守（外形一致、內部多料），不影響判定；要出圖採購時需換成型錄實際截面。
- [ ] 是否需要對接既有的採購件料號系統
- [ ] 網頁使用者範圍（僅內部工程師 / 含業務 / 含客戶）
- [ ] LLM API 成本上限與計費歸屬
