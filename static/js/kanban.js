/* Kanban board: native HTML5 drag and drop backed by the status API. */
(function () {
  "use strict";

  const K = window.Karya;
  if (document.body.dataset.page !== "kanban") return;
  const { fmtDate, daysBetween } = K.dates;
  const $ = (selector, root) => (root || document).querySelector(selector);

  const COLUMNS = [
    { key: "todo", label: "To Do", icon: "circle-dashed", color: "#6b7280", bg: "#f2f2f7" },
    { key: "in_progress", label: "In Progress", icon: "loader-circle", color: "#2f75e8", bg: "#eaf2ff" },
    { key: "in_review", label: "In Review", icon: "eye", color: "#b07208", bg: "#fff5e4" },
    { key: "completed", label: "Completed", icon: "circle-check-big", color: "#0b8f6a", bg: "#e8f8f2" },
  ];

  const params = new URLSearchParams(window.location.search);
  const state = {
    projects: [],
    projectId: params.get("project") ? Number(params.get("project")) : null,
    members: [],
    tasks: [],
    filters: { assigned_to: "", priority: "", q: "" },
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

  function emptyBoard(icon, title, text) {
    return `<div class="card"><div class="empty-state">
        <span class="empty-icon"><i data-lucide="${icon}"></i></span>
        <strong>${K.esc(title)}</strong>
        <p>${K.esc(text)}</p>
      </div></div>`;
  }

  function cardHtml(task) {
    const due = task.due_date ? fmtDate(task.due_date, { day: "numeric", month: "short" }) : null;
    const days = task.due_date ? daysBetween(task.due_date) : null;
    const dueLabel = task.due_date ? (task.is_overdue ? `Overdue · ${due}` : days === 0 ? "Due today" : due) : "";
    return `<article class="kanban-card ${task.is_blocked ? "is-blocked" : ""} ${task.status === "completed" ? "is-completed" : ""}"
        draggable="${task.can_edit ? "true" : "false"}"
        data-task-id="${task.id}" data-blocked="${task.is_blocked ? "1" : "0"}"
        style="${task.can_edit ? "" : "cursor:default"}">
      <div class="kanban-card-top">
        <div class="kanban-card-project truncate">${K.esc(task.project_name)}</div>
        <span class="kanban-card-priority">${K.priorityBadge(task.priority)}</span>
      </div>
      <h4>${K.esc(task.title)}</h4>
      ${task.description ? `<p class="clamp-2">${K.esc(task.description)}</p>` : ""}
      <div class="kanban-card-meta">
        ${task.is_blocked ? `<span class="kanban-blocked-tag"><i data-lucide="lock-keyhole"></i> Blocked</span>` : ""}
        ${task.open_blockers ? `<span class="chip" style="min-height:18px;padding:1px 6px;font-size:8px"><i data-lucide="git-branch"></i> ${task.open_blockers}</span>` : ""}
      </div>
      <div class="kanban-card-foot">
        <span class="kanban-assignee">
          ${task.assignee_name ? `${K.avatar(task.assignee_name, task.assignee_color, "xs")}<span>${K.esc(task.assignee_name)}</span>` : `<span class="muted">Unassigned</span>`}
        </span>
        ${dueLabel ? `<span class="kanban-due ${task.is_overdue ? "is-overdue" : ""}"><i data-lucide="calendar-days"></i>${K.esc(dueLabel)}</span>` : ""}
      </div>
    </article>`;
  }

  function render() {
    const board = $("#kanban-board");
    if (!state.projects.length) {
      board.outerHTML = emptyBoard("folder-kanban", "No project available", "You are not a member of any project yet.");
      return;
    }
    const canManage = state.projects.find((project) => project.id === state.projectId)?.can_manage;
    board.innerHTML = COLUMNS.map((column) => {
      const tasks = state.tasks.filter((task) => task.status === column.key);
      return `<section class="kanban-column" data-status="${column.key}" style="--col-color:${column.color};--col-bg:${column.bg}">
        <div class="kanban-col-head">
          <span class="kanban-col-icon"><i data-lucide="${column.icon}"></i></span>
          <strong>${column.label}</strong>
          <span class="kanban-col-count">${tasks.length}</span>
          ${
            canManage && column.key !== "completed"
              ? `<button class="kanban-col-add" type="button" data-add-task="${column.key}" title="Add task to ${column.label}" aria-label="Add task to ${column.label}"><i data-lucide="plus"></i></button>`
              : ""
          }
        </div>
        <div class="kanban-cards" data-dropzone="${column.key}">
          ${tasks.length ? tasks.map(cardHtml).join("") : `<div class="kanban-empty">No tasks in this stage</div>`}
        </div>
      </section>`;
    }).join("");
    $("#kanban-count").textContent = `${state.tasks.length} task${state.tasks.length === 1 ? "" : "s"} on board`;
    K.icons(board);
    bindDrag();
  }

  async function loadMembers() {
    const select = $("#kanban-assignee");
    state.members = [];
    if (!state.projectId) return;
    try {
      const data = await K.api(`/api/users?project_id=${state.projectId}`);
      state.members = data.users;
    } catch (error) {
      /* keep empty */
    }
    select.innerHTML =
      `<option value="">Everyone</option>` +
      state.members.map((member) => `<option value="${member.id}">${K.esc(member.name)}</option>`).join("");
  }

  async function loadTasks() {
    if (!state.projectId) return;
    const query = new URLSearchParams({ project_id: state.projectId, sort: "priority" });
    Object.entries(state.filters).forEach(([key, value]) => {
      if (value) query.set(key, value);
    });
    try {
      const data = await K.api(`/api/tasks?${query.toString()}`);
      state.tasks = data.tasks;
      render();
    } catch (error) {
      K.toast(error.message, { type: "error", title: "Board could not load" });
    }
  }

  async function loadProjects() {
    try {
      const data = await K.api("/api/projects");
      state.projects = data.projects.filter((project) => project.status !== "completed" || true);
    } catch (error) {
      K.toast(error.message, { type: "error" });
      return;
    }
    const select = $("#kanban-project");
    select.innerHTML = state.projects
      .map((project) => `<option value="${project.id}">${K.esc(project.name)}</option>`)
      .join("");
    if (!state.projects.length) {
      render();
      return;
    }
    const match = state.projects.find((project) => project.id === state.projectId);
    state.projectId = match ? match.id : preferredProject(state.projects).id;
    select.value = String(state.projectId);
    await loadMembers();
    await loadTasks();
  }

  function bindDrag() {
    const board = $("#kanban-board");
    board.querySelectorAll(".kanban-card").forEach((card) => {
      card.addEventListener("dragstart", (event) => {
        if (card.getAttribute("draggable") !== "true") {
          event.preventDefault();
          K.toast("You can only move tasks assigned to you.", { type: "info" });
          return;
        }
        event.dataTransfer.setData("text/plain", card.dataset.taskId);
        event.dataTransfer.effectAllowed = "move";
        requestAnimationFrame(() => card.classList.add("is-dragging"));
      });
      card.addEventListener("dragend", () => {
        card.classList.remove("is-dragging");
        board.querySelectorAll(".kanban-column").forEach((column) => column.classList.remove("is-drag-over"));
      });
      card.addEventListener("click", () => {
        KaryaTask.openDetail(Number(card.dataset.taskId), { onChange: loadTasks });
      });
    });

    board.querySelectorAll(".kanban-column").forEach((column) => {
      const zone = column.querySelector("[data-dropzone]");
      column.addEventListener("dragover", (event) => {
        event.preventDefault();
        event.dataTransfer.dropEffect = "move";
        column.classList.add("is-drag-over");
      });
      column.addEventListener("dragleave", (event) => {
        if (!column.contains(event.relatedTarget)) column.classList.remove("is-drag-over");
      });
      column.addEventListener("drop", async (event) => {
        event.preventDefault();
        column.classList.remove("is-drag-over");
        const taskId = Number(event.dataTransfer.getData("text/plain"));
        if (!taskId) return;
        const targetStatus = column.dataset.status;
        const task = state.tasks.find((row) => row.id === taskId);
        if (!task || task.status === targetStatus) return;
        if (targetStatus === "completed" && task.open_blockers > 0) {
          K.toast(
            `“${task.title}” is blocked by ${task.open_blockers} unfinished dependenc${task.open_blockers === 1 ? "y" : "ies"}. Complete the prerequisites first.`,
            { type: "error", title: "Cannot complete blocked task" }
          );
          return;
        }
        zone.style.opacity = "0.6";
        try {
          await K.api(`/api/tasks/${taskId}/status`, { method: "PATCH", body: { status: targetStatus } });
          K.toast(`“${task.title}” moved to ${K.LABELS.status[targetStatus]}.`);
          await loadTasks();
        } catch (error) {
          K.toast(error.message, { type: "error", title: "Move rejected" });
          await loadTasks();
        } finally {
          zone.style.opacity = "";
        }
      });
    });

    board.querySelectorAll("[data-add-task]").forEach((button) => {
      button.addEventListener("click", () => {
        KaryaTask.openForm({
          projectId: state.projectId,
          presetStatus: button.dataset.addTask,
          onSaved: loadTasks,
        });
      });
    });
  }

  $("#kanban-project")?.addEventListener("change", async (event) => {
    state.projectId = Number(event.target.value);
    const url = new URL(window.location.href);
    url.searchParams.set("project", state.projectId);
    window.history.replaceState({}, "", url);
    state.filters.assigned_to = "";
    $("#kanban-assignee").value = "";
    await loadMembers();
    await loadTasks();
  });
  $("#kanban-assignee")?.addEventListener("change", (event) => {
    state.filters.assigned_to = event.target.value;
    loadTasks();
  });
  $("#kanban-priority")?.addEventListener("change", (event) => {
    state.filters.priority = event.target.value;
    loadTasks();
  });
  const search = $("#kanban-search");
  search?.addEventListener(
    "input",
    K.debounce(() => {
      state.filters.q = search.value.trim();
      loadTasks();
    }, 220)
  );
  $("#kanban-refresh")?.addEventListener("click", (event) => {
    const button = event.currentTarget;
    button.disabled = true;
    loadTasks().finally(() => (button.disabled = false));
  });
  $("#kanban-new-task")?.addEventListener("click", () => {
    KaryaTask.openForm({ projectId: state.projectId, onSaved: loadTasks });
  });

  loadProjects();
})();
