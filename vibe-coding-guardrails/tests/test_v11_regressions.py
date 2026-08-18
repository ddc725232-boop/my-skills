import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "vibe_guardrails.py"
SPEC = importlib.util.spec_from_file_location("vibe_guardrails_v11", SCRIPT)
guardrails = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = guardrails
SPEC.loader.exec_module(guardrails)


class V11RegressionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        guardrails.initialize(self.root, "Demo", "做一个个人收藏页")

    def tearDown(self):
        self.temp.cleanup()

    def confirm(self, summary="展示个人收藏"):
        proposal = guardrails.update_mvp_proposal(self.root, summary, [summary], [])
        return guardrails.confirm_mvp(self.root, proposal["summary"], [], [], True, proposal["version"])

    def test_modifying_requirements_while_awaiting_confirmation_does_not_start_development(self):
        original = guardrails.Store(self.root).load_proposal()
        decision = guardrails.decide(self.root, "另外增加搜索，并删除分类功能", {})
        latest = guardrails.Store(self.root).load_proposal()
        state = guardrails.Store(self.root).load()
        self.assertEqual(decision["mvp_response"], "PROPOSAL_REVISION")
        self.assertGreater(latest["version"], original["version"])
        self.assertEqual(latest["status"], "AWAITING_CONFIRMATION")
        self.assertFalse(state["confirmation"]["mvp_confirmed"])
        self.assertEqual(state["phase"], "DISCOVERY")
        self.assertIsNone(state["execution_envelope"]["established_at"])
        with self.assertRaises(SystemExit):
            guardrails.set_current_task(self.root, "ENGINEER", "开始开发", [], ["index.html"], [], ["页面可用"], ["页面"], "QUICK", [])
        with self.assertRaises(SystemExit):
            guardrails.confirm_mvp(self.root, latest["summary"], [], [], True, original["version"])

    def test_requirement_origins_are_distinct_and_ai_suggestion_is_not_formal_scope_before_confirmation(self):
        proposal = guardrails.update_mvp_proposal(self.root, "展示收藏", ["展示收藏"], ["增加智能标签"])
        self.assertEqual({item["origin"] for item in proposal["items"]}, {"USER_REQUIREMENT", "AI_SUGGESTION"})
        self.assertNotIn("增加智能标签", (self.root / "PRODUCT.md").read_text(encoding="utf-8"))
        summary = guardrails.project_summary(self.root)
        self.assertEqual(summary["mvp"], "待明确确认")
        self.assertNotIn("80%", str(summary))
        self.assertNotIn("增加智能标签", str(summary))
        confirmed = guardrails.confirm_mvp(self.root, proposal["summary"], [], [], True, proposal["version"])
        self.assertEqual(confirmed["confirmation"]["proposal_version"], proposal["version"])
        confirmed_proposal = guardrails.Store(self.root).load_proposal()
        self.assertTrue(all(item["lifecycle"] == "CONFIRMED_REQUIREMENT" for item in confirmed_proposal["items"]))

    def test_project_summary_uses_qualitative_acceptance_state_not_invented_percentage(self):
        self.confirm()
        guardrails.set_current_task(self.root, "ENGINEER", "实现收藏列表", [], ["app.py"], [], ["列表可见"], ["代码"], "STANDARD", [])
        summary = guardrails.project_summary(self.root)
        self.assertEqual(summary["completion"], "部分完成")
        self.assertNotIn("%", str(summary))
        for internal in ("DISCOVERY", "FEASIBILITY", "DEVELOPMENT", "ACTIVE", "Execution Envelope", "Severity"):
            self.assertNotIn(internal, str(summary))

    def test_static_checks_cannot_finish_visual_task_without_browser_acceptance(self):
        self.confirm()
        page = self.root / "index.html"
        page.write_text("<main>收藏</main>\n", encoding="utf-8")
        guardrails.set_current_task(self.root, "ENGINEER", "调整页面布局", [], ["index.html"], [], ["布局清楚"], ["页面"], "QUICK", ["index.html"])
        result = guardrails.record_attempt(self.root, "布局规则明确", "调整 HTML", "静态检查通过", "SUCCEEDED", "", {}, approach_key="layout")
        self.assertEqual(result["visual_verification"]["status"], "VERIFY")
        self.assertEqual(guardrails.Store(self.root).load()["current_task"]["status"], "Verify")

    def test_visual_task_can_finish_after_browser_open_and_designer_acceptance(self):
        self.confirm()
        css = self.root / "style.css"
        css.write_text("body { color: #222; }\n", encoding="utf-8")
        guardrails.set_current_task(self.root, "DESIGNER", "调整页面视觉", [], ["style.css"], [], ["视觉层级清楚"], ["样式"], "QUICK", ["style.css"])
        visual = {"browser_available": True, "browser_opened": True, "visual_verified": True, "visual_verifier": "DESIGNER"}
        result = guardrails.record_attempt(self.root, "层级规则明确", "调整 CSS", "浏览器视觉检查通过", "SUCCEEDED", "", visual, approach_key="visual")
        self.assertTrue(result["visual_verification"]["accepted"])
        self.assertEqual(guardrails.Store(self.root).load()["current_task"]["status"], "Done")

    def test_quick_task_large_file_shrink_triggers_integrity_blocker(self):
        self.confirm()
        css = self.root / "style.css"
        css.write_text("\n".join(f".item-{index} {{ padding: {index}px; }}" for index in range(80)) + "\n", encoding="utf-8")
        guardrails.set_current_task(self.root, "ENGINEER", "只调整按钮颜色", [], ["style.css"], [], ["按钮颜色正确"], ["样式"], "QUICK", ["style.css"])
        css.write_text("button { color: red; }\n", encoding="utf-8")
        result = guardrails.record_attempt(self.root, "颜色覆盖即可", "修改一条 CSS", "静态检查通过", "SUCCEEDED", "", {"changed_files": ["style.css"]}, approach_key="color")
        self.assertEqual(result["stop_loss"], "BLOCKER")
        self.assertIn("FILE_INTEGRITY_RISK", result["blocker"]["reason_flags"])
        self.assertEqual(guardrails.Store(self.root).load()["current_task"]["status"], "Blocked")

    def test_invalid_utf8_or_nonstandard_json_cannot_be_source_of_truth(self):
        state_path = self.root / ".vibe" / "project_state.json"
        state_path.write_bytes(b"{\"schema_version\": 1, \"bad\": \xff}")
        with self.assertRaises(SystemExit):
            guardrails.Store(self.root).load()
        guardrails.write_utf8_text(state_path, '{"schema_version": NaN}\n')
        with self.assertRaises(SystemExit):
            guardrails.Store(self.root).load()


class V111ReliabilityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        guardrails.initialize(self.root, "Demo", "做一个简单提醒工具")

    def tearDown(self):
        self.temp.cleanup()

    def confirm(self, summary="提供基础提醒"):
        proposal = guardrails.update_mvp_proposal(self.root, summary, [summary], [])
        guardrails.confirm_mvp(self.root, proposal["summary"], [], [], True, proposal["version"])

    def set_web_task(self, objective="调整页面布局", change_size="QUICK"):
        page = self.root / "index.html"
        page.write_text("<button>提醒</button>\n", encoding="utf-8")
        return guardrails.set_current_task(self.root, "ENGINEER", objective, [], ["index.html"], [], ["实际结果符合目标"], ["页面"], change_size, ["index.html"])

    def test_status_query_uses_only_formal_later_and_excludes_ai_suggestions(self):
        guardrails.update_mvp_proposal(self.root, "自动提醒", ["自动提醒"], ["登录", "支付", "App", "导入导出"])
        guardrails.create_issue(self.root, "自动提醒 Later", "FEATURE", "以后再做自动提醒", [], "USER_LATER_REQUEST", {})
        decision = guardrails.decide(self.root, "当前项目状态，接下来做什么？", {})
        summary = decision["status_summary"]
        self.assertTrue(decision["status_query"])
        self.assertEqual(summary["later"], ["自动提醒 Later"])
        for phantom in ("登录", "支付", "App", "导入导出"):
            self.assertNotIn(phantom, str(summary))

    def test_non_goal_is_separate_and_never_listed_as_unfinished_or_next(self):
        self.confirm()
        product_path = self.root / "PRODUCT.md"
        product = product_path.read_text(encoding="utf-8")
        product = guardrails.replace_markdown_section(product, "Out of Scope", "- 登录\n- 支付")
        guardrails.write_utf8_text(product_path, product)
        summary = guardrails.project_summary(self.root)
        self.assertEqual(summary["non_goals"], ["登录", "支付"])
        self.assertNotIn("登录", str(summary["unfinished"]) + str(summary["next"]))
        self.assertNotIn("支付", str(summary["unfinished"]) + str(summary["next"]))

    def test_ui_success_without_browser_evidence_is_not_recorded_and_stays_verify(self):
        self.confirm()
        self.set_web_task()
        result = guardrails.record_attempt(self.root, "布局已改", "修改页面", "代码检查通过", "SUCCEEDED", "", {}, approach_key="ui-no-browser")
        self.assertFalse(result["recorded"])
        self.assertIsNone(result["attempt"])
        self.assertEqual(guardrails.Store(self.root).load()["current_task"]["status"], "Verify")
        self.assertEqual(guardrails.Store(self.root).load_attempts()["attempts"], [])
        self.assertIn("尚未完成真实视觉/交互验收", result["user_message"])

    def test_ui_success_with_browser_visual_evidence_can_finish(self):
        self.confirm()
        self.set_web_task()
        evidence = {"browser_available": True, "browser_opened": True, "visual_verified": True, "visual_verifier": "PM"}
        result = guardrails.record_attempt(self.root, "布局已改", "修改页面", "浏览器视觉检查通过", "SUCCEEDED", "", evidence, approach_key="ui-browser")
        self.assertTrue(result["recorded"])
        self.assertEqual(result["verification"]["status"], "PASSED")
        self.assertEqual(guardrails.Store(self.root).load()["current_task"]["status"], "Done")

    def test_localstorage_without_reload_read_cycle_cannot_pass(self):
        self.confirm()
        self.set_web_task("实现 localStorage 持久化")
        evidence = {"persistence_write_verified": True, "persistence_read_verified": True}
        result = guardrails.record_attempt(self.root, "写入逻辑完成", "实现本地存储", "写入成功", "SUCCEEDED", "", evidence, approach_key="storage")
        self.assertFalse(result["recorded"])
        self.assertIn("persistence_reload_performed", result["verification"]["missing"])
        self.assertEqual(guardrails.Store(self.root).load()["current_task"]["status"], "Verify")

    def test_demo_check_cannot_treat_existing_code_as_passed_user_flow(self):
        self.confirm()
        self.set_web_task("Demo Check")
        result = guardrails.record_attempt(self.root, "代码文件存在", "检查现有页面", "文件存在", "SUCCEEDED", "", {"source_check_passed": True}, approach_key="demo-code-only")
        self.assertFalse(result["recorded"])
        self.assertEqual(result["verification"]["profile"], "DEMO_RELEASE")
        self.assertEqual(guardrails.Store(self.root).load()["current_task"]["status"], "Verify")

    def test_quick_copy_change_remains_lightweight(self):
        self.confirm()
        decision = guardrails.decide(self.root, "改一下按钮文案", {"current_task_feedback": True, "within_execution_envelope": True})
        self.assertEqual(decision["change_size"], "QUICK")
        self.assertFalse(decision["create_issue"])
        self.assertFalse(decision["requires_confirmation"])
        self.set_web_task("改按钮文案")
        result = guardrails.record_attempt(self.root, "文案明确", "替换按钮文字", "核对源码文字", "SUCCEEDED", "", {"source_check_passed": True}, approach_key="copy")
        self.assertTrue(result["recorded"])
        self.assertEqual(guardrails.Store(self.root).load()["current_task"]["status"], "Done")

    def test_interaction_requires_actual_operation_evidence(self):
        self.confirm()
        self.set_web_task("修改按钮点击后交互")
        missing = guardrails.record_attempt(self.root, "交互已编码", "修改点击事件", "静态检查通过", "SUCCEEDED", "", {"automated_tests_passed": True}, approach_key="interaction-static")
        self.assertFalse(missing["recorded"])
        evidence = {"browser_available": True, "browser_opened": True, "interaction_executed": True, "interaction_passed": True}
        passed = guardrails.record_attempt(self.root, "交互已编码", "修改点击事件", "实际点击流程通过", "SUCCEEDED", "", evidence, approach_key="interaction-real")
        self.assertTrue(passed["recorded"])
        self.assertEqual(guardrails.Store(self.root).load()["current_task"]["status"], "Done")


if __name__ == "__main__":
    unittest.main()
