# agents — L1~L4

**Phase 0 刻意不放任何 LLM 相關程式碼。** 先讓幾何管線在無 AI 的情況下穩定運作
（P1 里程碑），AI 是最後才接上去的。

| 檔案 | 層 | 職責 | Phase |
|---|---|---|---|
| `selector.py` | L3 | 每個 `ModuleSlot` 一個 subagent，定尺寸並檢查參數範圍；可 `asyncio.gather` 並行 | P2 |
| `assembler.py` | L4 | 產出 `constraints`，輸出只能是約束，不得出現任何座標數值 | P2 |
| `clarifier.py` | L1 | 產出 `QuestionRound`，只能問可被選項或數值回答的問題 | P3 |
| `spec_builder.py` | L2 | 產出 `AssemblySpec`，先描述裝配拓樸再轉約束 | P3 |
| `prompts/` | — | 所有 system prompt 集中管理 | P2 |

各層的輸入輸出一律是 `core/schemas.py` 的模型，不自行定義格式。
