# core — 核心層

| 檔案 | 內容 | Phase |
|---|---|---|
| `schemas.py` | 所有 Pydantic 資料契約 | ✅ P0 |
| `assembly_engine.py` | `AssemblySpec` → `cq.Assembly`，白名單檢查後呼叫 `solve()` | P1 |
| `validator.py` | L5 驗證器（無 LLM）：干涉、有效性、包絡、行程、孔位、懸空件 | P1 |
| `exporter.py` | STEP / STL / BOM / 預覽圖，並記錄模組版本與參數快照 | P1 |
| `orchestrator.py` | 流程調度、重試、狀態機 | P2 |

`schemas.py` 不得匯入 cadquery 或任何 LLM SDK——它必須能在最輕量的環境單獨匯入。
