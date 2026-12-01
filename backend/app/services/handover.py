"""交班接收回执领域服务。

回执把上一班未办结的隐患、临时措施和封护状态随班次移交，下一班凭回执接续办理。
状态流转：待接班 → 已接班（当班接收后生效）；作废用于误开回执。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class HandoverService(BaseModuleService):
    MODULE = "handover"
    ENTITY = "交班接收回执"
    NUMBER_PREFIX = "HAND"
    NUMBER_FIELD = "回执编号"
    NUMBER_MIRROR = ["登记编号"]
    LIST_FIELDS = [
        "回执编号", "通道部位", "交班班次", "接班班次", "交班时间",
        "交班事项", "封护状态说明", "接班人", "登记编号", "负责人", "附注",
    ]
    REQUIRED_FIELDS = ["通道部位", "交班班次", "接班班次", "交班时间"]
    STATUS_ORDER = ["待接班", "已接班", "已作废"]
    ACTION_RULES = {"接班接收": "已接班", "作废回执": "已作废"}
    NEGATIVE_ACTIONS = ["作废回执"]

    def _run_action(self, entry_id: int, action: str, payload: dict[str, Any] | None = None) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        if action == "接班接收":
            if entry["status"] != "待接班":
                return None, "回执已接收或已作废，不能重复接班"
            receiver = str((payload or {}).get("接班人") or entry.get("接班人") or "").strip()
            if not receiver:
                return None, "接班接收必须登记接班人"
            entry["接班人"] = receiver
        entry["status"] = target
        entry["pending"] = target == "待接班"
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS
        return entry, f"{self.ENTITY}已{action}"
