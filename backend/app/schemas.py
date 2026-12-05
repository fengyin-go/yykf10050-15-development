"""通用接口契约；模块字段由领域服务持有，不再为每个模块复制一份模型类。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    size: int = 20


class ActionResult(BaseModel):
    ok: bool
    message: str
    entry: dict[str, Any] | None = None


class EntryPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


class ActionPayload(BaseModel):
    action: str
    remark: str | None = None


# ---------- 纠错反馈：人工标签批量办理 ----------


class LabelIntakeItem(BaseModel):
    """一条评审意见：核对（纠错编号, 原文版本, 复核人, 签字）后接收。"""

    纠错编号: str
    版本: str
    复核人: str
    签字: str
    标签: str | None = None
    弃权: bool = False


class LabelIntakePayload(BaseModel):
    """一次提交多条意见的批量接收载荷。"""

    items: list[LabelIntakeItem] = Field(min_length=1)


class ReviewersPayload(BaseModel):
    复核人: str


class VersionPayload(BaseModel):
    版本: str
    说明: str | None = None


class AdoptionPayload(BaseModel):
    """训练登记（采用）：按版本与标签计票，满足条件后开具小票。"""

    版本: str
    标签: str
    样本编号: str
    训练员: str


class AdjudicationPayload(BaseModel):
    版本: str
    裁定标签: str
    裁定人: str
    说明: str | None = None
