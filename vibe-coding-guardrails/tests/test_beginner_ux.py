import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
import urllib.request
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "vibe_guardrails.py"
SPEC = importlib.util.spec_from_file_location("vibe_guardrails_beginner", SCRIPT)
guardrails = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = guardrails
SPEC.loader.exec_module(guardrails)


class BeginnerUXTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.processes = []
        guardrails.initialize(self.root, "待办提醒", "做一个简单的 Todo 提醒工具")

    def tearDown(self):
        for process in self.processes:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except Exception:
                    process.kill()
        self.temp.cleanup()

    def confirm(self):
        proposal = guardrails.update_mvp_proposal(self.root, "新增、查看和删除 Todo", ["新增、查看和删除 Todo"], [])
        guardrails.confirm_mvp(self.root, proposal["summary"], [], [], True, proposal["version"])

    def set_task(self, owner="ENGINEER", objective="实现 Todo 新增功能", path="src/todo.py"):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("# todo\n", encoding="utf-8")
        return guardrails.set_current_task(
            self.root, owner, objective, ["MVP 已确认"], [path], ["登录和支付"],
            ["新增后列表立即显示"], ["代码和验证结果"], "STANDARD", [path],
        )

    def test_normal_status_uses_formal_phase_owner_task_progress_issues_reminder_and_next(self):
        self.confirm()
        self.set_task()
        guardrails.create_issue(self.root, "删除 Todo 后页面没有更新", "BUG", "删除后列表仍显示旧项目", [], "user", {})
        fixed = guardrails.create_issue(self.root, "修复中文标题", "BUG", "标题编码异常", [], "user", {})["issue"]
        guardrails.update_issue(self.root, fixed["id"], status="Done")
        guardrails.record_attempt(self.root, "新增逻辑完成", "实现新增逻辑", "只检查了代码", "SUCCEEDED", "", {}, approach_key="todo-add")

        view = guardrails.beginner_status(self.root)
        self.assertEqual(view["phase"], "开发中")
        self.assertEqual(view["owner"], "开发工程师")
        self.assertEqual(view["current_task"]["objective"], "实现 Todo 新增功能")
        self.assertEqual(view["progress"], {"current": None, "total": None, "label": "正在推进当前任务，整体进度尚未形成可靠的路线图统计"})
        self.assertEqual([item["title"] for item in view["open_issues"]], ["删除 Todo 后页面没有更新"])
        self.assertIn("还缺少自动测试或真实运行结果", view["reminders"][0])
        self.assertIn("补齐当前缺少的真实检查", view["next_step"])
        self.assertNotIn("%", view["text"])

    def test_roadmap_drives_mvp_position_and_next_user_visible_step(self):
        self.confirm()
        roadmap_path = self.root / "ROADMAP.md"
        roadmap = roadmap_path.read_text(encoding="utf-8")
        roadmap = guardrails.replace_markdown_section(
            roadmap,
            "Planned Outcomes",
            "- MVP 规划按以下顺序拆分：\n"
            "  1. 完成项目基础初始化与 Scope 文档\n"
            "  2. 定义 Todo 数据结构和 localStorage 持久化约束\n"
            "  3. 设计简单单页 UI 结构与核心交互\n"
            "  4. 实现 Todo 新增与列表展示\n"
            "  5. 实现完成状态切换\n"
            "  6. 实现 Todo 删除\n"
            "  7. 完成 localStorage 接入\n"
            "  8. 执行基础验收与回归检查",
        )
        guardrails.write_utf8_text(roadmap_path, roadmap)
        self.set_task(objective="定义 Todo 数据结构和 localStorage 持久化约束")
        view = guardrails.beginner_status(self.root)
        self.assertEqual(view["progress"], {"current": 2, "total": 8, "label": "当前为第 2 个任务 / 共 8 个 MVP 任务"})
        self.assertEqual(view["next_step"], "完成并检查当前任务后，开始“设计简单单页 UI 结构与核心交互”。")
        self.assertNotIn("按已记录任务和问题", view["text"])
        self.assertNotIn("进入真实测试验收", view["text"])

    def test_empty_status_does_not_create_issues_or_activity(self):
        self.confirm()
        view = guardrails.beginner_status(self.root)
        self.assertEqual(view["open_issues"], [])
        self.assertEqual(view["resolved_issues"], [])
        self.assertEqual(view["owner"], "尚未指定")
        self.assertIn("尚未建立当前任务", view["text"])
        self.assertIn("暂无待解决问题", view["text"])
        self.assertIn("暂无提醒", view["text"])
        self.assertNotIn("登录", view["text"])
        self.assertEqual(guardrails.Store(self.root).load_issues()["issues"], [])

    def test_visual_task_missing_browser_evidence_stays_unverified_in_status(self):
        self.confirm()
        self.set_task(objective="调整 Todo 页面布局", path="index.html")
        result = guardrails.record_attempt(self.root, "布局代码完成", "调整 HTML", "静态检查通过", "SUCCEEDED", "", {}, approach_key="layout")
        self.assertFalse(result["recorded"])
        view = guardrails.beginner_status(self.root)
        self.assertEqual(view["current_task"]["status"], "等待真实验收")
        self.assertIn("还没有经过真实浏览器验收", view["text"])
        self.assertNotIn("完全通过", view["text"])

    def test_role_mapping_is_plain_chinese_and_keeps_unknown_roles_compatible(self):
        expected = {
            "PM": "产品经理", "PLANNER": "产品经理", "ENGINEER": "开发工程师",
            "BUILDER": "开发工程师", "DEVELOPER": "开发工程师", "VERIFIER": "测试工程师",
            "DESIGNER": "体验设计师",
        }
        self.assertEqual({key: guardrails.display_role(key) for key in expected}, expected)
        self.assertEqual(guardrails.display_role("RESEARCHER"), "RESEARCHER")

    def test_concise_and_detailed_views_are_separate(self):
        self.confirm()
        self.set_task()
        concise = guardrails.beginner_status(self.root)
        detailed = guardrails.beginner_status(self.root, detailed=True)
        self.assertEqual(concise["mode"], "concise")
        self.assertIsNone(concise["details"])
        self.assertNotIn("当前修改范围", concise["text"])
        self.assertEqual(detailed["mode"], "detailed")
        self.assertIn("当前修改范围", detailed["text"])
        self.assertIn("验收要求", detailed["text"])
        self.assertEqual(detailed["details"]["current_change_range"], ["src/todo.py"])

    def test_status_intents_default_to_concise_and_expand_only_when_requested(self):
        self.confirm()
        self.set_task(owner="PM", objective="确认 Todo 优先级")
        concise = guardrails.decide(self.root, "查看项目进度", {})
        detailed = guardrails.decide(self.root, "查看详细进度", {})
        owner = guardrails.decide(self.root, "现在谁在负责", {})
        self.assertTrue(concise["status_query"])
        self.assertEqual(concise["beginner_status"]["mode"], "concise")
        self.assertEqual(detailed["beginner_status"]["mode"], "detailed")
        self.assertEqual(owner["beginner_status"]["owner"], "产品经理")
        self.assertFalse(concise["create_issue"])

    def test_real_skill_contract_forces_all_status_intents_through_cli_beginner_view(self):
        self.confirm()
        self.set_task()
        skill = (Path(__file__).parents[1] / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Mandatory status-query dispatch", skill)
        self.assertIn("output its `text` field verbatim, and stop", skill)
        self.assertIn("do not inspect or mention Git status", skill)
        for message in ("查看项目进度", "现在进度怎么样", "项目做到哪了", "现在谁在负责", "现在项目做到哪了？"):
            completed = subprocess.run(
                [sys.executable, str(SCRIPT), "decide", "--root", str(self.root), "--message", message],
                check=True, capture_output=True, text=True, encoding="utf-8",
            )
            decision = json.loads(completed.stdout)
            self.assertTrue(decision["status_query"], message)
            self.assertFalse(decision["create_issue"], message)
            self.assertTrue(decision["beginner_status"]["text"].startswith("📌 项目进度"), message)
            self.assertNotIn("Git 仓库", decision["beginner_status"]["text"])

    def test_cli_status_is_concise_until_cli_detailed_flag_is_explicit(self):
        self.confirm()
        self.set_task()
        base = [sys.executable, str(SCRIPT), "beginner-status", "--root", str(self.root)]
        concise = json.loads(subprocess.run(base, check=True, capture_output=True, text=True, encoding="utf-8").stdout)
        detailed = json.loads(subprocess.run([*base, "--detailed"], check=True, capture_output=True, text=True, encoding="utf-8").stdout)
        self.assertNotIn("当前修改范围", concise["text"])
        self.assertNotIn("最近一次实际尝试", concise["text"])
        self.assertIn("当前修改范围", detailed["text"])
        self.assertIn("最近一次实际尝试", detailed["text"])

    def test_completed_initialization_records_success_and_hands_off_real_current_task(self):
        self.confirm()
        roadmap_path = self.root / "ROADMAP.md"
        roadmap = roadmap_path.read_text(encoding="utf-8")
        roadmap = guardrails.replace_markdown_section(
            roadmap, "Planned Outcomes", "- MVP 顺序：\n  1. 完成初始化\n  2. 定义数据结构",
        )
        guardrails.write_utf8_text(roadmap_path, roadmap)
        guardrails.set_current_task(
            self.root, "PM", "完成项目初始化、Scope 写入和任务拆分，不编写业务代码", ["MVP 包含 localStorage 持久化"],
            ["PRODUCT.md", "ROADMAP.md", ".vibe/project_state.json"], ["应用源码"],
            ["六个长期项目文档存在且 Scope 已写入 PRODUCT.md", "ROADMAP.md 包含有序任务拆分", "未创建应用源码或业务代码"],
            ["文档、任务拆分和正式状态"], "QUICK", [],
        )
        result = guardrails.complete_initialization(
            self.root, "ENGINEER", "定义 Todo 数据结构和本地保存约束", ["初始化已正式验收完成"],
            ["ARCHITECTURE.md"], ["应用源码"], ["数据字段和保存约束已明确"], ["架构约束"], "QUICK", [],
        )
        state = guardrails.Store(self.root).load()
        current_task_text = (self.root / ".vibe" / "CURRENT_TASK.md").read_text(encoding="utf-8")
        attempts = guardrails.Store(self.root).load_attempts()["attempts"]
        log = (self.root / ".vibe" / "run_log.jsonl").read_text(encoding="utf-8")
        self.assertTrue(result["transitioned"])
        self.assertEqual(result["completed_task"]["status"], "Done")
        self.assertEqual(state["current_task"]["objective"], "定义 Todo 数据结构和本地保存约束")
        self.assertEqual(state["current_task"]["status"], "Active")
        self.assertNotIn("完成项目初始化", current_task_text)
        self.assertEqual(attempts[-1]["outcome"], "SUCCEEDED")
        self.assertIn('"event":"INITIALIZATION_COMPLETED"', log)
        status = guardrails.beginner_status(self.root)
        self.assertNotIn("完成项目初始化", status["text"])
        self.assertIn("定义 Todo 数据结构和本地保存约束", status["text"])

    def test_initialization_cannot_be_announced_complete_when_formal_checks_fail(self):
        self.confirm()
        guardrails.set_current_task(
            self.root, "PM", "完成项目初始化和任务拆分", [], ["PRODUCT.md"], [],
            ["ROADMAP.md 包含有序任务拆分"], ["文档"], "QUICK", [],
        )
        with self.assertRaises(SystemExit):
            guardrails.complete_initialization(
                self.root, "ENGINEER", "开始下一任务", [], ["ARCHITECTURE.md"], [], ["约束明确"], ["文档"], "QUICK", [],
            )
        self.assertEqual(guardrails.Store(self.root).load()["current_task"]["status"], "Active")
        self.assertNotIn("INITIALIZATION_COMPLETED", (self.root / ".vibe" / "run_log.jsonl").read_text(encoding="utf-8"))

    def test_lifecycle_discovery_hints_require_formal_state_and_never_repeat(self):
        first = guardrails.beginner_hint(self.root, "INITIALIZED")
        repeated = guardrails.beginner_hint(self.root, "INITIALIZED")
        premature = guardrails.beginner_hint(self.root, "DEVELOPMENT")
        self.assertTrue(first["shown"])
        self.assertFalse(repeated["shown"])
        self.assertFalse(premature["shown"])

        self.confirm()
        self.set_task()
        self.assertTrue(guardrails.beginner_hint(self.root, "DEVELOPMENT")["shown"])
        issue = guardrails.create_issue(self.root, "以后支持批量完成", "FEATURE", "后续能力", [], "USER_LATER_REQUEST", {})
        self.assertTrue(guardrails.beginner_hint(self.root, "ISSUE")["shown"])
        self.assertFalse(guardrails.beginner_hint(self.root, "ISSUE")["shown"])
        guardrails.record_attempt(self.root, "逻辑已完成", "实现功能", "只有代码检查", "SUCCEEDED", "", {}, approach_key="verify")
        self.assertTrue(guardrails.beginner_hint(self.root, "VERIFY")["shown"])
        log = (self.root / ".vibe" / "run_log.jsonl").read_text(encoding="utf-8")
        self.assertEqual(log.count('"hint":"ISSUE"'), 1)
        self.assertEqual(issue["issue"]["status"], "Inbox")

    def test_blocker_hint_comes_only_from_a_formal_active_blocker(self):
        self.confirm()
        self.set_task()
        self.assertFalse(guardrails.beginner_hint(self.root, "BLOCKER")["shown"])
        result = guardrails.record_attempt(
            self.root, "需要外部接口", "调用受限平台", "平台拒绝请求", "FAILED", "外部 API 限制",
            {"external_api_limit": True, "blocker_summary": "外部平台暂时不允许继续调用。"}, approach_key="external-api",
        )
        self.assertEqual(result["stop_loss"], "BLOCKER")
        self.assertTrue(guardrails.beginner_hint(self.root, "BLOCKER")["shown"])
        self.assertFalse(guardrails.beginner_hint(self.root, "BLOCKER")["shown"])

    def test_open_dashboard_intent_starts_existing_showcase_for_current_project(self):
        decision = guardrails.decide(self.root, "打开项目看板", {})
        self.assertTrue(decision["dashboard_query"])
        self.assertFalse(decision["requires_confirmation"])
        process, url = guardrails.launch_dashboard_process(self.root, open_browser=False)
        self.processes.append(process)
        with urllib.request.urlopen(url + "api/state", timeout=5) as response:
            payload = json.loads(response.read().decode("utf-8"))
        with urllib.request.urlopen(url, timeout=5) as response:
            page = response.read().decode("utf-8")
        self.assertEqual(payload["project"]["name"], "待办提醒")
        self.assertIn("项目看板", page)
        self.assertNotIn("showcase_dashboard.py", page)


if __name__ == "__main__":
    unittest.main()
