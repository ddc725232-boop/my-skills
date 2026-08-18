import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "vibe_guardrails.py"
SPEC = importlib.util.spec_from_file_location("vibe_guardrails_phase2", SCRIPT)
guardrails = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = guardrails
SPEC.loader.exec_module(guardrails)


class PhaseTwoContextTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        guardrails.initialize(self.root, "Demo", "做一个内容整理工具")
        proposal = guardrails.update_mvp_proposal(self.root, "整理并展示用户收藏的内容", ["整理并展示用户收藏的内容"], [])
        guardrails.confirm_mvp(self.root, proposal["summary"], [], [], True, proposal["version"])
        (self.root / "src").mkdir()
        (self.root / "src" / "card.py").write_text("def render_card():\n    return 'card'\n", encoding="utf-8")
        (self.root / "src" / "unrelated.py").write_text("SECRET_UNRELATED = True\n", encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def set_task(self, owner="ENGINEER", size="STANDARD", related=None):
        return guardrails.set_current_task(
            self.root,
            owner,
            "让收藏卡片显示摘要",
            ["卡片目前只显示标题"],
            ["src/card.py"],
            ["登录流程", "数据存储结构"],
            ["卡片显示标题和摘要", "现有测试通过"],
            ["代码修改", "测试结果"],
            size,
            related or ["src/card.py"],
        )

    def test_21_initializes_six_long_term_documents_without_overwrite(self):
        self.assertEqual(set(guardrails.LONG_TERM_DOCUMENTS), {path.name for path in self.root.glob("*.md")})
        product = self.root / "PRODUCT.md"
        product.write_text("# Product\n\nCustom scope\n", encoding="utf-8")
        self.assertEqual(guardrails.initialize_documents(self.root), [])
        self.assertIn("Custom scope", product.read_text(encoding="utf-8"))

    def test_22_roles_receive_different_documents(self):
        expected = {
            "PM": {".vibe/CURRENT_TASK.md", "PRODUCT.md", "ROADMAP.md"},
            "DESIGNER": {".vibe/CURRENT_TASK.md", "PRODUCT.md", "DESIGN.md"},
            "ENGINEER": {".vibe/CURRENT_TASK.md", "ARCHITECTURE.md", "src/card.py"},
        }
        for owner, files in expected.items():
            self.set_task(owner=owner)
            self.assertEqual(set(guardrails.route_context(self.root)["files"]), files)

    def test_23_quick_engineer_task_skips_unrelated_documents(self):
        self.set_task(size="QUICK")
        pack = guardrails.route_context(self.root)
        self.assertEqual(pack["files"], [".vibe/CURRENT_TASK.md", "src/card.py"])
        self.assertNotIn("ARCHITECTURE.md", pack["files"])

    def test_24_current_task_contains_all_boundaries_and_state_is_authority(self):
        self.set_task()
        rendered = (self.root / ".vibe" / "CURRENT_TASK.md").read_text(encoding="utf-8")
        for heading in ("Owner", "Objective", "Relevant Context", "Allowed Changes", "Do Not Change", "Acceptance Criteria", "Expected Output"):
            self.assertIn(f"## {heading}", rendered)
        self.assertIn("登录流程", rendered)
        state = json.loads((self.root / ".vibe" / "project_state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["current_task"]["allowed_changes"], ["src/card.py"])

    def test_25_source_of_truth_does_not_duplicate_scope_or_task_state(self):
        self.set_task()
        state = json.loads((self.root / ".vibe" / "project_state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["confirmation"]["scope_ref"], "PRODUCT.md")
        self.assertEqual(state["execution_envelope"]["goal_ref"], "PRODUCT.md")
        self.assertNotIn("mvp_summary", state["confirmation"])
        self.assertNotIn("idea", state["project"])
        self.assertIn("整理并展示用户收藏的内容", (self.root / "PRODUCT.md").read_text(encoding="utf-8"))
        for name in guardrails.LONG_TERM_DOCUMENTS:
            text = (self.root / name).read_text(encoding="utf-8")
            self.assertNotIn("## Current Task", text)
            self.assertNotIn("status: ACTIVE", text)

    def test_26_large_project_context_pack_stays_local(self):
        for index in range(100):
            path = self.root / "src" / f"module_{index}.py"
            path.write_text(f"VALUE = {index}\n", encoding="utf-8")
        self.set_task(related=["src/card.py", "src/missing.py", "../outside.py"])
        pack = guardrails.route_context(self.root)
        self.assertEqual(set(pack["files"]), {".vibe/CURRENT_TASK.md", "ARCHITECTURE.md", "src/card.py"})
        combined = "\n".join(item["content"] for item in pack["contents"])
        self.assertNotIn("SECRET_UNRELATED", combined)
        self.assertNotIn("VALUE = 99", combined)

    def test_related_code_must_also_be_allowed_to_change(self):
        self.set_task(related=["src/card.py", "src/unrelated.py"])
        pack = guardrails.route_context(self.root)
        self.assertIn("src/card.py", pack["files"])
        self.assertNotIn("src/unrelated.py", pack["files"])

    def test_do_not_change_overrides_allowed_code(self):
        guardrails.set_current_task(
            self.root, "ENGINEER", "检查边界", [], ["src/*.py"], ["src/unrelated.py"],
            ["只加载安全文件"], ["上下文包"], "STANDARD", ["src/card.py", "src/unrelated.py"],
        )
        pack = guardrails.route_context(self.root)
        self.assertIn("src/card.py", pack["files"])
        self.assertNotIn("src/unrelated.py", pack["files"])

    def test_27_document_sync_only_for_durable_changes(self):
        self.assertEqual(guardrails.documents_to_sync({"bug_fix": True, "copy_edit": True}), [])
        self.assertEqual(guardrails.documents_to_sync({"scope": True}), ["PRODUCT.md"])
        self.assertEqual(
            guardrails.documents_to_sync({"architecture": True, "dependency": True, "milestone": True}),
            ["ARCHITECTURE.md", "DECISIONS.md", "ROADMAP.md"],
        )

    def test_28_context_owner_cannot_escape_task_assignment(self):
        self.set_task(owner="ENGINEER")
        with self.assertRaises(SystemExit):
            guardrails.route_context(self.root, "PM")


if __name__ == "__main__":
    unittest.main()
