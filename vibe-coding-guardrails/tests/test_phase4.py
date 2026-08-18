import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "vibe_guardrails.py"
SPEC = importlib.util.spec_from_file_location("vibe_guardrails_phase4", SCRIPT)
guardrails = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = guardrails
SPEC.loader.exec_module(guardrails)


class PhaseFourStopLossTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        guardrails.initialize(self.root, "Demo", "做一个内容整理工具")
        proposal = guardrails.update_mvp_proposal(self.root, "整理收藏内容", ["整理收藏内容"], [])
        guardrails.confirm_mvp(self.root, proposal["summary"], [], [], True, proposal["version"])
        (self.root / "src").mkdir()
        (self.root / "src" / "card.py").write_text("def save(): return True\n", encoding="utf-8")
        guardrails.set_current_task(
            self.root, "ENGINEER", "修复卡片保存", ["保存失败"], ["src/card.py"], ["认证模块"],
            ["保存成功", "现有测试通过"], ["代码", "验证"], "QUICK", ["src/card.py"],
        )

    def tearDown(self):
        self.temp.cleanup()

    def fail(self, approach, verification="测试仍失败", reason="问题未解决", context=None, issue_id=None):
        return guardrails.record_attempt(
            self.root, f"假设 {approach} 可以解决", f"按 {approach} 修改", verification,
            "FAILED", reason, context or {}, issue_id=issue_id, approach_key=approach,
        )

    def three_failures(self, issue_id=None):
        return [self.fail("校正请求参数", issue_id=issue_id), self.fail("调整重试顺序", issue_id=issue_id), self.fail("替换保存适配器", issue_id=issue_id)]

    def test_44_two_distinct_failures_emit_risk_warning(self):
        self.assertEqual(self.fail("校正请求参数")["stop_loss"], "CONTINUE")
        result = self.fail("调整重试顺序")
        self.assertEqual(result["distinct_failed_count"], 2)
        self.assertEqual(result["stop_loss"], "RISK_WARNING")

    def test_45_same_approach_rephrased_does_not_increment_distinct_count(self):
        first = self.fail("校正 请求 参数")
        second = self.fail("重新 校正 请求 参数")
        self.assertTrue(first["attempt"]["distinct"])
        self.assertFalse(second["attempt"]["distinct"])
        self.assertEqual(second["distinct_failed_count"], 1)

    def test_46_three_distinct_failures_trigger_blocker_and_plain_choices(self):
        result = self.three_failures()[-1]
        self.assertEqual(result["stop_loss"], "BLOCKER")
        self.assertIn("THREE_DISTINCT_FAILURES", result["blocker"]["reason_flags"])
        self.assertEqual(set(result["user_decision"]["choices"]), {"A", "B", "C"})
        self.assertEqual(guardrails.Store(self.root).load()["current_task"]["status"], "Blocked")

    def test_47_continue_cannot_bypass_persisted_blocker_or_record_attempt(self):
        self.three_failures()
        decision = guardrails.decide(self.root, "继续", {"within_execution_envelope": True})
        self.assertEqual(decision["gate"], "BLOCKER_GATE")
        with self.assertRaises(SystemExit):
            self.fail("第四种方案")

    def test_48_scope_explosion_from_changed_files_is_blocked(self):
        result = self.fail("扩大修改", context={"changed_files": ["src/card.py", "src/a.py", "src/b.py", "src/c.py"]})
        self.assertEqual(result["stop_loss"], "BLOCKER")
        self.assertIn("BUG_FIX_SCOPE_EXPLOSION", result["blocker"]["reason_flags"])
        self.assertIn("OUTSIDE_EXECUTION_ENVELOPE", result["blocker"]["reason_flags"])

    def test_49_external_api_blocker_is_detected_from_verification_text(self):
        result = self.fail("调用外部服务", verification="验证发现 API 配额已用完", reason="quota exceeded")
        self.assertEqual(result["stop_loss"], "BLOCKER")
        self.assertIn("EXTERNAL_API_LIMIT", result["blocker"]["reason_flags"])

    def test_50_regression_and_high_risk_dependency_are_hard_blockers(self):
        result = self.fail("换依赖", context={"high_risk_dependency": True, "new_regression_count": 2})
        self.assertIn("HIGH_RISK_DEPENDENCY", result["blocker"]["reason_flags"])
        self.assertIn("REGRESSION_INCREASE", result["blocker"]["reason_flags"])

    def test_51_downgrade_resumes_task_with_smaller_objective(self):
        self.three_failures()
        resolved = guardrails.resolve_blocker(self.root, "DOWNGRADE", downgraded_objective="先保证本地保存可用")
        state = guardrails.Store(self.root).load()
        self.assertEqual(resolved["task_status"], "Active")
        self.assertEqual(state["current_task"]["objective"], "先保证本地保存可用")
        self.assertNotIn("BLOCKER_GATE", state["active_gates"])
        self.assertEqual(state["milestone"]["status"], "ACTIVE")

    def test_52_skip_keeps_issue_for_later_and_marks_task_skipped(self):
        issue = guardrails.create_issue(self.root, "保存时报错", "BUG", "保存失败", ["保存成功"], "user", {})["issue"]
        guardrails.start_issue(self.root, issue["id"], ["src/card.py"], ["认证模块"], ["src/card.py"])
        self.three_failures(issue["id"])
        resolved = guardrails.resolve_blocker(self.root, "SKIP", issue_id=issue["id"])
        self.assertEqual(resolved["task_status"], "Skipped")
        self.assertEqual(resolved["issue_status"], "Inbox")

    def test_53_retry_authorizes_only_one_new_failed_approach(self):
        self.three_failures()
        guardrails.resolve_blocker(self.root, "RETRY")
        result = self.fail("使用全新缓存策略")
        self.assertEqual(result["stop_loss"], "BLOCKER")
        self.assertIn("AUTHORIZED_RETRY_FAILED", result["blocker"]["reason_flags"])
        self.assertEqual(result["attempt"]["cycle"], 2)

    def test_54_success_moves_issue_to_verify_and_task_done(self):
        issue = guardrails.create_issue(self.root, "保存时报错", "BUG", "保存失败", ["保存成功"], "user", {})["issue"]
        guardrails.start_issue(self.root, issue["id"], ["src/card.py"], [], ["src/card.py"])
        guardrails.record_attempt(self.root, "参数格式错误", "修正参数", "测试通过", "SUCCEEDED", "", {"automated_tests_passed": True}, issue_id=issue["id"], approach_key="修正参数")
        self.assertEqual(guardrails.Store(self.root).load()["current_task"]["status"], "Done")
        self.assertEqual(guardrails.get_issue(guardrails.Store(self.root).load_issues(), issue["id"])["status"], "Verify")

    def test_55_attempt_history_is_opt_in_and_target_local(self):
        self.fail("校正请求参数")
        default_pack = guardrails.route_context(self.root)
        self.assertNotIn("attempt_history", default_pack)
        self.assertNotIn(".vibe/attempts.json", default_pack["files"])
        opt_in = guardrails.route_context(self.root, include_attempts=True)
        self.assertEqual(len(opt_in["attempt_history"]["attempts"]), 1)

    def test_56_attempt_store_is_separate_and_complete(self):
        self.fail("校正请求参数")
        state = json.loads((self.root / ".vibe" / "project_state.json").read_text(encoding="utf-8"))
        data = json.loads((self.root / ".vibe" / "attempts.json").read_text(encoding="utf-8"))
        self.assertNotIn("attempts", state)
        self.assertEqual(set(data), {"schema_version", "next_id", "attempts", "blockers"})
        attempt = data["attempts"][0]
        for field in ("hypothesis", "change", "verification", "failure_reason"):
            self.assertTrue(attempt[field])

    def test_new_current_task_does_not_inherit_old_attempt_count(self):
        self.fail("校正请求参数")
        guardrails.set_current_task(
            self.root, "ENGINEER", "修复另一个页面", [], ["src/card.py"], [],
            ["页面正常"], ["代码"], "QUICK", ["src/card.py"],
        )
        result = self.fail("校正请求参数")
        self.assertEqual(result["distinct_failed_count"], 1)
        history = guardrails.attempt_history(self.root)
        self.assertEqual(len(history["attempts"]), 1)


if __name__ == "__main__":
    unittest.main()
