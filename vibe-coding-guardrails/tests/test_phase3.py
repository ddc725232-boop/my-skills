import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "vibe_guardrails.py"
SPEC = importlib.util.spec_from_file_location("vibe_guardrails_phase3", SCRIPT)
guardrails = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = guardrails
SPEC.loader.exec_module(guardrails)


class PhaseThreeIssueTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        guardrails.initialize(self.root, "Demo", "做一个内容整理工具")
        proposal = guardrails.update_mvp_proposal(self.root, "整理并展示收藏内容", ["整理并展示收藏内容"], [])
        guardrails.confirm_mvp(self.root, proposal["summary"], [], [], True, proposal["version"])
        (self.root / "src").mkdir()
        (self.root / "src" / "card.py").write_text("def render(): return 'card'\n", encoding="utf-8")
        guardrails.set_current_task(
            self.root, "ENGINEER", "完成收藏卡片", ["已有卡片"], ["src/card.py"],
            ["登录流程"], ["卡片可用"], ["代码", "测试"], "STANDARD", ["src/card.py"],
        )

    def tearDown(self):
        self.temp.cleanup()

    def create(self, title, issue_type="BUG", description=None, context=None):
        return guardrails.create_issue(self.root, title, issue_type, description or title, ["完成并验证"], "user", context or {})

    def test_31_current_task_feedback_does_not_create_issue(self):
        result = guardrails.intake_issue(self.root, "刚才卡片再窄一点", {"current_task_feedback": True, "within_execution_envelope": True})
        self.assertEqual(result["disposition"], "CURRENT_TASK")
        self.assertEqual(guardrails.list_issues(self.root), [])
        state = guardrails.Store(self.root).load()
        self.assertIn("刚才卡片再窄一点", state["current_task"]["relevant_context"])

    def test_32_future_idea_creates_feature_issue(self):
        result = guardrails.intake_issue(self.root, "以后增加搜索，现在别做", {"future_request": True})
        self.assertEqual(result["issue"]["type"], "FEATURE")
        self.assertEqual(result["issue"]["status"], "Inbox")
        self.assertEqual(result["issue"]["owner"], "PM")
        self.assertEqual(result["issue"]["source"], "USER_LATER_REQUEST")

    def test_33_bug_ux_and_feature_route_correctly(self):
        bug = self.create("保存时报错", "BUG")["issue"]
        ux = self.create("卡片看起来很乱", "UX")["issue"]
        feature = self.create("增加导出功能", "FEATURE")["issue"]
        self.assertEqual((bug["owner"], ux["owner"], feature["owner"]), ("ENGINEER", "DESIGNER", "PM"))

    def test_34_high_confidence_duplicate_merges_occurrence(self):
        first = self.create("保存按钮点击后报错", "BUG", "保存按钮点击后报错")["issue"]
        guardrails.update_issue(self.root, first["id"], status="Done")
        second = self.create("保存按钮点击后报错", "BUG", "保存按钮点击后报错")
        self.assertEqual(second["disposition"], "MERGED")
        self.assertEqual(second["issue"]["id"], first["id"])
        self.assertEqual(second["issue"]["occurrence"], 2)
        self.assertEqual(second["issue"]["status"], "Ready")
        self.assertEqual(len(guardrails.list_issues(self.root)), 1)

    def test_35_medium_similarity_marks_related_without_merge(self):
        first = self.create("搜索结果无法按日期排序", "BUG", "搜索结果无法按日期排序")["issue"]
        second = self.create("搜索结果日期排序方向错误", "BUG", "搜索结果日期排序方向错误")
        self.assertEqual(second["disposition"], "RELATED")
        self.assertEqual(second["issue"]["occurrence"], 1)
        self.assertIn(first["id"], second["issue"]["related"])
        self.assertEqual(len(guardrails.list_issues(self.root)), 2)

    def test_36_uncertain_similarity_keeps_independent_issue(self):
        self.create("登录页按钮错位", "BUG")
        second = self.create("导出文件内容为空", "BUG")
        self.assertEqual(second["disposition"], "CREATED")
        self.assertEqual(second["issue"]["related"], [])

    def test_37_done_reopen_archive_lifecycle(self):
        issue_id = self.create("保存时报错")["issue"]["id"]
        self.assertEqual(guardrails.update_issue(self.root, issue_id, status="Done")["status"], "Done")
        self.assertEqual(guardrails.reopen_issue(self.root, issue_id)["status"], "Ready")
        self.assertEqual(guardrails.update_issue(self.root, issue_id, status="Archived")["status"], "Archived")
        self.assertEqual(guardrails.reopen_issue(self.root, issue_id)["status"], "Inbox")

    def test_38_invalid_lifecycle_transition_fails_closed(self):
        issue_id = self.create("保存时报错")["issue"]["id"]
        with self.assertRaises(SystemExit):
            guardrails.update_issue(self.root, issue_id, status="Verify")

    def test_39_update_and_list_hide_archived_by_default(self):
        first = self.create("旧问题")["issue"]["id"]
        second = self.create("新问题", "FEATURE")["issue"]["id"]
        guardrails.update_issue(self.root, first, title="旧问题已确认", description="详细描述")
        guardrails.update_issue(self.root, first, status="Archived")
        self.assertEqual([item["id"] for item in guardrails.list_issues(self.root)], [second])
        self.assertEqual(len(guardrails.list_issues(self.root, include_archived=True)), 2)

    def test_40_board_maps_simple_columns_and_counts(self):
        blocked = self.create("依赖服务不可用")["issue"]["id"]
        doing = self.create("实现导出", "FEATURE")["issue"]["id"]
        ready = self.create("调整间距", "UX")["issue"]["id"]
        guardrails.update_issue(self.root, blocked, status="Ready")
        guardrails.update_issue(self.root, blocked, status="Blocked")
        guardrails.update_issue(self.root, doing, status="In Progress")
        guardrails.update_issue(self.root, ready, status="Ready")
        board = guardrails.issue_board(self.root)
        self.assertEqual(board["phase"], "DEVELOPMENT")
        self.assertEqual(board["counts"]["Blocked"], 1)
        self.assertEqual([item["id"] for item in board["columns"]["Doing"]], [doing])
        self.assertEqual([item["id"] for item in board["columns"]["Waiting/Ready"]], [ready])

    def test_41_default_context_pack_never_contains_issues_json(self):
        self.create("保存时报错")
        pack = guardrails.route_context(self.root)
        self.assertNotIn(".vibe/issues.json", pack["files"])
        self.assertNotIn("ISSUE-0001", "\n".join(item["content"] for item in pack["contents"]))

    def test_42_start_issue_includes_only_current_issue_and_local_context(self):
        first = self.create("卡片保存时报错", "BUG", "保存收藏卡片时显示失败")["issue"]
        other = self.create("以后增加导出", "FEATURE")["issue"]
        started = guardrails.start_issue(self.root, first["id"], ["src/card.py"], ["登录流程"], ["src/card.py"])
        self.assertEqual(started["issue"]["status"], "In Progress")
        pack = started["context_pack"]
        combined = "\n".join(item["content"] for item in pack["contents"])
        self.assertIn(first["id"], combined)
        self.assertNotIn(other["id"], combined)
        self.assertNotIn(".vibe/issues.json", pack["files"])

    def test_43_issue_store_is_separate_and_minimal(self):
        self.create("保存时报错", context={"severity": "HIGH", "priority": "P1", "size": "QUICK"})
        state = json.loads((self.root / ".vibe" / "project_state.json").read_text(encoding="utf-8"))
        issues = json.loads((self.root / ".vibe" / "issues.json").read_text(encoding="utf-8"))
        self.assertNotIn("issues", state)
        self.assertEqual(set(issues), {"schema_version", "next_id", "issues"})
        issue = issues["issues"][0]
        self.assertEqual((issue["severity"], issue["priority"], issue["size"]), ("HIGH", "P1", "QUICK"))
        self.assertNotIn("sprint", issue)
        self.assertNotIn("story_points", issue)


if __name__ == "__main__":
    unittest.main()
