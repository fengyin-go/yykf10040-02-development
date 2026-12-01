"""当班处置看板领域服务。

看板不持有独立记录，而是按班次聚合四个处置域的实时状态：
  - 待接事项：待接班的交班接收回执；
  - 在办事项：本班涉及的临时措施、恢复防护、整改记录；
  - 两侧实际封护：按通道部位汇总东西侧最新封护/通行状态，供另一班落实封护或继续通行；
  - 原始留痕：白班原复核、撤围挡与已开放记录保留；夜班补传照片归原次核查，不覆盖历史。

看板同时提供：
  - 从当班隐患发起临时措施；
  - 从看板发起恢复防护（不预选封哪一侧）；
  - 巡查确认（东西侧可隔开）留痕到安全检查。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store

# 班次顺序，用于"下一班"推导。
SHIFTS = ("夜班", "白班")


class ShiftBoardService(BaseModuleService):
    MODULE = "shift_board"
    ENTITY = "当班处置看板"

    # 看板不走通用资源登记，占位配置保持与基类兼容。
    LIST_FIELDS: list[str] = []
    REQUIRED_FIELDS: list[str] = []
    STATUS_ORDER: list[str] = []
    ACTION_RULES: dict[str, str] = {}

    # ------------------------------------------------------------------
    # 看板聚合
    # ------------------------------------------------------------------
    def board(self, shift: str, site: str | None = None) -> dict[str, Any]:
        handovers = store.rows("handover")
        measures = store.rows("temp_measure")
        restores = store.rows("guard_restore")
        rectifies = store.rows("rectify")
        safeties = store.rows("safety")

        def same_site(row: dict[str, Any]) -> bool:
            return not site or row.get("通道部位") == site

        waiting_handovers = [
            row for row in handovers
            if row.get("接班班次") == shift and row.get("status") == "待接班" and same_site(row)
        ]
        # 在办含本班发起的全部措施/单据（已核查、已办结也保留，供换班核对历史结论）。
        active_measures = [
            row for row in measures
            if row.get("发起班次") == shift and row.get("status") != "已退回" and same_site(row)
        ]
        active_restores = [
            row for row in restores
            if row.get("发起班次") == shift and row.get("status") != "已退回" and same_site(row)
        ]
        active_rectifies = [
            row for row in rectifies
            if row.get("责任班次") == shift and row.get("status") != "已撤回" and same_site(row)
        ]

        return {
            "班次": shift,
            "通道部位": site or "全部",
            "待接事项": [self._brief_handover(row) for row in waiting_handovers],
            "在办临时措施": [self._brief_measure(row) for row in active_measures],
            "在办恢复防护": [self._brief_restore(row) for row in active_restores],
            "在办整改记录": [self._brief_rectify(row) for row in active_rectifies],
            "部位封护状态": self._site_guard_status(site),
            "当班隐患": [
                self._brief_safety(row) for row in safeties
                if row.get("当班班次") == shift and (not site or row.get("检查部位") == site)
            ],
            "统计": {
                "待接数": len(waiting_handovers),
                "临时措施在办数": sum(1 for row in active_measures if row.get("status") != "已核查"),
                "恢复防护在办数": sum(1 for row in active_restores if row.get("status") != "已办结"),
                "整改在办数": sum(1 for row in active_rectifies if row.get("status") != "已确认"),
            },
        }

    def handover_view(self, handover_id: int) -> dict[str, Any] | None:
        """接班视图：回执明细 + 两侧通行状态 + 双方班次的待办。"""
        handover = store.find("handover", handover_id)
        if handover is None:
            return None
        site = handover.get("通道部位")
        measures = [
            self._brief_measure(row) for row in store.rows("temp_measure")
            if row.get("通道部位") == site
        ]
        restores = [
            self._brief_restore(row) for row in store.rows("guard_restore")
            if row.get("通道部位") == site
        ]
        rectifies = [
            self._brief_rectify(row) for row in store.rows("rectify")
            if row.get("通道部位") == site
        ]
        return {
            "回执": handover,
            "接班视图": {
                "交班班次": handover.get("交班班次"),
                "接班班次": handover.get("接班班次"),
                "通道部位": site,
                "东侧通行状态": handover.get("东侧通行状态", ""),
                "西侧通行状态": handover.get("西侧通行状态", ""),
                "封护状态说明": handover.get("封护状态说明", ""),
            },
            "部位封护状态": self._site_guard_status(site).get(site),
            "关联临时措施": measures,
            "关联恢复防护": restores,
            "关联整改记录": rectifies,
        }

    # ------------------------------------------------------------------
    # 看板发起动作
    # ------------------------------------------------------------------
    def create_measure_from_hazard(self, payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        """安全员从当班隐患生成临时措施。"""
        safety_id = payload.get("safety_id")
        try:
            safety_id = int(safety_id)
        except (TypeError, ValueError):
            return None, "必须指定来源当班隐患"
        safety = store.find("safety", safety_id)
        if safety is None:
            return None, f"安全检查 {safety_id} 不存在，不能生成临时措施"
        shift = str(payload.get("发起班次") or safety.get("当班班次") or "").strip()
        if not shift:
            return None, "发起临时措施必须明确班次"
        content = str(payload.get("措施内容") or "").strip()
        if not content:
            return None, "临时措施内容不能为空"
        with store.edit("temp_measure"):
            rows = store.rows("temp_measure")
            entry = {
                "id": max((int(row.get("id", 0)) for row in rows), default=0) + 1,
                "措施编号": f"TEMP-{len(rows) + 1:04d}",
                "通道部位": safety.get("检查部位"),
                "来源隐患编号": safety.get("登记编号"),
                "来源隐患id": safety_id,
                "措施内容": content,
                "发起班次": shift,
                "责任班组": str(payload.get("责任班组") or "").strip(),
                "封护方式": str(payload.get("封护方式") or "").strip(),
                "核查结论": "",
                "登记编号": "",
                "负责人": safety.get("负责人"),
                "附注": str(payload.get("附注") or "").strip(),
                "status": "待领取",
                "pending": True,
                "abnormal": False,
            }
            entry["登记编号"] = f"TEMP-{entry['id']:04d}"
            entry["措施编号"] = entry["登记编号"]
            rows.append(entry)
        return entry, "已从当班隐患生成临时措施，等待班组凭回执领取核查"

    def create_restore(self, payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        """安全员从看板发起恢复防护，发起时不预选封闭侧别。"""
        site = str(payload.get("通道部位") or "").strip()
        shift = str(payload.get("发起班次") or "").strip()
        reason = str(payload.get("发起原因") or "").strip()
        if not site or not shift or not reason:
            return None, "发起恢复防护必须填写通道部位、发起班次和发起原因"
        if payload.get("东侧实际封护") or payload.get("西侧实际封护") or payload.get("处置方式"):
            return None, "发起恢复防护时不预选封闭侧别和处置方式，封护由现场处置后回填"
        with store.edit("guard_restore"):
            rows = store.rows("guard_restore")
            entry = {
                "id": max((int(row.get("id", 0)) for row in rows), default=0) + 1,
                "单据编号": "",
                "通道部位": site,
                "发起班次": shift,
                "发起原因": reason,
                "处置方式": "",
                "东侧实际封护": "",
                "西侧实际封护": "",
                "东侧通行状态": "",
                "西侧通行状态": "",
                "隔离维持人": "",
                "负责人": str(payload.get("负责人") or "").strip(),
                "附注": str(payload.get("附注") or "").strip(),
                "status": "待派单",
                "pending": True,
                "abnormal": False,
            }
            entry["单据编号"] = f"GRD-{entry['id']:04d}"
            entry["登记编号"] = entry["单据编号"]
            rows.append(entry)
        return entry, "恢复防护已发起（未预选封侧），等待凭回执和补传照片派单"

    def patrol_confirm(self, payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        """巡查员到场确认东西侧可隔开，留痕到同部位安全检查。"""
        site = str(payload.get("通道部位") or "").strip()
        inspector = str(payload.get("巡查员") or "").strip()
        if not site or not inspector:
            return None, "巡查确认必须填写通道部位和巡查员"
        with store.edit("safety"):
            targets = [row for row in store.rows("safety") if row.get("检查部位") == site]
            if not targets:
                return None, f"安全检查中没有部位「{site}」的记录，无法留痕巡查确认"
            for safety in targets:
                notes = list(safety.get("巡查确认") or [])
                notes.append({
                    "巡查员": inspector,
                    "东西侧可隔开": True,
                    "说明": str(payload.get("说明") or "巡查员到场确认西侧可与东侧隔开"),
                    "班次": payload.get("班次", ""),
                })
                safety["巡查确认"] = notes
        return {"通道部位": site, "巡查员": inspector}, "巡查确认已留痕到安全检查"

    # ------------------------------------------------------------------
    # 聚合辅助
    # ------------------------------------------------------------------
    def _site_guard_status(self, site_filter: str | None) -> dict[str, Any]:
        """每个通道部位取最新一张已落地封护单据的两侧实际封护状态。

        待派单/已退回单据没有实际封护，不参与状态聚合，避免覆盖真实通行状态。
        """
        result: dict[str, Any] = {}
        for row in store.rows("guard_restore"):
            site = row.get("通道部位")
            if site_filter and site != site_filter:
                continue
            if not site or row.get("status") in ("待派单", "已退回"):
                continue
            if not row.get("东侧实际封护") or not row.get("西侧实际封护"):
                continue
            # 后出现的单据 id 更大，覆盖旧状态。
            current = result.get(site)
            if current is None or int(row.get("id", 0)) > int(current.get("单据id", 0)):
                result[site] = {
                    "单据id": row.get("id"),
                    "单据编号": row.get("单据编号"),
                    "处置方式": row.get("处置方式", ""),
                    "东侧实际封护": row.get("东侧实际封护", ""),
                    "西侧实际封护": row.get("西侧实际封护", ""),
                    "东侧通行状态": row.get("东侧通行状态", ""),
                    "西侧通行状态": row.get("西侧通行状态", ""),
                    "单据状态": row.get("status"),
                    "隔离维持人": row.get("隔离维持人", ""),
                }
        return result

    @staticmethod
    def _brief_handover(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row.get("id"),
            "回执编号": row.get("回执编号"),
            "通道部位": row.get("通道部位"),
            "交班班次": row.get("交班班次"),
            "接班班次": row.get("接班班次"),
            "状态": row.get("status"),
            "交班事项": row.get("交班事项"),
            "东侧通行状态": row.get("东侧通行状态", ""),
            "西侧通行状态": row.get("西侧通行状态", ""),
        }

    @staticmethod
    def _brief_measure(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row.get("id"),
            "措施编号": row.get("措施编号"),
            "通道部位": row.get("通道部位"),
            "发起班次": row.get("发起班次"),
            "措施内容": row.get("措施内容"),
            "责任班组": row.get("责任班组", ""),
            "状态": row.get("status"),
            "核查结论": row.get("核查结论", ""),
            "领取回执编号": row.get("领取回执编号", ""),
        }

    @staticmethod
    def _brief_restore(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row.get("id"),
            "单据编号": row.get("单据编号"),
            "通道部位": row.get("通道部位"),
            "发起班次": row.get("发起班次"),
            "处置方式": row.get("处置方式", ""),
            "东侧实际封护": row.get("东侧实际封护", ""),
            "西侧实际封护": row.get("西侧实际封护", ""),
            "东侧通行状态": row.get("东侧通行状态", ""),
            "西侧通行状态": row.get("西侧通行状态", ""),
            "状态": row.get("status"),
            "补传照片编号": row.get("补传照片编号", ""),
        }

    @staticmethod
    def _brief_rectify(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row.get("id"),
            "登记编号": row.get("登记编号"),
            "整改事项": row.get("整改事项"),
            "通道部位": row.get("通道部位", ""),
            "复核侧别": row.get("复核侧别", ""),
            "复核结果": row.get("复核结果", ""),
            "责任班组": row.get("责任班组"),
            "状态": row.get("status"),
            "关联措施编号": row.get("关联措施编号", ""),
        }

    @staticmethod
    def _brief_safety(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row.get("id"),
            "登记编号": row.get("登记编号"),
            "检查部位": row.get("检查部位"),
            "隐患描述": row.get("隐患描述"),
            "当班班次": row.get("当班班次", ""),
            "状态": row.get("status"),
        }
