"""纠错反馈领域服务：通用骨架来自基类；人工标签的批量接收、按版本计票、
分歧裁定与采用小票核对在本文件内闭环。

办理规则（与业务约定一一对应）：
- 评审标签按（文本身份, 原文版本）计票，异版意见不增加本轮票数；
- 同一复核人重复提交同一签字只记一次，同一复核人同一版本只保留一条有效意见；
- 至少两份一致且无未裁定的实质反对才具备采用资格；
- 未提交意见的复核人不阻塞采用，可稍后补交或明确弃权（待收意见能接续）；
- 迟到分歧保留处理机会：到达后暂停新的采用，已合法开具的小票保留原票源；
- 分歧须先裁定，裁定后按同一文本身份继续办理，只可采用裁定对应的一条标签。
"""
from __future__ import annotations

import re
from typing import Any

from app.services.base import BaseModuleService
from app.store import store

MIN_CONSISTENT_VOTES = 2  # 至少两份一致意见才具备采用资格
_PANEL_SPLIT = re.compile(r"[、,，;；/\s]+")


def _split_reviewers(raw: Any) -> list[str]:
    names = [part.strip() for part in _PANEL_SPLIT.split(str(raw or "")) if part.strip()]
    return list(dict.fromkeys(names))


class FeedbackService(BaseModuleService):
    MODULE = "feedback"
    ENTITY = "纠错"
    OPERATION_TERM = "纠错确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["纠错编号", "原预测项", "正确结果", "纠正原因", "负责人", "附注"]
    REQUIRED_FIELDS = ["纠错编号", "原预测项", "正确结果"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"纠错确认": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    # ---------- 登记 ----------

    def _create_entry(self, values: dict[str, Any]):
        entry, missing = super()._create_entry(values)
        if entry is not None:
            entry["文本身份"] = (
                str(values.get("文本身份") or entry.get("纠错编号") or "").strip()
                or f"纠错{entry['id']}"
            )
            entry["复核人"] = _split_reviewers(values.get("复核人"))
            first = str(values.get("原文版本") or "V1").strip() or "V1"
            entry["原文版本"] = [{"版本": first, "说明": "登记时的原文版本", "序号": 1}]
            entry["评审意见"] = []
            entry["裁定"] = []
            entry["小票"] = []
            entry["办理序号"] = 1
            self._refresh_summary(entry)
        return entry, missing

    # ---------- 状态工具 ----------

    @staticmethod
    def _ensure_state(entry: dict[str, Any]) -> None:
        """为早期登记（含种子数据）补齐标签办理状态。"""
        entry.setdefault("文本身份", str(entry.get("纠错编号") or f"纠错{entry.get('id')}"))
        entry.setdefault("复核人", [])
        entry.setdefault("原文版本", [{"版本": "V1", "说明": "默认版本", "序号": 1}])
        entry.setdefault("评审意见", [])
        entry.setdefault("裁定", [])
        entry.setdefault("小票", [])
        entry.setdefault("办理序号", 1)

    @staticmethod
    def _next_seq(entry: dict[str, Any]) -> int:
        entry["办理序号"] = int(entry.get("办理序号", 0)) + 1
        return entry["办理序号"]

    def _round(self, entry: dict[str, Any], version: str) -> dict[str, Any]:
        """汇总某一原文版本的计票轮次：票源、待收、弃权与未裁定分歧。"""
        opinions = [o for o in entry["评审意见"] if o["版本"] == version]
        votes = [o for o in opinions if not o.get("弃权")]
        spoken = {o["复核人"] for o in opinions}
        pending = [name for name in entry["复核人"] if name not in spoken]
        sources: dict[str, list[dict[str, str]]] = {}
        for opinion in votes:
            sources.setdefault(opinion["标签"], []).append(
                {"复核人": opinion["复核人"], "签字": opinion["签字"]}
            )
        adjudications = [a for a in entry["裁定"] if a["版本"] == version]
        last = adjudications[-1] if adjudications else None
        if last is None:
            dissent = votes if len({o["标签"] for o in votes}) > 1 else []
        else:
            dissent = [
                o for o in votes
                if o["标签"] != last["裁定标签"] and o["序号"] > last["序号"]
            ]
        return {
            "版本": version,
            "票数": {label: len(src) for label, src in sources.items()},
            "票源": sources,
            "弃权": [o["复核人"] for o in opinions if o.get("弃权")],
            "待收": pending,
            "裁定": adjudications,
            "最近裁定": last,
            "分歧意见": dissent,
            "未裁定分歧": bool(dissent),
        }

    def _refresh_summary(self, entry: dict[str, Any]) -> None:
        pending: dict[str, list[str]] = {}
        disputed: list[str] = []
        for item in entry["原文版本"]:
            rnd = self._round(entry, item["版本"])
            if rnd["待收"]:
                pending[item["版本"]] = rnd["待收"]
            if rnd["未裁定分歧"]:
                disputed.append(item["版本"])
        entry["标签办理"] = {
            "版本数": len(entry["原文版本"]),
            "小票数": len(entry["小票"]),
            "未裁定分歧版本": disputed,
            "待收": pending,
        }

    # ---------- 复核人名单与原文版本 ----------

    def set_reviewers(self, entry_id: int, raw: str) -> tuple[dict[str, Any] | None, str]:
        names = _split_reviewers(raw)
        if not names:
            return None, "复核人名单不能为空"
        with store.edit(self.MODULE):
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            self._ensure_state(entry)
            if entry["评审意见"]:
                return None, "已收到评审意见，不能再调整复核人名单"
            entry["复核人"] = names
            self._refresh_summary(entry)
            return entry, f"复核人名单已登记：{'、'.join(names)}"

    def register_version(
        self, entry_id: int, version: str, note: str = ""
    ) -> tuple[dict[str, Any] | None, str]:
        version = (version or "").strip()
        if not version:
            return None, "版本号不能为空"
        with store.edit(self.MODULE):
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            self._ensure_state(entry)
            if version in [item["版本"] for item in entry["原文版本"]]:
                return None, f"版本「{version}」已登记"
            entry["原文版本"].append({
                "版本": version,
                "说明": note or "后续登记的原文版本",
                "序号": self._next_seq(entry),
            })
            self._refresh_summary(entry)
            return entry, f"已登记版本{version}，按同一文本身份「{entry['文本身份']}」继续办理"

    # ---------- 批量接收人工标签 ----------

    def intake_labels(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """一次提交多条意见：逐条核对原文版本与复核人身份后接收。"""
        with store.edit(self.MODULE):
            rows = store.rows(self.MODULE)
            return [self._intake_one(rows, item) for item in items]

    def _intake_one(self, rows: list[dict[str, Any]], item: dict[str, Any]) -> dict[str, Any]:
        base = {
            "纠错编号": item.get("纠错编号"),
            "版本": item.get("版本"),
            "复核人": item.get("复核人"),
        }
        code = str(item.get("纠错编号") or "").strip()
        version = str(item.get("版本") or "").strip()
        reviewer = str(item.get("复核人") or "").strip()
        signature = str(item.get("签字") or "").strip()
        label = str(item.get("标签") or "").strip()
        abstain = bool(item.get("弃权"))
        if not all([code, version, reviewer, signature]):
            return {**base, "ok": False, "message": "纠错编号、版本、复核人、签字均为必填"}
        if not abstain and not label:
            return {**base, "ok": False, "message": "未勾选弃权时必须给出评审标签"}
        entry = next((row for row in rows if row.get("纠错编号") == code), None)
        if entry is None:
            return {**base, "ok": False, "message": f"纠错{code}不存在"}
        self._ensure_state(entry)
        if version not in [v["版本"] for v in entry["原文版本"]]:
            return {**base, "ok": False, "message": f"版本「{version}」未登记，须核对原文版本后接收"}
        if reviewer not in entry["复核人"]:
            return {**base, "ok": False, "message": f"{reviewer}不在本纠错的复核人名单中"}
        existing = [
            o for o in entry["评审意见"]
            if o["版本"] == version and o["复核人"] == reviewer
        ]
        if existing:
            first = existing[0]
            if first.get("弃权"):
                return {**base, "ok": False, "message": f"{reviewer}已明确弃权，本版本不再接收其意见"}
            if abstain:
                return {**base, "ok": False, "message": f"{reviewer}已提交意见，不能改为弃权"}
            if first["标签"] == label:
                note = (
                    "重复提交同一签字，只记一次"
                    if first["签字"] == signature
                    else "同一复核人同一标签，只记一次"
                )
                return {**base, "ok": True, "重复": True, "message": note}
            return {
                **base, "ok": False,
                "message": f"{reviewer}在版本{version}已投「{first['标签']}」，与本次「{label}」冲突",
            }
        late = any(rc["版本"] == version for rc in entry["小票"])
        entry["评审意见"].append({
            "版本": version,
            "复核人": reviewer,
            "签字": signature,
            "标签": label,
            "弃权": abstain,
            "迟到": late,
            "序号": self._next_seq(entry),
        })
        self._refresh_summary(entry)
        if abstain:
            return {**base, "ok": True, "message": f"已记录{reviewer}对版本{version}的弃权"}
        message = f"已接收{reviewer}对版本{version}的「{label}」意见"
        adopted = {rc["采用标签"] for rc in entry["小票"] if rc["版本"] == version}
        if late and label not in adopted:
            message += "；迟到分歧已保留，未裁定前暂停新的采用"
        return {**base, "ok": True, "迟到": late, "message": message}

    # ---------- 训练登记（采用） ----------

    def propose_adoption(
        self, entry_id: int, version: str, label: str, sample_no: str, trainer: str
    ) -> tuple[dict[str, Any] | None, str]:
        version = (version or "").strip()
        label = (label or "").strip()
        sample_no = (sample_no or "").strip()
        trainer = (trainer or "").strip()
        if not all([version, label, sample_no, trainer]):
            return None, "版本、标签、样本编号、训练员均为必填"
        with store.edit(self.MODULE):
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            self._ensure_state(entry)
            if version not in [item["版本"] for item in entry["原文版本"]]:
                return None, f"版本「{version}」未登记，请先核对原文版本"
            for receipt in entry["小票"]:
                if receipt["样本编号"] != sample_no:
                    continue
                if receipt["版本"] == version and receipt["采用标签"] == label:
                    rnd = self._round(entry, version)
                    return {
                        "小票": receipt,
                        "重复": True,
                        "待收": rnd["待收"],
                        "未裁定分歧": rnd["未裁定分歧"],
                    }, f"训练登记{sample_no}已采用，小票{receipt['小票号']}仍有效"
                return None, (
                    f"样本编号{sample_no}已按版本{receipt['版本']}标签"
                    f"「{receipt['采用标签']}」采用（小票{receipt['小票号']}），不能重复登记"
                )
            if any(row.get("样本编号") == sample_no for row in store.rows("train_data")):
                return None, f"样本编号{sample_no}已存在，请更换训练登记编号"
            rnd = self._round(entry, version)
            last = rnd["最近裁定"]
            if last is not None and label != last["裁定标签"]:
                return None, (
                    f"版本{version}已裁定为「{last['裁定标签']}」，只可采用裁定对应的一条标签"
                )
            if rnd["未裁定分歧"]:
                detail = "、".join(
                    f"{o['复核人']}投「{o['标签']}」" for o in rnd["分歧意见"]
                )
                return None, (
                    f"版本{version}存在未裁定的实质分歧（{detail}），须先裁定，已暂停新的采用"
                )
            supporters = rnd["票源"].get(label, [])
            if len(supporters) < MIN_CONSISTENT_VOTES:
                pending = "、".join(rnd["待收"]) or "无"
                return None, (
                    f"版本{version}标签「{label}」一致意见不足{MIN_CONSISTENT_VOTES}份"
                    f"（当前{len(supporters)}份），待收意见：{pending}"
                )
            receipt = {
                "小票号": f"RCPT-{entry['纠错编号']}-{len(entry['小票']) + 1:02d}",
                "文本身份": entry["文本身份"],
                "版本": version,
                "采用标签": label,
                "票源": supporters,
                "样本编号": sample_no,
                "训练员": trainer,
                "依据裁定": last["序号"] if last else None,
                "序号": self._next_seq(entry),
            }
            entry["小票"].append(receipt)
            self._refresh_summary(entry)
            result: dict[str, Any] = {"小票": receipt, "待收": rnd["待收"], "重复": False}
        sample, sample_msg = self._create_sample(entry, receipt)
        if sample is None:
            return None, sample_msg
        result["样本"] = sample
        suffix = ""
        if rnd["待收"]:
            suffix = f"；待收意见：{'、'.join(rnd['待收'])}（可稍后补交或明确弃权）"
        return result, f"已采用并开具小票{receipt['小票号']}，标签「{label}」进入样本{sample_no}{suffix}"

    @staticmethod
    def _create_sample(entry: dict[str, Any], receipt: dict[str, Any]):
        from app.services import SERVICES  # 延迟导入，避免服务注册表循环依赖

        train_svc = SERVICES["train_data"]
        return train_svc.create_from_adoption(
            样本编号=receipt["样本编号"],
            条款原文=str(entry.get("原预测项") or ""),
            标注结果=receipt["采用标签"],
            标注人员="、".join(src["复核人"] for src in receipt["票源"]),
            训练员=receipt["训练员"],
            小票号=receipt["小票号"],
            纠错编号=str(entry.get("纠错编号") or ""),
            文本身份=receipt["文本身份"],
            版本=receipt["版本"],
        )

    # ---------- 分歧裁定 ----------

    def adjudicate(
        self, entry_id: int, version: str, ruling_label: str, adjudicator: str, note: str = ""
    ) -> tuple[dict[str, Any] | None, str]:
        version = (version or "").strip()
        ruling_label = (ruling_label or "").strip()
        adjudicator = (adjudicator or "").strip()
        if not all([version, ruling_label, adjudicator]):
            return None, "版本、裁定标签、裁定人均为必填"
        with store.edit(self.MODULE):
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            self._ensure_state(entry)
            if version not in [item["版本"] for item in entry["原文版本"]]:
                return None, f"版本「{version}」未登记"
            rnd = self._round(entry, version)
            if not rnd["未裁定分歧"]:
                return None, f"版本{version}当前没有待裁定的实质分歧"
            disputed = sorted({o["标签"] for o in rnd["分歧意见"]})
            if ruling_label not in disputed:
                return None, f"裁定标签须来自分歧标签：{'、'.join(disputed)}"
            entry["裁定"].append({
                "版本": version,
                "裁定标签": ruling_label,
                "裁定人": adjudicator,
                "说明": note or "",
                "序号": self._next_seq(entry),
            })
            self._refresh_summary(entry)
            return entry, (
                f"版本{version}分歧已裁定为「{ruling_label}」，"
                f"按同一文本身份「{entry['文本身份']}」继续办理"
            )

    # ---------- 进度与小票核对 ----------

    def rounds_view(self, entry_id: int) -> dict[str, Any] | None:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None
        self._ensure_state(entry)
        versions = []
        for item in entry["原文版本"]:
            rnd = self._round(entry, item["版本"])
            versions.append({
                "版本": item["版本"],
                "说明": item.get("说明", ""),
                "票数": rnd["票数"],
                "票源": rnd["票源"],
                "弃权": rnd["弃权"],
                "待收": rnd["待收"],
                "未裁定分歧": rnd["未裁定分歧"],
                "分歧意见": [
                    {"复核人": o["复核人"], "标签": o["标签"], "迟到": o.get("迟到", False)}
                    for o in rnd["分歧意见"]
                ],
                "裁定": rnd["裁定"],
                "小票": [rc for rc in entry["小票"] if rc["版本"] == item["版本"]],
            })
        return {
            "id": entry["id"],
            "纠错编号": entry.get("纠错编号"),
            "文本身份": entry["文本身份"],
            "复核人": entry["复核人"],
            "版本": versions,
        }

    def find_receipt(self, receipt_no: str) -> dict[str, Any] | None:
        """按小票号核对：历史合法开具的小票始终保留当时的票源。"""
        for entry in store.rows(self.MODULE):
            self._ensure_state(entry)
            for receipt in entry["小票"]:
                if receipt["小票号"] == receipt_no:
                    return {
                        "小票": receipt,
                        "纠错编号": entry.get("纠错编号"),
                        "文本身份": entry["文本身份"],
                    }
        return None

    def verify_sample_receipt(self, sample_no: str) -> tuple[dict[str, Any] | None, str]:
        """训练样本按关联的纠错采用小票，校验实际取得的票源。"""
        sample = next(
            (row for row in store.rows("train_data") if row.get("样本编号") == sample_no),
            None,
        )
        if sample is None:
            return None, f"训练样本{sample_no}不存在"
        receipt_no = sample.get("采用小票")
        if not receipt_no:
            return None, f"训练样本{sample_no}未关联纠错采用小票"
        found = self.find_receipt(receipt_no)
        if found is None:
            return None, f"小票{receipt_no}未找到"
        signers = "、".join(
            f"{src['复核人']}({src['签字']})" for src in found["小票"]["票源"]
        )
        return {**found, "样本": sample}, f"样本{sample_no}票源核对一致：{signers}"
