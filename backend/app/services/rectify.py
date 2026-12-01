"""整改记录领域服务：整改确认前检查关联工序是否已验收，复核结果追踪整改闭环。

当班处置扩展：
  - 整改记录凭交班接收回执领取本次临时措施复核（回执须已接班且部位一致）；
  - 分侧（东侧/西侧）实地复核结论是恢复防护恢复该侧通行的前置条件；
  - 相邻部位（如 S6）的复核不能用于本部位（S5），按通道部位严格隔离。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class RectifyService(BaseModuleService):
    MODULE = "rectify"
    ENTITY = "整改记录"
    OPERATION_TERM = "确认整改"
    LIST_FIELDS = [
        "整改事项", "责任班组", "整改期限", "复核结果", "通道部位",
        "复核侧别", "关联措施编号", "登记编号", "负责人", "附注",
    ]
    REQUIRED_FIELDS = ["整改事项", "责任班组", "整改期限"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认整改": "已确认", "提交确认": "待确认", "撤回记录": "已撤回", "领取复核": "待确认"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def linked_inspections(self, rectify_item: str) -> list[dict[str, Any]]:
        """查找与该整改事项关联的已验收工序。"""
        return [
            row for row in store.rows("inspection")
            if rectify_item in str(row.get("工序名称", ""))
        ]

    def _run_action(self, entry_id: int, action: str, payload: dict[str, Any] | None = None) -> tuple[dict[str, Any] | None, str]:
        payload = payload or {}
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"

        if action == "领取复核":
            if entry["status"] != "草稿":
                return None, "该整改记录已领取复核，不能重复领取"
            handover_id = payload.get("handover_id")
            handover = self._handover_for_site(entry, handover_id)
            if handover is None:
                return None, "整改记录必须凭本部位已接班的交班接收回执领取临时措施复核"
            measure_no = str(payload.get("关联措施编号") or entry.get("关联措施编号") or "").strip()
            if not measure_no:
                return None, "领取复核必须关联本次临时措施编号"
            measure = next(
                (row for row in store.rows("temp_measure")
                 if row.get("措施编号") == measure_no
                 and row.get("通道部位") == entry.get("通道部位")),
                None,
            )
            if measure is None:
                return None, f"临时措施 {measure_no} 不属于本部位，不能领取"
            entry["关联措施编号"] = measure_no
            entry["领取回执编号"] = handover["回执编号"]
            entry["handover_id"] = handover["id"]
            entry["status"] = "待确认"
            entry["pending"] = True
            return entry, "整改记录已凭交班接收回执领取本次临时措施复核"

        if target == "已确认":
            # 动作载荷可回填分侧实地复核结果。
            for field in ("复核结果", "复核侧别", "通道部位", "复查说明"):
                if payload.get(field) not in (None, ""):
                    entry[field] = payload[field]
            # 分侧实地复核：确认整改时必须落本部位、本侧的复核结果。
            side = str(entry.get("复核侧别") or "").strip()
            site = str(entry.get("通道部位") or "").strip()
            is_side_review = bool(site and side)
            if is_side_review:
                if side not in ("东侧", "西侧"):
                    return None, "复核侧别必须为东侧或西侧"
                if not str(entry.get("复核结果") or "").strip():
                    return None, f"确认整改前必须填写{site}{side}实地复核结果"
            else:
                # 通用整改记录保留原有工序验收前置校验。
                linked = self.linked_inspections(str(entry.get("整改事项", "")))
                if not linked:
                    return None, f"未找到「{entry.get('整改事项')}」关联的工序验收记录，无法确认"
                has_confirmed = any(r.get("status") == "已确认" for r in linked)
                if not has_confirmed:
                    return None, f"关联工序「{entry.get('整改事项')}」尚未验收，先完成工序验收"
                return None, f"关联工序「{entry.get('整改事项')}」尚未验收，先完成工序验收"
        entry["status"] = target
        entry["pending"] = target not in ("已确认", self.STATUS_ORDER[-1])
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS
        return entry, f"{self.ENTITY}已{action}"

    @staticmethod
    def _handover_for_site(entry: dict[str, Any], handover_id: Any) -> dict[str, Any] | None:
        if handover_id in (None, ""):
            return None
        try:
            handover_id = int(handover_id)
        except (TypeError, ValueError):
            return None
        handover = store.find("handover", handover_id)
        if handover is None or handover.get("status") != "已接班":
            return None
        if handover.get("通道部位") != entry.get("通道部位"):
            return None
        if handover.get("接班班次") != entry.get("责任班次"):
            return None
        return handover
