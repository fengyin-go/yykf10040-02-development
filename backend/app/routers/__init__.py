"""业务路由汇总：看板固定路径先注册，模块动态资源路由后注册。"""
from __future__ import annotations

from app.routers import resource, shift_board

# shift_board 含 /api/shift-board 固定前缀，必须在资源动态路由 /api/{module} 之前。
ROUTERS = [shift_board, resource]
