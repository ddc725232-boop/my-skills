import hashlib
import importlib.util
import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "showcase_dashboard.py"
SPEC = importlib.util.spec_from_file_location("showcase_dashboard", SCRIPT)
showcase = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = showcase
SPEC.loader.exec_module(showcase)


class ShowcaseDashboardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.vibe = self.root / ".vibe"
        self.vibe.mkdir()
        self.state = {
            "schema_version": 1,
            "project": {"name": "中文提醒器"},
            "phase": "DEVELOPMENT",
            "milestone": {"name": "MVP", "status": "ACTIVE"},
            "confirmation": {"mvp_confirmed": True},
            "execution_envelope": {"established_at": "2026-08-14T08:00:00Z"},
            "active_gates": [],
            "current_task": {
                "owner": "DESIGNER",
                "objective": "检查提醒页面的真实视觉层级",
                "allowed_changes": ["index.html", "styles.css"],
                "do_not_change": ["存储结构"],
                "acceptance_criteria": ["浏览器视觉检查通过"],
                "status": "Verify",
                "task_id": "TASK-001",
            },
        }
        self.issues = {
            "schema_version": 1,
            "issues": [
                {"id": "ISSUE-1", "title": "修复保存失败", "type": "BUG", "status": "In Progress"},
                {"id": "ISSUE-2", "title": "以后增加自动提醒", "type": "FEATURE", "status": "Inbox"},
                {"id": "ISSUE-3", "title": "等待视觉验收", "type": "UX", "status": "Verify"},
                {"id": "ISSUE-4", "title": "已修复编码", "type": "BUG", "status": "Done"},
                {"id": "ISSUE-5", "title": "旧记录", "type": "IMPROVEMENT", "status": "Archived"},
            ],
        }
        self.attempts = {"schema_version": 1, "attempts": [], "blockers": []}
        self.write_documents()

    def tearDown(self):
        self.temp.cleanup()

    def write_documents(self):
        for name, value in (("project_state.json", self.state), ("issues.json", self.issues), ("attempts.json", self.attempts)):
            (self.vibe / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def hashes(self):
        return {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in self.vibe.iterdir() if path.is_file()}

    def snapshot(self):
        return showcase.StateAdapter.from_project(self.root).snapshot()

    def test_dashboard_http_request_never_modifies_vibe(self):
        before = self.hashes()
        handler = showcase.make_handler(showcase.StateAdapter.from_project(self.root), Path(__file__).parents[1] / "showcase")
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{server.server_port}/api/state", timeout=5) as response:
                payload = json.loads(response.read().decode("utf-8"))
            self.assertEqual(payload["project"]["name"], "中文提醒器")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)
        self.assertEqual(self.hashes(), before)

    def test_active_role_comes_only_from_current_owner(self):
        team = self.snapshot()["team"]
        active = [role for role in team if role["state"] == "ACTIVE"]
        self.assertEqual([(role["id"], role["name"]) for role in active], [("DESIGNER", "体验设计师")])
        self.assertTrue(all(role["state"] == "STANDBY" for role in team if role["id"] != "DESIGNER"))

    def test_issue_board_is_exact_read_only_projection(self):
        board = self.snapshot()["issue_board"]
        columns = {column["key"]: column for column in board["columns"]}
        self.assertEqual(board["total"], 4)
        self.assertEqual([card["id"] for card in columns["doing"]["cards"]], ["ISSUE-1"])
        self.assertEqual([card["id"] for card in columns["ready"]["cards"]], ["ISSUE-3"])
        self.assertEqual([card["id"] for card in columns["later"]["cards"]], ["ISSUE-2"])
        self.assertEqual([card["id"] for card in columns["done"]["cards"]], ["ISSUE-4"])
        self.assertNotIn("ISSUE-5", str(board))

    def test_guardrails_do_not_invent_pass_or_blocker(self):
        snapshot = self.snapshot()
        guards = {item["key"]: item for item in snapshot["guardrails"]}
        self.assertEqual(guards["verification"]["state"], "VERIFY")
        self.assertEqual(guards["stop_loss"]["state"], "NORMAL")
        self.state["current_task"]["status"] = "Done"
        self.write_documents()
        guards = {item["key"]: item for item in self.snapshot()["guardrails"]}
        self.assertEqual(guards["verification"]["state"], "MISSING")
        self.assertNotEqual(guards["verification"]["label"], "证据已通过")

    def test_missing_and_empty_state_render_standby_and_empty_columns(self):
        empty_root = self.root / "empty-project"
        empty_root.mkdir()
        snapshot = showcase.StateAdapter.from_project(empty_root).snapshot()
        self.assertFalse(snapshot["current_task"]["exists"])
        self.assertTrue(all(role["state"] == "STANDBY" for role in snapshot["team"]))
        self.assertEqual(snapshot["issue_board"]["total"], 0)
        self.assertTrue(all(column["cards"] == [] for column in snapshot["issue_board"]["columns"]))
        self.assertEqual({item["key"]: item["state"] for item in snapshot["guardrails"]}["context"], "EMPTY")

    def test_chinese_utf8_round_trips_without_replacement(self):
        snapshot = self.snapshot()
        serialized = json.dumps(snapshot, ensure_ascii=False)
        self.assertIn("中文提醒器", serialized)
        self.assertIn("检查提醒页面的真实视觉层级", serialized)
        self.assertNotIn("�", serialized)

    def test_demo_and_project_modes_share_schema_and_one_page(self):
        demo = showcase.StateAdapter.from_documents(*showcase.demo_documents("normal"), mode="demo:normal").snapshot()
        project = self.snapshot()
        self.assertEqual(set(demo), set(project))
        self.assertEqual(set(demo["current_task"]), set(project["current_task"]))
        html = (Path(__file__).parents[1] / "showcase" / "index.html").read_text(encoding="utf-8")
        for region in ("team-grid", "task-panel", "issue-board", "guardrails-list"):
            self.assertIn(region, html)


if __name__ == "__main__":
    unittest.main()
