"""临时措施领域服务。

安全员从当班隐患生成临时措施（如围挡、便道隔离），班组凭交班接收回执领取核查，
核查结论分侧回填，并同步到安全检查。
状态流转：待领取 → 待核查（班组领取）→ 已核查 / 已退回。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class TempMeasureService(BaseModuleService):
    MODULE = "temp_measure"
    ENTITY = "临时措施"
    NUMBER_PREFIX = "TEMP"
    NUMBER_FIELD = "措施编号"
    NUMBER_MIRROR = ["登记编号"]
    LIST_FIELDS = [
        "措施编号", "通道部位", "来源隐患编号", "措施内容", "发起班次",
        "责任班组", "封护方式", "核查结论", "登记编号", "负责人", "附注",
    ]
    REQUIRED_FIELDS = ["通道部位", "来源隐患编号", "措施内容", "发起班次"]
    STATUS_ORDER = ["待领取", "待核查", "已核查", "已退回"]
    ACTION_RULES = {
        "领取核查": "待核查",
        "提交核查": "已核查",
        "退回措施": "已退回",
    }
    NEGATIVE_ACTIONS = ["退回措施"]

    def _run_action(self, entry_id: int, action: str, payload: dict[str, Any] | None = None) -> tuple[dict[str, Any] | None, str]:
        payload = payload or {}
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"

        if action == "领取核查":
            if entry["status"] != "待领取":
                return None, "该临时措施已被领取或已办结，不能重复领取"
            handover_id = payload.get("handover_id")
            handover = self._valid_handover(entry, handover_id)
            if handover is None:
                return None, "领取临时措施核查必须凭本班已接班的交班接收回执"
            crew = str(payload.get("责任班组") or entry.get("责任班组") or "").strip()
            if not crew:
                return None, "领取时必须登记责任班组"
            entry["责任班组"] = crew
            entry["领取回执编号"] = handover["回执编号"]
            entry["handover_id"] = handover["id"]

        elif action == "提交核查":
            if entry["status"] != "待核查":
                return None, "只有领取后的临时措施才能提交核查"
            conclusion = str(payload.get("核查结论") or "").strip()
            if not conclusion:
                return None, "提交核查必须填写核查结论"
            entry["核查结论"] = conclusion
            for field in ("东侧核查结论", "西侧核查结论", "东侧通行状态", "西侧通行状态", "复核照片编号", "核查说明"):
                if payload.get(field) not in (None, ""):
                    entry[field] = payload[field]
            self._sync_to_safety(entry, payload)

        entry["status"] = target
        entry["pending"] = target == "待领取"
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS
        return entry, f"{self.ENTITY}已{action}"

    @staticmethod
    def _valid_handover(entry: dict[str, Any], handover_id: Any) -> dict[str, Any] | None:
        """回执必须存在、已接班、部位一致，且接班班次就是措施发起班次，才允许凭证领取。"""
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
        if handover.get("接班班次") != entry.get("发起班次"):
            return None
        return handover

    @staticmethod
    def _sync_to_safety(entry: dict[str, Any], payload: dict[str, Any]) -> None:
        """把分侧核查结论与实际封护状态回写到来源安全检查记录（追加留痕，不覆盖原记录）。"""
        source_no = entry.get("来源隐患编号")
        if not source_no:
            return
        for safety in store.rows("safety"):
            if safety.get("登记编号") != source_no:
                continue
            ledger = list(safety.get("处置同步") or [])
            ledger.append({
                "来源": "临时措施核查",
                "措施编号": entry.get("措施编号"),
                "通道部位": entry.get("通道部位"),
                "东侧通行状态": payload.get("东侧通行状态", ""),
                "西侧通行状态": payload.get("西侧通行状态", ""),
                "东侧核查结论": payload.get("东侧核查结论", ""),
                "西侧核查结论": payload.get("西侧核查结论", ""),
                "核查结论": payload.get("核查结论", ""),
            })
            safety["处置同步"] = ledger
            safety["abnormal"] = True
