/* Karya Pulse: workload, dependencies, risk and the read-only simulator. */
(function () {
  "use strict";

  const K = window.Karya;
  if (document.body.dataset.page !== "pulse") return;
  const $ = (selector, root) => (root || document).querySelector(selector);
  const $$ = (selector, root) => Array.from((root || document).querySelectorAll(selector));
  const { fmtDate, fmtDateFull, daysBetween } = K.dates;

  const params = new URLSearchParams(window.location.search);
  const state = {
    projects: [],
    projectId: params.get("project") ? Number(params.get("project")) : null,
    canManage: false,
    capacity: 40,
    workload: null,
    graph: null,
    risk: null,
    members: [],
    loaded: false,
  };

  const RISK_RANK = { high: 3, medium: 2, low: 1 };

  function preferredProject(projects) {
    const open = projects.filter((project) => project.status !== "completed");
    const pool = open.length ? open : projects.slice();
    return pool.sort(
      (a, b) =>
        (RISK_RANK[b.risk_level] || 0) - (RISK_RANK[a.risk_level] || 0) ||
        (a.status === "active" ? 0 : 1) - (b.status === "active" ? 0 : 1)
    )[0];
  }

  const HEAT_STATUS_LABEL = { overloaded: "Over capacity", balanced: "Balanced", underutilized: "Spare capacity" };
  const HEAT_STATUS_BADGE = {
    overloaded: "badge-risk-high",
    balanced: "badge-risk-low",
    underutilized: "badge-risk-medium",
  };
  const RISK_COLORS = { low: "#34c99a", medium: "#f0b23f", high: "#ef6b6b" };

  function esc(value) {
    return K.esc(value);
  }

  function emptyLine(icon, title, text) {
    return `<div class="empty-state" style="padding:26px 14px">
        <span class="empty-icon" style="width:40px;height:40px"><i data-lucide="${icon}"></i></span>
        <strong>${esc(title)}</strong>
        <p>${esc(text)}</p>
      </div>`;
  }

  /* ------------------------------------------------------------------ */
  /* Project selection                                                   */
  /* ------------------------------------------------------------------ */
  async function loadProjects() {
    try {
      const data = await K.api("/api/projects");
      state.projects = data.projects;
    } catch (error) {
      K.toast(error.message, { type: "error", title: "Projects could not load" });
      return false;
    }
    const select = $("#pulse-project");
    if (!state.projects.length) {
      select.innerHTML = `<option value="">No accessible projects</option>`;
      renderEmptyPage();
      return false;
    }
    select.innerHTML = state.projects
      .map((project) => `<option value="${project.id}">${esc(project.name)}</option>`)
      .join("");
    const match = state.projects.find((project) => project.id === state.projectId);
    state.projectId = match ? match.id : preferredProject(state.projects).id;
    select.value = String(state.projectId);
    applyProjectPermission();
    return true;
  }

  function applyProjectPermission() {
    const project = state.projects.find((row) => row.id === state.projectId);
    state.canManage = Boolean(project && project.can_manage);
    const badge = $("#sim-permission-badge");
    const run = $("#sim-run");
    if (badge) {
      badge.textContent = state.canManage ? "Manager access · simulation enabled" : "Read-only analysis";
      badge.className = "badge " + (state.canManage ? "badge-manager" : "badge-member");
    }
    if (run) run.disabled = !state.canManage;
    $$("#sim-form select, #sim-form input").forEach((field) => {
      field.disabled = !state.canManage;
    });
    const hint = $("#sim-permission-hint");
    if (hint) {
      hint.innerHTML = state.canManage
        ? `<i data-lucide="info"></i> Simulations are calculated by the server against the real dependency graph and never written to the database.`
        : `<i data-lucide="lock"></i> Only ${esc(project?.manager_name || "this project's manager")} can run scenarios. All analysis above stays available read-only.`;
      K.icons(hint);
    }
  }

  function renderEmptyPage() {
    ["#pulse-workload", "#pulse-dependencies", "#pulse-risk", "#pulse-simulator"].forEach((selector) => {
      const node = $(selector);
      if (node) node.classList.add("is-hidden");
    });
  }

  /* ------------------------------------------------------------------ */
  /* Hero metrics                                                        */
  /* ------------------------------------------------------------------ */
  function renderMetrics() {
    const workload = state.workload;
    const graph = state.graph;
    const risk = state.risk;
    const root = $("#pulse-metrics");
    if (!root) return;
    const overloaded = workload ? workload.summary.overloaded : 0;
    const blocked = graph ? graph.stats.blocked_count : 0;
    root.innerHTML = `
      <div class="pulse-hero-metric">
        <span><i data-lucide="gauge"></i> Risk score</span>
        <strong style="color:${RISK_COLORS[risk.level]}">${risk.score}</strong>
        <small>${esc(risk.label)} · ${risk.metrics.open_tasks} open tasks</small>
      </div>
      <div class="pulse-hero-metric">
        <span><i data-lucide="flame"></i> Over capacity</span>
        <strong>${overloaded}</strong>
        <small>${workload ? workload.summary.balanced : 0} balanced · ${workload ? workload.summary.underutilized : 0} spare</small>
      </div>
      <div class="pulse-hero-metric">
        <span><i data-lucide="lock-keyhole"></i> Blocked tasks</span>
        <strong>${blocked}</strong>
        <small>${graph ? graph.stats.blocking_count : 0} blocking other work</small>
      </div>
      <div class="pulse-hero-metric">
        <span><i data-lucide="git-branch"></i> Dependencies</span>
        <strong>${graph ? graph.stats.dependency_count : 0}</strong>
        <small>${graph ? graph.levels : 0} graph level${graph && graph.levels === 1 ? "" : "s"}</small>
      </div>`;
    K.icons(root);
    const chip = $("#workload-capacity-chip");
    if (chip && workload) chip.textContent = `${workload.summary.capacity_override || workload.members[0]?.capacity || state.capacity}h / week`;
    const note = $("#pulse-capacity-note");
    if (note && workload) note.textContent = workload.capacity_note;
  }

  /* ------------------------------------------------------------------ */
  /* Workload                                                            */
  /* ------------------------------------------------------------------ */
  function renderWorkload() {
    const data = state.workload;
    const summaryRoot = $("#workload-summary");
    const summary = data.summary;
    summaryRoot.innerHTML = `
      <div class="load-summary is-overloaded">
        <span class="load-summary-icon"><i data-lucide="flame"></i></span>
        <div><strong>${summary.overloaded}</strong><span>Over capacity</span></div>
      </div>
      <div class="load-summary is-balanced">
        <span class="load-summary-icon"><i data-lucide="scale"></i></span>
        <div><strong>${summary.balanced}</strong><span>Balanced</span></div>
      </div>
      <div class="load-summary is-under">
        <span class="load-summary-icon"><i data-lucide="battery-low"></i></span>
        <div><strong>${summary.underutilized}</strong><span>Spare capacity</span></div>
      </div>`;
    K.icons(summaryRoot);

    const heat = $("#workload-heatmap");
    if (!data.members.length) {
      heat.innerHTML = emptyLine("users-round", "No active members", "Add active project members to analyse workload.");
    } else {
      heat.innerHTML =
        `<div class="heatmap-head"><span>Member</span><span>Capacity usage</span><span class="heatmap-load">Load</span><span class="heatmap-state">Status</span></div>` +
        data.members
          .map((member) => {
            const filled = Math.min(10, Math.round(member.utilization / 10));
            const tone = member.utilization > 100 ? "heat-hot" : member.utilization >= 60 ? "heat-warm" : "heat-cool";
            const cells = Array.from({ length: 10 }, (_, index) =>
              `<span class="heat-cell ${index < filled ? "is-filled " + tone : ""}" title="${esc(member.name)} · ${Math.round(member.utilization)}%"></span>`
            ).join("");
            return `<div class="heatmap-row">
              <div class="heatmap-person">
                ${K.avatar(member.name, member.avatar_color, "xs")}
                <span class="heatmap-person-copy">
                  <strong>${esc(member.name)}${member.project_role === "manager" ? " · PM" : ""}</strong>
                  <small>${member.task_count} task${member.task_count === 1 ? "" : "s"} · ${member.active_hours}h / ${member.capacity}h</small>
                </span>
              </div>
              <div class="heat-cells">${cells}</div>
              <div class="heatmap-load">${member.utilization}%<small>${member.remaining_hours >= 0 ? member.remaining_hours + "h free" : Math.abs(member.remaining_hours) + "h over"}</small></div>
              <div class="heatmap-state"><span class="badge ${HEAT_STATUS_BADGE[member.status]}">${HEAT_STATUS_LABEL[member.status]}</span></div>
            </div>`;
          })
          .join("");
    }
    K.icons(heat);

    const suggestionRoot = $("#suggestion-list");
    if (!data.suggestions.length) {
      suggestionRoot.innerHTML = `<div class="suggest-empty">No capacity-backed move is needed. Either the team is balanced, or no single move fits within another member's real remaining hours.</div>`;
    } else {
      suggestionRoot.innerHTML = data.suggestions
        .map(
          (suggestion) => `<div class="suggestion-card">
            <div class="suggestion-top">
              <span class="suggestion-icon"><i data-lucide="arrow-left-right"></i></span>
              <div class="suggestion-title">Move <strong>${esc(suggestion.task_title)}</strong> (${suggestion.task_hours}h)</div>
            </div>
            <div class="suggestion-route">
              ${K.avatar(suggestion.from_member.name, "#ef8b8b", "xs")}
              <span>${esc(suggestion.from_member.name)} · ${suggestion.from_member.utilization}%</span>
              <i data-lucide="arrow-right"></i>
              ${K.avatar(suggestion.to_member.name, "#8fdcb9", "xs")}
              <span>${esc(suggestion.to_member.name)} · ${suggestion.to_member.utilization}%</span>
            </div>
            <p class="suggestion-reason">${esc(suggestion.reason)}</p>
            <div class="suggestion-actions">
              <span class="badge badge-risk-low">After: ${suggestion.after.from_utilization}% / ${suggestion.after.to_utilization}%</span>
              <a class="text-btn" href="/tasks?task=${suggestion.task_id}">Open task <i data-lucide="arrow-up-right"></i></a>
            </div>
          </div>`
        )
        .join("");
    }
    K.icons(suggestionRoot);

    const unassigned = data.unassigned_tasks || [];
    $("#unassigned-count").textContent = `${unassigned.length} task${unassigned.length === 1 ? "" : "s"}`;
    $("#unassigned-list").innerHTML = unassigned.length
      ? unassigned
          .map(
            (task) => `<div class="member-load-row">
              <span class="member-load-name" title="${esc(task.title)}">${esc(task.title)}</span>
              <span class="member-load-bar"><span class="progress progress-sm is-amber"><span style="width:${Math.min(100, task.estimated_hours * 4)}%"></span></span></span>
              <span class="member-load-value">${task.estimated_hours}h</span>
            </div>`
          )
          .join("")
      : `<div class="suggest-empty">Every open task has an owner.</div>`;
  }

  /* ------------------------------------------------------------------ */
  /* Dependency graph                                                    */
  /* ------------------------------------------------------------------ */
  function truncate(text, max) {
    const value = String(text || "");
    return value.length > max ? value.slice(0, max - 1) + "…" : value;
  }

  function renderGraph() {
    const graph = state.graph;
    const root = $("#dependency-canvas");
    const stats = graph.stats;
    $("#dep-stats").innerHTML = `
      <div class="dep-stat"><span>Tasks in graph</span><strong>${stats.total_tasks}</strong></div>
      <div class="dep-stat"><span>Blocked</span><strong style="color:#d13b3b">${stats.blocked_count}</strong></div>
      <div class="dep-stat"><span>Blocking</span><strong style="color:#c98a0a">${stats.blocking_count}</strong></div>`;

    $("#cycle-warning").hidden = !graph.cycle_detected;
    $("#cycle-warning-badge").classList.toggle("is-hidden", !graph.cycle_detected);

    if (!graph.nodes.length) {
      root.innerHTML = emptyLine("git-branch", "No tasks to map", "Add tasks with dependencies to see the graph.");
    } else {
      const byLevel = new Map();
      graph.nodes.forEach((node) => {
        if (!byLevel.has(node.level)) byLevel.set(node.level, []);
        byLevel.get(node.level).push(node);
      });
      const maxRows = Math.max(...Array.from(byLevel.values(), (rows) => rows.length));
      const nodeW = 198;
      const nodeH = 56;
      const gapX = 58;
      const gapY = 20;
      const colW = nodeW + gapX;
      const width = Math.max(720, byLevel.size * colW + 26);
      const height = Math.max(230, maxRows * (nodeH + gapY) + 44);
      const positions = new Map();
      byLevel.forEach((rows, level) => {
        rows.forEach((node, index) => {
          positions.set(node.id, {
            x: 14 + level * colW,
            y: 24 + index * (nodeH + gapY),
          });
        });
      });
      const edges = graph.edges
        .map((edge) => {
          const from = positions.get(edge.from);
          const to = positions.get(edge.to);
          if (!from || !to) return "";
          const x1 = from.x + nodeW;
          const y1 = from.y + nodeH / 2;
          const x2 = to.x;
          const y2 = to.y + nodeH / 2;
          const mid = Math.max(30, (x2 - x1) / 2);
          return `<path class="graph-edge" marker-end="url(#pulse-arrow)" d="M ${x1} ${y1} C ${x1 + mid} ${y1}, ${x2 - mid} ${y2}, ${x2} ${y2}"></path>`;
        })
        .join("");
      const nodes = graph.nodes
        .map((node) => {
          const position = positions.get(node.id);
          const blocked = node.is_blocked;
          const done = node.status === "completed";
          const dot = done ? "#34c99a" : blocked ? "#f08e8e" : "#8a79ff";
          const status = K.LABELS.status[node.status] || node.status;
          const assignee = node.assignee_name || "Unassigned";
          return `<g class="graph-node${done ? " is-completed" : ""}${blocked ? " is-blocked" : ""}" transform="translate(${position.x} ${position.y})" data-task-id="${node.id}" role="link" tabindex="0" aria-label="${esc(node.title)}">
            <rect width="${nodeW}" height="${nodeH}" rx="10"></rect>
            <circle class="node-status-dot" cx="14" cy="${nodeH / 2}" r="4" fill="${dot}"></circle>
            <text class="node-title" x="26" y="23">${esc(truncate(node.title, 27))}</text>
            <text class="node-meta" x="26" y="38">${esc(status)} · ${esc(truncate(assignee, 18))}${node.open_blockers ? " · blocked" : ""}${node.downstream_count ? " · " + node.downstream_count + " downstream" : ""}</text>
          </g>`;
        })
        .join("");
      root.innerHTML = `<svg viewBox="0 0 ${width} ${height}" width="${width}" height="${height}" role="img" aria-label="Task dependency graph">
        <defs><marker id="pulse-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#c9c1e2"></path></marker></defs>
        ${edges}${nodes}
      </svg>`;
      $$(".graph-node", root).forEach((node) => {
        const open = () => {
          window.location.href = `/tasks?task=${node.dataset.taskId}`;
        };
        node.addEventListener("click", open);
        node.addEventListener("keydown", (event) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            open();
          }
        });
      });
    }

    const blockedList = $("#blocked-list");
    $("#blocked-count").textContent = `${graph.blocked_tasks.length} task${graph.blocked_tasks.length === 1 ? "" : "s"}`;
    blockedList.innerHTML = graph.blocked_tasks.length
      ? graph.blocked_tasks
          .map(
            (task) => `<a class="dep-list-item" href="/tasks?task=${task.id}">
              <i data-lucide="lock-keyhole" style="color:#e08c8c"></i>
              <span class="dep-list-copy">
                <strong>${esc(task.title)}</strong>
                <small>Waiting on ${task.blocked_by.map((item) => esc(item.title)).join(", ")}</small>
                <span class="chip">${esc(task.assignee_name || "Unassigned")} · due ${fmtDate(task.due_date)}</span>
              </span>
              <span class="badge badge-risk-high">${task.blocked_by_count} blocker${task.blocked_by_count === 1 ? "" : "s"}</span>
            </a>`
          )
          .join("")
      : `<div class="dep-list-empty">No task is currently blocked by an unfinished dependency.</div>`;

    const blockingList = $("#blocking-list");
    $("#blocking-count").textContent = `${graph.blocking_tasks.length} task${graph.blocking_tasks.length === 1 ? "" : "s"}`;
    blockingList.innerHTML = graph.blocking_tasks.length
      ? graph.blocking_tasks
          .map(
            (task) => `<a class="dep-list-item" href="/tasks?task=${task.id}">
              <i data-lucide="git-branch" style="color:#d4a53f"></i>
              <span class="dep-list-copy">
                <strong>${esc(task.title)}</strong>
                <small>Holds up ${task.affected_tasks.slice(0, 2).map((item) => esc(item.title)).join(", ")}${task.affected_count > 2 ? " +" + (task.affected_count - 2) + " more" : ""}</small>
                <span class="chip">${esc(task.assignee_name || "Unassigned")} · ${K.LABELS.status[task.status]}</span>
              </span>
              <span class="badge badge-risk-medium">${task.affected_count} downstream</span>
            </a>`
          )
          .join("")
      : `<div class="dep-list-empty">No unfinished task is blocking downstream work.</div>`;
    K.icons(blockedList);
    K.icons(blockingList);
  }

  /* ------------------------------------------------------------------ */
  /* Risk                                                                */
  /* ------------------------------------------------------------------ */
  function renderRisk() {
    const risk = state.risk;
    const color = RISK_COLORS[risk.level];
    const circumference = 2 * Math.PI * 76;
    const gauge = $("#risk-gauge-value");
    gauge.setAttribute("stroke", color);
    gauge.style.strokeDasharray = String(circumference);
    gauge.style.strokeDashoffset = String(circumference * (1 - risk.score / 100));
    $("#risk-score").textContent = risk.score;
    $("#risk-score").style.color = color;
    $("#risk-label").textContent = risk.label;
    $("#risk-caption").textContent = `${risk.metrics.open_tasks} open tasks · ${risk.metrics.overdue_tasks} overdue · ${risk.metrics.blocked_tasks} blocked`;

    $("#risk-factors").innerHTML = risk.factors
      .map(
        (factor) => `<div class="risk-factor">
          <div class="risk-factor-top">
            <strong>${esc(factor.label)}</strong>
            <span>${factor.weight}% weight</span>
            <b>${factor.points} pts</b>
          </div>
          <div class="risk-factor-bar"><i class="is-${factor.key}" style="width:${Math.min(100, (factor.points / factor.weight) * 100)}%"></i></div>
          <div class="risk-factor-top"><span style="margin-left:0">${esc(factor.detail)} · ratio ${factor.ratio}%</span></div>
        </div>`
      )
      .join("");

    $("#risk-reasons").innerHTML = risk.reasons
      .map((reason) => `<div class="risk-reason"><i data-lucide="circle-alert"></i><span>${esc(reason)}</span></div>`)
      .join("");

    $("#risk-actions").innerHTML = risk.recommended_actions
      .map((action) => `<div class="risk-action"><i data-lucide="circle-check-big"></i><span>${esc(action)}</span></div>`)
      .join("");

    $("#risk-contributor-count").textContent = `${risk.contributing_tasks.length} task${risk.contributing_tasks.length === 1 ? "" : "s"}`;
    $("#risk-contributors").innerHTML = risk.contributing_tasks.length
      ? risk.contributing_tasks
          .map(
            (task) => `<a class="risk-contributor" href="/tasks?task=${task.id}">
              <strong>${esc(task.title)}</strong>
              ${task.reasons.map((reason) => `<span class="badge ${reason === "Overdue" ? "badge-risk-high" : "badge-risk-medium"}">${esc(reason)}</span>`).join("")}
              <span class="badge badge-member">${esc(task.assignee_name || "Unassigned")}</span>
            </a>`
          )
          .join("")
      : `<div class="dep-list-empty">No overdue or blocked task contributes to the score right now.</div>`;

    $("#risk-weights").innerHTML = risk.factors
      .map((factor) => `<span class="chip">${esc(factor.label.split(" ")[0])} ${factor.weight}%</span>`)
      .join("");
    K.icons($("#pulse-risk"));
  }

  /* ------------------------------------------------------------------ */
  /* Simulator                                                           */
  /* ------------------------------------------------------------------ */
  function openTaskOptions() {
    return (state.graph?.nodes || []).filter((node) => node.status !== "completed");
  }

  function fillSimTasks() {
    const select = $("#sim-task");
    const tasks = openTaskOptions();
    select.innerHTML = tasks.length
      ? tasks
          .map(
            (task) =>
              `<option value="${task.id}">${esc(truncate(task.title, 52))} · ${K.LABELS.status[task.status]}${task.is_blocked ? " · blocked" : ""}</option>`
          )
          .join("")
      : `<option value="">No unfinished tasks in this project</option>`;
    renderDynamic();
  }

  function currentSimTask() {
    const id = Number($("#sim-task").value);
    return openTaskOptions().find((task) => task.id === id) || null;
  }

  function renderDynamic() {
    const scenario = $("#sim-scenario").value;
    const task = currentSimTask();
    const root = $("#sim-dynamic");
    const hint = $("#sim-task-hint");
    if (hint) {
      hint.textContent = task
        ? `Baseline due ${fmtDateFull(task.due_date)} · ${task.estimated_hours}h estimate · ${task.assignee_name || "unassigned"}`
        : "Only unfinished tasks can be simulated.";
    }
    if (scenario === "delay_task") {
      root.innerHTML = `<div class="field"><label for="sim-days">Delay (days)</label>
        <input class="input" id="sim-days" name="days" type="number" min="1" max="365" step="1" value="7"></div>`;
    } else if (scenario === "change_deadline") {
      const base = task?.due_date ? K.dates.toDate(task.due_date) : new Date();
      if (base) base.setDate(base.getDate() + 7);
      const value = base ? base.toISOString().slice(0, 10) : "";
      root.innerHTML = `<div class="field"><label for="sim-deadline">New deadline</label>
        <input class="input" id="sim-deadline" name="new_deadline" type="date" value="${value}"></div>`;
    } else if (scenario === "reassign_task") {
      const members = state.members.filter((member) => member.id !== task?.assigned_to);
      root.innerHTML = `<div class="field"><label for="sim-assignee">New assignee</label>
        <select class="select" id="sim-assignee" name="new_assignee_id">
          ${members
            .map(
              (member) =>
                `<option value="${member.id}">${esc(member.name)}${member.project_role === "manager" ? " (manager)" : ""}</option>`
            )
            .join("")}
        </select>
        <span class="field-hint">Reassignment never speeds work up; an overloaded new owner adds duration.</span></div>`;
    } else {
      root.innerHTML = `<div class="field"><label for="sim-extra">Additional hours</label>
        <input class="input" id="sim-extra" name="extra_hours" type="number" min="1" max="500" step="1" value="8">
        <span class="field-hint">Added to the selected task's estimate to test scope growth.</span></div>`;
    }
    $$("#sim-form select, #sim-form input").forEach((field) => {
      if (!state.canManage) field.disabled = true;
    });
    K.icons(root);
  }

  function simEmpty() {
    $("#sim-result").innerHTML = `<div class="sim-empty">
        <span class="sim-empty-icon"><i data-lucide="flask-conical"></i></span>
        <strong>No scenario run yet</strong>
        <p>Choose a scenario and run it to compare baseline and simulated completion dates, dependent slippage and workload changes.</p>
      </div>`;
    K.icons($("#sim-result"));
  }

  function renderSimulation(result) {
    const tone = result.risk_level;
    const bannerClass = tone === "high" ? "is-high" : tone === "medium" ? "is-medium" : "is-low";
    const impact = result.completion_impact_days;
    const sign = impact > 0 ? "+" : "";
    const affected = result.affected_tasks || [];
    const changed = affected.filter((task) => task.slippage_days !== 0);
    $("#sim-result").innerHTML = `<div class="sim-result">
      <div class="sim-banner ${bannerClass}">
        <i data-lucide="${tone === "high" ? "triangle-alert" : tone === "medium" ? "circle-alert" : "shield-check"}"></i>
        <span><strong>${esc(result.scenario.label)}</strong> · ${esc(result.risk_level.toUpperCase())} impact on this project</span>
        <span class="simulated-badge">Simulated</span>
      </div>
      <div class="sim-result-body">
        <div class="sim-result-head">
          <div>
            <h3>${esc(result.scenario.task_title)}</h3>
            <p>${esc(result.explanation.split(". ")[0])}.</p>
          </div>
          <span class="badge badge-member">Read-only</span>
        </div>
        <div class="sim-comparison">
          <div class="sim-compare-card">
            <span>Baseline completion</span>
            <strong>${fmtDateFull(result.original_projected_completion)}</strong>
            <small>${result.deadline_buffer_before === null ? "No baseline" : result.deadline_buffer_before >= 0 ? result.deadline_buffer_before + " days inside deadline" : Math.abs(result.deadline_buffer_before) + " days past deadline"}</small>
          </div>
          <div class="sim-compare-card">
            <span>Simulated completion</span>
            <strong style="color:${tone === "high" ? "#d13b3b" : tone === "medium" ? "#b07208" : "#0b8f6a"}">${fmtDateFull(result.simulated_projected_completion)}</strong>
            <small>${result.deadline_buffer_after === null ? "No completion" : result.deadline_buffer_after >= 0 ? result.deadline_buffer_after + " days inside deadline" : Math.abs(result.deadline_buffer_after) + " days past deadline"}</small>
          </div>
        </div>
        <div class="sim-metrics">
          <div class="sim-metric"><span>Completion impact</span><strong class="${impact > 0 ? "is-negative" : impact < 0 ? "is-positive" : ""}">${sign}${impact} day${Math.abs(impact) === 1 ? "" : "s"}</strong></div>
          <div class="sim-metric"><span>Affected tasks</span><strong>${changed.length} of ${affected.length}</strong></div>
          <div class="sim-metric"><span>Task finish</span><strong>${fmtDate(result.task.simulated_projected_finish)}</strong></div>
        </div>
        <div class="sim-explanation">${esc(result.explanation)}</div>
        <div class="sim-section-title"><strong>Downstream tasks</strong><span>${affected.length} in dependency chain</span></div>
        <div class="sim-affected-list">
          ${
            affected.length
              ? affected
                  .map(
                    (task) => `<div class="sim-affected-row">
                      <strong>${esc(task.title)}</strong>
                      ${K.statusBadge(task.status)}
                      <span class="slip ${task.slippage_days === 0 ? "is-neutral" : ""}">${task.slippage_days > 0 ? "+" : ""}${task.slippage_days}d</span>
                    </div>`
                  )
                  .join("")
              : `<div class="dep-list-empty">This task has no downstream dependents.</div>`
          }
        </div>
        ${
          result.workload_changes.length
            ? `<div class="sim-section-title"><strong>Workload shift</strong><span>active hours change</span></div>
               <table class="sim-workload-table">
                 <thead><tr><th>Member</th><th>Before</th><th>After</th><th>Utilisation</th></tr></thead>
                 <tbody>
                   ${result.workload_changes
                     .map(
                       (row) => `<tr><td><strong>${esc(row.member)}</strong></td><td>${row.before_hours}h</td><td>${row.after_hours}h</td><td>${row.before_utilization}% → ${row.after_utilization}%</td></tr>`
                     )
                     .join("")}
                 </tbody>
               </table>`
            : ""
        }
        <details class="sim-assumptions">
          <summary>Model assumptions (${result.assumptions.length})</summary>
          <ul>${result.assumptions.map((item) => `<li>${esc(item)}</li>`).join("")}</ul>
        </details>
      </div>
      <div class="sim-result-foot">
        <span class="badge badge-risk-${tone}">${esc(result.risk_level)} scenario risk</span>
        <span class="help-text">Nothing was saved to the database.</span>
        <button class="text-btn" type="button" data-clear-sim>Clear result</button>
      </div>
    </div>`;
    K.icons($("#sim-result"));
    $("[data-clear-sim]").addEventListener("click", simEmpty);
  }

  async function runSimulation(event) {
    event.preventDefault();
    if (!state.canManage) {
      K.toast("Only this project's manager can run simulations.", { type: "error" });
      return;
    }
    const scenario = $("#sim-scenario").value;
    const task = currentSimTask();
    if (!task) {
      K.toast("Choose an unfinished task first.", { type: "error" });
      return;
    }
    const payload = {
      project_id: state.projectId,
      scenario_type: scenario,
      task_id: task.id,
    };
    if (scenario === "delay_task") {
      payload.days = Number($("#sim-days").value);
      if (!payload.days || payload.days < 1) {
        K.toast("Enter a delay of at least 1 day.", { type: "error" });
        return;
      }
    } else if (scenario === "change_deadline") {
      payload.new_deadline = $("#sim-deadline").value;
      if (!payload.new_deadline) {
        K.toast("Choose a new deadline.", { type: "error" });
        return;
      }
    } else if (scenario === "reassign_task") {
      payload.new_assignee_id = Number($("#sim-assignee").value);
      if (!payload.new_assignee_id) {
        K.toast("Choose a new assignee.", { type: "error" });
        return;
      }
    } else {
      payload.extra_hours = Number($("#sim-extra").value);
      if (!payload.extra_hours || payload.extra_hours < 1) {
        K.toast("Enter additional hours of at least 1.", { type: "error" });
        return;
      }
    }
    const capacityInput = $("#sim-capacity").value;
    if (capacityInput) payload.capacity = Number(capacityInput);
    const button = $("#sim-run");
    K.setBusy(button, true, "Simulating…");
    try {
      const data = await K.api("/api/pulse/simulate", { method: "POST", body: payload });
      renderSimulation(data.simulation);
      K.toast("Simulation complete — nothing was saved.");
    } catch (error) {
      K.toast(error.message, { type: "error", title: "Simulation rejected" });
    } finally {
      K.setBusy(button, false);
    }
  }

  /* ------------------------------------------------------------------ */
  /* Load                                                                */
  /* ------------------------------------------------------------------ */
  async function loadMembersForSim() {
    try {
      const data = await K.api(`/api/users?project_id=${state.projectId}`);
      state.members = data.users;
    } catch (error) {
      state.members = [];
    }
  }

  async function loadAll() {
    if (!state.projectId) return;
    const capacity = Number($("#pulse-capacity").value) || 40;
    state.capacity = capacity;
    try {
      const [workload, graph, risk] = await Promise.all([
        K.api(`/api/pulse/workload?project_id=${state.projectId}&capacity=${capacity}`),
        K.api(`/api/pulse/dependencies?project_id=${state.projectId}`),
        K.api(`/api/pulse/risk?project_id=${state.projectId}`),
      ]);
      state.workload = workload;
      state.graph = graph.graph;
      state.risk = risk.risk;
      await loadMembersForSim();
      renderMetrics();
      renderWorkload();
      renderGraph();
      renderRisk();
      fillSimTasks();
      simEmpty();
      state.loaded = true;
    } catch (error) {
      K.toast(error.message, { type: "error", title: "Pulse could not analyse this project" });
    }
  }

  async function bootstrap() {
    const ready = await loadProjects();
    if (!ready) return;
    await loadAll();
  }

  $("#pulse-project")?.addEventListener("change", async (event) => {
    state.projectId = Number(event.target.value);
    const url = new URL(window.location.href);
    url.searchParams.set("project", state.projectId);
    window.history.replaceState({}, "", url);
    simEmpty();
    applyProjectPermission();
    await loadAll();
  });

  $("#pulse-apply")?.addEventListener("click", async (event) => {
    const button = event.currentTarget;
    K.setBusy(button, true, "Recalculating…");
    await loadAll();
    K.setBusy(button, false);
    K.toast("Pulse recalculated from live data.");
  });

  $("#sim-scenario")?.addEventListener("change", renderDynamic);
  $("#sim-task")?.addEventListener("change", renderDynamic);
  $("#sim-form")?.addEventListener("submit", runSimulation);

  bootstrap();
})();
