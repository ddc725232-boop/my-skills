#!/usr/bin/env python3
"""Serve the read-only Vibe Coding Guardrails Project Cockpit."""

from __future__ import annotations

import argparse
import copy
import json
import mimetypes
import threading
import webbrowser
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


ROLE_INFO = {
    "PM": ("产品经理", "范围与优先级"),
    "DESIGNER": ("体验设计师", "体验与交互"),
    "ENGINEER": ("开发工程师", "实现与验证"),
}
TASK_STATUS = {
    "Active": "进行中",
    "Verify": "等待验收",
    "Blocked": "已阻塞",
    "Skipped": "已暂缓",
    "Done": "已完成",
}
ISSUE_TYPE = {
    "BUG": "问题",
    "FEATURE": "功能",
    "UX": "体验",
    "IMPROVEMENT": "改进",
    "TECH_DEBT": "技术维护",
}
ISSUE_COLUMNS = (
    ("doing", "正在处理", {"In Progress"}),
    ("ready", "等待 / 可开始", {"Ready", "Verify"}),
    ("later", "以后处理", {"Inbox"}),
    ("blocked", "遇到卡点", {"Blocked"}),
    ("done", "已解决", {"Done"}),
)
VERIFICATION_LABELS = {
    "CONTENT": "结果核对",
    "LOGIC": "自动测试或真实运行",
    "VISUAL": "浏览器视觉检查",
    "INTERACTION": "关键交互实操",
    "PERSISTENCE": "写入、重开、读取",
    "DEMO_RELEASE": "真实用户流程",
    "LEGACY": "历史验证记录",
}


class DashboardDataError(RuntimeError):
    pass


def _strict_json(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    if not path.exists():
        return copy.deepcopy(default)
    try:
        raw = path.read_bytes().decode("utf-8", errors="strict")
        value = json.loads(raw, parse_constant=lambda item: (_ for _ in ()).throw(ValueError(item)))
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise DashboardDataError(f"{path.name} 不是有效的 UTF-8 JSON，无法作为展示数据源。") from exc
    if not isinstance(value, dict):
        raise DashboardDataError(f"{path.name} 顶层必须是 JSON 对象。")
    return value


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _text(value: Any, fallback: str = "") -> str:
    return str(value).strip() if value is not None and str(value).strip() else fallback


def _current_target(task: dict[str, Any]) -> str | None:
    if not task:
        return None
    if task.get("issue_id"):
        return f"ISSUE:{task['issue_id']}"
    if task.get("task_id"):
        return f"TASK:{task['task_id']}"
    return None


def _latest_success(attempts: list[dict[str, Any]], target: str | None) -> dict[str, Any] | None:
    if target is None:
        return None
    for attempt in reversed(attempts):
        if attempt.get("target") == target and attempt.get("outcome") == "SUCCEEDED":
            return attempt
    return None


def _verification(task: dict[str, Any], attempts: list[dict[str, Any]]) -> dict[str, Any]:
    if not task:
        return {
            "state": "EMPTY",
            "label": "暂无任务",
            "detail": "创建当前任务后，这里会显示最低验收要求。",
            "profile": None,
            "evidence": [],
        }
    success = _latest_success(attempts, _current_target(task))
    status = task.get("status", "Active")
    if status == "Verify":
        state, label = "VERIFY", "等待真实验收"
        detail = "代码可能已经修改，但正式状态仍要求补齐真实验证。"
    elif status == "Done" and success:
        state, label = "PASSED", "证据已通过"
        profile = _text(success.get("verification_profile"), "LEGACY")
        detail = f"已记录：{VERIFICATION_LABELS.get(profile, '验证结果')}。"
    elif status == "Done":
        state, label = "MISSING", "缺少证据记录"
        detail = "任务状态为完成，但没有可追溯的成功验证记录。"
    elif status == "Blocked":
        state, label = "MISSING", "阻塞中"
        detail = "当前任务被阻塞，尚未具备完成证据。"
    else:
        state, label = "MISSING", "尚未取得完成证据"
        detail = "任务正在进行，不能从代码存在推断功能已通过。"
    evidence: list[str] = []
    profile = None
    if success:
        profile = _text(success.get("verification_profile"), "LEGACY")
        for key, value in _dict(success.get("verification_evidence")).items():
            if value is True:
                evidence.append(key)
    return {"state": state, "label": label, "detail": detail, "profile": profile, "evidence": evidence}


def _team(task: dict[str, Any]) -> list[dict[str, Any]]:
    owner = task.get("owner") if task else None
    return [
        {
            "id": role,
            "name": name,
            "responsibility": responsibility,
            "state": "ACTIVE" if owner == role else "STANDBY",
            "state_label": "当前负责" if owner == role else "待命",
        }
        for role, (name, responsibility) in ROLE_INFO.items()
    ]


def _issue_board(issues: list[dict[str, Any]]) -> dict[str, Any]:
    visible = [issue for issue in issues if issue.get("status") != "Archived"]
    columns: list[dict[str, Any]] = []
    for key, label, statuses in ISSUE_COLUMNS:
        cards = [
            {
                "id": _text(issue.get("id"), "Issue"),
                "title": _text(issue.get("title"), "未命名问题"),
                "type": ISSUE_TYPE.get(issue.get("type"), "事项"),
                "status": _text(issue.get("status"), "Unknown"),
            }
            for issue in visible
            if issue.get("status") in statuses
        ]
        columns.append({"key": key, "label": label, "count": len(cards), "cards": cards})
    return {"total": len(visible), "columns": columns}


def _guardrails(state: dict[str, Any], task: dict[str, Any], attempts_doc: dict[str, Any], verification: dict[str, Any]) -> list[dict[str, Any]]:
    confirmation = _dict(state.get("confirmation"))
    envelope = _dict(state.get("execution_envelope"))
    gates = [str(item) for item in _list(state.get("active_gates"))]
    target = _current_target(task)
    attempts = [item for item in _list(attempts_doc.get("attempts")) if isinstance(item, dict)]
    blockers = [item for item in _list(attempts_doc.get("blockers")) if isinstance(item, dict)]
    active_blockers = [item for item in blockers if item.get("status") == "ACTIVE" and (target is None or item.get("target") == target)]
    target_failures = [item for item in attempts if item.get("target") == target and item.get("outcome") == "FAILED"]
    failed_approaches = len({item.get("approach_id") for item in target_failures if item.get("approach_id")})

    if confirmation.get("mvp_confirmed") is True and envelope.get("established_at"):
        scope = {"state": "NORMAL", "label": "范围已确认", "detail": "执行边界来自正式 MVP 状态。"}
    else:
        scope = {"state": "PENDING", "label": "范围待确认", "detail": "尚未建立正式开发边界。"}

    if task and _list(task.get("allowed_changes")):
        context = {"state": "NORMAL", "label": "只读取相关内容", "detail": "只围绕当前任务和明确相关文件工作。"}
    elif task:
        context = {"state": "PENDING", "label": "修改范围不够明确", "detail": "当前任务没有明确允许修改的内容。"}
    else:
        context = {"state": "EMPTY", "label": "暂无任务内容", "detail": "没有当前任务，不声称正在读取项目。"}

    verification_guard = {"state": verification["state"], "label": verification["label"], "detail": verification["detail"]}
    if active_blockers or "BLOCKER_GATE" in gates:
        stop_loss = {"state": "BLOCKED", "label": "已停止自动重试", "detail": "存在正式 Blocker，等待用户选择。"}
    elif failed_approaches >= 2:
        stop_loss = {"state": "WARNING", "label": "风险提醒", "detail": f"已记录 {failed_approaches} 个不同失败方案。"}
    else:
        stop_loss = {"state": "NORMAL", "label": "正常", "detail": "没有达到重复失败止损条件。"}

    return [
        {"key": "scope", "name": "项目范围", **scope},
        {"key": "context", "name": "读取内容", **context},
        {"key": "verification", "name": "真实检查", **verification_guard},
        {"key": "stop_loss", "name": "失败止损", **stop_loss},
    ]


def build_dashboard(state: dict[str, Any], issues_doc: dict[str, Any], attempts_doc: dict[str, Any], *, mode: str) -> dict[str, Any]:
    project = _dict(state.get("project"))
    milestone = _dict(state.get("milestone"))
    task = _dict(state.get("current_task"))
    attempts = [item for item in _list(attempts_doc.get("attempts")) if isinstance(item, dict)]
    issues = [item for item in _list(issues_doc.get("issues")) if isinstance(item, dict)]
    verification = _verification(task, attempts)
    owner = task.get("owner") if task.get("owner") in ROLE_INFO else None
    current_task = {
        "exists": bool(task),
        "owner": owner,
        "owner_label": ROLE_INFO[owner][0] if owner else "尚未指定",
        "status": _text(task.get("status"), "Empty") if task else "Empty",
        "status_label": TASK_STATUS.get(task.get("status"), "暂无任务") if task else "暂无任务",
        "objective": _text(task.get("objective"), "当前没有正式任务。"),
        "allowed_changes": [str(item) for item in _list(task.get("allowed_changes"))],
        "do_not_change": [str(item) for item in _list(task.get("do_not_change"))],
        "acceptance_criteria": [str(item) for item in _list(task.get("acceptance_criteria"))],
        "verification": verification,
    }
    phase_labels = {"DISCOVERY": "目标确认", "FEASIBILITY": "可行性检查", "DEVELOPMENT": "开发中", "RELEASED": "已发布"}
    milestone_status = {"PLANNED": "待开始", "ACTIVE": "进行中", "BLOCKED": "已阻塞", "DONE": "已完成"}
    return {
        "schema_version": 1,
        "mode": mode,
        "project": {
            "name": _text(project.get("name"), "未初始化项目"),
            "phase": phase_labels.get(state.get("phase"), "暂无正式阶段"),
            "milestone": _text(milestone.get("name"), "暂无里程碑"),
            "milestone_status": milestone_status.get(milestone.get("status"), "暂无状态"),
            "source_available": bool(state),
        },
        "team": _team(task),
        "current_task": current_task,
        "issue_board": _issue_board(issues),
        "guardrails": _guardrails(state, task, attempts_doc, verification),
    }


@dataclass(frozen=True)
class StateAdapter:
    project: Path | None = None
    documents: dict[str, dict[str, Any]] | None = None
    mode: str = "project"

    @classmethod
    def from_project(cls, project: Path) -> "StateAdapter":
        return cls(project=project.resolve(), mode="project")

    @classmethod
    def from_documents(cls, state: dict[str, Any], issues: dict[str, Any], attempts: dict[str, Any], *, mode: str = "demo") -> "StateAdapter":
        return cls(documents={"state": copy.deepcopy(state), "issues": copy.deepcopy(issues), "attempts": copy.deepcopy(attempts)}, mode=mode)

    def read_documents(self) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        if self.documents is not None:
            return copy.deepcopy(self.documents["state"]), copy.deepcopy(self.documents["issues"]), copy.deepcopy(self.documents["attempts"])
        if self.project is None:
            return {}, {"issues": []}, {"attempts": [], "blockers": []}
        vibe = self.project / ".vibe"
        state = _strict_json(vibe / "project_state.json", {})
        issues = _strict_json(vibe / "issues.json", {"schema_version": 1, "next_id": 1, "issues": []})
        attempts = _strict_json(vibe / "attempts.json", {"schema_version": 1, "next_id": 1, "attempts": [], "blockers": []})
        return state, issues, attempts

    def snapshot(self) -> dict[str, Any]:
        state, issues, attempts = self.read_documents()
        return build_dashboard(state, issues, attempts, mode=self.mode)


def demo_documents(scenario: str = "normal") -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    task_status = {"normal": "Active", "verify": "Verify", "blocked": "Blocked", "empty": None}[scenario]
    owner = "DESIGNER" if scenario == "verify" else "ENGINEER"
    task = None if task_status is None else {
        "owner": owner,
        "objective": "让招聘者在 20 秒内看懂当前任务与保护机制",
        "allowed_changes": ["showcase/index.html", "showcase/styles.css", "showcase/app.js"],
        "do_not_change": ["Phase 1–4 核心决策逻辑", "Issue 生命周期"],
        "acceptance_criteria": ["真实 Owner 高亮", "所有状态可追溯", "浏览器视觉验收通过"],
        "related_code": ["showcase/index.html", "showcase/styles.css", "showcase/app.js"],
        "change_size": "STANDARD",
        "status": task_status,
        "task_id": "TASK-showcase",
        "issue_id": "ISSUE-0002" if scenario in {"verify", "blocked"} else None,
    }
    state: dict[str, Any] = {
        "project": {"name": "Vibe Coding Guardrails"},
        "phase": "DEVELOPMENT",
        "milestone": {"name": "V1.2 Showcase", "status": "BLOCKED" if scenario == "blocked" else "ACTIVE"},
        "confirmation": {"mvp_confirmed": True},
        "execution_envelope": {"established_at": "2026-08-14T08:00:00Z"},
        "active_gates": ["BLOCKER_GATE"] if scenario == "blocked" else [],
    }
    if task:
        state["current_task"] = task
    issue_items = [] if scenario == "empty" else [
        {"id": "ISSUE-0001", "title": "以后增加作品集截图导出", "type": "FEATURE", "status": "Inbox"},
        {"id": "ISSUE-0003", "title": "补充窄屏布局验收", "type": "UX", "status": "Ready"},
        {"id": "ISSUE-0004", "title": "核心回归保持通过", "type": "BUG", "status": "Done"},
    ]
    if scenario == "verify":
        issue_items.append({"id": "ISSUE-0002", "title": "完成真实浏览器视觉验收", "type": "UX", "status": "Verify"})
    if scenario == "blocked":
        issue_items.append({"id": "ISSUE-0002", "title": "浏览器环境无法启动", "type": "BUG", "status": "Blocked"})
    attempts: list[dict[str, Any]] = []
    blockers: list[dict[str, Any]] = []
    if scenario == "blocked":
        attempts = [
            {"target": "ISSUE:ISSUE-0002", "outcome": "FAILED", "approach_id": "edge-headless"},
            {"target": "ISSUE:ISSUE-0002", "outcome": "FAILED", "approach_id": "browser-profile"},
        ]
        blockers = [{"target": "ISSUE:ISSUE-0002", "status": "ACTIVE", "summary": "当前浏览器环境无法完成真实视觉验收。"}]
    return state, {"schema_version": 1, "issues": issue_items}, {"schema_version": 1, "attempts": attempts, "blockers": blockers}


def make_handler(adapter: StateAdapter, showcase_dir: Path) -> type[BaseHTTPRequestHandler]:
    class ShowcaseHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            route = urlparse(self.path).path
            if route == "/api/state":
                try:
                    payload = json.dumps(adapter.snapshot(), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                    self.send_response(200)
                except DashboardDataError as exc:
                    payload = json.dumps({"error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self.send_response(422)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return
            filename = "index.html" if route in {"/", "/index.html"} else route.lstrip("/")
            if filename not in {"index.html", "styles.css", "app.js"}:
                self.send_error(404)
                return
            path = showcase_dir / filename
            if not path.is_file():
                self.send_error(404)
                return
            payload = path.read_bytes()
            content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            if content_type.startswith("text/") or content_type == "application/javascript":
                content_type += "; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: Any) -> None:
            return

    return ShowcaseHandler


def parser() -> argparse.ArgumentParser:
    main = argparse.ArgumentParser(description=__doc__)
    source = main.add_mutually_exclusive_group(required=True)
    source.add_argument("--project", type=Path, help="Project root containing .vibe")
    source.add_argument("--demo", action="store_true", help="Use built-in read-only demo documents")
    main.add_argument("--demo-scenario", choices=("normal", "verify", "blocked", "empty"), default="normal")
    main.add_argument("--host", default="127.0.0.1")
    main.add_argument("--port", type=int, default=8765)
    main.add_argument("--open", action="store_true", help="Open the Cockpit in the default browser")
    return main


def main() -> int:
    args = parser().parse_args()
    if args.demo:
        adapter = StateAdapter.from_documents(*demo_documents(args.demo_scenario), mode=f"demo:{args.demo_scenario}")
    else:
        adapter = StateAdapter.from_project(args.project)
    showcase_dir = Path(__file__).parents[1] / "showcase"
    server = ThreadingHTTPServer((args.host, args.port), make_handler(adapter, showcase_dir))
    url = f"http://{args.host}:{server.server_port}/"
    print(f"Project Cockpit: {url}", flush=True)
    if args.open:
        threading.Timer(0.3, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
