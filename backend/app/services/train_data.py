"""训练样本领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

另提供 `create_from_adoption`：纠错反馈完成标签采用后，按小票把标签落入样本，
样本记录采用小票号，供后续核对实际取得的票源。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class TrainDataService(BaseModuleService):
    MODULE = "train_data"
    ENTITY = "训练样本"
    OPERATION_TERM = "样本确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["样本编号", "条款原文", "标注结果", "标注人员", "负责人", "附注"]
    REQUIRED_FIELDS = ["样本编号", "条款原文", "标注结果"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"样本确认": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def create_from_adoption(
        self,
        *,
        样本编号: str,
        条款原文: str,
        标注结果: str,
        标注人员: str,
        训练员: str,
        小票号: str,
        纠错编号: str,
        文本身份: str,
        版本: str,
    ) -> tuple[dict[str, Any] | None, str]:
        """纠错采用开票后落样本：样本关联小票，票源以采用时的签署为准。"""
        with store.edit(self.MODULE):
            rows = store.rows(self.MODULE)
            if any(row.get("样本编号") == 样本编号 for row in rows):
                return None, f"样本编号{样本编号}已存在"
            entry = {
                "id": max((int(row.get("id", 0)) for row in rows), default=0) + 1,
                "样本编号": 样本编号,
                "条款原文": 条款原文,
                "标注结果": 标注结果,
                "标注人员": 标注人员,
                "负责人": 训练员,
                "附注": f"纠错{纠错编号}{版本}采用，小票{小票号}",
                "status": self.STATUS_ORDER[0],
                "pending": True,
                "abnormal": False,
                "采用小票": 小票号,
                "纠错编号": 纠错编号,
                "文本身份": 文本身份,
                "版本": 版本,
            }
            rows.append(entry)
            return entry, f"训练样本{样本编号}已登记"
