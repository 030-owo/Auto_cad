"""模組註冊表測試。"""

from __future__ import annotations

import pytest

from library.base import ModuleDefinitionError
from library.modules.base_plate import BasePlate
from library.modules.frame_profile import FrameProfile
from library.registry import REGISTRY, ModuleRegistry


def test_builtin_modules_are_registered_lazily() -> None:
    """呼叫端只 import registry，不必逐一 import 模組檔。"""
    assert set(REGISTRY.ids()) >= {BasePlate.id, FrameProfile.id}
    assert BasePlate.id in REGISTRY
    assert len(REGISTRY) >= 2


def test_get_returns_a_shared_instance() -> None:
    assert REGISTRY.get(BasePlate.id) is REGISTRY.get(BasePlate.id)
    assert isinstance(REGISTRY.get(BasePlate.id), BasePlate)


def test_unknown_id_lists_available_modules() -> None:
    with pytest.raises(KeyError) as exc:
        REGISTRY.get_class("linear_slide_v9")
    message = str(exc.value)
    assert "linear_slide_v9" in message
    assert BasePlate.id in message


def test_duplicate_id_is_refused() -> None:
    registry = ModuleRegistry()
    registry.register(BasePlate)

    class Clone(BasePlate):
        pass  # 同一個 id

    with pytest.raises(ModuleDefinitionError, match="重複註冊"):
        registry.register(Clone)


def test_iteration_order_is_stable() -> None:
    assert [c.id for c in REGISTRY] == sorted(REGISTRY.ids())


def test_mate_whitelist_covers_every_module() -> None:
    whitelist = REGISTRY.mate_whitelist()
    assert whitelist[BasePlate.id] == set(BasePlate.mate_names())
    assert "end_a" in whitelist[FrameProfile.id]


def test_categories_group_modules() -> None:
    categories = REGISTRY.categories()
    assert BasePlate.id in categories[BasePlate.category]


@pytest.mark.parametrize(
    "query,expected",
    [
        ("底板", BasePlate.id),
        ("鋁擠型", FrameProfile.id),
        ("aluminum extrusion", FrameProfile.id),
        ("mounting plate", BasePlate.id),
    ],
)
def test_search_finds_the_right_module(query: str, expected: str) -> None:
    results = REGISTRY.search(query)
    assert results, f"{query!r} 找不到任何模組"
    assert results[0].id == expected


def test_search_returns_nothing_for_unrelated_query() -> None:
    assert REGISTRY.search("量子糾纏") == []


def test_summaries_match_registered_modules() -> None:
    assert [s.id for s in REGISTRY.summaries()] == REGISTRY.ids()
