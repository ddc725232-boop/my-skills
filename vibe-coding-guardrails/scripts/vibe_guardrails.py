#!/usr/bin/env python3
"""Deterministic control and localized context for beginner Vibe Coding projects."""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from fnmatch import fnmatch
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCALE_ORDER = {"MICRO": 0, "STANDARD": 1, "COMPLEX": 2}
HARD_CONFIRMATIONS = {
    "first_mvp_scope": "confirm the first MVP scope",
    "core_direction_change": "confirm the change in product direction",
    "outside_confirmed_scope": "choose whether to expand the confirmed scope",
    "paid_service": "approve the paid service and expected cost",
    "external_account_required": "approve creating or connecting an external account",
    "irreversible_operation": "approve the irreversible operation",
    "high_risk_operation": "approve the high-risk operation",
    "severe_blocker": "choose how to handle the development blocker",
    "cross_milestone": "approve moving to the next milestone",
    "release": "approve release",
    "architecture_change": "approve the architecture change and migration cost",
}
RISK_CONTEXT_KEYS = {
    "paid_service": "PAID_SERVICE",
    "api_key_required": "API_KEY_REQUIRED",
    "external_account_required": "EXTERNAL_ACCOUNT",
    "irreversible_operation": "IRREVERSIBLE_OPERATION",
    "high_risk_operation": "HIGH_RISK_OPERATION",
    "severe_blocker": "SEVERE_BLOCKER",
    "architecture_change": "ARCHITECTURE_CHANGE",
    "outside_confirmed_scope": "SCOPE_EXPANSION",
    "cross_milestone": "CROSS_MILESTONE",
    "release": "RELEASE",
}

MAX_GOAL_LENGTH = 500
MAX_SUMMARY_LENGTH = 800
MAX_BOUNDARY_LENGTH = 200
MAX_BOUNDARIES = 20
MAX_TASK_ITEMS = 20
MAX_TASK_ITEM_LENGTH = 300
MAX_CONTEXT_FILE_BYTES = 64 * 1024
LONG_TERM_DOCUMENTS = (
    "PROJECT.md", "PRODUCT.md", "ROADMAP.md", "DESIGN.md", "ARCHITECTURE.md", "DECISIONS.md",
)
DOC_TEMPLATES = {
    "PROJECT.md": """# Project\n\n## Project Identity\n- Record the project name, stakeholders, and delivery framing only. Product goal and scope live in `PRODUCT.md`.\n\n## Users\n- To be confirmed.\n\n## Delivery Constraints\n- Record durable delivery constraints only.\n- Current phase, milestone status, and active task live in `.vibe/project_state.json`.\n""",
    "PRODUCT.md": """# Product\n\n## Product Goal\n{goal}\n\n## In Scope\n- Confirmed product capabilities only.\n\n## Out of Scope\n- Explicit product exclusions only.\n\n## Product Behaviors\n- Durable user-visible behavior only.\n""",
    "ROADMAP.md": """# Roadmap\n\n## Planned Outcomes\n- Describe durable milestone outcomes, not current milestone status.\n\n## Later\n- Future outcomes only; do not maintain issue status here.\n""",
    "DESIGN.md": """# Design\n\n## Core Interaction\n- Durable user flows and interaction rules only.\n\n## UX Constraints\n- Accessibility, content, and visual constraints only.\n\n## Open UX Questions\n- Questions, not task status.\n""",
    "ARCHITECTURE.md": """# Architecture\n\n## System Boundaries\n- Durable component boundaries only.\n\n## Data Model Constraints\n- Durable invariants only; code and migrations remain implementation truth.\n\n## External Dependencies\n- Durable dependency constraints only.\n\n## Non-Negotiable Constraints\n- Constraints that every implementation must respect.\n""",
    "DECISIONS.md": """# Decisions\n\nAppend only decisions with lasting product or technical impact. Do not copy current task status.\n\n## Decision Log\n\n<!-- Format: date, decision, reason, consequences. -->\n""",
}
ROLE_DOCUMENTS = {
    "PM": ("PRODUCT.md", "ROADMAP.md"),
    "DESIGNER": ("PRODUCT.md", "DESIGN.md"),
    "ENGINEER": ("ARCHITECTURE.md",),
}
SYNC_TRIGGERS = {
    "scope": ("PRODUCT.md",),
    "architecture": ("ARCHITECTURE.md", "DECISIONS.md"),
    "data_model": ("ARCHITECTURE.md", "DECISIONS.md"),
    "core_interaction": ("DESIGN.md", "DECISIONS.md"),
    "dependency": ("ARCHITECTURE.md", "DECISIONS.md"),
    "milestone": ("ROADMAP.md",),
    "major_decision": ("DECISIONS.md",),
}
ISSUE_TYPES = {"BUG", "FEATURE", "UX", "IMPROVEMENT", "TECH_DEBT"}
ISSUE_STATUSES = {"Inbox", "Ready", "In Progress", "Verify", "Blocked", "Done", "Archived"}
ISSUE_OWNERS = {"PM", "DESIGNER", "ENGINEER"}
ISSUE_SEVERITIES = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
ISSUE_PRIORITIES = {"P0", "P1", "P2", "P3"}
ISSUE_SIZES = {"QUICK", "STANDARD", "MAJOR"}
VERIFY_ROLES = {"PM", "DESIGNER"}
ISSUE_TRANSITIONS = {
    "Inbox": {"Ready", "In Progress", "Done", "Archived"},
    "Ready": {"Inbox", "In Progress", "Blocked", "Done", "Archived"},
    "In Progress": {"Ready", "Verify", "Blocked", "Done", "Archived"},
    "Verify": {"In Progress", "Blocked", "Done", "Archived"},
    "Blocked": {"Ready", "In Progress", "Done", "Archived"},
    "Done": {"Ready", "Archived"},
    "Archived": {"Inbox", "Ready"},
}
BOARD_COLUMNS = {
    "Blocked": ("Blocked",),
    "Doing": ("In Progress",),
    "Waiting/Ready": ("Ready", "Verify"),
    "Later": ("Inbox",),
    "Done": ("Done",),
}
MAX_ISSUE_TEXT = 1200
MAX_ISSUE_ITEMS = 20
ATTEMPT_OUTCOMES = {"FAILED", "SUCCEEDED"}
BLOCKER_RESOLUTIONS = {"DOWNGRADE", "SKIP", "RETRY"}
BLOCKER_FLAGS = {
    "external_platform_limit": "EXTERNAL_PLATFORM_LIMIT",
    "external_api_limit": "EXTERNAL_API_LIMIT",
    "high_risk_dependency": "HIGH_RISK_DEPENDENCY",
    "bug_fix_requires_large_refactor": "BUG_FIX_SCOPE_EXPLOSION",
    "scope_expanding": "SCOPE_EXPLOSION",
    "regressions_increasing": "REGRESSION_INCREASE",
    "outside_execution_envelope": "OUTSIDE_EXECUTION_ENVELOPE",
}
MAX_ATTEMPT_TEXT = 1200
PROPOSAL_KINDS = {"USER_REQUIREMENT", "AI_SUGGESTION"}
VISUAL_SUFFIXES = {".html", ".htm", ".css", ".scss", ".sass", ".less", ".jsx", ".tsx", ".vue", ".svelte"}
WEB_SUFFIXES = VISUAL_SUFFIXES | {".js", ".ts"}
VERIFICATION_EVIDENCE_KEYS = {
    "automated_tests_passed", "runtime_check_passed", "source_check_passed",
    "browser_available", "browser_opened", "visual_verified", "visual_verifier",
    "interaction_executed", "interaction_passed",
    "persistence_write_verified", "persistence_reload_performed", "persistence_read_verified",
    "user_flow_executed", "user_flow_passed",
}
ROLE_DISPLAY_NAMES = {
    "PM": "产品经理",
    "PLANNER": "产品经理",
    "DESIGNER": "体验设计师",
    "ENGINEER": "开发工程师",
    "BUILDER": "开发工程师",
    "DEVELOPER": "开发工程师",
    "VERIFIER": "测试工程师",
}
BEGINNER_HINTS = {
    "INITIALIZED": "项目已经初始化完成。之后你随时可以说“查看项目进度”，了解当前负责人、任务和待解决问题。",
    "DEVELOPMENT": "项目已经进入开发阶段。需要了解做到哪里时，可以说“查看项目进度”。",
    "ISSUE": "已经记录了需要持续跟进的问题。你可以说“查看项目进度”查看待解决和已解决问题。",
    "BLOCKER": "当前出现了需要你决定的卡点。你可以说“查看项目进度”了解影响和下一步。",
    "VERIFY": "当前工作已经进入验收阶段。你可以说“查看项目进度”确认还缺少哪项真实检查。",
}


def now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def contains_any(text: str, terms: tuple[str, ...]) -> bool:
    lowered = text.casefold()
    return any(term.casefold() in lowered for term in terms)


def unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def compact_text(value: str, limit: int) -> str:
    """Keep state readable and prevent full specifications from becoming state."""
    normalized = " ".join(value.split())
    return normalized if len(normalized) <= limit else normalized[: limit - 1].rstrip() + "…"


def compact_items(items: list[str]) -> list[str]:
    return unique([compact_text(str(item), MAX_TASK_ITEM_LENGTH) for item in items])[:MAX_TASK_ITEMS]


def is_status_query(message: str) -> bool:
    return contains_any(message, (
        "做到哪", "做到什么程度", "还有什么没做", "还有哪些没做", "接下来做什么", "下一步做什么",
        "有哪些以后再做", "哪些以后再做", "当前项目状态", "项目状态", "目前进展", "现在进展",
        "查看项目进度", "现在进度怎么样", "现在谁在负责", "查看详细进度", "展开详细信息",
        "还有哪些任务", "详细说说",
        "what is the project status", "what is next", "what remains", "where are we",
    ))


def is_detailed_status_query(message: str) -> bool:
    return contains_any(message, ("查看详细进度", "展开详细信息", "还有哪些任务", "详细说说", "detailed progress", "show details"))


def is_dashboard_query(message: str) -> bool:
    return contains_any(message, ("打开项目看板", "打开项目进度看板", "open project dashboard", "open project cockpit"))


def display_role(owner: Any) -> str:
    if owner is None or not str(owner).strip():
        return "尚未指定"
    value = str(owner).strip()
    return ROLE_DISPLAY_NAMES.get(value.upper(), value)


def strict_json_loads(raw: str, label: str) -> Any:
    def reject_constant(value: str) -> None:
        raise ValueError(f"non-standard JSON constant: {value}")

    try:
        return json.loads(raw, parse_constant=reject_constant)
    except (json.JSONDecodeError, ValueError) as exc:
        raise SystemExit(f"{label} is invalid; refusing to continue.") from exc


def read_utf8_text(path: Path, label: str | None = None) -> str:
    try:
        return path.read_bytes().decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise SystemExit(f"{label or path.name} is not valid UTF-8; refusing to continue.") from exc


def write_utf8_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = content.encode("utf-8", errors="strict")
    fd, temp_name = tempfile.mkstemp(prefix=f"{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
        if read_utf8_text(path) != content:
            raise SystemExit(f"{path.name} failed UTF-8 write verification; refusing to continue.")
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def write_json_verified(path: Path, payload: Any) -> None:
    serialized = json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    write_utf8_text(path, serialized)
    reparsed = strict_json_loads(read_utf8_text(path, path.name), path.name)
    if reparsed != payload:
        raise SystemExit(f"{path.name} failed strict JSON write verification; refusing to continue.")


def infer_signals(message: str, context: dict[str, Any]) -> list[str]:
    signals: list[str] = []
    term_groups = {
        "backend": ("后端", "backend", "server"),
        "persistent_data": ("数据库", "保存数据", "持久化", "database", "store data"),
        "third_party_api": ("api", "第三方", "接入"),
        "accounts": ("账号", "登录", "用户账户", "account", "login", "auth"),
        "payment": ("支付", "付费", "订阅", "payment", "billing", "subscription"),
        "media_processing": ("视频处理", "音频处理", "图片处理", "media processing"),
        "multi_user": ("多人", "协作", "团队", "multi-user", "collaboration"),
        "deployment": ("部署", "上线", "deploy", "hosting"),
        "long_term": ("长期维护", "持续运营", "long-term", "maintain"),
    }
    for signal, terms in term_groups.items():
        if context.get(signal) is True or contains_any(message, terms):
            signals.append(signal)
    page_count = context.get("page_count")
    if isinstance(page_count, int) and page_count > 3:
        signals.append("many_pages")
    return unique(signals)


def infer_scale(message: str, context: dict[str, Any]) -> tuple[str, list[str]]:
    signals = infer_signals(message, context)
    complex_signals = {"payment", "multi_user"}
    if complex_signals.intersection(signals) or context.get("complex_workflows") is True:
        return "COMPLEX", signals
    if signals or context.get("multiple_integrations") is True:
        return "STANDARD", signals
    return "MICRO", signals


def classify(message: str, context: dict[str, Any]) -> tuple[str, str, str]:
    if context.get("current_task_feedback") is True:
        return "IMPROVEMENT", "DESIGNER", "QUICK"
    if contains_any(message, ("继续", "continue", "go on")) and len(message.strip()) < 20:
        return "CONTINUE", "ORCHESTRATOR", "QUICK"
    if contains_any(message, ("bug", "报错", "失败", "不工作", "显示完成", "崩溃")):
        return "BUG", "ENGINEER", "STANDARD"
    if contains_any(message, ("很乱", "不好看", "交互", "布局", "ux", "ui", "窄一点", "颜色")):
        return "UX", "DESIGNER", "QUICK"
    if contains_any(message, ("重构", "技术债", "tech debt")):
        return "TECH_DEBT", "ENGINEER", "MAJOR"
    if context.get("new_project") is True or contains_any(message, ("我想做", "帮我做", "build me", "i want to build")):
        return "PROJECT_IDEA", "PM", "STANDARD"
    if contains_any(message, ("增加", "新增", "添加", "feature", "支持")):
        return "FEATURE", "PM", "STANDARD"
    return "IMPROVEMENT", "ENGINEER", "STANDARD"


def infer_context_from_text(message: str, context: dict[str, Any]) -> dict[str, Any]:
    inferred = dict(context)
    if contains_any(message, (
        "sqlite 换成 postgresql", "sqlite换成postgresql", "更换技术栈", "换技术栈",
        "重写后端", "更换框架", "换个框架", "迁移数据库", "核心数据模型",
        "底层换一套", "replace the stack", "rewrite the backend", "migrate the database",
    )):
        inferred["architecture_change"] = True
    if contains_any(message, ("以后", "later", "not now", "现在别做")):
        inferred.setdefault("future_request", True)
    if contains_any(message, ("按钮换颜色", "按钮改颜色", "刚才卡片", "再窄一点", "再宽一点")):
        inferred.setdefault("current_task_feedback", True)
    if contains_any(message, ("明天面试", "先做漂亮", "先优化外观", "demo tomorrow", "polish first")):
        inferred.setdefault("user_priority_override", True)
        inferred.setdefault("current_task_feedback", True)
    if contains_any(message, ("支付", "付费", "订阅", "收费", "花钱", "payment", "billing", "subscription")):
        inferred["paid_service"] = True
    if contains_any(message, ("api key", "api_key", "apikey", "密钥", "访问令牌", "access token")):
        inferred["api_key_required"] = True
    if contains_any(message, (
        "删除全部", "全部删除", "永久删除", "彻底删除", "清空数据", "清空数据库",
        "删库", "销毁数据", "不可恢复", "delete all", "drop database", "wipe data",
        "permanently delete", "cannot be undone",
    )):
        inferred["irreversible_operation"] = True
    if contains_any(message, (
        "顺便再做", "顺手加个", "再增加一个管理后台", "新增管理后台", "加上多人账号",
        "再加支付", "扩展到企业版", "整个平台", "完整电商", "while you're at it",
        "add an admin portal", "turn it into a platform",
    )):
        inferred["outside_confirmed_scope"] = True
    return inferred


def mvp_response_kind(message: str, context: dict[str, Any]) -> str:
    """Fail closed: agreement must be explicit and must not contain a scope edit."""
    if context.get("mvp_proposal_revision") is True or contains_any(message, (
        "增加", "新增", "添加", "再加", "删除", "去掉", "不要", "改成", "修改", "调整需求",
        "还要", "另外", "补充", "换成", "remove", "delete", "add ", "also", "change", "instead",
    )):
        return "PROPOSAL_REVISION"
    normalized = re.sub(r"[\s，。！!、,.]+", "", message).casefold()
    explicit_phrases = {
        "确认最新版方案", "我确认最新版方案", "同意最新版方案", "我同意最新版方案",
        "确认这个mvp", "我确认这个mvp", "同意按最新版方案开始", "确认按这个方案开始开发",
        "iconfirmthelatestproposal", "iagreewiththelatestproposal",
    }
    if context.get("explicit_mvp_confirmation") is True or normalized in explicit_phrases:
        return "EXPLICIT_CONFIRMATION"
    return "AWAITING_EXPLICIT_CONFIRMATION"


def minimal_state(state: dict[str, Any]) -> dict[str, Any]:
    """Project state is a control snapshot, never an issue or document store."""
    project = state["project"]
    confirmation = state["confirmation"]
    envelope = state["execution_envelope"]
    milestone = state["milestone"]
    result = {
        "schema_version": 1,
        "project": {
            "name": compact_text(str(project["name"]), 120),
            "scale": project["scale"],
            "scale_signals": unique([str(item) for item in project.get("scale_signals", [])])[:20],
        },
        "phase": state["phase"],
        "milestone": {
            "name": compact_text(str(milestone["name"]), 120),
            "status": milestone["status"],
        },
        "confirmation": {
            "mvp_confirmed": bool(confirmation["mvp_confirmed"]),
            "confirmed_at": confirmation.get("confirmed_at"),
            "proposal_version": confirmation.get("proposal_version"),
            "scope_ref": "PRODUCT.md",
        },
        "execution_envelope": {
            "goal_ref": "PRODUCT.md",
            "allowed": [compact_text(str(item), MAX_BOUNDARY_LENGTH) for item in envelope.get("allowed", [])[:MAX_BOUNDARIES]],
            "forbidden": [compact_text(str(item), MAX_BOUNDARY_LENGTH) for item in envelope.get("forbidden", [])[:MAX_BOUNDARIES]],
            "established_at": envelope.get("established_at"),
        },
        "active_gates": unique([str(item) for item in state.get("active_gates", [])])[:20],
        "updated_at": state["updated_at"],
    }
    if state.get("current_task") is not None:
        task = state["current_task"]
        result["current_task"] = {
            "owner": task["owner"],
            "objective": compact_text(str(task["objective"]), MAX_SUMMARY_LENGTH),
            "relevant_context": compact_items(task.get("relevant_context", [])),
            "allowed_changes": compact_items(task.get("allowed_changes", [])),
            "do_not_change": compact_items(task.get("do_not_change", [])),
            "acceptance_criteria": compact_items(task.get("acceptance_criteria", [])),
            "expected_output": compact_items(task.get("expected_output", [])),
            "change_size": task["change_size"],
            "related_code": compact_items(task.get("related_code", [])),
            "file_baseline": {
                compact_text(str(path), MAX_TASK_ITEM_LENGTH): {
                    "bytes": max(0, int(values.get("bytes", 0))),
                    "lines": max(0, int(values.get("lines", 0))),
                }
                for path, values in list(task.get("file_baseline", {}).items())[:MAX_TASK_ITEMS]
            },
            "status": task.get("status", "Active"),
            "issue_id": task.get("issue_id"),
            "task_id": task.get("task_id") or hashlib.sha256(f"{task['created_at']}|{task['objective']}".encode("utf-8")).hexdigest()[:16],
            "created_at": task["created_at"],
        }
    return result


@dataclass
class Store:
    root: Path

    @property
    def vibe_dir(self) -> Path:
        return self.root / ".vibe"

    @property
    def state_path(self) -> Path:
        return self.vibe_dir / "project_state.json"

    @property
    def log_path(self) -> Path:
        return self.vibe_dir / "run_log.jsonl"

    @property
    def issues_path(self) -> Path:
        return self.vibe_dir / "issues.json"

    @property
    def attempts_path(self) -> Path:
        return self.vibe_dir / "attempts.json"

    @property
    def proposal_path(self) -> Path:
        return self.vibe_dir / "mvp_proposal.json"

    def load(self) -> dict[str, Any]:
        try:
            state = strict_json_loads(read_utf8_text(self.state_path, "project_state.json"), "project_state.json")
        except FileNotFoundError as exc:
            raise SystemExit("No .vibe/project_state.json. Run the init command first.") from exc
        required = {"schema_version", "project", "phase", "milestone", "confirmation", "execution_envelope", "active_gates", "updated_at"}
        if not required.issubset(state):
            raise SystemExit("project_state.json is missing required fields; refusing to continue.")
        if state["project"].get("scale") not in SCALE_ORDER:
            raise SystemExit("project_state.json has an invalid project scale; refusing to continue.")
        task = state.get("current_task")
        if task is not None and (task.get("owner") not in ROLE_DOCUMENTS or task.get("change_size") not in {"QUICK", "STANDARD", "MAJOR"} or task.get("status", "Active") not in {"Active", "Verify", "Blocked", "Skipped", "Done"}):
            raise SystemExit("project_state.json has an invalid current task; refusing to continue.")
        return state

    def save(self, state: dict[str, Any]) -> None:
        self.vibe_dir.mkdir(parents=True, exist_ok=True)
        state["updated_at"] = now()
        state = minimal_state(state)
        write_json_verified(self.state_path, state)

    def log(self, event: dict[str, Any]) -> None:
        self.vibe_dir.mkdir(parents=True, exist_ok=True)
        payload = {"schema_version": 1, "timestamp": now(), **event}
        line = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
        with self.log_path.open("ab") as handle:
            handle.write(line.encode("utf-8", errors="strict"))
            handle.flush()
            os.fsync(handle.fileno())
        for raw_line in read_utf8_text(self.log_path, "run_log.jsonl").splitlines():
            if raw_line.strip():
                strict_json_loads(raw_line, "run_log.jsonl")

    def load_issues(self) -> dict[str, Any]:
        if not self.issues_path.exists():
            return {"schema_version": 1, "next_id": 1, "issues": []}
        try:
            data = strict_json_loads(read_utf8_text(self.issues_path, "issues.json"), "issues.json")
        except FileNotFoundError:
            return {"schema_version": 1, "next_id": 1, "issues": []}
        if data.get("schema_version") != 1 or not isinstance(data.get("next_id"), int) or not isinstance(data.get("issues"), list):
            raise SystemExit("issues.json has an invalid top-level schema; refusing to continue.")
        for issue in data["issues"]:
            if (issue.get("type") not in ISSUE_TYPES or issue.get("status") not in ISSUE_STATUSES or issue.get("owner") not in ISSUE_OWNERS or issue.get("severity") not in ISSUE_SEVERITIES or issue.get("priority") not in ISSUE_PRIORITIES or issue.get("size") not in ISSUE_SIZES):
                raise SystemExit("issues.json contains an invalid issue; refusing to continue.")
        return data

    def save_issues(self, data: dict[str, Any]) -> None:
        self.vibe_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": 1,
            "next_id": int(data["next_id"]),
            "issues": [minimal_issue(issue) for issue in data["issues"]],
        }
        write_json_verified(self.issues_path, payload)

    def load_attempts(self) -> dict[str, Any]:
        if not self.attempts_path.exists():
            return {"schema_version": 1, "next_id": 1, "attempts": [], "blockers": []}
        try:
            data = strict_json_loads(read_utf8_text(self.attempts_path, "attempts.json"), "attempts.json")
        except FileNotFoundError:
            return {"schema_version": 1, "next_id": 1, "attempts": [], "blockers": []}
        if data.get("schema_version") != 1 or not isinstance(data.get("next_id"), int) or not isinstance(data.get("attempts"), list) or not isinstance(data.get("blockers"), list):
            raise SystemExit("attempts.json has an invalid top-level schema; refusing to continue.")
        return data

    def save_attempts(self, data: dict[str, Any]) -> None:
        self.vibe_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": 1,
            "next_id": int(data["next_id"]),
            "attempts": [minimal_attempt(item) for item in data["attempts"]],
            "blockers": [minimal_blocker(item) for item in data["blockers"]],
        }
        write_json_verified(self.attempts_path, payload)

    def load_proposal(self) -> dict[str, Any]:
        try:
            data = strict_json_loads(read_utf8_text(self.proposal_path, "mvp_proposal.json"), "mvp_proposal.json")
        except FileNotFoundError as exc:
            raise SystemExit("No MVP proposal exists; update the proposal before confirmation.") from exc
        if data.get("schema_version") != 1 or not isinstance(data.get("version"), int) or data.get("status") not in {"AWAITING_CONFIRMATION", "CONFIRMED"} or not isinstance(data.get("items"), list):
            raise SystemExit("mvp_proposal.json has an invalid schema; refusing to continue.")
        for item in data["items"]:
            if item.get("origin") not in PROPOSAL_KINDS or item.get("lifecycle") not in {"PROPOSED", "CONFIRMED_REQUIREMENT"}:
                raise SystemExit("mvp_proposal.json contains an invalid item; refusing to continue.")
        return data

    def save_proposal(self, data: dict[str, Any]) -> None:
        payload = {
            "schema_version": 1,
            "version": max(1, int(data["version"])),
            "status": data["status"],
            "summary": compact_text(str(data["summary"]), MAX_SUMMARY_LENGTH),
            "items": [
                {
                    "origin": item["origin"],
                    "lifecycle": item.get("lifecycle", "PROPOSED"),
                    "text": compact_text(str(item["text"]), MAX_TASK_ITEM_LENGTH),
                }
                for item in data.get("items", [])[:MAX_TASK_ITEMS]
            ],
            "updated_at": data.get("updated_at") or now(),
            "confirmed_at": data.get("confirmed_at"),
        }
        write_json_verified(self.proposal_path, payload)


def make_decision(message: str, context: dict[str, Any], state: dict[str, Any] | None = None) -> dict[str, Any]:
    context = infer_context_from_text(message, context)
    status_query = is_status_query(message)
    dashboard_query = is_dashboard_query(message)
    read_only_query = status_query or dashboard_query
    input_type, route, change_size = classify(message, context)
    if read_only_query:
        input_type, route, change_size = "CONTINUE", "ORCHESTRATOR", "QUICK"
    inferred_scale, scale_signals = infer_scale(message, context)
    current_scale = state["project"]["scale"] if state else "MICRO"
    project_scale = max((current_scale, inferred_scale), key=lambda item: SCALE_ORDER[item])

    risk_flags = [flag for key, flag in RISK_CONTEXT_KEYS.items() if context.get(key) is True]
    if SCALE_ORDER[project_scale] > SCALE_ORDER[current_scale]:
        risk_flags.append("PROJECT_SCALE_UPGRADE")

    confirmation_keys = [key for key in HARD_CONFIRMATIONS if context.get(key) is True]
    if context.get("api_key_required") is True:
        confirmation_keys.append("external_account_required")
    awaiting_first_mvp = bool(state and not state["confirmation"]["mvp_confirmed"])
    proposal_action = mvp_response_kind(message, context) if awaiting_first_mvp else "NOT_APPLICABLE"
    if awaiting_first_mvp and proposal_action != "EXPLICIT_CONFIRMATION" and not read_only_query:
        confirmation_keys.insert(0, "first_mvp_scope")
    confirmation_keys = unique(confirmation_keys)

    explicit_within = context.get("within_execution_envelope")
    envelope_exists = bool(state and state["execution_envelope"].get("established_at"))
    outside = context.get("outside_confirmed_scope") is True or explicit_within is False
    within_envelope = bool(envelope_exists and not outside) if explicit_within is None else bool(explicit_within and not outside)
    if state is None and explicit_within is None:
        within_envelope = input_type == "PROJECT_IDEA"
    if read_only_query:
        within_envelope = True

    future_request = context.get("future_request") is True
    current_feedback = context.get("current_task_feedback") is True
    create_issue = future_request or (input_type in {"BUG", "FEATURE", "UX", "IMPROVEMENT", "TECH_DEBT"} and not current_feedback)
    if awaiting_first_mvp:
        create_issue = False
    if read_only_query:
        create_issue = False
    if current_feedback:
        disposition = "CURRENT_TASK"
    elif create_issue:
        disposition = "DEFER_TO_PHASE_3"
    else:
        disposition = "NONE"
    if awaiting_first_mvp:
        disposition = "NONE"
    if read_only_query:
        disposition = "NONE"

    attempts = context.get("failed_distinct_approaches", 0)
    if not isinstance(attempts, int) or attempts < 0:
        attempts = 0
    if attempts >= 2:
        risk_flags.append("REPEATED_FAILURE")
    gate: str | None = None
    if attempts >= 3:
        gate = "BLOCKER_GATE"
        confirmation_keys = unique([*confirmation_keys, "severe_blocker"])
        within_envelope = False
    elif confirmation_keys:
        gate = "CONFIRMATION_GATE"
    elif not within_envelope and not future_request and proposal_action != "EXPLICIT_CONFIRMATION" and not read_only_query:
        gate = "EXECUTION_ENVELOPE_GATE"

    legacy_unscoped_blocker = bool(state and "BLOCKER_GATE" in state.get("active_gates", []) and not state.get("current_task"))
    if input_type == "CONTINUE" and not read_only_query and (context.get("persistent_current_blocker") is True or legacy_unscoped_blocker):
        gate = "BLOCKER_GATE"
        confirmation_keys = unique([*confirmation_keys, "severe_blocker"])
        within_envelope = False

    if context.get("architecture_change") is True:
        change_size = "MAJOR"
    elif current_feedback:
        change_size = "QUICK"

    requires_confirmation = bool(confirmation_keys or gate in {"BLOCKER_GATE", "EXECUTION_ENVELOPE_GATE"})
    reasons = [HARD_CONFIRMATIONS[key] for key in confirmation_keys]
    confidence = 0.96 if any(context.get(key) is True for key in context) else 0.72
    reason_parts = [f"Classified as {input_type} and routed to {route}."]
    if scale_signals:
        reason_parts.append("Scale signals: " + ", ".join(scale_signals) + ".")
    if future_request:
        reason_parts.append("The request is explicitly deferred and must not interrupt the current task.")
    if gate:
        reason_parts.append(f"Automatic progress stops at {gate}.")

    if status_query:
        user_message = "我会只根据已确认范围、当前任务、正式问题记录、阻塞、后续项、非目标和已记录决策汇报状态。"
    elif dashboard_query:
        user_message = "我会读取当前项目的正式状态并打开只读项目看板。"
    elif gate == "BLOCKER_GATE":
        user_message = "这个问题仍然卡住，不能仅凭“继续”再次尝试。请决定是降低目标、暂时跳过，还是批准一次范围明确的尝试。"
    elif awaiting_first_mvp and proposal_action == "PROPOSAL_REVISION":
        user_message = "我会更新最新版方案；这不是确认，开发仍会等待你明确同意。"
    elif awaiting_first_mvp and proposal_action == "AWAITING_EXPLICIT_CONFIRMATION":
        user_message = "方案仍在等待确认。只有你明确同意最新版方案后，才会开始开发。"
    elif awaiting_first_mvp and proposal_action == "EXPLICIT_CONFIRMATION":
        user_message = "你已明确同意最新版方案，可以建立已确认范围后开始开发。"
    elif confirmation_keys:
        user_message = "这项变化会增加成本、风险或超出已确认范围，需要你先确认是否继续。"
    elif future_request:
        user_message = "已记下这个后续想法，当前工作继续按原目标推进。"
    elif not within_envelope:
        user_message = "这项工作不在刚才确认的范围内，请先决定是否扩大本次目标。"
    else:
        user_message = "这项工作仍在已确认范围内，可以继续推进。"

    return {
        "project_scale": project_scale,
        "input_type": input_type,
        "change_size": change_size,
        "route": route,
        "create_issue": create_issue,
        "issue_disposition": disposition,
        "mvp_response": proposal_action,
        "status_query": status_query,
        "dashboard_query": dashboard_query,
        "requires_confirmation": requires_confirmation,
        "confirmation_reasons": reasons,
        "risk_flags": unique(risk_flags),
        "within_execution_envelope": within_envelope,
        "gate": gate,
        "confidence": confidence,
        "reason": " ".join(reason_parts),
        "stop_loss": {"implementation": "PERSISTED", "failed_approaches": attempts, "source": "legacy_context_adapter"},
        "verification_required": input_type == "BUG",
        "user_message": user_message,
    }


def audit_reasoning(decision: dict[str, Any]) -> dict[str, str]:
    return {
        "change_size": f"Classified as {decision['change_size']} by task and risk rules.",
        "issue": f"Issue intent is {decision['create_issue']} with disposition {decision['issue_disposition']}.",
        "confirmation": "User confirmation is required." if decision["requires_confirmation"] else "No user value judgment is required.",
        "automation": "May continue inside the envelope." if decision["within_execution_envelope"] and not decision["requires_confirmation"] else "Automatic progress is paused or deferred.",
        "gate": decision["gate"] or "No gate triggered.",
    }


def initialize(root: Path, name: str, idea: str) -> dict[str, Any]:
    store = Store(root.resolve())
    if store.state_path.exists():
        raise SystemExit("Project state already exists; refusing to overwrite it.")
    scale, signals = infer_scale(idea, {"new_project": True})
    timestamp = now()
    state = {
        "schema_version": 1,
        "project": {"name": compact_text(name, 120), "idea": compact_text(idea, MAX_GOAL_LENGTH), "scale": scale, "scale_signals": signals},
        "phase": "DISCOVERY",
        "milestone": {"name": "MVP", "status": "PLANNED"},
        "confirmation": {"mvp_confirmed": False, "confirmed_at": None, "proposal_version": None, "scope_ref": "PRODUCT.md"},
        "execution_envelope": {"goal_ref": "PRODUCT.md", "allowed": [], "forbidden": [], "established_at": None},
        "active_gates": ["FIRST_MVP_CONFIRMATION"],
        "updated_at": timestamp,
    }
    store.save(state)
    store.save_proposal({
        "schema_version": 1,
        "version": 1,
        "status": "AWAITING_CONFIRMATION",
        "summary": compact_text(idea, MAX_SUMMARY_LENGTH),
        "items": [{"origin": "USER_REQUIREMENT", "lifecycle": "PROPOSED", "text": compact_text(idea, MAX_TASK_ITEM_LENGTH)}],
        "updated_at": timestamp,
        "confirmed_at": None,
    })
    store.save_issues({"schema_version": 1, "next_id": 1, "issues": []})
    store.save_attempts({"schema_version": 1, "next_id": 1, "attempts": [], "blockers": []})
    initialize_documents(root.resolve(), state)
    decision = make_decision(idea, {"new_project": True, "first_mvp_scope": True}, state)
    store.log({
        "event": "PROJECT_INITIALIZED",
        "user_input": idea,
        "context": {"new_project": True},
        "decision": decision,
        "execution_envelope": state["execution_envelope"],
        "reasoning": audit_reasoning(decision),
    })
    return {"state": state, "decision": decision}


def initialize_documents(root: Path, state: dict[str, Any] | None = None) -> list[str]:
    store = Store(root.resolve())
    state = state or store.load()
    values = {
        "idea": state["project"].get("idea", "To be confirmed with the user."),
        "goal": state["project"].get("idea", "To be confirmed with the user."),
    }
    created: list[str] = []
    for name in LONG_TERM_DOCUMENTS:
        path = root.resolve() / name
        if not path.exists():
            write_utf8_text(path, DOC_TEMPLATES[name].format(**values))
            created.append(name)
    return created


def replace_markdown_section(content: str, heading: str, body: str) -> str:
    marker = f"## {heading}"
    lines = content.splitlines()
    try:
        start = lines.index(marker)
    except ValueError:
        suffix = "" if content.endswith("\n") else "\n"
        return f"{content}{suffix}\n{marker}\n{body}\n"
    end = len(lines)
    for index in range(start + 1, len(lines)):
        if lines[index].startswith("## "):
            end = index
            break
    replacement = [marker, body, ""]
    return "\n".join([*lines[:start], *replacement, *lines[end:]]).rstrip() + "\n"


def markdown_section_items(content: str, heading: str) -> list[str]:
    marker = f"## {heading}"
    lines = content.splitlines()
    try:
        start = lines.index(marker) + 1
    except ValueError:
        return []
    result: list[str] = []
    placeholders = {
        "None.", "Confirmed product capabilities only.", "Explicit product exclusions only.",
        "Durable user-visible behavior only.", "Future outcomes only; do not maintain issue status here.",
    }
    for raw in lines[start:]:
        if raw.startswith("## "):
            break
        value = raw.strip()
        if not value or value.startswith("<!--") or value.startswith("#"):
            continue
        value = re.sub(r"^[-*]\s+", "", value).strip()
        if value and value not in placeholders:
            result.append(compact_text(value, MAX_TASK_ITEM_LENGTH))
    return unique(result)


def markdown_list(items: list[str]) -> str:
    return "\n".join(f"- {item}" for item in items) if items else "- None."


def render_current_task(task: dict[str, Any]) -> str:
    return (
        "# Current Task\n\n"
        f"## Owner\n{task['owner']}\n\n"
        f"## Status\n{task.get('status', 'Active')}\n\n"
        f"## Objective\n{task['objective']}\n\n"
        f"## Relevant Context\n{markdown_list(task['relevant_context'])}\n\n"
        f"## Allowed Changes\n{markdown_list(task['allowed_changes'])}\n\n"
        f"## Do Not Change\n{markdown_list(task['do_not_change'])}\n\n"
        f"## Acceptance Criteria\n{markdown_list(task['acceptance_criteria'])}\n\n"
        f"## Expected Output\n{markdown_list(task['expected_output'])}\n"
    )


def capture_file_baseline(root: Path, related_code: list[str]) -> dict[str, dict[str, int]]:
    baseline: dict[str, dict[str, int]] = {}
    for raw_path in compact_items(related_code):
        path = safe_relative_file(root.resolve(), raw_path)
        if path is None:
            continue
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8", errors="strict")
            lines = len(text.splitlines())
        except UnicodeDecodeError:
            lines = 0
        baseline[raw_path.replace("\\", "/")] = {"bytes": len(raw), "lines": lines}
    return baseline


def set_current_task(root: Path, owner: str, objective: str, relevant_context: list[str], allowed_changes: list[str], do_not_change: list[str], acceptance_criteria: list[str], expected_output: list[str], change_size: str, related_code: list[str], issue_id: str | None = None) -> dict[str, Any]:
    owner = owner.upper()
    change_size = change_size.upper()
    if owner not in ROLE_DOCUMENTS:
        raise SystemExit("--owner must be PM, DESIGNER, or ENGINEER.")
    if change_size not in {"QUICK", "STANDARD", "MAJOR"}:
        raise SystemExit("--change-size must be QUICK, STANDARD, or MAJOR.")
    if not allowed_changes or not acceptance_criteria:
        raise SystemExit("A current task requires at least one allowed change and acceptance criterion.")
    store = Store(root.resolve())
    state = store.load()
    if not state["confirmation"]["mvp_confirmed"]:
        raise SystemExit("The latest MVP proposal is not explicitly confirmed; refusing to start development.")
    created_at = now()
    task = {
        "owner": owner,
        "objective": compact_text(objective, MAX_SUMMARY_LENGTH),
        "relevant_context": compact_items(relevant_context),
        "allowed_changes": compact_items(allowed_changes),
        "do_not_change": compact_items(do_not_change),
        "acceptance_criteria": compact_items(acceptance_criteria),
        "expected_output": compact_items(expected_output),
        "change_size": change_size,
        "related_code": compact_items(related_code),
        "file_baseline": capture_file_baseline(root.resolve(), related_code),
        "status": "Active",
        "issue_id": issue_id,
        "task_id": f"TASK-{hashlib.sha256(f'{created_at}|{objective}'.encode('utf-8')).hexdigest()[:12]}",
        "created_at": created_at,
    }
    state["current_task"] = task
    if state["phase"] == "FEASIBILITY":
        state["phase"] = "DEVELOPMENT"
    store.save(state)
    current_task_path = store.vibe_dir / "CURRENT_TASK.md"
    write_utf8_text(current_task_path, render_current_task(task))
    store.log({"event": "CURRENT_TASK_SET", "user_input": objective, "context": {"owner": owner, "change_size": change_size}, "decision": {}, "execution_envelope": state["execution_envelope"], "reasoning": {"context": "Created a bounded current-task projection."}})
    return task


def initialization_readiness(root: Path) -> dict[str, Any]:
    """Verify the formal initialization contract before allowing it to close."""
    root = root.resolve()
    store = Store(root)
    state = store.load()
    task = state.get("current_task")
    objective = str((task or {}).get("objective", ""))
    is_initialization_task = contains_any(objective, ("项目初始化", "初始化", "initialization"))
    documents_exist = all((root / name).is_file() for name in LONG_TERM_DOCUMENTS)
    product = read_utf8_text(root / "PRODUCT.md", "PRODUCT.md") if (root / "PRODUCT.md").is_file() else ""
    roadmap = read_utf8_text(root / "ROADMAP.md", "ROADMAP.md") if (root / "ROADMAP.md").is_file() else ""
    confirmed_scope = markdown_section_items(product, "In Scope") if product else []
    roadmap_has_ordered_tasks = bool(re.search(r"(?m)^\s+\d+\.\s+\S", roadmap))
    no_source_required = bool(task and contains_any(" ".join(task.get("acceptance_criteria", [])), ("未创建应用源码", "不编写业务代码", "no application source")))
    unexpected_root_items: list[str] = []
    if no_source_required:
        allowed_names = {*LONG_TERM_DOCUMENTS, ".vibe"}
        unexpected_root_items = sorted(item.name for item in root.iterdir() if item.name not in allowed_names)
    checks = {
        "current_task_is_initialization": bool(task and is_initialization_task and task.get("status") in {"Active", "Verify"}),
        "mvp_scope_confirmed": state["confirmation"]["mvp_confirmed"] is True and bool(state["execution_envelope"].get("established_at")),
        "long_term_documents_exist": documents_exist,
        "confirmed_scope_written": bool(confirmed_scope),
        "roadmap_has_ordered_tasks": roadmap_has_ordered_tasks,
        "no_unexpected_source_created": not unexpected_root_items,
    }
    return {"ready": all(checks.values()), "checks": checks, "unexpected_root_items": unexpected_root_items}


def complete_initialization(
    root: Path,
    owner: str,
    objective: str,
    relevant_context: list[str],
    allowed_changes: list[str],
    do_not_change: list[str],
    acceptance_criteria: list[str],
    expected_output: list[str],
    change_size: str,
    related_code: list[str],
) -> dict[str, Any]:
    """Close a verified initialization task and atomically hand Current Task to the next formal task."""
    owner = owner.upper()
    change_size = change_size.upper()
    if owner not in ROLE_DOCUMENTS or change_size not in {"QUICK", "STANDARD", "MAJOR"}:
        raise SystemExit("The next task requires a valid owner and change size.")
    if not objective.strip() or not allowed_changes or not acceptance_criteria:
        raise SystemExit("The next task requires an objective, allowed changes, and acceptance criteria.")
    root = root.resolve()
    store = Store(root)
    readiness = initialization_readiness(root)
    if not readiness["ready"]:
        missing = [name for name, passed in readiness["checks"].items() if not passed]
        raise SystemExit("Initialization cannot be completed because formal checks are missing: " + ", ".join(missing))
    completed_task = dict(store.load()["current_task"])
    result = record_attempt(
        root,
        "初始化验收条件已经满足",
        "完成项目文档、已确认范围和有序任务拆分",
        "严格检查正式状态、长期文档、产品范围和路线图",
        "SUCCEEDED",
        "",
        {"formal_initialization_check": True, "runtime_check_passed": True},
        approach_key="formal-initialization-acceptance",
    )
    if not result.get("recorded") or result.get("verification", {}).get("status") != "PASSED":
        raise SystemExit("Initialization verification did not produce formal success evidence.")
    completed_task["status"] = "Done"
    store.log({
        "event": "INITIALIZATION_COMPLETED",
        "user_input": completed_task["objective"],
        "context": {"completed_task_id": completed_task["task_id"]},
        "decision": {"status": "Done", "next_objective": compact_text(objective, MAX_SUMMARY_LENGTH)},
        "execution_envelope": store.load()["execution_envelope"],
        "reasoning": {"verification": "All formal initialization acceptance checks passed before task handoff."},
    })
    next_task = set_current_task(
        root, owner, objective, relevant_context, allowed_changes, do_not_change,
        acceptance_criteria, expected_output, change_size, related_code,
    )
    return {"transitioned": True, "completed_task": completed_task, "next_task": next_task, "checks": readiness["checks"]}


def safe_relative_file(root: Path, raw_path: str) -> Path | None:
    candidate = (root / raw_path).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError:
        return None
    if not candidate.is_file() or candidate.stat().st_size > MAX_CONTEXT_FILE_BYTES:
        return None
    return candidate


def path_is_allowed(raw_path: str, allowed_changes: list[str]) -> bool:
    path = raw_path.replace("\\", "/")
    for raw_rule in allowed_changes:
        rule = raw_rule.replace("\\", "/").strip()
        if not ("/" in rule or "*" in rule or "." in Path(rule).name):
            continue
        if path == rule or fnmatch(path, rule) or (rule.endswith("/") and path.startswith(rule)):
            return True
    return False


def path_is_forbidden(raw_path: str, do_not_change: list[str]) -> bool:
    path = raw_path.replace("\\", "/")
    for raw_rule in do_not_change:
        rule = raw_rule.replace("\\", "/").strip()
        if not ("/" in rule or "*" in rule or "." in Path(rule).name):
            continue
        if path == rule or fnmatch(path, rule) or (rule.endswith("/") and path.startswith(rule)):
            return True
    return False


def route_context(root: Path, owner: str | None = None, include_attempts: bool = False) -> dict[str, Any]:
    root = root.resolve()
    store = Store(root)
    state = store.load()
    task = state.get("current_task")
    if not task:
        raise SystemExit("No current task. Run set-task before routing context.")
    owner = (owner or task["owner"]).upper()
    if owner != task["owner"] or owner not in ROLE_DOCUMENTS:
        raise SystemExit("Context owner must match the current task owner.")
    documents = list(ROLE_DOCUMENTS[owner])
    if owner == "ENGINEER" and task["change_size"] == "QUICK":
        documents = []
    files = [".vibe/CURRENT_TASK.md", *documents]
    if owner == "ENGINEER":
        for raw_path in task["related_code"]:
            if not path_is_allowed(raw_path, task["allowed_changes"]) or path_is_forbidden(raw_path, task["do_not_change"]):
                continue
            path = safe_relative_file(root, raw_path)
            if path:
                files.append(path.relative_to(root).as_posix())
    files = unique(files)
    contents: list[dict[str, str]] = []
    for raw_path in files:
        path = safe_relative_file(root, raw_path)
        if path:
            contents.append({"path": raw_path, "content": read_utf8_text(path, raw_path)})
    result = {"owner": owner, "change_size": task["change_size"], "files": files, "contents": contents}
    if include_attempts:
        result["attempt_history"] = attempt_history(root, task.get("issue_id"))
    return result


def documents_to_sync(changes: dict[str, Any]) -> list[str]:
    documents: list[str] = []
    for trigger, targets in SYNC_TRIGGERS.items():
        if changes.get(trigger) is True:
            documents.extend(targets)
    return unique(documents)


def normalize_issue_text(value: str) -> str:
    value = value.casefold()
    value = re.sub(r"[^\w\u4e00-\u9fff]+", "", value)
    for filler in ("请", "帮我", "一下", "这个", "问题", "希望", "以后", "现在别做", "麻烦"):
        value = value.replace(filler, "")
    return value


def issue_similarity(first: dict[str, Any], second_type: str, title: str, description: str) -> float:
    if first["type"] != second_type:
        return 0.0
    existing = normalize_issue_text(first["title"] + first.get("description", ""))
    candidate = normalize_issue_text(title + description)
    if not existing or not candidate:
        return 0.0
    return difflib.SequenceMatcher(None, existing, candidate).ratio()


def route_issue(issue_type: str, context: dict[str, Any]) -> str:
    if issue_type in {"BUG", "TECH_DEBT"}:
        return "ENGINEER"
    if issue_type == "UX":
        return "DESIGNER"
    if context.get("product_scope") is True or issue_type == "FEATURE":
        return "PM"
    return "ENGINEER"


def minimal_issue(issue: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(issue["id"]),
        "title": compact_text(str(issue["title"]), 200),
        "type": issue["type"],
        "status": issue["status"],
        "owner": issue["owner"],
        "severity": issue.get("severity", "MEDIUM"),
        "priority": issue.get("priority", "P2"),
        "size": issue.get("size", "STANDARD"),
        "description": compact_text(str(issue.get("description", "")), MAX_ISSUE_TEXT),
        "acceptance_criteria": compact_items([str(item) for item in issue.get("acceptance_criteria", [])])[:MAX_ISSUE_ITEMS],
        "source": compact_text(str(issue.get("source", "user")), 120),
        "occurrence": max(1, int(issue.get("occurrence", 1))),
        "related": unique([str(item) for item in issue.get("related", []) if str(item) != str(issue["id"])])[:MAX_ISSUE_ITEMS],
        "created_at": issue["created_at"],
        "updated_at": issue["updated_at"],
    }


def get_issue(data: dict[str, Any], issue_id: str) -> dict[str, Any]:
    for issue in data["issues"]:
        if issue["id"] == issue_id:
            return issue
    raise SystemExit(f"Issue {issue_id} was not found.")


def append_current_task_feedback(root: Path, feedback: str) -> dict[str, Any]:
    store = Store(root.resolve())
    state = store.load()
    task = state.get("current_task")
    if not task:
        raise SystemExit("No current task exists for this feedback.")
    item = compact_text(feedback, MAX_TASK_ITEM_LENGTH)
    task["relevant_context"] = unique([*task.get("relevant_context", []), item])[:MAX_TASK_ITEMS]
    state["current_task"] = task
    store.save(state)
    write_utf8_text(store.vibe_dir / "CURRENT_TASK.md", render_current_task(task))
    store.log({"event": "CURRENT_TASK_FEEDBACK", "user_input": feedback, "context": {}, "decision": {"create_issue": False}, "execution_envelope": state["execution_envelope"], "reasoning": {"issue": "Resolved inside the current task."}})
    return {"disposition": "CURRENT_TASK", "created": False, "task": task}


def override_current_task(root: Path, owner: str, objective: str, relevant_context: list[str], allowed_changes: list[str], do_not_change: list[str], acceptance_criteria: list[str], expected_output: list[str], change_size: str, related_code: list[str], reason: str) -> dict[str, Any]:
    if not reason.strip():
        raise SystemExit("Priority override requires a user-visible reason.")
    store = Store(root.resolve())
    state = store.load()
    previous = state.get("current_task")
    deferred = None
    if previous and previous.get("status") not in {"Done", "Skipped"}:
        if previous.get("issue_id"):
            issues = store.load_issues()
            issue = get_issue(issues, previous["issue_id"])
            issue["status"] = "Ready"
            issue["updated_at"] = now()
            store.save_issues(issues)
            deferred = {"issue": minimal_issue(issue)}
        else:
            previous_type = "FEATURE" if previous["owner"] == "PM" else ("UX" if previous["owner"] == "DESIGNER" else "IMPROVEMENT")
            deferred = create_issue(root, f"恢复：{previous['objective']}", previous_type, f"临时优先级调整前的任务。{reason}", previous["acceptance_criteria"], "priority_override", {"size": previous["change_size"]})
    task = set_current_task(root, owner, objective, relevant_context, allowed_changes, do_not_change, acceptance_criteria, expected_output, change_size, related_code)
    store.log({"event": "TASK_PRIORITY_OVERRIDDEN", "user_input": reason, "context": {}, "decision": {"deferred_issue": deferred["issue"]["id"] if deferred else None}, "execution_envelope": store.load()["execution_envelope"], "reasoning": {"priority": "User priority was honored without losing unfinished work."}})
    return {"task": task, "deferred_issue": deferred["issue"] if deferred else None}


def create_issue(root: Path, title: str, issue_type: str, description: str, acceptance_criteria: list[str], source: str, context: dict[str, Any]) -> dict[str, Any]:
    issue_type = issue_type.upper()
    if issue_type not in ISSUE_TYPES:
        raise SystemExit("Issue type must be BUG, FEATURE, UX, IMPROVEMENT, or TECH_DEBT.")
    severity = str(context.get("severity", "MEDIUM")).upper()
    priority = str(context.get("priority", "P2")).upper()
    size = str(context.get("size", "STANDARD")).upper()
    if severity not in ISSUE_SEVERITIES or priority not in ISSUE_PRIORITIES or size not in ISSUE_SIZES:
        raise SystemExit("Issue severity, priority, or size is invalid.")
    store = Store(root.resolve())
    data = store.load_issues()
    active = [issue for issue in data["issues"] if issue["status"] != "Archived"]
    ranked = sorted(((issue_similarity(issue, issue_type, title, description), issue) for issue in active), key=lambda item: item[0], reverse=True)
    best_score, best = ranked[0] if ranked else (0.0, None)
    timestamp = now()
    # Phase 3 uses deliberately conservative fixed thresholds. This is lexical
    # similarity, not semantic identity; uncertain reports remain independent.
    if best is not None and best_score >= 0.86:
        best["occurrence"] = int(best.get("occurrence", 1)) + 1
        if best["status"] == "Done":
            best["status"] = "Ready"
        best["updated_at"] = timestamp
        store.save_issues(data)
        store.log({"event": "ISSUE_MERGED", "user_input": title, "context": {"issue_id": best["id"]}, "decision": {"disposition": "MERGED", "occurrence": best["occurrence"]}, "execution_envelope": {}, "reasoning": {"issue": "High-confidence duplicate merged."}})
        return {"disposition": "MERGED", "issue": minimal_issue(best), "similarity": round(best_score, 3)}

    issue_id = f"ISSUE-{data['next_id']:04d}"
    issue = {
        "id": issue_id,
        "title": title,
        "type": issue_type,
        "status": "Inbox",
        "owner": route_issue(issue_type, context),
        "severity": severity,
        "priority": priority,
        "size": size,
        "description": description,
        "acceptance_criteria": acceptance_criteria,
        "source": source,
        "occurrence": 1,
        "related": [],
        "created_at": timestamp,
        "updated_at": timestamp,
    }
    disposition = "CREATED"
    if best is not None and best_score >= 0.58:
        issue["related"].append(best["id"])
        best["related"] = unique([*best.get("related", []), issue_id])
        best["updated_at"] = timestamp
        disposition = "RELATED"
    data["next_id"] += 1
    data["issues"].append(issue)
    store.save_issues(data)
    store.log({"event": "ISSUE_CREATED", "user_input": title, "context": {"issue_id": issue_id}, "decision": {"disposition": disposition, "owner": issue["owner"]}, "execution_envelope": {}, "reasoning": {"issue": "Created independently or related conservatively."}})
    return {"disposition": disposition, "issue": minimal_issue(issue), "similarity": round(best_score, 3)}


def intake_issue(root: Path, message: str, context: dict[str, Any]) -> dict[str, Any]:
    decision = make_decision(message, context, Store(root.resolve()).load())
    if decision["issue_disposition"] == "CURRENT_TASK":
        return append_current_task_feedback(root, message)
    if not decision["create_issue"]:
        return {"disposition": "NO_ISSUE", "created": False, "decision": decision}
    issue_type = decision["input_type"] if decision["input_type"] in ISSUE_TYPES else "IMPROVEMENT"
    source = context.get("source") or ("USER_LATER_REQUEST" if context.get("future_request") is True else "user")
    result = create_issue(root, message, issue_type, context.get("description", message), context.get("acceptance_criteria", []), source, context)
    result["decision"] = decision
    return result


def update_issue(root: Path, issue_id: str, status: str | None = None, title: str | None = None, description: str | None = None) -> dict[str, Any]:
    store = Store(root.resolve())
    data = store.load_issues()
    issue = get_issue(data, issue_id)
    if status is not None:
        if status not in ISSUE_STATUSES:
            raise SystemExit("Invalid issue status.")
        if status != issue["status"] and status not in ISSUE_TRANSITIONS[issue["status"]]:
            raise SystemExit(f"Cannot move issue from {issue['status']} to {status}.")
        issue["status"] = status
    if title is not None:
        issue["title"] = title
    if description is not None:
        issue["description"] = description
    issue["updated_at"] = now()
    store.save_issues(data)
    store.log({"event": "ISSUE_UPDATED", "user_input": issue_id, "context": {}, "decision": {"status": issue["status"]}, "execution_envelope": {}, "reasoning": {"issue": "Issue content or lifecycle updated."}})
    return minimal_issue(issue)


def reopen_issue(root: Path, issue_id: str) -> dict[str, Any]:
    store = Store(root.resolve())
    data = store.load_issues()
    issue = get_issue(data, issue_id)
    if issue["status"] not in {"Done", "Archived"}:
        raise SystemExit("Only Done or Archived issues can be reopened.")
    issue["status"] = "Ready" if issue["status"] == "Done" else "Inbox"
    issue["updated_at"] = now()
    store.save_issues(data)
    store.log({"event": "ISSUE_REOPENED", "user_input": issue_id, "context": {}, "decision": {"status": issue["status"]}, "execution_envelope": {}, "reasoning": {"issue": "Closed issue returned to active intake."}})
    return minimal_issue(issue)


def list_issues(root: Path, include_archived: bool = False) -> list[dict[str, Any]]:
    issues = Store(root.resolve()).load_issues()["issues"]
    return [minimal_issue(issue) for issue in issues if include_archived or issue["status"] != "Archived"]


def issue_board(root: Path) -> dict[str, Any]:
    store = Store(root.resolve())
    state = store.load()
    issues = list_issues(root, include_archived=True)
    status_counts = {status: sum(issue["status"] == status for issue in issues) for status in ISSUE_STATUSES}
    columns = {column: [issue for issue in issues if issue["status"] in statuses] for column, statuses in BOARD_COLUMNS.items()}
    return {"phase": state["phase"], "counts": status_counts, "columns": columns, "archived": status_counts["Archived"]}


def verify_issue(root: Path, issue_id: str, verifier: str, passed: bool, evidence: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
    verifier = verifier.upper()
    if verifier not in VERIFY_ROLES:
        raise SystemExit("Issue verification must be performed through PM or DESIGNER acceptance, not by the implementing Engineer.")
    if not evidence.strip():
        raise SystemExit("Verification evidence is required.")
    store = Store(root.resolve())
    data = store.load_issues()
    issue = get_issue(data, issue_id)
    if issue["status"] != "Verify":
        raise SystemExit("Only an issue in Verify can be accepted or rejected.")
    if issue["type"] == "UX" and verifier != "DESIGNER":
        raise SystemExit("UX verification must be performed through the Designer lens.")
    if issue["type"] != "UX" and verifier != "PM":
        raise SystemExit("Non-UX acceptance must be performed through the PM lens using user-visible evidence.")
    context = context or {}
    state = store.load()
    current_task = state.get("current_task") if (state.get("current_task") or {}).get("issue_id") == issue_id else None
    current_evidence = verification_evidence(current_task, issue, context)
    recorded_evidence = stored_success_has_required_evidence(store, f"ISSUE:{issue_id}")
    if passed and not (current_evidence["passed"] or recorded_evidence):
        raise SystemExit("The issue must remain in Verify until its required real verification evidence is recorded.")
    issue["status"] = "Done" if passed else "In Progress"
    issue["updated_at"] = now()
    store.save_issues(data)
    if state.get("current_task") and state["current_task"].get("issue_id") == issue_id:
        state["current_task"]["status"] = "Done" if passed else "Active"
        store.save(state)
        write_utf8_text(store.vibe_dir / "CURRENT_TASK.md", render_current_task(state["current_task"]))
    store.log({"event": "ISSUE_VERIFIED", "user_input": evidence, "context": {"issue_id": issue_id, "verifier": verifier}, "decision": {"passed": passed, "status": issue["status"]}, "execution_envelope": state["execution_envelope"], "reasoning": {"verification": "Independent acceptance applied after implementation."}})
    return minimal_issue(issue)


def handoff_issue(root: Path, issue_id: str, owner: str, reason: str) -> dict[str, Any]:
    owner = owner.upper()
    if owner not in ISSUE_OWNERS:
        raise SystemExit("Issue owner must be PM, DESIGNER, or ENGINEER.")
    if not reason.strip():
        raise SystemExit("Issue handoff requires a reason.")
    store = Store(root.resolve())
    data = store.load_issues()
    issue = get_issue(data, issue_id)
    if issue["status"] not in {"In Progress", "Verify", "Ready"}:
        raise SystemExit("Only active or verification work can be handed off.")
    issue["owner"] = owner
    issue["status"] = "Ready"
    issue["updated_at"] = now()
    store.save_issues(data)
    state = store.load()
    if state.get("current_task") and state["current_task"].get("issue_id") == issue_id:
        state["current_task"]["status"] = "Done"
        store.save(state)
        write_utf8_text(store.vibe_dir / "CURRENT_TASK.md", render_current_task(state["current_task"]))
    store.log({"event": "ISSUE_HANDED_OFF", "user_input": reason, "context": {"issue_id": issue_id}, "decision": {"owner": owner, "status": "Ready"}, "execution_envelope": {}, "reasoning": {"route": "Professional responsibility changed without duplicating the Issue."}})
    return minimal_issue(issue)


def milestone_check(root: Path) -> dict[str, Any]:
    store = Store(root.resolve())
    state = store.load()
    issues = list_issues(root)
    all_active_blockers = [item for item in store.load_attempts()["blockers"] if item["status"] == "ACTIVE"]
    current_issue_id = state.get("current_task", {}).get("issue_id") if state.get("current_task") else None
    current_target = None
    if state.get("current_task"):
        current_target = f"ISSUE:{current_issue_id}" if current_issue_id else f"TASK:{state['current_task']['task_id']}"
    active_blockers = all_active_blockers if state["milestone"]["status"] == "BLOCKED" else [item for item in all_active_blockers if item["target"] == current_target]
    blocking_issues = [item["id"] for item in issues if item["status"] == "Blocked" and item["id"] == current_issue_id]
    nonblocking_blocked = [item["id"] for item in issues if item["status"] == "Blocked" and item["id"] != current_issue_id]
    verify_issues = [item["id"] for item in issues if item["status"] == "Verify"]
    current_task_done = not state.get("current_task") or state["current_task"]["status"] in {"Done", "Skipped"}
    ready = current_task_done and not active_blockers and not blocking_issues and not verify_issues
    return {
        "ready": ready,
        "current_task_done": current_task_done,
        "active_blockers": [item["id"] for item in active_blockers],
        "blocked_issues": blocking_issues,
        "nonblocking_blocked_issues": nonblocking_blocked,
        "awaiting_verification": verify_issues,
        "open_later_issues": [item["id"] for item in issues if item["status"] in {"Inbox", "Ready"}],
        "requires_user_confirmation": ready,
        "user_message": "当前阶段的必要工作已完成，可以由你决定是否进入下一阶段。" if ready else "还有阻塞、待验收或未结束的当前任务，暂时不能进入下一阶段。",
    }


def advance_milestone(root: Path, next_name: str, confirmed: bool) -> dict[str, Any]:
    if not confirmed:
        raise SystemExit("Crossing a milestone requires explicit user confirmation.")
    check = milestone_check(root)
    if not check["ready"]:
        raise SystemExit("Milestone completion checks have not passed.")
    store = Store(root.resolve())
    state = store.load()
    state["milestone"] = {"name": compact_text(next_name, 120), "status": "ACTIVE"}
    state.pop("current_task", None)
    state["active_gates"] = [gate for gate in state["active_gates"] if gate != "MILESTONE_GATE"]
    store.save(state)
    current_task_path = store.vibe_dir / "CURRENT_TASK.md"
    if current_task_path.exists():
        current_task_path.unlink()
    store.log({"event": "MILESTONE_ADVANCED", "user_input": next_name, "context": {}, "decision": {"confirmed": True}, "execution_envelope": state["execution_envelope"], "reasoning": {"milestone": "Completion checks passed and the user confirmed the transition."}})
    return state["milestone"]


def release_check(root: Path, context: dict[str, Any] | None = None) -> dict[str, Any]:
    context = context or {}
    check = milestone_check(root)
    store = Store(root.resolve())
    issues = list_issues(root)
    all_active_blockers = [item["id"] for item in store.load_attempts()["blockers"] if item["status"] == "ACTIVE"]
    unresolved_high = [item["id"] for item in issues if item["severity"] in {"HIGH", "CRITICAL"} and item["status"] not in {"Done", "Archived"}]
    user_flow_verified = context.get("user_flow_executed") is True and context.get("user_flow_passed") is True
    ready = check["ready"] and not unresolved_high and not all_active_blockers and user_flow_verified
    if ready:
        user_message = "发布前真实用户流程已通过，需要你确认是否发布。"
    elif not user_flow_verified:
        user_message = "代码已经准备好，但尚未实际走完发布前用户流程。"
    else:
        user_message = "发布前仍有高风险问题、阻塞或待验收内容。"
    return {**check, "ready": ready, "user_flow_verified": user_flow_verified, "all_active_blockers": all_active_blockers, "unresolved_high_risk": unresolved_high, "requires_user_confirmation": ready, "user_message": user_message}


def confirm_release(root: Path, confirmed: bool, context: dict[str, Any] | None = None) -> dict[str, Any]:
    if not confirmed:
        raise SystemExit("Release requires explicit user confirmation.")
    check = release_check(root, context)
    if not check["ready"]:
        raise SystemExit("Release checks have not passed.")
    store = Store(root.resolve())
    state = store.load()
    state["phase"] = "RELEASED"
    state["milestone"]["status"] = "DONE"
    store.save(state)
    store.log({"event": "RELEASE_CONFIRMED", "user_input": "release", "context": {}, "decision": {"confirmed": True}, "execution_envelope": state["execution_envelope"], "reasoning": {"release": "Release checks passed and the user confirmed release."}})
    return {"phase": state["phase"], "milestone": state["milestone"]}


def start_issue(root: Path, issue_id: str, allowed_changes: list[str], do_not_change: list[str], related_code: list[str]) -> dict[str, Any]:
    store = Store(root.resolve())
    data = store.load_issues()
    issue = get_issue(data, issue_id)
    if issue["status"] in {"Done", "Archived"}:
        raise SystemExit("Reopen the issue before starting it.")
    update_issue(root, issue_id, status="In Progress")
    set_current_task(root, issue["owner"], issue["title"], [f"Issue {issue_id}: {issue['description']}"], allowed_changes, do_not_change, issue.get("acceptance_criteria") or ["The reported issue is resolved and verified."], ["Implementation", "Verification result"], "STANDARD", related_code, issue_id=issue_id)
    pack = route_context(root, issue["owner"])
    return {"issue": minimal_issue(get_issue(Store(root.resolve()).load_issues(), issue_id)), "context_pack": pack}


def target_for_state(state: dict[str, Any], issue_id: str | None = None) -> tuple[str, str | None]:
    task = state.get("current_task")
    if issue_id:
        if task and task.get("issue_id") and task.get("issue_id") != issue_id:
            raise SystemExit("Attempt issue does not match the current task issue.")
        return f"ISSUE:{issue_id}", issue_id
    if not task:
        raise SystemExit("No current task exists for attempt tracking.")
    linked_issue = task.get("issue_id")
    return (f"ISSUE:{linked_issue}" if linked_issue else f"TASK:{task['task_id']}"), linked_issue


def normalize_approach(value: str) -> str:
    value = value.casefold()
    value = re.sub(r"[^\w\u4e00-\u9fff]+", " ", value)
    stopwords = {"尝试", "方案", "修改", "改成", "一下", "重新", "通过", "使用", "the", "a", "an", "try", "attempt", "use", "using"}
    return " ".join(token for token in value.split() if token not in stopwords)


def approach_identity(data: dict[str, Any], target: str, cycle: int, hypothesis: str, change: str, approach_key: str | None) -> tuple[str, bool]:
    normalized = normalize_approach(approach_key or f"{hypothesis} {change}")
    if not normalized:
        raise SystemExit("Attempt approach cannot be empty.")
    for attempt in data["attempts"]:
        if attempt["target"] != target or attempt.get("cycle", 1) != cycle:
            continue
        score = difflib.SequenceMatcher(None, attempt["approach_normalized"], normalized).ratio()
        if attempt["approach_normalized"] == normalized or score >= 0.84:
            return attempt["approach_id"], False
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]
    return f"APPROACH-{digest}", True


def current_attempt_cycle(data: dict[str, Any], target: str) -> int:
    cycles = [int(item.get("cycle", 1)) for item in data["attempts"] if item["target"] == target]
    blockers = [item for item in data["blockers"] if item["target"] == target]
    blocker_cycles = [int(item.get("cycle", 1)) for item in blockers]
    current = max([1, *cycles, *blocker_cycles])
    latest = blockers[-1] if blockers else None
    if latest and latest["status"] == "RESOLVED" and latest.get("resolution") in {"DOWNGRADE", "RETRY"} and max([0, *cycles]) <= int(latest["cycle"]):
        return int(latest["cycle"]) + 1
    return current


def minimal_attempt(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(item["id"]),
        "target": str(item["target"]),
        "cycle": max(1, int(item.get("cycle", 1))),
        "approach_id": str(item["approach_id"]),
        "approach_normalized": compact_text(str(item["approach_normalized"]), 500),
        "distinct": bool(item["distinct"]),
        "hypothesis": compact_text(str(item["hypothesis"]), MAX_ATTEMPT_TEXT),
        "change": compact_text(str(item["change"]), MAX_ATTEMPT_TEXT),
        "verification": compact_text(str(item["verification"]), MAX_ATTEMPT_TEXT),
        "verification_profile": str(item.get("verification_profile", "LEGACY")),
        "verification_evidence": {
            str(key): value
            for key, value in item.get("verification_evidence", {}).items()
            if key in VERIFICATION_EVIDENCE_KEYS and isinstance(value, (bool, str))
        },
        "outcome": item["outcome"],
        "failure_reason": compact_text(str(item.get("failure_reason", "")), MAX_ATTEMPT_TEXT),
        "risk_flags": unique([str(flag) for flag in item.get("risk_flags", [])]),
        "created_at": item["created_at"],
    }


def minimal_blocker(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(item["id"]),
        "target": str(item["target"]),
        "cycle": max(1, int(item.get("cycle", 1))),
        "status": item["status"],
        "reason_flags": unique([str(flag) for flag in item.get("reason_flags", [])]),
        "summary": compact_text(str(item["summary"]), MAX_ATTEMPT_TEXT),
        "recommendation": compact_text(str(item["recommendation"]), MAX_ATTEMPT_TEXT),
        "resolution": item.get("resolution"),
        "created_at": item["created_at"],
        "resolved_at": item.get("resolved_at"),
    }


def task_is_visual(task: dict[str, Any] | None, issue: dict[str, Any] | None = None) -> bool:
    if issue and issue.get("type") == "UX":
        return True
    if not task:
        return False
    if task.get("owner") == "DESIGNER":
        return True
    paths = [*task.get("related_code", []), *task.get("allowed_changes", [])]
    if any(Path(str(path)).suffix.casefold() in VISUAL_SUFFIXES for path in paths):
        return True
    return contains_any(str(task.get("objective", "")), ("html", "css", "布局", "视觉", "样式", "界面", "ui", "ux"))


def visual_acceptance_passed(context: dict[str, Any], require_designer: bool = False) -> bool:
    if context.get("browser_available") is not True:
        return False
    if context.get("browser_opened") is not True or context.get("visual_verified") is not True:
        return False
    verifier = str(context.get("visual_verifier", "")).upper()
    return verifier == "DESIGNER" if require_designer else verifier in {"DESIGNER", "PM"}


def stored_success_has_required_evidence(store: Store, target: str) -> bool:
    for item in reversed(store.load_attempts()["attempts"]):
        if item.get("target") != target or item.get("outcome") != "SUCCEEDED":
            continue
        profile = item.get("verification_profile")
        evidence = item.get("verification_evidence", {})
        if profile == "CONTENT" and (evidence.get("source_check_passed") is True or evidence.get("automated_tests_passed") is True or evidence.get("runtime_check_passed") is True):
            return True
        if profile == "LOGIC" and (evidence.get("automated_tests_passed") is True or evidence.get("runtime_check_passed") is True):
            return True
        if profile == "VISUAL" and evidence.get("browser_available") is True and evidence.get("browser_opened") is True and evidence.get("visual_verified") is True and str(evidence.get("visual_verifier", "")).upper() in {"DESIGNER", "PM"}:
            return True
        if profile == "INTERACTION" and evidence.get("interaction_executed") is True and evidence.get("interaction_passed") is True and (evidence.get("browser_available") is not True or evidence.get("browser_opened") is True):
            return True
        if profile == "PERSISTENCE" and all(evidence.get(key) is True for key in ("persistence_write_verified", "persistence_reload_performed", "persistence_read_verified")):
            return True
        if profile == "DEMO_RELEASE" and evidence.get("user_flow_executed") is True and evidence.get("user_flow_passed") is True:
            return True
    return False


def verification_profile(task: dict[str, Any] | None, issue: dict[str, Any] | None, context: dict[str, Any]) -> str:
    task = task or {}
    if context.get("formal_initialization_check") is True:
        return "LOGIC"
    task_text = " ".join([
        str(task.get("objective", "")),
        *[str(item) for item in task.get("acceptance_criteria", [])],
        *[str(item) for item in task.get("relevant_context", [])],
        str((issue or {}).get("title", "")),
        str((issue or {}).get("description", "")),
        *[str(item) for item in (issue or {}).get("acceptance_criteria", [])],
    ])
    paths = [*task.get("related_code", []), *task.get("allowed_changes", [])]
    if context.get("demo_check") is True or context.get("release_check") is True or contains_any(task_text, ("demo check", "release check", "演示检查", "发布前检查", "demo 验收", "发布验收")):
        return "DEMO_RELEASE"
    if context.get("persistence_change") is True or contains_any(task_text, ("localstorage", "持久化", "刷新后", "重新打开后", "重开后", "写入后读取")):
        return "PERSISTENCE"
    if context.get("interaction_change") is True or contains_any(task_text, ("交互", "点击后", "提交后", "拖拽", "关键操作", "操作流程")):
        return "INTERACTION"
    if contains_any(task_text, ("文案", "一句说明", "按钮文字", "按钮文案", "copy change", "text change")):
        return "CONTENT"
    if task_is_visual(task, issue):
        return "VISUAL"
    return "LOGIC"


def verification_evidence(task: dict[str, Any] | None, issue: dict[str, Any] | None, context: dict[str, Any]) -> dict[str, Any]:
    profile = verification_profile(task, issue, context)
    evidence = {key: context[key] for key in VERIFICATION_EVIDENCE_KEYS if key in context and isinstance(context[key], (bool, str))}
    missing: list[str] = []
    if profile == "CONTENT":
        passed = context.get("source_check_passed") is True or context.get("automated_tests_passed") is True or context.get("runtime_check_passed") is True
        if not passed:
            missing.append("source_check_or_test")
    elif profile == "LOGIC":
        passed = context.get("automated_tests_passed") is True or context.get("runtime_check_passed") is True
        if not passed:
            missing.append("automated_test_or_real_run")
    elif profile == "VISUAL":
        require_designer = bool(issue and issue.get("type") == "UX") or bool(task and task.get("owner") == "DESIGNER")
        passed = visual_acceptance_passed(context, require_designer=require_designer)
        if not passed:
            missing.extend(["browser_opened", "visual_check"])
    elif profile == "INTERACTION":
        web_task = any(Path(str(path)).suffix.casefold() in WEB_SUFFIXES for path in [*(task or {}).get("related_code", []), *(task or {}).get("allowed_changes", [])])
        passed = context.get("interaction_executed") is True and context.get("interaction_passed") is True
        if web_task:
            passed = passed and context.get("browser_available") is True and context.get("browser_opened") is True
        if not passed:
            missing.append("actual_key_interaction")
            if web_task:
                missing.append("browser_opened")
    elif profile == "PERSISTENCE":
        passed = all(context.get(key) is True for key in ("persistence_write_verified", "persistence_reload_performed", "persistence_read_verified"))
        if not passed:
            missing.extend([key for key in ("persistence_write_verified", "persistence_reload_performed", "persistence_read_verified") if context.get(key) is not True])
    else:
        passed = context.get("user_flow_executed") is True and context.get("user_flow_passed") is True
        if not passed:
            missing.append("real_user_flow")
    return {"profile": profile, "passed": passed, "missing": unique(missing), "evidence": evidence}


def verification_pending_message(profile: str) -> str:
    if profile in {"VISUAL", "INTERACTION"}:
        return "代码修改已完成，但尚未完成真实视觉/交互验收。"
    if profile == "PERSISTENCE":
        return "代码修改已完成，但尚未完成写入、刷新或重新打开、再读取的真实验证。"
    if profile == "DEMO_RELEASE":
        return "代码修改已完成，但尚未实际走完 Demo 或发布前用户流程。"
    if profile == "CONTENT":
        return "修改已完成，但尚未核对实际文案结果。"
    return "代码修改已完成，但尚未取得自动测试或真实运行结果。"


def file_integrity_flags(root: Path, task: dict[str, Any] | None) -> list[str]:
    if not task or task.get("change_size") != "QUICK":
        return []
    flags: list[str] = []
    for raw_path, before in task.get("file_baseline", {}).items():
        candidate = (root.resolve() / raw_path).resolve()
        try:
            candidate.relative_to(root.resolve())
        except ValueError:
            flags.append("FILE_INTEGRITY_RISK")
            continue
        if not candidate.is_file():
            flags.append("FILE_INTEGRITY_RISK")
            continue
        after_raw = candidate.read_bytes()
        before_bytes = int(before.get("bytes", 0))
        after_bytes = len(after_raw)
        if before_bytes >= 400 and before_bytes - after_bytes >= 300 and after_bytes < before_bytes * 0.5:
            flags.append("FILE_INTEGRITY_RISK")
        before_lines = int(before.get("lines", 0))
        try:
            after_lines = len(after_raw.decode("utf-8", errors="strict").splitlines())
        except UnicodeDecodeError:
            flags.append("FILE_INTEGRITY_RISK")
            continue
        if before_lines >= 20 and before_lines - after_lines >= 15 and after_lines < before_lines * 0.5:
            flags.append("FILE_INTEGRITY_RISK")
    return unique(flags)


def detect_blocker_flags(context: dict[str, Any], evidence: str = "", task: dict[str, Any] | None = None, root: Path | None = None) -> list[str]:
    flags = [flag for key, flag in BLOCKER_FLAGS.items() if context.get(key) is True]
    if context.get("within_execution_envelope") is False:
        flags.append("OUTSIDE_EXECUTION_ENVELOPE")
    lowered = evidence.casefold()
    text_rules = {
        "EXTERNAL_PLATFORM_LIMIT": ("平台限制", "平台不允许", "platform limit", "not supported by the platform"),
        "EXTERNAL_API_LIMIT": ("api 配额", "api 限流", "速率限制", "rate limit", "quota exceeded", "api limit"),
        "HIGH_RISK_DEPENDENCY": ("新增高风险依赖", "不可信依赖", "untrusted dependency", "high-risk dependency"),
        "BUG_FIX_SCOPE_EXPLOSION": ("需要大范围重构", "必须重写整个", "large refactor", "rewrite the whole"),
        "SCOPE_EXPLOSION": ("范围持续扩大", "越改越多", "scope keeps growing", "scope explosion"),
        "REGRESSION_INCREASE": ("新增回归", "更多功能坏了", "new regression", "more tests regressed"),
        "OUTSIDE_EXECUTION_ENVELOPE": ("超出已确认范围", "不在允许修改范围", "outside the confirmed scope", "outside allowed changes"),
    }
    for flag, phrases in text_rules.items():
        if any(phrase in lowered for phrase in phrases):
            flags.append(flag)
    regression_count = context.get("new_regression_count", 0)
    if isinstance(regression_count, int) and regression_count > 0:
        flags.append("REGRESSION_INCREASE")
    changed_files = context.get("changed_files", [])
    if task and isinstance(changed_files, list):
        for raw_path in changed_files:
            if not path_is_allowed(str(raw_path), task.get("allowed_changes", [])) or path_is_forbidden(str(raw_path), task.get("do_not_change", [])):
                flags.append("OUTSIDE_EXECUTION_ENVELOPE")
        if task.get("change_size") == "QUICK" and len(unique([str(item) for item in changed_files])) > 3:
            flags.append("BUG_FIX_SCOPE_EXPLOSION")
    if root is not None:
        flags.extend(file_integrity_flags(root, task))
    return unique(flags)


def active_blocker(data: dict[str, Any], target: str) -> dict[str, Any] | None:
    return next((item for item in reversed(data["blockers"]) if item["target"] == target and item["status"] == "ACTIVE"), None)


def distinct_failed_count(data: dict[str, Any], target: str, cycle: int) -> int:
    return len({item["approach_id"] for item in data["attempts"] if item["target"] == target and item.get("cycle", 1) == cycle and item["outcome"] == "FAILED"})


def set_blocked_state(root: Path, target: str, issue_id: str | None, milestone_blocking: bool = False) -> None:
    store = Store(root.resolve())
    state = store.load()
    if state.get("current_task"):
        state["current_task"]["status"] = "Blocked"
    if milestone_blocking:
        state["milestone"]["status"] = "BLOCKED"
    if "BLOCKER_GATE" not in state["active_gates"]:
        state["active_gates"].append("BLOCKER_GATE")
    store.save(state)
    if state.get("current_task"):
        write_utf8_text(store.vibe_dir / "CURRENT_TASK.md", render_current_task(state["current_task"]))
    if issue_id:
        data = store.load_issues()
        issue = get_issue(data, issue_id)
        if issue["status"] not in {"Done", "Archived", "Blocked"}:
            if "Blocked" not in ISSUE_TRANSITIONS[issue["status"]]:
                issue["status"] = "In Progress"
            issue["status"] = "Blocked"
            issue["updated_at"] = now()
            store.save_issues(data)


def blocker_user_view(data: dict[str, Any], blocker: dict[str, Any]) -> dict[str, Any]:
    attempts = [item for item in data["attempts"] if item["target"] == blocker["target"] and item.get("cycle", 1) == blocker["cycle"]]
    tried = unique([compact_text(item["hypothesis"], 180) for item in attempts if item["distinct"]])
    return {
        "current_blocker": blocker["summary"],
        "tried": tried,
        "why_costly": "继续投入很可能重复消耗时间，并扩大改动范围或带来新的问题。",
        "recommendation": blocker["recommendation"],
        "choices": {
            "A": "降低目标，先完成一个更稳妥的版本",
            "B": "暂时跳过，保留记录以后处理",
            "C": "批准一次边界明确的新方案",
        },
    }


def create_blocker(root: Path, data: dict[str, Any], target: str, cycle: int, flags: list[str], issue_id: str | None, summary: str | None, recommendation: str | None, milestone_blocking: bool = False) -> dict[str, Any]:
    existing = active_blocker(data, target)
    if existing:
        return existing
    blocker = {
        "id": f"BLOCKER-{len(data['blockers']) + 1:04d}",
        "target": target,
        "cycle": cycle,
        "status": "ACTIVE",
        "reason_flags": unique(flags),
        "summary": summary or "当前方案已经多次失败，或继续修改会明显扩大风险。",
        "recommendation": recommendation or "优先缩小目标，先保住已经可用的部分。",
        "resolution": None,
        "created_at": now(),
        "resolved_at": None,
    }
    data["blockers"].append(blocker)
    Store(root.resolve()).save_attempts(data)
    set_blocked_state(root, target, issue_id, milestone_blocking)
    return blocker


def record_attempt(root: Path, hypothesis: str, change: str, verification: str, outcome: str, failure_reason: str, context: dict[str, Any], issue_id: str | None = None, approach_key: str | None = None) -> dict[str, Any]:
    outcome = outcome.upper()
    if outcome not in ATTEMPT_OUTCOMES:
        raise SystemExit("Attempt outcome must be FAILED or SUCCEEDED.")
    if not hypothesis.strip() or not change.strip() or not verification.strip() or (outcome == "FAILED" and not failure_reason.strip()):
        raise SystemExit("A valid attempt requires hypothesis, change, verification, and failure reason when failed.")
    store = Store(root.resolve())
    state = store.load()
    if issue_id:
        get_issue(store.load_issues(), issue_id)
    target, linked_issue = target_for_state(state, issue_id)
    data = store.load_attempts()
    if active_blocker(data, target):
        raise SystemExit("This task is blocked. Resolve the blocker before recording another attempt.")
    cycle = current_attempt_cycle(data, target)
    flags = detect_blocker_flags(context, f"{hypothesis} {change} {verification} {failure_reason}", state.get("current_task"), root.resolve())
    linked_issue_data = get_issue(store.load_issues(), linked_issue) if linked_issue else None
    evidence_check = verification_evidence(state.get("current_task"), linked_issue_data, context)
    if outcome == "SUCCEEDED" and (flags or not evidence_check["passed"]):
        blocker = None
        if flags:
            blocker = create_blocker(root, data, target, cycle, flags, linked_issue, context.get("blocker_summary"), context.get("recommendation"), context.get("milestone_blocking") is True)
            data = store.load_attempts()
        else:
            if state.get("current_task"):
                state["current_task"]["status"] = "Verify"
                store.save(state)
                write_utf8_text(store.vibe_dir / "CURRENT_TASK.md", render_current_task(state["current_task"]))
            if linked_issue:
                issues = store.load_issues()
                issue = get_issue(issues, linked_issue)
                if issue["status"] not in {"Done", "Archived"}:
                    issue["status"] = "Verify"
                    issue["updated_at"] = now()
                    store.save_issues(issues)
        result = {
            "attempt": None,
            "recorded": False,
            "distinct_failed_count": distinct_failed_count(data, target, cycle),
            "stop_loss": "BLOCKER" if blocker else "CONTINUE",
            "blocker": minimal_blocker(blocker) if blocker else None,
            "verification": {"profile": evidence_check["profile"], "status": "VERIFY", "missing": evidence_check["missing"]},
            "user_message": blocker["summary"] if blocker else verification_pending_message(evidence_check["profile"]),
        }
        if blocker:
            result["user_decision"] = blocker_user_view(data, blocker)
        if evidence_check["profile"] == "VISUAL":
            result["visual_verification"] = {"required": True, "browser_opened": context.get("browser_opened") is True, "accepted": False, "status": "VERIFY"}
        store.log({"event": "ATTEMPT_SUCCESS_REJECTED", "user_input": hypothesis, "context": {"target": target}, "decision": {"recorded": False, "verification_profile": evidence_check["profile"], "missing": evidence_check["missing"], "blocked": blocker is not None}, "execution_envelope": state["execution_envelope"], "reasoning": {"verification": "Success was not recorded because required real evidence was missing or an integrity blocker was present."}})
        return result
    approach_id, distinct = approach_identity(data, target, cycle, hypothesis, change, approach_key)
    item = {
        "id": f"ATTEMPT-{data['next_id']:04d}", "target": target, "cycle": cycle,
        "approach_id": approach_id, "approach_normalized": normalize_approach(approach_key or f"{hypothesis} {change}"),
        "distinct": distinct, "hypothesis": hypothesis, "change": change, "verification": verification,
        "verification_profile": evidence_check["profile"], "verification_evidence": evidence_check["evidence"],
        "outcome": outcome, "failure_reason": failure_reason, "risk_flags": flags, "created_at": now(),
    }
    data["next_id"] += 1
    data["attempts"].append(item)
    store.save_attempts(data)
    count = distinct_failed_count(data, target, cycle)
    blocker = None
    previous_retry = any(item["target"] == target and item["status"] == "RESOLVED" and item.get("resolution") == "RETRY" and int(item["cycle"]) == cycle - 1 for item in data["blockers"])
    retry_failed = previous_retry and outcome == "FAILED" and distinct
    if flags or count >= 3 or retry_failed:
        reason_flags = unique([*flags, *( ["THREE_DISTINCT_FAILURES"] if count >= 3 else []), *( ["AUTHORIZED_RETRY_FAILED"] if retry_failed else [])])
        blocker = create_blocker(root, data, target, cycle, reason_flags, linked_issue, context.get("blocker_summary"), context.get("recommendation"), context.get("milestone_blocking") is True)
        data = store.load_attempts()
    result = {
        "attempt": minimal_attempt(item), "distinct_failed_count": count,
        "recorded": True,
        "stop_loss": "BLOCKER" if blocker else ("RISK_WARNING" if count >= 2 else "CONTINUE"),
        "blocker": minimal_blocker(blocker) if blocker else None,
    }
    if blocker:
        result["user_decision"] = blocker_user_view(data, blocker)
    elif outcome == "SUCCEEDED":
        state = store.load()
        visual_required = evidence_check["profile"] == "VISUAL"
        visual_passed = evidence_check["passed"] if visual_required else True
        if state.get("current_task"):
            state["current_task"]["status"] = "Verify" if visual_required and (linked_issue or not visual_passed) else "Done"
            store.save(state)
            write_utf8_text(store.vibe_dir / "CURRENT_TASK.md", render_current_task(state["current_task"]))
        if linked_issue:
            issues = store.load_issues()
            issue = get_issue(issues, linked_issue)
            issue["status"] = "Verify"
            issue["updated_at"] = now()
            store.save_issues(issues)
        result["visual_verification"] = {
            "required": visual_required,
            "browser_opened": context.get("browser_opened") is True,
            "accepted": visual_passed,
            "status": "VERIFY" if visual_required and not visual_passed else "PASSED",
        }
        result["verification"] = {"profile": evidence_check["profile"], "status": "PASSED", "missing": []}
    store.log({"event": "ATTEMPT_RECORDED", "user_input": hypothesis, "context": {"target": target}, "decision": {"distinct": distinct, "failed_count": count, "stop_loss": result["stop_loss"]}, "execution_envelope": state["execution_envelope"], "reasoning": {"attempt": "Recorded verified attempt and applied hard stop-loss rules."}})
    return result


def attempt_history(root: Path, issue_id: str | None = None) -> dict[str, Any]:
    store = Store(root.resolve())
    state = store.load()
    target, _ = target_for_state(state, issue_id)
    data = store.load_attempts()
    return {
        "target": target,
        "attempts": [minimal_attempt(item) for item in data["attempts"] if item["target"] == target],
        "blockers": [minimal_blocker(item) for item in data["blockers"] if item["target"] == target],
    }


def resolve_blocker(root: Path, choice: str, issue_id: str | None = None, downgraded_objective: str | None = None) -> dict[str, Any]:
    choice = choice.upper()
    if choice not in BLOCKER_RESOLUTIONS:
        raise SystemExit("Blocker choice must be DOWNGRADE, SKIP, or RETRY.")
    if choice == "DOWNGRADE" and not downgraded_objective:
        raise SystemExit("DOWNGRADE requires --downgraded-objective.")
    store = Store(root.resolve())
    state = store.load()
    target, linked_issue = target_for_state(state, issue_id)
    data = store.load_attempts()
    blocker = active_blocker(data, target)
    if not blocker:
        raise SystemExit("No active blocker exists for this target.")
    blocker["status"] = "RESOLVED"
    blocker["resolution"] = choice
    blocker["resolved_at"] = now()
    if choice == "RETRY":
        # Seed the next cycle so one explicitly authorized approach is evaluated
        # independently from the exhausted cycle.
        blocker["cycle"] = int(blocker["cycle"])
    store.save_attempts(data)
    task = state.get("current_task")
    if task:
        if choice == "SKIP":
            task["status"] = "Skipped"
        else:
            task["status"] = "Active"
            if choice == "DOWNGRADE":
                task["objective"] = compact_text(downgraded_objective, MAX_SUMMARY_LENGTH)
        state["current_task"] = task
    remaining_active = [item for item in data["blockers"] if item["status"] == "ACTIVE"]
    if not remaining_active:
        state["active_gates"] = [gate for gate in state["active_gates"] if gate != "BLOCKER_GATE"]
    if state["milestone"]["status"] == "BLOCKED":
        state["milestone"]["status"] = "ACTIVE"
    store.save(state)
    if task:
        write_utf8_text(store.vibe_dir / "CURRENT_TASK.md", render_current_task(task))
    if linked_issue:
        issues = store.load_issues()
        issue = get_issue(issues, linked_issue)
        issue["status"] = "Inbox" if choice == "SKIP" else "In Progress"
        issue["updated_at"] = now()
        store.save_issues(issues)
    store.log({"event": "BLOCKER_RESOLVED", "user_input": choice, "context": {"target": target}, "decision": {"choice": choice}, "execution_envelope": state["execution_envelope"], "reasoning": {"blocker": "User selected a bounded recovery path."}})
    return {"choice": choice, "task_status": task["status"] if task else None, "issue_status": get_issue(store.load_issues(), linked_issue)["status"] if linked_issue else None}


def update_mvp_proposal(root: Path, summary: str, user_requirements: list[str], ai_suggestions: list[str]) -> dict[str, Any]:
    store = Store(root.resolve())
    state = store.load()
    if state["confirmation"]["mvp_confirmed"]:
        raise SystemExit("The MVP is already confirmed; later requests must be handled as current-task feedback or Issues.")
    current = store.load_proposal()
    items = [
        *({"origin": "USER_REQUIREMENT", "lifecycle": "PROPOSED", "text": item} for item in compact_items(user_requirements)),
        *({"origin": "AI_SUGGESTION", "lifecycle": "PROPOSED", "text": item} for item in compact_items(ai_suggestions)),
    ]
    if not items:
        raise SystemExit("An MVP proposal requires at least one user requirement or AI suggestion.")
    proposal = {
        "schema_version": 1,
        "version": int(current["version"]) + 1,
        "status": "AWAITING_CONFIRMATION",
        "summary": compact_text(summary, MAX_SUMMARY_LENGTH),
        "items": items,
        "updated_at": now(),
        "confirmed_at": None,
    }
    store.save_proposal(proposal)
    state["confirmation"] = {"mvp_confirmed": False, "confirmed_at": None, "proposal_version": None, "scope_ref": "PRODUCT.md"}
    state["execution_envelope"] = {"goal_ref": "PRODUCT.md", "allowed": [], "forbidden": [], "established_at": None}
    if "FIRST_MVP_CONFIRMATION" not in state["active_gates"]:
        state["active_gates"].append("FIRST_MVP_CONFIRMATION")
    store.save(state)
    store.log({"event": "MVP_PROPOSAL_UPDATED", "user_input": proposal["summary"], "context": {"version": proposal["version"]}, "decision": {"status": "AWAITING_CONFIRMATION"}, "execution_envelope": state["execution_envelope"], "reasoning": {"confirmation": "A requirement change created a new proposal version; development remains paused."}})
    return store.load_proposal()


def project_summary(root: Path) -> dict[str, Any]:
    """Return only facts from formal sources of truth; never infer a percentage."""
    root = root.resolve()
    store = Store(root)
    state = store.load()
    task = state.get("current_task")
    if not state["confirmation"]["mvp_confirmed"]:
        completion = "范围仍待确认"
        basis = "最新版方案尚未得到明确同意"
    elif not task:
        completion = "尚未开始"
        basis = "尚无已确认任务"
    elif task["status"] == "Done":
        completion = "核心功能已完成"
        basis = "当前任务的验收条件已通过"
    elif task["status"] == "Verify":
        completion = "部分完成，等待验收"
        basis = "实现已完成，但验收条件尚未全部通过"
    else:
        completion = "部分完成"
        basis = "当前任务仍在进行或受阻"
    phase_labels = {"DISCOVERY": "正在确认目标", "FEASIBILITY": "正在检查可行性", "DEVELOPMENT": "正在开发", "RELEASED": "已经发布"}
    status_labels = {"PLANNED": "待开始", "ACTIVE": "进行中", "BLOCKED": "有阻塞", "DONE": "已完成"}
    task_status_labels = {"Active": "进行中", "Verify": "等待验收", "Blocked": "有阻塞", "Skipped": "已暂缓", "Done": "已完成"}
    issue_status_labels = {"Inbox": "以后再做", "Ready": "可开始", "In Progress": "进行中", "Verify": "等待验收", "Blocked": "有阻塞", "Done": "已完成", "Archived": "已归档"}
    issue_type_labels = {"BUG": "问题", "FEATURE": "功能", "UX": "体验", "IMPROVEMENT": "改进", "TECH_DEBT": "技术维护"}
    product = read_utf8_text(root / "PRODUCT.md", "PRODUCT.md")
    decisions_text = read_utf8_text(root / "DECISIONS.md", "DECISIONS.md")
    confirmed_scope = markdown_section_items(product, "In Scope") if state["confirmation"]["mvp_confirmed"] else []
    non_goals = markdown_section_items(product, "Out of Scope") if state["confirmation"]["mvp_confirmed"] else []
    decisions = markdown_section_items(decisions_text, "Decision Log")
    all_issues = [minimal_issue(issue) for issue in store.load_issues()["issues"]]
    visible_issues = [issue for issue in all_issues if issue["status"] != "Archived"]
    later = [issue["title"] for issue in visible_issues if issue["status"] == "Inbox"]
    unfinished = [
        {"title": issue["title"], "status": issue_status_labels[issue["status"]]}
        for issue in visible_issues if issue["status"] in {"Ready", "In Progress", "Verify", "Blocked"}
    ]
    blocked: list[dict[str, str]] = []
    if task and task["status"] == "Blocked":
        blocked.append({"source": "当前任务", "item": task["objective"]})
    blocked.extend({"source": "问题记录", "item": issue["title"]} for issue in visible_issues if issue["status"] == "Blocked")
    blocked.extend({"source": "止损记录", "item": item["summary"]} for item in store.load_attempts()["blockers"] if item["status"] == "ACTIVE")
    next_items: list[str] = []
    if task and task["status"] in {"Active", "Verify", "Blocked"}:
        next_items.append(task["objective"])
    else:
        next_items.extend(issue["title"] for issue in visible_issues if issue["status"] in {"In Progress", "Ready"})
    return {
        "mvp": "已确认" if state["confirmation"]["mvp_confirmed"] else "待明确确认",
        "phase": phase_labels[state["phase"]],
        "milestone": {"name": state["milestone"]["name"], "status": status_labels[state["milestone"]["status"]]},
        "current_task": {"objective": task["objective"], "status": task_status_labels[task["status"]]} if task else None,
        "confirmed_scope": confirmed_scope,
        "unfinished": unfinished,
        "next": unique(next_items),
        "issues": [{"title": issue["title"], "status": issue_status_labels[issue["status"]], "type": issue_type_labels[issue["type"]]} for issue in visible_issues],
        "blocked": blocked,
        "later": later,
        "non_goals": non_goals,
        "decisions": decisions,
        "completion": completion,
        "completion_basis": basis,
    }


def _task_target(task: dict[str, Any] | None) -> str | None:
    if not task:
        return None
    if task.get("issue_id"):
        return f"ISSUE:{task['issue_id']}"
    if task.get("task_id"):
        return f"TASK:{task['task_id']}"
    return None


def _verification_reminder(task: dict[str, Any] | None, issue: dict[str, Any] | None, attempts: dict[str, Any]) -> tuple[list[str], dict[str, Any]]:
    if not task:
        return [], {"required": False, "checked": False, "missing": []}
    target = _task_target(task)
    successful = next((item for item in reversed(attempts["attempts"]) if item.get("target") == target and item.get("outcome") == "SUCCEEDED"), None)
    profile = verification_profile(task, issue, {})
    missing = verification_evidence(task, issue, {})["missing"]
    status = task.get("status", "Active")
    reminders: list[str] = []
    if status == "Verify":
        if successful:
            reminders.append("实现检查已有记录，但仍在等待最终验收。")
        elif profile == "VISUAL":
            reminders.append("界面修改还没有经过真实浏览器验收，暂时不能算完全完成。")
        elif profile == "INTERACTION":
            reminders.append("关键操作还没有实际操作验证，暂时不能算完全完成。")
        elif profile == "PERSISTENCE":
            reminders.append("保存功能还没有完成“写入、重新打开、再读取”的真实验证。")
        elif profile == "DEMO_RELEASE":
            reminders.append("演示或发布流程还没有真实走完，不能仅根据代码存在判定通过。")
        else:
            reminders.append("代码修改已经完成，但还缺少自动测试或真实运行结果。")
    elif status == "Done" and not successful:
        reminders.append("任务显示已完成，但没有可追溯的真实检查记录。")
    return reminders, {
        "required": status in {"Verify", "Done"},
        "checked": successful is not None,
        "missing": missing if not successful else [],
        "profile": profile,
    }


def _roadmap_mvp_tasks(root: Path) -> list[str]:
    path = root / "ROADMAP.md"
    if not path.is_file():
        return []
    lines = read_utf8_text(path, "ROADMAP.md").splitlines()
    try:
        start = lines.index("## Planned Outcomes") + 1
    except ValueError:
        return []
    end = next((index for index in range(start, len(lines)) if lines[index].startswith("## ")), len(lines))
    tasks: list[str] = []
    for line in lines[start:end]:
        match = re.match(r"^\s*(?:[-*]\s*)?(\d+)[.)、]\s+(.+?)\s*$", line)
        if match:
            tasks.append(compact_text(match.group(2), MAX_TASK_ITEM_LENGTH))
    return tasks


def _roadmap_task_index(task: dict[str, Any] | None, roadmap_tasks: list[str]) -> int | None:
    if not task or not roadmap_tasks:
        return None
    objective = re.sub(r"[^\w\u4e00-\u9fff]+", "", str(task.get("objective", "")).casefold())
    if not objective:
        return None
    scores: list[tuple[float, int]] = []
    for index, title in enumerate(roadmap_tasks, start=1):
        normalized = re.sub(r"[^\w\u4e00-\u9fff]+", "", title.casefold())
        if normalized == objective or normalized in objective or objective in normalized:
            return index
        scores.append((difflib.SequenceMatcher(None, objective, normalized).ratio(), index))
    score, index = max(scores, default=(0.0, 0))
    return index if score >= 0.72 else None


def _roadmap_progress(state: dict[str, Any], task: dict[str, Any] | None, roadmap_tasks: list[str], current_index: int | None) -> dict[str, Any]:
    total = len(roadmap_tasks)
    if total and current_index is not None:
        if task and task.get("status") == "Done":
            label = f"第 {current_index} 个任务已完成 / 共 {total} 个 MVP 任务"
        else:
            label = f"当前为第 {current_index} 个任务 / 共 {total} 个 MVP 任务"
        return {"current": current_index, "total": total, "label": label}
    if total and not task:
        if state["milestone"].get("status") == "DONE":
            return {"current": None, "total": total, "label": f"{total} 个 MVP 任务已完成"}
        return {"current": None, "total": total, "label": f"MVP 已拆分为 {total} 个任务，当前尚未指定执行项"}
    if total:
        return {"current": None, "total": total, "label": f"MVP 已拆分为 {total} 个任务，当前任务序号待确认"}
    if not state["confirmation"]["mvp_confirmed"]:
        label = "项目范围尚未确认"
    elif not task:
        label = "尚未建立当前任务"
    elif task.get("status") == "Done":
        label = "当前任务已完成，整体进度尚未形成可靠的路线图统计"
    else:
        label = "正在推进当前任务，整体进度尚未形成可靠的路线图统计"
    return {"current": None, "total": None, "label": label}


def _next_step(state: dict[str, Any], task: dict[str, Any] | None, issues: list[dict[str, Any]], reminders: list[str], roadmap_tasks: list[str], current_index: int | None) -> str:
    if not state["confirmation"]["mvp_confirmed"]:
        return "先明确同意最新版项目方案，再开始开发。"
    if task:
        status = task.get("status", "Active")
        if status == "Blocked":
            return "先处理当前卡点，并由你选择降低目标、暂时跳过或受限重试。"
        next_roadmap = roadmap_tasks[current_index] if current_index is not None and current_index < len(roadmap_tasks) else None
        if next_roadmap:
            if status == "Done":
                return f"开始“{next_roadmap}”。"
            if status == "Verify" or reminders:
                return f"完成当前缺少的真实检查后，开始“{next_roadmap}”。"
            return f"完成并检查当前任务后，开始“{next_roadmap}”。"
        if current_index is not None and current_index == len(roadmap_tasks):
            if status == "Done":
                return "确认 MVP 是否达到发布条件。"
            return "完成并检查当前任务后，确认 MVP 是否达到发布条件。"
        if status == "Active":
            return "完成并检查当前任务，再根据 MVP 路线图确定下一项。"
        if status == "Verify":
            return "补齐当前缺少的真实检查，再根据 MVP 路线图确定下一项。"
        if status == "Done":
            ready = next((item for item in issues if item["status"] in {"In Progress", "Ready"}), None)
            return f"开始处理“{ready['title']}”。" if ready else "根据 MVP 路线图确定下一项。"
        if status == "Skipped":
            return "根据已确认优先级重新选择下一项工作。"
    if roadmap_tasks:
        return f"开始“{roadmap_tasks[0]}”。"
    ready = next((item for item in issues if item["status"] in {"In Progress", "Ready"}), None)
    if ready:
        return f"开始处理“{ready['title']}”。"
    if reminders:
        return "先处理当前提醒。"
    return "尚未建立当前任务；先从已确认范围中确定下一项工作。"


def _bullet_lines(items: list[str], empty: str) -> list[str]:
    return [f"- {item}" for item in items] if items else [f"- {empty}"]


def beginner_status(root: Path, detailed: bool = False) -> dict[str, Any]:
    """Render a plain-Chinese status view from the existing formal sources only."""
    root = root.resolve()
    store = Store(root)
    state = store.load()
    task = state.get("current_task")
    issues = [minimal_issue(item) for item in store.load_issues()["issues"] if item["status"] != "Archived"]
    attempts = store.load_attempts()
    linked_issue = next((item for item in issues if task and item["id"] == task.get("issue_id")), None)
    verification_reminders, verification = _verification_reminder(task, linked_issue, attempts)
    active_blockers = [item for item in attempts["blockers"] if item["status"] == "ACTIVE"]
    reminders = unique([*[item["summary"] for item in active_blockers], *verification_reminders])

    open_issues = [item for item in issues if item["status"] not in {"Done"}]
    resolved_issues = [item for item in issues if item["status"] == "Done"]
    roadmap_tasks = _roadmap_mvp_tasks(root)
    current_index = _roadmap_task_index(task, roadmap_tasks)
    progress = _roadmap_progress(state, task, roadmap_tasks, current_index)

    phase_labels = {"DISCOVERY": "目标确认中", "FEASIBILITY": "准备开发", "DEVELOPMENT": "开发中", "RELEASED": "已发布"}
    task_status_labels = {"Active": "进行中", "Verify": "等待真实验收", "Blocked": "遇到卡点", "Skipped": "已暂缓", "Done": "已完成"}
    issue_status_labels = {"Inbox": "以后处理", "Ready": "可以开始", "In Progress": "正在处理", "Verify": "等待验收", "Blocked": "遇到卡点", "Done": "已解决"}
    phase = phase_labels.get(state["phase"], str(state["phase"]))
    owner = display_role(task.get("owner") if task else None)
    objective = task["objective"] if task else "尚未建立当前任务"
    next_step = _next_step(state, task, issues, reminders, roadmap_tasks, current_index)

    concise_lines = [
        "📌 项目进度",
        "",
        f"当前阶段：{phase}",
        f"当前负责人：{owner}",
        f"正在处理：{objective}",
        f"进度：{progress['label']}",
        "",
        f"🐛 待解决问题：{len(open_issues)}",
        *_bullet_lines([item["title"] for item in open_issues], "暂无待解决问题"),
        "",
        f"✅ 已解决问题：{len(resolved_issues)}" + ("（可查看详情）" if resolved_issues else ""),
        "",
        "⚠️ 当前提醒",
        *_bullet_lines(reminders, "暂无提醒"),
        "",
        f"下一步：{next_step}",
    ]

    summary = project_summary(root)
    target = _task_target(task)
    relevant_attempts = [item for item in attempts["attempts"] if item.get("target") == target]
    latest_attempt = relevant_attempts[-1] if relevant_attempts else None
    details = {
        "confirmed_scope": summary["confirmed_scope"],
        "current_change_range": list(task.get("allowed_changes", [])) if task else [],
        "do_not_change": list(task.get("do_not_change", [])) if task else [],
        "acceptance": list(task.get("acceptance_criteria", [])) if task else [],
        "verification": verification,
        "issues_by_status": {
            label: [item["title"] for item in issues if item["status"] == status]
            for status, label in issue_status_labels.items()
        },
        "latest_attempt": minimal_attempt(latest_attempt) if latest_attempt else None,
    }
    text = "\n".join(concise_lines)
    if detailed:
        attempt_lines = ["- 暂无已记录的有效尝试"]
        if latest_attempt:
            outcome = "成功" if latest_attempt["outcome"] == "SUCCEEDED" else "未成功"
            attempt_lines = [f"- 最近一次修改：{latest_attempt['change']}", f"- 检查结果：{outcome}；{latest_attempt['verification']}"]
            if latest_attempt.get("failure_reason"):
                attempt_lines.append(f"- 未成功原因：{latest_attempt['failure_reason']}")
        detail_lines = [
            "",
            "🔎 详细进度",
            "",
            "已确认范围",
            *_bullet_lines(details["confirmed_scope"], "暂无已确认范围"),
            "",
            "当前修改范围",
            *_bullet_lines(details["current_change_range"], "暂无当前修改范围"),
            "",
            "明确不修改",
            *_bullet_lines(details["do_not_change"], "暂无额外限制"),
            "",
            "验收要求",
            *_bullet_lines(details["acceptance"], "尚未建立验收要求"),
            "",
            "问题流转",
        ]
        for label, titles in details["issues_by_status"].items():
            if titles:
                detail_lines.append(f"- {label}：" + "；".join(titles))
        if not any(details["issues_by_status"].values()):
            detail_lines.append("- 暂无问题记录")
        detail_lines.extend(["", "最近一次实际尝试", *attempt_lines])
        text += "\n" + "\n".join(detail_lines)

    return {
        "mode": "detailed" if detailed else "concise",
        "text": text,
        "phase": phase,
        "owner": owner,
        "current_task": {"objective": objective, "status": task_status_labels.get(task.get("status"), "暂无任务") if task else "暂无任务"},
        "progress": progress,
        "open_issues": [{"title": item["title"], "status": issue_status_labels[item["status"]]} for item in open_issues],
        "resolved_issues": [{"title": item["title"]} for item in resolved_issues],
        "reminders": reminders,
        "next_step": next_step,
        "details": details if detailed else None,
    }


def _hint_condition(store: Store, event: str) -> bool:
    state = store.load()
    if event == "INITIALIZED":
        return True
    if event == "DEVELOPMENT":
        return state["phase"] in {"DEVELOPMENT", "RELEASED"}
    if event == "ISSUE":
        return bool(store.load_issues()["issues"])
    if event == "BLOCKER":
        return any(item["status"] == "ACTIVE" for item in store.load_attempts()["blockers"])
    if event == "VERIFY":
        return bool((state.get("current_task") or {}).get("status") == "Verify" or any(item["status"] == "Verify" for item in store.load_issues()["issues"]))
    return False


def beginner_hint(root: Path, event: str) -> dict[str, Any]:
    """Emit each lifecycle discovery hint once, using the existing audit log as the record."""
    event = event.upper()
    if event not in BEGINNER_HINTS:
        raise SystemExit("Unknown beginner hint event.")
    store = Store(root.resolve())
    if not _hint_condition(store, event):
        return {"shown": False, "message": None, "reason": "当前正式状态尚未进入这个阶段。"}
    shown: set[str] = set()
    if store.log_path.exists():
        for line in read_utf8_text(store.log_path, "run_log.jsonl").splitlines():
            if not line.strip():
                continue
            item = strict_json_loads(line, "run_log.jsonl")
            if item.get("event") == "BEGINNER_HINT_SHOWN":
                shown.add(str(item.get("context", {}).get("hint")))
    if event in shown:
        return {"shown": False, "message": None, "reason": "这条提示已经显示过。"}
    message = BEGINNER_HINTS[event]
    store.log({
        "event": "BEGINNER_HINT_SHOWN",
        "user_input": "",
        "context": {"hint": event},
        "decision": {"shown": True},
        "execution_envelope": store.load()["execution_envelope"],
        "reasoning": {"discovery": "The beginner progress hint is shown once for this lifecycle event."},
    })
    return {"shown": True, "message": message}


def _reserve_local_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def launch_dashboard_process(root: Path, open_browser: bool = True) -> tuple[subprocess.Popen[Any], str]:
    root = root.resolve()
    Store(root).load()
    script = Path(__file__).with_name("showcase_dashboard.py")
    port = _reserve_local_port()
    url = f"http://127.0.0.1:{port}/"
    command = [sys.executable, str(script), "--project", str(root), "--host", "127.0.0.1", "--port", str(port)]
    if open_browser:
        command.append("--open")
    kwargs: dict[str, Any] = {
        "cwd": str(root),
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        kwargs["start_new_session"] = True
    process = subprocess.Popen(command, **kwargs)
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise SystemExit("项目看板未能启动。")
        try:
            with urllib.request.urlopen(url + "api/state", timeout=0.4) as response:
                if response.status == 200:
                    return process, url
        except OSError:
            time.sleep(0.1)
    process.terminate()
    raise SystemExit("项目看板启动超时。")


def open_project_dashboard(root: Path, open_browser: bool = True) -> dict[str, Any]:
    _, url = launch_dashboard_process(root, open_browser=open_browser)
    message = f"项目看板已启动。访问地址：{url}"
    if open_browser:
        message = f"项目看板已启动，并已发送浏览器打开请求。访问地址：{url}"
    return {"url": url, "browser_open_requested": open_browser, "user_message": message}


def confirm_mvp(root: Path, summary: str, allowed: list[str], forbidden: list[str], explicit_confirmation: bool = False, proposal_version: int | None = None) -> dict[str, Any]:
    if not explicit_confirmation:
        raise SystemExit("MVP confirmation requires explicit user agreement to the latest proposal.")
    store = Store(root.resolve())
    state = store.load()
    proposal = store.load_proposal()
    if proposal["status"] != "AWAITING_CONFIRMATION":
        raise SystemExit("The MVP proposal is not awaiting confirmation.")
    if proposal_version is None or int(proposal_version) != int(proposal["version"]):
        raise SystemExit("MVP confirmation must reference the latest proposal version.")
    summary = compact_text(summary, MAX_SUMMARY_LENGTH)
    if summary != proposal["summary"]:
        raise SystemExit("The confirmation summary does not match the latest proposal; update the proposal first.")
    timestamp = now()
    defaults_allowed = ["changes needed for the confirmed MVP", "implementation in the current stack", "necessary tests", "necessary bug fixes"]
    defaults_forbidden = ["new features", "scope expansion", "technology stack replacement", "new paid services", "major core data-model changes", "irreversible operations", "crossing a milestone"]
    allowed = [compact_text(item, MAX_BOUNDARY_LENGTH) for item in allowed[:MAX_BOUNDARIES]]
    forbidden = [compact_text(item, MAX_BOUNDARY_LENGTH) for item in forbidden[:MAX_BOUNDARIES]]
    initialize_documents(root.resolve(), state)
    product_path = root.resolve() / "PRODUCT.md"
    product = read_utf8_text(product_path, "PRODUCT.md")
    product = replace_markdown_section(product, "Product Goal", summary)
    product = replace_markdown_section(product, "In Scope", markdown_list([item["text"] for item in proposal["items"]]))
    write_utf8_text(product_path, product)
    state["confirmation"] = {"mvp_confirmed": True, "confirmed_at": timestamp, "proposal_version": proposal["version"], "scope_ref": "PRODUCT.md"}
    state["execution_envelope"] = {
        "goal_ref": "PRODUCT.md",
        "allowed": unique([*defaults_allowed, *allowed]),
        "forbidden": unique([*defaults_forbidden, *forbidden]),
        "established_at": timestamp,
    }
    state["phase"] = "FEASIBILITY"
    state["milestone"]["status"] = "ACTIVE"
    state["active_gates"] = [gate for gate in state["active_gates"] if gate != "FIRST_MVP_CONFIRMATION"]
    store.save(state)
    proposal["status"] = "CONFIRMED"
    proposal["confirmed_at"] = timestamp
    proposal["updated_at"] = timestamp
    for item in proposal["items"]:
        item["lifecycle"] = "CONFIRMED_REQUIREMENT"
    store.save_proposal(proposal)
    store.log({
        "event": "MVP_CONFIRMED",
        "user_input": summary,
        "context": {},
        "decision": {"requires_confirmation": False, "gate": None},
        "execution_envelope": state["execution_envelope"],
        "reasoning": {"confirmation": "The user confirmed the first MVP scope and execution envelope."},
    })
    return state


def decide(root: Path, message: str, context: dict[str, Any]) -> dict[str, Any]:
    store = Store(root.resolve())
    state = store.load()
    task = state.get("current_task")
    if task:
        target = f"ISSUE:{task['issue_id']}" if task.get("issue_id") else f"TASK:{task['task_id']}"
        if active_blocker(store.load_attempts(), target):
            context = {**context, "persistent_current_blocker": True}
    decision = make_decision(message, context, state)
    if decision["status_query"]:
        decision["status_summary"] = project_summary(root)
        decision["beginner_status"] = beginner_status(root, detailed=is_detailed_status_query(message))
    if not state["confirmation"]["mvp_confirmed"] and decision["mvp_response"] == "PROPOSAL_REVISION":
        proposal = store.load_proposal()
        existing_user = [item["text"] for item in proposal["items"] if item["origin"] == "USER_REQUIREMENT"]
        existing_ai = [item["text"] for item in proposal["items"] if item["origin"] == "AI_SUGGESTION"]
        user_requirements = context.get("proposal_user_requirements")
        ai_suggestions = context.get("proposal_ai_suggestions")
        if not isinstance(user_requirements, list):
            user_requirements = unique([*existing_user, compact_text(message, MAX_TASK_ITEM_LENGTH)])
        if not isinstance(ai_suggestions, list):
            ai_suggestions = existing_ai
        update_mvp_proposal(root, str(context.get("proposal_summary", proposal["summary"])), user_requirements, ai_suggestions)
        state = store.load()
        decision["proposal_version"] = store.load_proposal()["version"]
    if SCALE_ORDER[decision["project_scale"]] > SCALE_ORDER[state["project"]["scale"]]:
        state["project"]["scale"] = decision["project_scale"]
        state["project"]["scale_signals"] = unique([*state["project"].get("scale_signals", []), *infer_signals(message, context)])
    # Blockers survive across inputs and are resolved only through blocker-resolve.
    # Other gates remain one-decision audit events.
    if decision["gate"] == "BLOCKER_GATE" and decision["gate"] not in state["active_gates"]:
        state["active_gates"].append(decision["gate"])
    store.save(state)
    store.log({
        "event": "DECISION",
        "user_input": message,
        "context": context,
        "decision": decision,
        "execution_envelope": state["execution_envelope"],
        "reasoning": audit_reasoning(decision),
    })
    return decision


def parse_context(raw: str) -> dict[str, Any]:
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"--context-json must be valid JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise SystemExit("--context-json must be a JSON object.")
    return value


def parser() -> argparse.ArgumentParser:
    main = argparse.ArgumentParser(description=__doc__)
    sub = main.add_subparsers(dest="command", required=True)
    init_cmd = sub.add_parser("init", help="Initialize Phase 1 project state")
    init_cmd.add_argument("--root", type=Path, required=True)
    init_cmd.add_argument("--name", required=True)
    init_cmd.add_argument("--idea", required=True)
    confirm = sub.add_parser("confirm-mvp", help="Confirm MVP and create its execution envelope")
    confirm.add_argument("--root", type=Path, required=True)
    confirm.add_argument("--summary", required=True)
    confirm.add_argument("--allow", action="append", default=[])
    confirm.add_argument("--forbid", action="append", default=[])
    confirm.add_argument("--explicit-confirmation", action="store_true")
    confirm.add_argument("--proposal-version", type=int, required=True)
    proposal_cmd = sub.add_parser("update-mvp-proposal", help="Revise the pending MVP proposal without starting development")
    proposal_cmd.add_argument("--root", type=Path, required=True)
    proposal_cmd.add_argument("--summary", required=True)
    proposal_cmd.add_argument("--user-requirement", action="append", default=[])
    proposal_cmd.add_argument("--ai-suggestion", action="append", default=[])
    summary_cmd = sub.add_parser("project-summary", help="Summarize progress only from formal sources of truth")
    summary_cmd.add_argument("--root", type=Path, required=True)
    beginner_status_cmd = sub.add_parser("beginner-status", help="Render concise or detailed plain-Chinese project progress")
    beginner_status_cmd.add_argument("--root", type=Path, required=True)
    beginner_status_cmd.add_argument("--detailed", action="store_true")
    hint_cmd = sub.add_parser("beginner-hint", help="Show one lifecycle discovery hint at most once")
    hint_cmd.add_argument("--root", type=Path, required=True)
    hint_cmd.add_argument("--event", choices=tuple(BEGINNER_HINTS), required=True)
    dashboard_cmd = sub.add_parser("open-dashboard", help="Start the existing read-only project dashboard")
    dashboard_cmd.add_argument("--root", type=Path, required=True)
    dashboard_cmd.add_argument("--no-open", action="store_true")
    decision_cmd = sub.add_parser("decide", help="Evaluate one user input")
    decision_cmd.add_argument("--root", type=Path, required=True)
    decision_cmd.add_argument("--message", required=True)
    decision_cmd.add_argument("--context-json", default="{}")
    docs_cmd = sub.add_parser("init-docs", help="Create missing long-term document contracts")
    docs_cmd.add_argument("--root", type=Path, required=True)
    task_cmd = sub.add_parser("set-task", help="Persist and render the bounded current task")
    task_cmd.add_argument("--root", type=Path, required=True)
    task_cmd.add_argument("--owner", required=True)
    task_cmd.add_argument("--objective", required=True)
    task_cmd.add_argument("--relevant-context", action="append", default=[])
    task_cmd.add_argument("--allow", action="append", default=[])
    task_cmd.add_argument("--do-not-change", action="append", default=[])
    task_cmd.add_argument("--accept", action="append", default=[])
    task_cmd.add_argument("--expected-output", action="append", default=[])
    task_cmd.add_argument("--change-size", default="STANDARD")
    task_cmd.add_argument("--related-code", action="append", default=[])
    complete_init_cmd = sub.add_parser("complete-initialization", help="Verify and close initialization before handing off to the next formal task")
    complete_init_cmd.add_argument("--root", type=Path, required=True)
    complete_init_cmd.add_argument("--owner", required=True)
    complete_init_cmd.add_argument("--objective", required=True)
    complete_init_cmd.add_argument("--relevant-context", action="append", default=[])
    complete_init_cmd.add_argument("--allow", action="append", default=[])
    complete_init_cmd.add_argument("--do-not-change", action="append", default=[])
    complete_init_cmd.add_argument("--accept", action="append", default=[])
    complete_init_cmd.add_argument("--expected-output", action="append", default=[])
    complete_init_cmd.add_argument("--change-size", default="STANDARD")
    complete_init_cmd.add_argument("--related-code", action="append", default=[])
    route_cmd = sub.add_parser("route-context", help="Build a localized context pack for the current task")
    route_cmd.add_argument("--root", type=Path, required=True)
    route_cmd.add_argument("--owner")
    route_cmd.add_argument("--include-attempts", action="store_true")
    sync_cmd = sub.add_parser("sync-plan", help="List long-term documents affected by durable changes")
    sync_cmd.add_argument("--changes-json", required=True)
    intake_cmd = sub.add_parser("issue-intake", help="Add current-task feedback or create a tracked issue")
    intake_cmd.add_argument("--root", type=Path, required=True)
    intake_cmd.add_argument("--message", required=True)
    intake_cmd.add_argument("--context-json", default="{}")
    create_cmd = sub.add_parser("issue-create", help="Create an issue with conservative deduplication")
    create_cmd.add_argument("--root", type=Path, required=True)
    create_cmd.add_argument("--title", required=True)
    create_cmd.add_argument("--type", required=True)
    create_cmd.add_argument("--description", default="")
    create_cmd.add_argument("--accept", action="append", default=[])
    create_cmd.add_argument("--source", default="user")
    create_cmd.add_argument("--context-json", default="{}")
    update_cmd = sub.add_parser("issue-update", help="Update issue content or lifecycle status")
    update_cmd.add_argument("--root", type=Path, required=True)
    update_cmd.add_argument("--id", required=True)
    update_cmd.add_argument("--status")
    update_cmd.add_argument("--title")
    update_cmd.add_argument("--description")
    close_cmd = sub.add_parser("issue-close", help="Mark an issue Done")
    close_cmd.add_argument("--root", type=Path, required=True)
    close_cmd.add_argument("--id", required=True)
    archive_cmd = sub.add_parser("issue-archive", help="Archive an issue")
    archive_cmd.add_argument("--root", type=Path, required=True)
    archive_cmd.add_argument("--id", required=True)
    reopen_cmd = sub.add_parser("issue-reopen", help="Reopen a Done or Archived issue")
    reopen_cmd.add_argument("--root", type=Path, required=True)
    reopen_cmd.add_argument("--id", required=True)
    list_cmd = sub.add_parser("issue-list", help="List tracked issues")
    list_cmd.add_argument("--root", type=Path, required=True)
    list_cmd.add_argument("--include-archived", action="store_true")
    board_cmd = sub.add_parser("issue-board", help="Render the lightweight issue board data")
    board_cmd.add_argument("--root", type=Path, required=True)
    start_issue_cmd = sub.add_parser("issue-start", help="Start one issue with a localized context pack")
    start_issue_cmd.add_argument("--root", type=Path, required=True)
    start_issue_cmd.add_argument("--id", required=True)
    start_issue_cmd.add_argument("--allow", action="append", default=[])
    start_issue_cmd.add_argument("--do-not-change", action="append", default=[])
    start_issue_cmd.add_argument("--related-code", action="append", default=[])
    attempt_cmd = sub.add_parser("attempt-record", help="Record a verified attempt and apply stop-loss rules")
    attempt_cmd.add_argument("--root", type=Path, required=True)
    attempt_cmd.add_argument("--hypothesis", required=True)
    attempt_cmd.add_argument("--change", required=True)
    attempt_cmd.add_argument("--verification", required=True)
    attempt_cmd.add_argument("--outcome", required=True)
    attempt_cmd.add_argument("--failure-reason", default="")
    attempt_cmd.add_argument("--context-json", default="{}")
    attempt_cmd.add_argument("--issue-id")
    attempt_cmd.add_argument("--approach-key")
    history_cmd = sub.add_parser("attempt-history", help="Read attempts only for the current task or selected issue")
    history_cmd.add_argument("--root", type=Path, required=True)
    history_cmd.add_argument("--issue-id")
    resolve_cmd = sub.add_parser("blocker-resolve", help="Apply the user's downgrade, skip, or bounded retry choice")
    resolve_cmd.add_argument("--root", type=Path, required=True)
    resolve_cmd.add_argument("--choice", required=True)
    resolve_cmd.add_argument("--issue-id")
    resolve_cmd.add_argument("--downgraded-objective")
    handoff_cmd = sub.add_parser("issue-handoff", help="Hand an active issue to the next professional role")
    handoff_cmd.add_argument("--root", type=Path, required=True)
    handoff_cmd.add_argument("--id", required=True)
    handoff_cmd.add_argument("--owner", required=True)
    handoff_cmd.add_argument("--reason", required=True)
    verify_cmd = sub.add_parser("issue-verify", help="Independently accept or reject implemented issue behavior")
    verify_cmd.add_argument("--root", type=Path, required=True)
    verify_cmd.add_argument("--id", required=True)
    verify_cmd.add_argument("--verifier", required=True)
    verify_cmd.add_argument("--passed", action="store_true")
    verify_cmd.add_argument("--evidence", required=True)
    verify_cmd.add_argument("--context-json", default="{}")
    milestone_check_cmd = sub.add_parser("milestone-check", help="Check whether the current milestone may advance")
    milestone_check_cmd.add_argument("--root", type=Path, required=True)
    milestone_advance_cmd = sub.add_parser("milestone-advance", help="Advance after checks and user confirmation")
    milestone_advance_cmd.add_argument("--root", type=Path, required=True)
    milestone_advance_cmd.add_argument("--next-name", required=True)
    milestone_advance_cmd.add_argument("--confirmed", action="store_true")
    release_check_cmd = sub.add_parser("release-check", help="Run minimum release readiness checks")
    release_check_cmd.add_argument("--root", type=Path, required=True)
    release_check_cmd.add_argument("--context-json", default="{}")
    release_cmd = sub.add_parser("release-confirm", help="Release after checks and user confirmation")
    release_cmd.add_argument("--root", type=Path, required=True)
    release_cmd.add_argument("--confirmed", action="store_true")
    release_cmd.add_argument("--context-json", default="{}")
    override_cmd = sub.add_parser("task-override", help="Honor a temporary priority without losing unfinished work")
    override_cmd.add_argument("--root", type=Path, required=True)
    override_cmd.add_argument("--owner", required=True)
    override_cmd.add_argument("--objective", required=True)
    override_cmd.add_argument("--relevant-context", action="append", default=[])
    override_cmd.add_argument("--allow", action="append", default=[])
    override_cmd.add_argument("--do-not-change", action="append", default=[])
    override_cmd.add_argument("--accept", action="append", default=[])
    override_cmd.add_argument("--expected-output", action="append", default=[])
    override_cmd.add_argument("--change-size", default="QUICK")
    override_cmd.add_argument("--related-code", action="append", default=[])
    override_cmd.add_argument("--reason", required=True)
    return main


def main() -> int:
    args = parser().parse_args()
    if args.command == "init":
        result = initialize(args.root, args.name, args.idea)
    elif args.command == "confirm-mvp":
        result = confirm_mvp(args.root, args.summary, args.allow, args.forbid, args.explicit_confirmation, args.proposal_version)
    elif args.command == "update-mvp-proposal":
        result = update_mvp_proposal(args.root, args.summary, args.user_requirement, args.ai_suggestion)
    elif args.command == "project-summary":
        result = project_summary(args.root)
    elif args.command == "beginner-status":
        result = beginner_status(args.root, args.detailed)
    elif args.command == "beginner-hint":
        result = beginner_hint(args.root, args.event)
    elif args.command == "open-dashboard":
        result = open_project_dashboard(args.root, open_browser=not args.no_open)
    elif args.command == "decide":
        result = decide(args.root, args.message, parse_context(args.context_json))
    elif args.command == "init-docs":
        result = {"created": initialize_documents(args.root)}
    elif args.command == "set-task":
        result = set_current_task(args.root, args.owner, args.objective, args.relevant_context, args.allow, args.do_not_change, args.accept, args.expected_output, args.change_size, args.related_code)
    elif args.command == "complete-initialization":
        result = complete_initialization(args.root, args.owner, args.objective, args.relevant_context, args.allow, args.do_not_change, args.accept, args.expected_output, args.change_size, args.related_code)
    elif args.command == "route-context":
        result = route_context(args.root, args.owner, args.include_attempts)
    elif args.command == "sync-plan":
        result = {"documents": documents_to_sync(parse_context(args.changes_json))}
    elif args.command == "issue-intake":
        result = intake_issue(args.root, args.message, parse_context(args.context_json))
    elif args.command == "issue-create":
        result = create_issue(args.root, args.title, args.type, args.description, args.accept, args.source, parse_context(args.context_json))
    elif args.command == "issue-update":
        result = update_issue(args.root, args.id, args.status, args.title, args.description)
    elif args.command == "issue-close":
        result = update_issue(args.root, args.id, status="Done")
    elif args.command == "issue-archive":
        result = update_issue(args.root, args.id, status="Archived")
    elif args.command == "issue-reopen":
        result = reopen_issue(args.root, args.id)
    elif args.command == "issue-list":
        result = {"issues": list_issues(args.root, args.include_archived)}
    elif args.command == "issue-board":
        result = issue_board(args.root)
    elif args.command == "issue-start":
        result = start_issue(args.root, args.id, args.allow, args.do_not_change, args.related_code)
    elif args.command == "attempt-record":
        result = record_attempt(args.root, args.hypothesis, args.change, args.verification, args.outcome, args.failure_reason, parse_context(args.context_json), args.issue_id, args.approach_key)
    elif args.command == "attempt-history":
        result = attempt_history(args.root, args.issue_id)
    elif args.command == "blocker-resolve":
        result = resolve_blocker(args.root, args.choice, args.issue_id, args.downgraded_objective)
    elif args.command == "issue-handoff":
        result = handoff_issue(args.root, args.id, args.owner, args.reason)
    elif args.command == "issue-verify":
        result = verify_issue(args.root, args.id, args.verifier, args.passed, args.evidence, parse_context(args.context_json))
    elif args.command == "milestone-check":
        result = milestone_check(args.root)
    elif args.command == "milestone-advance":
        result = advance_milestone(args.root, args.next_name, args.confirmed)
    elif args.command == "release-check":
        result = release_check(args.root, parse_context(args.context_json))
    elif args.command == "release-confirm":
        result = confirm_release(args.root, args.confirmed, parse_context(args.context_json))
    else:
        result = override_current_task(args.root, args.owner, args.objective, args.relevant_context, args.allow, args.do_not_change, args.accept, args.expected_output, args.change_size, args.related_code, args.reason)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
