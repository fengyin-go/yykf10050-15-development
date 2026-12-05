"""业务路由汇总：纠错反馈的标签办理入口先于通用资源路由注册，
其余模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import feedback, resource

ROUTERS = [feedback, resource]
