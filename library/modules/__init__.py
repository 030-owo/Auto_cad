"""內建模組集合。

每個模組檔以 ``@register`` 自我註冊，這裡負責把它們 import 進來，
讓 ``library.registry.REGISTRY`` 一次載齊。新增模組時記得加一行。
"""

from library.modules.base_plate import BasePlate
from library.modules.frame_profile import FrameProfile

__all__ = ["BasePlate", "FrameProfile"]
