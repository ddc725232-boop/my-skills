"use strict";

const $ = (id) => document.getElementById(id);

function clear(node) {
  while (node.firstChild) node.removeChild(node.firstChild);
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function renderList(node, items, emptyText) {
  clear(node);
  const values = items && items.length ? items : [emptyText];
  values.forEach((item) => node.appendChild(el("li", items && items.length ? "" : "empty-item", item)));
}

function renderTeam(team) {
  const grid = $("team-grid");
  clear(grid);
  team.forEach((role) => {
    const card = el("article", `role-card ${role.state === "ACTIVE" ? "active" : ""}`.trim());
    card.dataset.role = role.id;
    const kicker = el("div", "role-kicker");
    kicker.append(el("span", "", "专业角色"), el("span", "", role.state_label));
    card.append(kicker, el("h3", "", role.name), el("p", "", role.responsibility));
    grid.appendChild(card);
  });
}

function renderTask(task) {
  $("task-owner").textContent = task.owner_label;
  $("task-status").textContent = task.status_label;
  $("task-objective").textContent = task.objective;
  renderList($("allowed-list"), task.allowed_changes, "暂无允许修改项");
  renderList($("forbidden-list"), task.do_not_change, "暂无禁止修改项");
  renderList($("acceptance-list"), task.acceptance_criteria, "暂无验收条件");

  const verification = task.verification;
  $("verification-label").textContent = verification.label;
  $("verification-detail").textContent = verification.detail;
  const dot = $("verification-dot");
  dot.className = `state-dot ${verification.state.toLowerCase()}`;
}

function renderGuardrails(items) {
  const list = $("guardrails-list");
  clear(list);
  items.forEach((item, index) => {
    const row = el("article", "guardrail-item");
    row.dataset.guardrail = item.key;
    row.appendChild(el("span", "guardrail-number", String(index + 1).padStart(2, "0")));
    const content = el("div", "");
    const state = el("div", "guardrail-state");
    state.append(el("strong", "", item.name), el("span", `tone-${item.state.toLowerCase()}`, item.label));
    content.append(state, el("p", "", item.detail));
    row.appendChild(content);
    list.appendChild(row);
  });
}

function renderIssues(board) {
  $("issue-total").textContent = String(board.total);
  const container = $("issue-board");
  clear(container);
  board.columns.forEach((column) => {
    const section = el("section", "issue-column");
    section.dataset.column = column.key;
    const head = el("div", "column-head");
    head.append(el("h3", "", column.label), el("span", "", String(column.count)));
    const stack = el("div", "issue-stack");
    if (!column.cards.length) {
      stack.appendChild(el("p", "empty-column", "暂无"));
    } else {
      column.cards.forEach((issue) => {
        const card = el("article", "issue-card");
        const meta = el("div", "issue-meta");
        meta.append(el("span", "", issue.type), el("span", "", issue.id));
        card.append(el("p", "", issue.title), meta);
        stack.appendChild(card);
      });
    }
    section.append(head, stack);
    container.appendChild(section);
  });
}

function render(data) {
  $("project-name").textContent = data.project.name;
  $("project-phase").textContent = `${data.project.phase} · ${data.project.milestone} / ${data.project.milestone_status}`;
  $("source-mode").textContent = data.mode.startsWith("demo") ? "演示数据 · 只读" : "当前项目 · 只读";
  renderTeam(data.team);
  renderTask(data.current_task);
  renderGuardrails(data.guardrails);
  renderIssues(data.issue_board);
}

async function loadCockpit() {
  try {
    const response = await fetch("/api/state", { cache: "no-store" });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "状态读取失败");
    render(data);
  } catch (error) {
    const banner = $("error-banner");
    banner.textContent = `无法读取正式状态：${error.message}`;
    banner.hidden = false;
  }
}

loadCockpit();
