"""防护恢复（围挡恢复）领域服务。

安全员从当班看板发起恢复防护，发起时不预选封闭侧别，由现场按两种处置方式落地：
  - 单侧封闭（仅封东侧）：西侧可维持通行，但须安排路口隔离维持；
  - 整段封闭：先撤走通行班组，等待专人复查。

硬规则：
  1. 相邻部位（如卸料口 S6）的照片或复核不能解除本部位（通道 S5）的围挡；
  2. 同一张补传照片重复提交不得重复派单（按照片编号/指纹去重）；
  3. 整改未记录该侧实地复核结论前，该侧不得恢复通行；
  4. 巡查确认东西侧可隔开是单侧封闭的前提；
  5. 实际封护与分侧复核结论同步回安全检查。
状态流转：待派单 → 待处置（已派单）→ 待复查 → 已办结；退回终止误发起的单据。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store

# 各侧允许恢复通行的前置实地复核结论（必须来自本部位、本侧的整改记录）。
SIDE_REVIEW_PASS = ("复核通过", "已整改")
SIDES = ("东侧", "西侧")


class GuardRestoreService(BaseModuleService):
    MODULE = "guard_restore"
    ENTITY = "恢复防护"
    NUMBER_PREFIX = "GRD"
    NUMBER_FIELD = "单据编号"
    NUMBER_MIRROR = ["登记编号"]
    LIST_FIELDS = [
        "单据编号", "通道部位", "发起班次", "发起原因", "处置方式",
        "东侧实际封护", "西侧实际封护", "东侧通行状态", "西侧通行状态",
        "隔离维持人", "登记编号", "负责人", "附注",
    ]
    REQUIRED_FIELDS = ["通道部位", "发起班次", "发起原因"]
    STATUS_ORDER = ["待派单", "待处置", "待复查", "已办结", "已退回"]
    ACTION_RULES = {
        "派单处置": "待处置",
        "提交封护": "待复查",
        "复查办结": "已办结",
        "退回单据": "已退回",
    }
    NEGATIVE_ACTIONS = ["退回单据"]

    # ---------- 动作分派 ----------
    def _run_action(self, entry_id: int, action: str, payload: dict[str, Any] | None = None) -> tuple[dict[str, Any] | None, str]:
        payload = payload or {}
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"

        if action == "派单处置":
            return self._dispatch(entry, payload)
        if action == "提交封护":
            return self._submit_guard(entry, payload)
        if action == "复查办结":
            return self._finish(entry, payload)

        # 退回单据
        if entry["status"] in ("已办结", "已退回"):
            return None, "单据已办结或已退回，不能再操作"
        entry["status"] = target
        entry["pending"] = False
        entry["abnormal"] = True
        return entry, f"{self.ENTITY}已{action}"

    # ---------- 派单：校验回执、照片去重、相邻部位隔离 ----------
    def _dispatch(self, entry: dict[str, Any], payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        if entry["status"] != "待派单":
            return None, "该恢复防护已派单，不能重复派单"
        handover_id = payload.get("handover_id")
        handover = self._handover_for_site(entry, handover_id)
        if handover is None:
            return None, "派单必须凭本部位已接班的交班接收回执"

        photo_no = str(payload.get("补传照片编号") or "").strip()
        if not photo_no:
            return None, "派单必须登记补传照片编号"
        # 相邻部位照片不得用于本部位：照片所属部位必须与本单据一致。
        photo = self._find_photo(photo_no)
        if photo is None:
            return None, f"补传照片 {photo_no} 未在现场影像中登记，不能作为派单依据"
        if photo.get("拍摄部位") != entry.get("通道部位"):
            return None, (
                f"照片 {photo_no} 属于「{photo.get('拍摄部位')}」，"
                f"不能用于解除「{entry.get('通道部位')}」的围挡"
            )
        # 同一张照片重复提交不得重复派单（含已退回之外的全部有效单据）。
        duplicate = any(
            row.get("补传照片编号") == photo_no
            and row.get("通道部位") == entry.get("通道部位")
            and row.get("status") != "已退回"
            and row["id"] != entry["id"]
            for row in store.rows(self.MODULE)
        )
        if duplicate:
            return None, f"补传照片 {photo_no} 已用于本部位恢复防护派单，不得重复提交"

        entry["handover_id"] = handover["id"]
        entry["领取回执编号"] = handover["回执编号"]
        entry["补传照片编号"] = photo_no
        entry["照片指纹"] = str(payload.get("照片指纹") or photo_no)
        entry["status"] = "待处置"
        entry["pending"] = True
        return entry, "恢复防护已凭回执和补传照片派单"

    # ---------- 提交封护：不预选侧别，按现场实际分侧落状态 ----------
    def _submit_guard(self, entry: dict[str, Any], payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        if entry["status"] != "待处置":
            return None, "只有已派单的恢复防护才能提交实际封护"
        mode = str(payload.get("处置方式") or "").strip()
        if mode not in ("单侧封闭", "整段封闭"):
            return None, "处置方式必须为「单侧封闭」或「整段封闭」"

        east_guard = str(payload.get("东侧实际封护") or "").strip()
        west_guard = str(payload.get("西侧实际封护") or "").strip()
        if east_guard not in ("封闭", "通行") or west_guard not in ("封闭", "通行"):
            return None, "必须分别明确东侧、西侧的实际封护状态（封闭/通行）"

        # 通行前置优先校验：任一侧标记为通行，都必须先有该侧本部位实地复核通过结论。
        for side, guard in (("东侧", east_guard), ("西侧", west_guard)):
            if guard == "通行" and not self._side_review_passed(entry, side):
                return None, f"整改未记录{side}实地复核通过结论，{side}不得恢复通行"

        if mode == "单侧封闭":
            # 巡查员须先到场确认东西侧可隔开。
            if not self._patrol_confirmed(entry):
                return None, "巡查员尚未确认东西侧可隔开，不能采用单侧封闭"
            if not (east_guard == "封闭" and west_guard == "通行"):
                return None, "单侧封闭仅允许封东侧、保西侧通行；其余方案请走整段封闭"
            keeper = str(payload.get("隔离维持人") or "").strip()
            if not keeper:
                return None, "只封东侧保持西侧通行时，必须安排路口隔离维持人"
            entry["隔离维持人"] = keeper
        else:
            # 整段封闭：先撤走通行班组，再等专人复查。
            if east_guard != "封闭" or west_guard != "封闭":
                return None, "整段封闭必须东西两侧同时封闭"
            if not str(payload.get("通行班组撤离说明") or "").strip():
                return None, "整段封闭须先撤走通行班组，并登记撤离说明"
            entry["通行班组撤离说明"] = payload["通行班组撤离说明"]

        entry["处置方式"] = mode
        entry["东侧实际封护"] = east_guard
        entry["西侧实际封护"] = west_guard
        entry["东侧通行状态"] = "可通行" if east_guard == "通行" else "禁止通行"
        entry["西侧通行状态"] = "可通行" if west_guard == "通行" else "禁止通行"
        entry["封护说明"] = str(payload.get("封护说明") or "").strip()
        entry["status"] = "待复查"
        entry["pending"] = True
        self._sync_to_safety(entry, stage="实际封护")
        return entry, "实际封护已登记，等待专人复查"

    # ---------- 复查办结：分侧复核结论同步安全检查 ----------
    def _finish(self, entry: dict[str, Any], payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        if entry["status"] != "待复查":
            return None, "只有待复查的恢复防护可以复查办结"
        east_conclusion = str(payload.get("东侧复核结论") or "").strip()
        west_conclusion = str(payload.get("西侧复核结论") or "").strip()
        if not east_conclusion or not west_conclusion:
            return None, "复查办结必须分别填写东侧、西侧复核结论"
        # 若封护登记为通行而复查结论未通过，强制回退为禁止通行。
        if entry.get("东侧通行状态") == "可通行" and east_conclusion not in SIDE_REVIEW_PASS:
            entry["东侧通行状态"] = "禁止通行"
            entry["东侧实际封护"] = "封闭"
        if entry.get("西侧通行状态") == "可通行" and west_conclusion not in SIDE_REVIEW_PASS:
            entry["西侧通行状态"] = "禁止通行"
            entry["西侧实际封护"] = "封闭"
        entry["东侧复核结论"] = east_conclusion
        entry["西侧复核结论"] = west_conclusion
        entry["复查人"] = str(payload.get("复查人") or "").strip()
        entry["复查说明"] = str(payload.get("复查说明") or "").strip()
        entry["status"] = "已办结"
        entry["pending"] = False
        self._sync_to_safety(entry, stage="复查办结")
        return entry, "恢复防护复查办结，分侧结论已同步安全检查"

    # ---------- 校验辅助 ----------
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
        if handover.get("接班班次") != entry.get("发起班次"):
            return None
        return handover

    @staticmethod
    def _find_photo(photo_no: str) -> dict[str, Any] | None:
        for row in store.rows("photo_log"):
            if row.get("登记编号") == photo_no or row.get("照片编号") == photo_no:
                return row
        return None

    @staticmethod
    def _patrol_confirmed(entry: dict[str, Any]) -> bool:
        """巡查员到场确认东西侧可隔开：看安全检查记录的巡查确认留痕。"""
        site = entry.get("通道部位")
        for safety in store.rows("safety"):
            if safety.get("检查部位") != site:
                continue
            for note in safety.get("巡查确认") or []:
                if note.get("东西侧可隔开") is True:
                    return True
        return False

    @staticmethod
    def _side_review_passed(entry: dict[str, Any], side: str) -> bool:
        """整改记录中必须存在本部位、本侧的实地复核通过结论（S6 的复核不算 S5）。"""
        site = entry.get("通道部位")
        for rectify in store.rows("rectify"):
            if rectify.get("通道部位") != site:
                continue
            if rectify.get("复核侧别") != side:
                continue
            if rectify.get("status") != "已确认":
                continue
            if str(rectify.get("复核结果") or "").strip() in SIDE_REVIEW_PASS:
                return True
        return False

    @staticmethod
    def _sync_to_safety(entry: dict[str, Any], *, stage: str) -> None:
        """实际封护与分侧复核结论同步到同部位安全检查，追加留痕、不改写历史记录。"""
        site = entry.get("通道部位")
        for safety in store.rows("safety"):
            if safety.get("检查部位") != site:
                continue
            ledger = list(safety.get("处置同步") or [])
            ledger.append({
                "来源": f"恢复防护-{stage}",
                "单据编号": entry.get("单据编号"),
                "东侧实际封护": entry.get("东侧实际封护", ""),
                "西侧实际封护": entry.get("西侧实际封护", ""),
                "东侧通行状态": entry.get("东侧通行状态", ""),
                "西侧通行状态": entry.get("西侧通行状态", ""),
                "东侧复核结论": entry.get("东侧复核结论", ""),
                "西侧复核结论": entry.get("西侧复核结论", ""),
            })
            safety["处置同步"] = ledger
            safety["abnormal"] = True
