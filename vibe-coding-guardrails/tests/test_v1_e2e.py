import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "vibe_guardrails.py"
SPEC = importlib.util.spec_from_file_location("vibe_guardrails_v1_e2e", SCRIPT)
guardrails = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = guardrails
SPEC.loader.exec_module(guardrails)


class V1EndToEndAcceptance(unittest.TestCase):
    def new_project(self):
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name)
        initialized = guardrails.initialize(root, "收藏夹", "做一个整理收藏内容的小工具")
        return temp, root, initialized

    def confirm_and_task(self, root, owner="ENGINEER", objective="实现收藏卡片"):
        proposal = guardrails.update_mvp_proposal(root, "添加并查看收藏内容；暂不做搜索和多人账号", ["添加并查看收藏内容"], [])
        guardrails.confirm_mvp(root, proposal["summary"], ["收藏卡片"], [], True, proposal["version"])
        (root / "src").mkdir(exist_ok=True)
        (root / "src" / "card.py").write_text("def render(): return 'card'\n", encoding="utf-8")
        return guardrails.set_current_task(root, owner, objective, ["MVP 已确认"], ["src/card.py"], ["登录", "支付"], ["卡片可用"], ["代码", "测试"], "STANDARD", ["src/card.py"])

    def create_bug(self, root, title="保存收藏时显示成功但实际失败"):
        return guardrails.create_issue(root, title, "BUG", title, ["保存结果真实可靠"], "user", {"severity": "HIGH"})["issue"]

    def succeed_issue(self, root, issue_id, approach="修正保存结果判断", context=None):
        return guardrails.record_attempt(root, "结果判断错误", approach, "自动测试通过", "SUCCEEDED", "", context or {"automated_tests_passed": True}, issue_id=issue_id, approach_key=approach)

    def test_e2e_01_new_project_mvp_confirmation_and_automatic_progress(self):
        temp, root, initialized = self.new_project()
        self.addCleanup(temp.cleanup)
        self.assertTrue(initialized["decision"]["requires_confirmation"])
        proposal = guardrails.update_mvp_proposal(root, "添加并查看收藏内容；暂不做搜索", ["添加并查看收藏内容"], [])
        state = guardrails.confirm_mvp(root, proposal["summary"], ["收藏卡片"], [], True, proposal["version"])
        self.assertEqual(state["phase"], "FEASIBILITY")
        (root / "src").mkdir()
        (root / "src" / "card.py").write_text("PASS = True\n", encoding="utf-8")
        task = guardrails.set_current_task(root, "ENGINEER", "实现收藏卡片", ["MVP 已确认"], ["src/card.py"], [], ["卡片可用"], ["代码", "测试"], "STANDARD", ["src/card.py"])
        state = guardrails.Store(root).load()
        self.assertEqual((state["phase"], state["milestone"]["status"], task["status"]), ("DEVELOPMENT", "ACTIVE", "Active"))
        self.assertEqual(set(guardrails.route_context(root)["files"]), {".vibe/CURRENT_TASK.md", "ARCHITECTURE.md", "src/card.py"})
        self.assertNotIn("CONFIRMATION_GATE", state["active_gates"])

    def test_e2e_02_later_feature_becomes_issue_without_interrupting_task(self):
        temp, root, _ = self.new_project(); self.addCleanup(temp.cleanup)
        original = self.confirm_and_task(root)
        result = guardrails.intake_issue(root, "以后增加搜索，现在别做", {"future_request": True})
        state = guardrails.Store(root).load()
        self.assertEqual(result["issue"]["owner"], "PM")
        self.assertEqual(result["issue"]["status"], "Inbox")
        self.assertEqual(state["current_task"]["task_id"], original["task_id"])
        self.assertEqual(state["current_task"]["status"], "Active")

    def test_e2e_03_bug_engineer_fix_then_independent_pm_verify(self):
        temp, root, _ = self.new_project(); self.addCleanup(temp.cleanup)
        self.confirm_and_task(root)
        bug = self.create_bug(root)
        guardrails.start_issue(root, bug["id"], ["src/card.py"], ["支付"], ["src/card.py"])
        self.assertEqual(guardrails.Store(root).load()["current_task"]["owner"], "ENGINEER")
        self.succeed_issue(root, bug["id"])
        self.assertEqual(guardrails.get_issue(guardrails.Store(root).load_issues(), bug["id"])["status"], "Verify")
        with self.assertRaises(SystemExit):
            guardrails.verify_issue(root, bug["id"], "ENGINEER", True, "我自己测试通过")
        accepted = guardrails.verify_issue(root, bug["id"], "PM", True, "保存成功和失败提示与实际结果一致")
        self.assertEqual(accepted["status"], "Done")

    def test_e2e_04_ux_designer_to_engineer_to_designer_acceptance(self):
        temp, root, _ = self.new_project(); self.addCleanup(temp.cleanup)
        self.confirm_and_task(root)
        ux = guardrails.create_issue(root, "卡片层级看起来很乱", "UX", "标题和摘要缺少层级", ["信息层级清楚"], "user", {})["issue"]
        guardrails.start_issue(root, ux["id"], ["DESIGN.md"], [], [])
        self.assertEqual(guardrails.route_context(root)["owner"], "DESIGNER")
        handed = guardrails.handoff_issue(root, ux["id"], "ENGINEER", "设计方案已明确，需要实现")
        self.assertEqual((handed["owner"], handed["status"]), ("ENGINEER", "Ready"))
        guardrails.start_issue(root, ux["id"], ["src/card.py"], [], ["src/card.py"])
        visual = {"browser_available": True, "browser_opened": True, "visual_verified": True, "visual_verifier": "DESIGNER"}
        self.succeed_issue(root, ux["id"], "调整卡片排版", visual)
        with self.assertRaises(SystemExit):
            guardrails.verify_issue(root, ux["id"], "PM", True, "看起来可以")
        self.assertEqual(guardrails.verify_issue(root, ux["id"], "DESIGNER", True, "层级与设计约束一致", visual)["status"], "Done")

    def test_e2e_05_failures_block_continue_and_allow_bounded_recovery(self):
        temp, root, _ = self.new_project(); self.addCleanup(temp.cleanup)
        self.confirm_and_task(root)
        for index, approach in enumerate(("校正参数", "调整重试", "替换适配器"), start=1):
            result = guardrails.record_attempt(root, f"方案 {index}", approach, "测试仍失败", "FAILED", "问题未解决", {}, approach_key=approach)
        self.assertEqual(result["stop_loss"], "BLOCKER")
        self.assertEqual(guardrails.decide(root, "继续", {"within_execution_envelope": True})["gate"], "BLOCKER_GATE")
        self.assertEqual(guardrails.resolve_blocker(root, "DOWNGRADE", downgraded_objective="先支持本地保存")["task_status"], "Active")
        self.assertEqual(guardrails.Store(root).load()["milestone"]["status"], "ACTIVE")

    def test_e2e_06_noncurrent_blocker_does_not_freeze_whole_milestone(self):
        temp, root, _ = self.new_project(); self.addCleanup(temp.cleanup)
        self.confirm_and_task(root)
        bug = self.create_bug(root)
        guardrails.start_issue(root, bug["id"], ["src/card.py"], [], ["src/card.py"])
        guardrails.record_attempt(root, "平台支持", "调用平台接口", "发现平台限制", "FAILED", "platform limit", {}, issue_id=bug["id"], approach_key="平台接口")
        override = guardrails.override_current_task(root, "DESIGNER", "准备 Demo 视觉", ["明天 Demo"], ["DESIGN.md"], [], ["视觉清晰"], ["设计调整"], "QUICK", [], "明天要 Demo，先做视觉")
        self.assertEqual(override["task"]["status"], "Active")
        decision = guardrails.decide(root, "继续", {"within_execution_envelope": True})
        self.assertNotEqual(decision["gate"], "BLOCKER_GATE")
        self.assertEqual(guardrails.Store(root).load()["milestone"]["status"], "ACTIVE")
        self.assertEqual(guardrails.get_issue(guardrails.Store(root).load_issues(), bug["id"])["status"], "Ready")
        visual = {"browser_available": True, "browser_opened": True, "visual_verified": True, "visual_verifier": "DESIGNER"}
        guardrails.record_attempt(root, "视觉规则明确", "完成 Demo 视觉", "视觉检查通过", "SUCCEEDED", "", visual, approach_key="完成 Demo 视觉")
        self.assertTrue(guardrails.milestone_check(root)["ready"])
        self.assertFalse(guardrails.release_check(root)["ready"])
        self.assertTrue(guardrails.release_check(root)["all_active_blockers"])

    def test_e2e_07_priority_override_preserves_unfinished_work(self):
        temp, root, _ = self.new_project(); self.addCleanup(temp.cleanup)
        old = self.confirm_and_task(root)
        result = guardrails.override_current_task(root, "DESIGNER", "先优化 Demo 首页", ["明天展示"], ["DESIGN.md"], [], ["首页清晰"], ["设计结果"], "QUICK", [], "明天要 Demo，先做视觉")
        self.assertNotEqual(result["task"]["task_id"], old["task_id"])
        self.assertIsNotNone(result["deferred_issue"])
        self.assertEqual(result["deferred_issue"]["status"], "Inbox")
        self.assertEqual(guardrails.Store(root).load()["current_task"]["owner"], "DESIGNER")

    def test_e2e_08_milestone_and_release_require_checks_and_confirmation(self):
        temp, root, _ = self.new_project(); self.addCleanup(temp.cleanup)
        self.confirm_and_task(root)
        guardrails.record_attempt(root, "实现完整", "完成卡片", "测试通过", "SUCCEEDED", "", {"automated_tests_passed": True}, approach_key="完成卡片")
        check = guardrails.milestone_check(root)
        self.assertTrue(check["ready"])
        with self.assertRaises(SystemExit):
            guardrails.advance_milestone(root, "发布准备", False)
        milestone = guardrails.advance_milestone(root, "发布准备", True)
        self.assertEqual(milestone, {"name": "发布准备", "status": "ACTIVE"})
        flow = {"user_flow_executed": True, "user_flow_passed": True}
        release_check = guardrails.release_check(root, flow)
        self.assertTrue(release_check["ready"])
        with self.assertRaises(SystemExit):
            guardrails.confirm_release(root, False, flow)
        released = guardrails.confirm_release(root, True, flow)
        self.assertEqual(released["phase"], "RELEASED")
        self.assertEqual(released["milestone"]["status"], "DONE")


if __name__ == "__main__":
    unittest.main()
