"""模組註冊表——零件庫的目錄，供上層檢索與取用。

模組檔案用 ``@register`` 自我註冊；``library.modules`` 於首次查詢時延遲載入，
呼叫端只要 ``from library.registry import REGISTRY`` 即可，不必手動 import
每一個模組檔。

檢索是純字串比對計分，沒有 LLM、沒有向量庫。等模組數量長到幾十個
再考慮換成 RAG——Phase 0 用不著。
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import TypeVar

from core.schemas import ModuleSummary
from library.base import ModuleBase, ModuleDefinitionError

__all__ = ["REGISTRY", "ModuleRegistry", "register"]

T = TypeVar("T", bound=type[ModuleBase])


class ModuleRegistry:
    """``module_id -> 模組類別`` 的對照表。"""

    def __init__(self) -> None:
        self._classes: dict[str, type[ModuleBase]] = {}
        self._instances: dict[str, ModuleBase] = {}
        self._loading = False
        self._loaded = False

    # -- 註冊 --------------------------------------------------------------

    def register(self, cls: T) -> T:
        """類別裝飾器：把模組登記進註冊表。"""
        module_id = getattr(cls, "id", None)
        if not module_id:
            raise ModuleDefinitionError(f"{cls.__name__} 未定義 id，無法註冊")
        existing = self._classes.get(module_id)
        if existing is not None and existing is not cls:
            raise ModuleDefinitionError(
                f"模組 id {module_id!r} 重複註冊："
                f"{existing.__module__}.{existing.__name__} 與 "
                f"{cls.__module__}.{cls.__name__}"
            )
        self._classes[module_id] = cls
        return cls

    def _ensure_loaded(self) -> None:
        if self._loaded or self._loading:
            return
        self._loading = True
        try:
            import library.modules  # noqa: F401  # 各模組於 import 時自我註冊
        finally:
            self._loading = False
            self._loaded = True

    # -- 查詢 --------------------------------------------------------------

    def ids(self) -> list[str]:
        self._ensure_loaded()
        return sorted(self._classes)

    def get_class(self, module_id: str) -> type[ModuleBase]:
        self._ensure_loaded()
        try:
            return self._classes[module_id]
        except KeyError:
            raise KeyError(
                f"未知模組 {module_id!r}；零件庫現有模組：{sorted(self._classes)}"
            ) from None

    def get(self, module_id: str) -> ModuleBase:
        """取得模組實例（同一 id 共用一個，模組本身無狀態）。"""
        if module_id not in self._instances:
            self._instances[module_id] = self.get_class(module_id)()
        return self._instances[module_id]

    def __contains__(self, module_id: object) -> bool:
        self._ensure_loaded()
        return module_id in self._classes

    def __len__(self) -> int:
        self._ensure_loaded()
        return len(self._classes)

    def __iter__(self) -> Iterator[type[ModuleBase]]:
        self._ensure_loaded()
        return iter(self._classes[i] for i in sorted(self._classes))

    def classes(self) -> list[type[ModuleBase]]:
        return list(self)

    def summaries(self) -> list[ModuleSummary]:
        return [cls.summary() for cls in self]

    def categories(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for cls in self:
            out.setdefault(cls.category, []).append(cls.id)
        return out

    def mate_whitelist(self) -> dict[str, set[str]]:
        """``module_id -> {mate 名稱}``，L4 的引用白名單來源（P3）。"""
        return {cls.id: set(cls.mate_names()) for cls in self}

    def search(self, query: str, limit: int = 10) -> list[ModuleSummary]:
        """依關鍵字粗略檢索，分數相同時以 id 排序保證結果穩定。"""
        q = query.strip().lower()
        if not q:
            return self.summaries()[:limit]
        terms = [t for t in q.replace("/", " ").replace(",", " ").split() if t]

        scored: list[tuple[int, str, ModuleSummary]] = []
        for s in self.summaries():
            haystacks = [s.id.lower(), s.display_name.lower(), s.category.lower()] + [
                k.lower() for k in s.keywords
            ]
            score = 0
            for term in terms or [q]:
                for weight, hay in zip((3, 3, 2), haystacks[:3], strict=True):
                    if term == hay:
                        score += weight * 2
                    elif term in hay:
                        score += weight
                score += sum(2 for k in haystacks[3:] if term in k or k in term)
            if score:
                scored.append((score, s.id, s))

        scored.sort(key=lambda t: (-t[0], t[1]))
        return [s for _, _, s in scored[:limit]]


#: 全域註冊表
REGISTRY = ModuleRegistry()

#: ``@register`` 裝飾器捷徑
register = REGISTRY.register
