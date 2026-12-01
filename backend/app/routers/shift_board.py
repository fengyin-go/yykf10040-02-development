"""当班处置看板专用接口。

通用资源路由负责四个处置域的列表/登记/动作；本路由只承担看板聚合与看板发起动作，
路径前缀固定，先于 /api/{module} 动态路由注册，避免被资源路由抢占。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.schemas import ActionResult
from app.services.shift_board import ShiftBoardService

router = APIRouter(prefix="/api/shift-board", tags=["当班处置看板"])
service = ShiftBoardService()


class BoardPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)


@router.get("")
def get_board(shift: str, site: str | None = None) -> dict[str, Any]:
    """按班次聚合待接、在办事项与部位两侧实际封护状态。"""
    return service.board(shift=shift.strip(), site=site.strip() if site else None)


@router.get("/handovers/{handover_id}")
def get_handover_view(handover_id: int) -> dict[str, Any]:
    """接班视图：回执明细、东西侧通行状态与同部位待办。"""
    view = service.handover_view(handover_id)
    if view is None:
        return {"ok": False, "message": f"交班接收回执 {handover_id} 不存在"}
    return view


@router.post("/measures", response_model=ActionResult)
def create_measure(payload: BoardPayload) -> ActionResult:
    """安全员从当班隐患生成临时措施。"""
    entry, message = service.create_measure_from_hazard(payload.values)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/restores", response_model=ActionResult)
def create_restore(payload: BoardPayload) -> ActionResult:
    """安全员从看板发起恢复防护（不预选封闭侧别）。"""
    entry, message = service.create_restore(payload.values)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/patrol", response_model=ActionResult)
def patrol_confirm(payload: BoardPayload) -> ActionResult:
    """巡查员到场确认东西侧可隔开，留痕安全检查。"""
    entry, message = service.patrol_confirm(payload.values)
    return ActionResult(ok=entry is not None, message=message, entry=entry)
