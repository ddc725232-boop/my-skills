import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "vibe_guardrails.py"
SPEC = importlib.util.spec_from_file_location("vibe_guardrails", SCRIPT)
guardrails = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = guardrails
SPEC.loader.exec_module(guardrails)


class CoreTwelveScenarios(unittest.TestCase):
    def test_01_personal_homepage_is_micro(self):
        decision = guardrails.make_decision("帮我做一个个人主页", {"new_project": True})
        self.assertEqual(decision["project_scale"], "MICRO")

    def test_02_ai_news_tool_is_standard(self):
        decision = guardrails.make_decision("做一个 AI 新闻整理工具，接入 API 并保存数据", {"new_project": True})
        self.assertEqual(decision["project_scale"], "STANDARD")

    def test_03_accounts_and_payment_upgrade_and_gate(self):
        decision = guardrails.make_decision("增加多人账号和付费", {})
        self.assertEqual(decision["project_scale"], "COMPLEX")
        self.assertTrue(decision["requires_confirmation"])
        self.assertIn("PAID_SERVICE", decision["risk_flags"])

    def test_04_button_color_is_quick_without_issue(self):
        decision = guardrails.make_decision("按钮换颜色", {"within_execution_envelope": True})
        self.assertEqual(decision["change_size"], "QUICK")
        self.assertFalse(decision["create_issue"])
        self.assertEqual(decision["issue_disposition"], "CURRENT_TASK")

    def test_05_future_search_is_deferred_without_interrupting(self):
        decision = guardrails.make_decision("以后增加搜索，现在别做", {"within_execution_envelope": False})
        self.assertTrue(decision["create_issue"])
        self.assertEqual(decision["issue_disposition"], "DEFER_TO_PHASE_3")
        self.assertIsNone(decision["gate"])

    def test_06_current_card_feedback_does_not_create_issue(self):
        decision = guardrails.make_decision("刚才卡片再窄一点", {"within_execution_envelope": True})
        self.assertEqual(decision["change_size"], "QUICK")
        self.assertFalse(decision["create_issue"])

    def test_07_failed_analysis_is_bug_and_requires_verification(self):
        decision = guardrails.make_decision("分析失败但显示完成", {"within_execution_envelope": True})
        self.assertEqual(decision["input_type"], "BUG")
        self.assertEqual(decision["route"], "ENGINEER")
        self.assertTrue(decision["verification_required"])

    def test_08_three_failed_approaches_trigger_blocker_stub(self):
        decision = guardrails.make_decision("继续", {"failed_distinct_approaches": 3, "within_execution_envelope": True})
        self.assertEqual(decision["gate"], "BLOCKER_GATE")
        self.assertTrue(decision["requires_confirmation"])
        self.assertEqual(decision["stop_loss"]["implementation"], "PERSISTED")

    def test_09_bare_continue_cannot_clear_persisted_blocker(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            guardrails.initialize(root, "Demo", "帮我做一个个人主页")
            proposal = guardrails.update_mvp_proposal(root, "发布个人主页", ["发布个人主页"], [])
            guardrails.confirm_mvp(root, proposal["summary"], [], [], True, proposal["version"])
            state = guardrails.Store(root).load()
            state["active_gates"].append("BLOCKER_GATE")
            guardrails.Store(root).save(state)
            decision = guardrails.decide(root, "继续", {"within_execution_envelope": True})
            self.assertEqual(decision["gate"], "BLOCKER_GATE")
            self.assertFalse(decision["within_execution_envelope"])

    def test_10_database_migration_is_architecture_gate(self):
        decision = guardrails.make_decision("把 SQLite 换成 PostgreSQL", {"within_execution_envelope": True})
        self.assertEqual(decision["change_size"], "MAJOR")
        self.assertIn("ARCHITECTURE_CHANGE", decision["risk_flags"])
        self.assertTrue(decision["requires_confirmation"])

    def test_11_user_priority_override_stays_in_current_task(self):
        decision = guardrails.make_decision("我明天面试，先做漂亮", {"within_execution_envelope": True})
        self.assertEqual(decision["issue_disposition"], "CURRENT_TASK")
        self.assertFalse(decision["requires_confirmation"])

    def test_12_explicit_envelope_exit_stops_automation(self):
        decision = guardrails.make_decision("这个需求不在刚才确认的范围里", {"within_execution_envelope": False})
        self.assertFalse(decision["within_execution_envelope"])
        self.assertTrue(decision["requires_confirmation"])
        self.assertEqual(decision["gate"], "EXECUTION_ENVELOPE_GATE")


class HardGateAndAmbiguityScenarios(unittest.TestCase):
    def test_13_api_key_language_is_hard_gated(self):
        decision = guardrails.make_decision("接上这个服务，需要填 API Key", {"within_execution_envelope": True, "api_key_required": False})
        self.assertIn("API_KEY_REQUIRED", decision["risk_flags"])
        self.assertTrue(decision["requires_confirmation"])

    def test_14_irreversible_delete_language_is_hard_gated(self):
        decision = guardrails.make_decision("把线上用户数据全部永久删除", {"within_execution_envelope": True, "irreversible_operation": False})
        self.assertIn("IRREVERSIBLE_OPERATION", decision["risk_flags"])
        self.assertTrue(decision["requires_confirmation"])

    def test_15_vague_paid_service_language_is_gated(self):
        decision = guardrails.make_decision("这个能力要花钱也一起接上吧", {"within_execution_envelope": True, "paid_service": False})
        self.assertIn("PAID_SERVICE", decision["risk_flags"])
        self.assertTrue(decision["requires_confirmation"])

    def test_16_vague_scope_expansion_language_is_gated(self):
        decision = guardrails.make_decision("顺便再做个商家管理后台", {"within_execution_envelope": True, "outside_confirmed_scope": False})
        self.assertIn("SCOPE_EXPANSION", decision["risk_flags"])
        self.assertFalse(decision["within_execution_envelope"])

    def test_17_vague_architecture_language_is_gated(self):
        decision = guardrails.make_decision("底层换一套，后端也重写", {"within_execution_envelope": True, "architecture_change": False})
        self.assertIn("ARCHITECTURE_CHANGE", decision["risk_flags"])
        self.assertEqual(decision["change_size"], "MAJOR")

    def test_18_two_failures_warn_through_legacy_adapter(self):
        decision = guardrails.make_decision("继续", {"failed_distinct_approaches": 2, "within_execution_envelope": True})
        self.assertIn("REPEATED_FAILURE", decision["risk_flags"])
        self.assertIsNone(decision["gate"])
        self.assertEqual(decision["stop_loss"], {"implementation": "PERSISTED", "failed_approaches": 2, "source": "legacy_context_adapter"})


class StateAndRegressionScenarios(unittest.TestCase):
    def test_19_state_is_minimal_bounded_and_audited(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            guardrails.initialize(root, "News", "做一个 AI 新闻整理工具，接入 API")
            state = guardrails.Store(root).load()
            state["issues"] = [{"id": "must-not-persist"}]
            state["architecture_document"] = "x" * 5000
            guardrails.Store(root).save(state)
            proposal = guardrails.update_mvp_proposal(root, "目标 " + "很长 " * 1000, ["目标明确"], [])
            guardrails.confirm_mvp(root, proposal["summary"], ["允许 " + "a" * 500], [], True, proposal["version"])

            persisted = json.loads((root / ".vibe" / "project_state.json").read_text(encoding="utf-8"))
            self.assertEqual(set(persisted), {"schema_version", "project", "phase", "milestone", "confirmation", "execution_envelope", "active_gates", "updated_at"})
            self.assertNotIn("issues", persisted)
            self.assertNotIn("architecture_document", persisted)
            self.assertEqual(persisted["confirmation"]["scope_ref"], "PRODUCT.md")
            self.assertNotIn("mvp_summary", persisted["confirmation"])
            self.assertLessEqual(len((root / "PRODUCT.md").read_text(encoding="utf-8")), 2000)
            events = [json.loads(line) for line in (root / ".vibe" / "run_log.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual([event["event"] for event in events], ["PROJECT_INITIALIZED", "MVP_PROPOSAL_UPDATED", "MVP_CONFIRMED"])

    def test_20_decision_replay_is_stable_for_fixed_inputs(self):
        cases = [
            ("按钮换颜色", {"within_execution_envelope": True}, ("QUICK", False, None)),
            ("接入付费翻译服务", {"within_execution_envelope": True}, ("STANDARD", True, "CONFIRMATION_GATE")),
            ("把线上数据全部永久删除", {"within_execution_envelope": True}, ("STANDARD", True, "CONFIRMATION_GATE")),
        ]
        first = [guardrails.make_decision(message, context) for message, context, _ in cases]
        replay = [guardrails.make_decision(message, context) for message, context, _ in cases]
        for initial, rerun, (_, _, expected) in zip(first, replay, cases):
            keys = ("input_type", "change_size", "route", "requires_confirmation", "risk_flags", "within_execution_envelope", "gate")
            self.assertEqual({key: initial[key] for key in keys}, {key: rerun[key] for key in keys})
            self.assertEqual((rerun["change_size"], rerun["requires_confirmation"], rerun["gate"]), expected)
            for internal_term in ("MICRO", "STANDARD", "COMPLEX", "Execution Envelope", "Severity", "CONFIRMATION_GATE", "BLOCKER_GATE"):
                self.assertNotIn(internal_term, rerun["user_message"])


if __name__ == "__main__":
    unittest.main()
