"""纠错反馈标签办理入口：批量接收人工标签、复核人名单、原文版本登记、
训练登记（采用）、分歧裁定，以及小票/样本票源核对。

业务判断全部落在 FeedbackService，路由只做载荷解析与结果包装。
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas import (
    ActionResult,
    AdjudicationPayload,
    AdoptionPayload,
    LabelIntakePayload,
    ReviewersPayload,
    VersionPayload,
)
from app.services import service_for
from app.services.feedback import FeedbackService

router = APIRouter(prefix="/api/feedback", tags=["纠错反馈标签办理"])


def _service() -> FeedbackService:
    service = service_for("feedback")
    assert isinstance(service, FeedbackService)
    return service


@router.post("/labels/batch", response_model=ActionResult)
def intake_labels(payload: LabelIntakePayload) -> ActionResult:
    """批量接收人工标签：一次提交多条意见，逐条回执。"""
    results = _service().intake_labels([item.model_dump() for item in payload.items])
    accepted = sum(1 for item in results if item["ok"] and not item.get("重复"))
    return ActionResult(
        ok=all(item["ok"] for item in results),
        message=f"批量接收完成：新受理{accepted}条，共{len(results)}条",
        entry={"items": results},
    )


@router.post("/{entry_id}/reviewers", response_model=ActionResult)
def set_reviewers(entry_id: int, payload: ReviewersPayload) -> ActionResult:
    entry, message = _service().set_reviewers(entry_id, payload.复核人)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/{entry_id}/versions", response_model=ActionResult)
def register_version(entry_id: int, payload: VersionPayload) -> ActionResult:
    entry, message = _service().register_version(entry_id, payload.版本, payload.说明 or "")
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/{entry_id}/adoptions", response_model=ActionResult)
def propose_adoption(entry_id: int, payload: AdoptionPayload) -> ActionResult:
    """训练登记（采用）：计票满足条件则开具小票并把标签落入训练样本。"""
    result, message = _service().propose_adoption(
        entry_id, payload.版本, payload.标签, payload.样本编号, payload.训练员
    )
    return ActionResult(ok=result is not None, message=message, entry=result)


@router.post("/{entry_id}/adjudications", response_model=ActionResult)
def adjudicate(entry_id: int, payload: AdjudicationPayload) -> ActionResult:
    entry, message = _service().adjudicate(
        entry_id, payload.版本, payload.裁定标签, payload.裁定人, payload.说明 or ""
    )
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.get("/receipts/{receipt_no}", response_model=dict)
def receipt_detail(receipt_no: str) -> dict:
    """核对小票：历史合法开具的小票始终返回当时的票源。"""
    found = _service().find_receipt(receipt_no)
    if found is None:
        raise HTTPException(status_code=404, detail=f"小票{receipt_no}不存在")
    return found


@router.get("/sample-receipts/{sample_no}", response_model=dict)
def sample_receipt(sample_no: str) -> dict:
    """训练样本按关联的纠错采用小票，校验实际取得的票源。"""
    result, message = _service().verify_sample_receipt(sample_no)
    if result is None:
        raise HTTPException(status_code=404, detail=message)
    return {**result, "message": message}


@router.get("/{entry_id}/rounds", response_model=dict)
def rounds_view(entry_id: int) -> dict:
    """各原文版本的计票轮次：票源、待收、弃权、分歧、裁定与小票。"""
    view = _service().rounds_view(entry_id)
    if view is None:
        raise HTTPException(status_code=404, detail=f"纠错 {entry_id} 不存在或已归档")
    return view
