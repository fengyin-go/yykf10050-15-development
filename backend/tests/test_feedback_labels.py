# 纠错反馈-人工标签批量办理：批量接收、按版本计票、分歧裁定、采用小票核对。
import pytest

from app.services import SERVICES
from app.store import store


def make_feedback(svc, code, reviewers="梁、田、王", version="V1"):
    entry, missing = svc.create_entry({
        "纠错编号": code,
        "原预测项": "本合同违约金可由一方单方调整",
        "正确结果": "中风险",
        "纠正原因": "模型误判风险等级",
        "负责人": "法务",
        "附注": "",
        "复核人": reviewers,
        "文本身份": f"TXT-{code}",
        "原文版本": version,
    })
    assert entry is not None and not missing
    return entry


def opinion(code, version, reviewer, sign, label=None, abstain=False):
    return {
        "纠错编号": code, "版本": version, "复核人": reviewer,
        "签字": sign, "标签": label, "弃权": abstain,
    }


class TestScenario:
    """完整办理剧本：三名复核人、两个版本、一次迟到分歧与裁定后继续办理。"""

    def test_late_dissent_and_adjudication(self):
        svc = SERVICES["feedback"]
        entry = make_feedback(svc, "FEED-T100")
        fid = entry["id"]
        registered, _ = svc.register_version(fid, "V2", "修订后文本")
        assert registered is not None

        # 1) 梁将中风险重送两次（同一签字），田只对新版投中
        results = svc.intake_labels([
            opinion("FEED-T100", "V1", "梁", "梁-01", "中风险"),
            opinion("FEED-T100", "V1", "梁", "梁-01", "中风险"),
            opinion("FEED-T100", "V1", "梁", "梁-01", "中风险"),
            opinion("FEED-T100", "V2", "田", "田-01", "中风险"),
        ])
        assert [r["ok"] for r in results] == [True, True, True, True]
        assert results[1]["重复"] and results[2]["重复"], "同一签字重复提交只记一次"

        # 旧版仍只计一人（异版意见不增加本轮票数），训练不能采用
        result, msg = svc.propose_adoption(fid, "V1", "中风险", "TRAI-T100", "训练员小赵")
        assert result is None and "不足" in msg and "田" in msg and "王" in msg

        # 2) 田补交旧版中风险；第三人王尚未发表意见，提交同一份训练登记
        r = svc.intake_labels([opinion("FEED-T100", "V1", "田", "田-02", "中风险")])[0]
        assert r["ok"]
        result, msg = svc.propose_adoption(fid, "V1", "中风险", "TRAI-T100", "训练员小赵")
        assert result is not None, msg
        receipt = result["小票"]
        assert [s["复核人"] for s in receipt["票源"]] == ["梁", "田"], "小票记录实际票源"
        assert result["待收"] == ["王"], "两份一致即可采用，明确不等待第三人"
        sample = result["样本"]
        assert sample["标注结果"] == "中风险"
        assert sample["采用小票"] == receipt["小票号"]

        # 训练样本按关联的纠错采用小票校验实际取得的票源
        verified, msg = svc.verify_sample_receipt("TRAI-T100")
        assert verified is not None
        assert [s["复核人"] for s in verified["小票"]["票源"]] == ["梁", "田"]

        # 3) 再次采用前，王提交旧版高风险：迟到分歧保留处理机会，暂停新的采用
        r = svc.intake_labels([opinion("FEED-T100", "V1", "王", "王-01", "高风险")])[0]
        assert r["ok"] and r["迟到"] and "暂停" in r["message"]
        result, msg = svc.propose_adoption(fid, "V1", "中风险", "TRAI-T101", "训练员小赵")
        assert result is None and "裁定" in msg, "未裁定的实质分歧阻止新采用"

        # 4) 先前已合法采用的小票仍可追查原票源与两名签署
        found = svc.find_receipt(receipt["小票号"])
        assert found is not None
        assert [s["复核人"] for s in found["小票"]["票源"]] == ["梁", "田"]

        # 5) 对旧版完成分歧裁定后，按同一文本身份继续办理
        adjudicated, msg = svc.adjudicate(fid, "V1", "中风险", "复核主管", "多数意见成立")
        assert adjudicated is not None

        # 重送同一份训练登记：幂等返回原小票，不重复开票、不重复落样本
        again, msg = svc.propose_adoption(fid, "V1", "中风险", "TRAI-T100", "训练员小赵")
        assert again is not None and again["重复"]
        assert again["小票"]["小票号"] == receipt["小票号"]
        samples = [row for row in store.rows("train_data") if row.get("样本编号") == "TRAI-T100"]
        assert len(samples) == 1

        # 只可采用裁定对应的一条标签：高风险登记被拒
        rejected, msg = svc.propose_adoption(fid, "V1", "高风险", "TRAI-T102", "训练员小赵")
        assert rejected is None and "裁定" in msg

        # 裁定标签可继续办理，新小票注明依据裁定
        adopted, msg = svc.propose_adoption(fid, "V1", "中风险", "TRAI-T103", "训练员小赵")
        assert adopted is not None and adopted["小票"]["依据裁定"] is not None

        # 新版意见保持独立：V2 仍只有田一票，不能采用
        result, msg = svc.propose_adoption(fid, "V2", "中风险", "TRAI-T104", "训练员小赵")
        assert result is None and "不足" in msg


class TestLabelRules:
    """逐条办理规则。"""

    def test_intake_requires_registered_version(self):
        svc = SERVICES["feedback"]
        make_feedback(svc, "FEED-T201")
        r = svc.intake_labels([opinion("FEED-T201", "V9", "梁", "梁-1", "中风险")])[0]
        assert not r["ok"] and "版本" in r["message"]

    def test_intake_requires_panel_member(self):
        svc = SERVICES["feedback"]
        make_feedback(svc, "FEED-T202")
        r = svc.intake_labels([opinion("FEED-T202", "V1", "外人", "外-1", "中风险")])[0]
        assert not r["ok"] and "复核人名单" in r["message"]

    def test_intake_requires_label_unless_abstain(self):
        svc = SERVICES["feedback"]
        make_feedback(svc, "FEED-T203")
        r = svc.intake_labels([opinion("FEED-T203", "V1", "梁", "梁-1")])[0]
        assert not r["ok"] and "标签" in r["message"]

    def test_conflicting_opinion_rejected(self):
        svc = SERVICES["feedback"]
        make_feedback(svc, "FEED-T204")
        first = svc.intake_labels([opinion("FEED-T204", "V1", "梁", "梁-1", "中风险")])[0]
        assert first["ok"]
        r = svc.intake_labels([opinion("FEED-T204", "V1", "梁", "梁-2", "高风险")])[0]
        assert not r["ok"] and "冲突" in r["message"]

    def test_abstention_not_objection_and_round_continues(self):
        svc = SERVICES["feedback"]
        entry = make_feedback(svc, "FEED-T205")
        fid = entry["id"]
        svc.intake_labels([opinion("FEED-T205", "V1", "梁", "梁-1", "中风险")])
        r = svc.intake_labels([opinion("FEED-T205", "V1", "王", "王-1", abstain=True)])[0]
        assert r["ok"]
        v1 = svc.rounds_view(fid)["版本"][0]
        assert v1["弃权"] == ["王"] and v1["待收"] == ["田"]
        # 弃权不是实质反对：田补票后仍具备采用资格
        svc.intake_labels([opinion("FEED-T205", "V1", "田", "田-1", "中风险")])
        result, msg = svc.propose_adoption(fid, "V1", "中风险", "TRAI-T205", "训练员")
        assert result is not None, msg
        # 弃权后不再接收其意见
        r = svc.intake_labels([opinion("FEED-T205", "V1", "王", "王-2", "高风险")])[0]
        assert not r["ok"] and "弃权" in r["message"]

    def test_adjudication_guards(self):
        svc = SERVICES["feedback"]
        entry = make_feedback(svc, "FEED-T206")
        fid = entry["id"]
        result, msg = svc.adjudicate(fid, "V1", "中风险", "主管")
        assert result is None and "没有待裁定" in msg
        svc.intake_labels([
            opinion("FEED-T206", "V1", "梁", "梁-1", "中风险"),
            opinion("FEED-T206", "V1", "田", "田-1", "高风险"),
        ])
        result, msg = svc.adjudicate(fid, "V1", "低风险", "主管")
        assert result is None and "分歧标签" in msg
        result, msg = svc.adjudicate(fid, "V1", "高风险", "主管")
        assert result is not None

    def test_reviewers_locked_after_opinions(self):
        svc = SERVICES["feedback"]
        entry = make_feedback(svc, "FEED-T207")
        fid = entry["id"]
        svc.intake_labels([opinion("FEED-T207", "V1", "梁", "梁-1", "中风险")])
        result, msg = svc.set_reviewers(fid, "梁、田")
        assert result is None and "不能再调整" in msg

    def test_sample_without_receipt(self):
        svc = SERVICES["feedback"]
        result, msg = svc.verify_sample_receipt("TRAI-0001")
        assert result is None and "未关联" in msg
        result, msg = svc.verify_sample_receipt("TRAI-XXXX")
        assert result is None and "不存在" in msg

    def test_cross_version_votes_not_counted(self):
        svc = SERVICES["feedback"]
        entry = make_feedback(svc, "FEED-T208")
        fid = entry["id"]
        svc.register_version(fid, "V2")
        svc.intake_labels([
            opinion("FEED-T208", "V1", "梁", "梁-1", "中风险"),
            opinion("FEED-T208", "V2", "田", "田-1", "中风险"),
            opinion("FEED-T208", "V2", "王", "王-1", "中风险"),
        ])
        result, msg = svc.propose_adoption(fid, "V1", "中风险", "TRAI-T208", "训练员")
        assert result is None and "不足" in msg, "异版意见不增加本轮票数"
        result, msg = svc.propose_adoption(fid, "V2", "中风险", "TRAI-T208", "训练员")
        assert result is not None, "本版两票一致可采用"

    def test_same_sample_no_cannot_rebind(self):
        svc = SERVICES["feedback"]
        entry = make_feedback(svc, "FEED-T209")
        fid = entry["id"]
        svc.intake_labels([
            opinion("FEED-T209", "V1", "梁", "梁-1", "中风险"),
            opinion("FEED-T209", "V1", "田", "田-1", "中风险"),
        ])
        result, _ = svc.propose_adoption(fid, "V1", "中风险", "TRAI-T209", "训练员")
        assert result is not None
        result, msg = svc.propose_adoption(fid, "V1", "高风险", "TRAI-T209", "训练员")
        assert result is None and "不能重复登记" in msg

    def test_router_registered(self):
        from app.main import app
        paths = []
        for route in app.routes:
            if hasattr(route, "path"):
                paths.append(route.path)
            else:  # 挂载的子路由（如纠错反馈标签办理入口）
                paths.extend(r.path for r in route.original_router.routes)
        assert "/api/feedback/labels/batch" in paths
        assert "/api/feedback/{entry_id}/adoptions" in paths
        assert "/api/feedback/{entry_id}/adjudications" in paths
        assert "/api/feedback/receipts/{receipt_no}" in paths


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
