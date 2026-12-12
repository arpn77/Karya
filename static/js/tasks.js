/* My Tasks: filtered task table and detail modal entry point. */
(function () {
  "use strict";

  const K = window.Karya;
  if (document.body.dataset.page !== "tasks") return;
  const { fmtDate, daysBetween } = K.dates;
  const $ = (selector, root) => (root || document).querySelector(selector);
  const params = new URLSearchParams(window.location.search);

  const state = {
    mine: true,
    filters: {
      q: "",
      project_id: params.get("project") || "",
      status: "",
      priority: "",
      assigned_to: "",
      overdue: false,
      sort: "due",
    },
    meta: null,
    openedTask: params.get("task"),
  };

  function emptyState(icon, title, text) {
    return `<div class="empty-state">
        <span class="empty-icon"><i data-lucide="${icon}"></i></span>
        <strong>${K.esc(title)}</strong>
        <p>${K.esc(text)}</p>
      </div>`;
  }

  function dueCell(task) {
    if (!task.due_date) return `<div class="due-cell"><span>—</span><small>No due date</small></div>`;
    const days = daysBetween(task.due_date);
    const relative = task.is_overdue
      ? `${Math.abs(days)}d overdue`
      : days === 0
        ? "Due today"
        : `in ${days}d`;
    return `<div class="due-cell ${task.is_overdue ? "is-overdue" : ""}">
        <span>${fmtDate(task.due_date, { day: "numeric", month: "short" })}</span>
        <small>${relative}</small>
      </div>`;
  }

  function renderSummary(tasks) {
    const open = tasks.filter((task) => task.status !== "completed");
    const cards = [
      { label: "Open in view", value: open.length, foot: `${tasks.length - open.length} completed`, icon: "list-todo", tone: "" },
      { label: "In progress", value: tasks.filter((task) => task.status === "in_progress").length, foot: "actively being worked", icon: "loader", tone: "is-amber" },
      { label: "In review", value: tasks.filter((task) => task.status === "in_review").length, foot: "awaiting sign-off", icon: "eye", tone: "" },
      { label: "Overdue", value: tasks.filter((task) => task.is_overdue).length, foot: "past their due date", icon: "alarm-clock", tone: "is-red" },
    ];
    $("#task-summary").innerHTML = cards
      .map(
        (card) => `<div class="mini-stat ${card.tone}">
          <span class="mini-stat-icon"><i data-lucide="${card.icon}"></i></span>
          <div><strong>${card.value}</strong><span>${K.esc(card.label)}</span></div>
        </div>`
      )
      .join("");
    K.icons($("#task-summary"));
  }

  function render(tasks) {
    renderSummary(tasks);
    const body = $("#task-table-body");
    const empty = $("#task-table-empty");
    $("#task-list-count").textContent = `${tasks.length} task${tasks.length === 1 ? "" : "s"}`;
    const projects = new Set(tasks.map((task) => task.project_id)).size;
    $("#task-list-subtitle").textContent = state.mine
      ? `Assigned to you${projects ? ` across ${projects} project${projects === 1 ? "" : "s"}` : ""}`
      : `All tasks you can access${projects ? ` across ${projects} project${projects === 1 ? "" : "s"}` : ""}`;

    if (!tasks.length) {
      body.innerHTML = "";
      empty.innerHTML = emptyState(
        "clipboard-check",
        "No tasks match this view",
        state.mine
          ? "Nothing is assigned to you with these filters. Switch to All tasks or clear a filter."
          : "Try a different search, status or assignee."
      );
      K.icons(empty);
      return;
    }
    empty.innerHTML = "";
    body.innerHTML = tasks
      .map(
        (task) => `<tr class="is-clickable ${task.is_overdue ? "row-alert" : ""}" data-task-id="${task.id}">
          <td class="task-cell">
            <strong>${K.esc(task.title)}</strong>
            <small>${K.esc(task.project_name)}</small>
            ${task.is_blocked ? `<span class="task-blocked-note"><i data-lucide="lock-keyhole"></i> Blocked by ${task.open_blockers} dependenc${task.open_blockers === 1 ? "y" : "ies"}</span>` : ""}
          </td>
          <td>
            ${
              task.assignee_name
                ? `<span class="assignee-cell">${K.avatar(task.assignee_name, task.assignee_color, "xs")}<span>${K.esc(task.assignee_name)}</span></span>`
                : `<span class="muted text-sm">Unassigned</span>`
            }
          </td>
          <td>${K.priorityBadge(task.priority)}</td>
          <td>${K.statusBadge(task.status)}</td>
          <td>${dueCell(task)}</td>
          <td class="effort-cell">${task.estimated_hours ? `<strong>${task.estimated_hours}h</strong>` : "—"}${task.actual_hours ? `<span class="muted"> / ${task.actual_hours}h actual</span>` : ""}</td>
          <td><button class="icon-btn" type="button" data-open-task="${task.id}" aria-label="Open ${K.esc(task.title)}"><i data-lucide="arrow-up-right"></i></button></td>
        </tr>`
      )
      .join("");
    K.icons(body);
  }

  function hasFilters() {
    const f = state.filters;
    return Boolean(f.q || f.status || f.priority || f.project_id || f.overdue || (!state.mine && f.assigned_to));
  }

  function toggleClear() {
    $("#clear-filters").hidden = !hasFilters();
  }

  async function load() {
    const query = new URLSearchParams();
    const f = state.filters;
    if (state.mine) query.set("mine", "1");
    if (f.q) query.set("q", f.q);
    if (f.project_id) query.set("project_id", f.project_id);
    if (f.status) query.set("status", f.status);
    if (f.priority) query.set("priority", f.priority);
    if (!state.mine && f.assigned_to) query.set("assigned_to", f.assigned_to);
    if (f.overdue) query.set("overdue", "1");
    if (f.sort) query.set("sort", f.sort);
    try {
      const data = await K.api(`/api/tasks?${query.toString()}`);
      render(data.tasks);
      return data.tasks.length;
    } catch (error) {
      K.toast(error.message, { type: "error", title: "Tasks could not load" });
      return 0;
    }
  }

  async function loadMeta() {
    try {
      state.meta = await K.api("/api/meta");
      const projectSelect = $("#task-project-filter");
      projectSelect.innerHTML =
        `<option value="">All projects</option>` +
        state.meta.projects
          .map(
            (project) =>
              `<option value="${project.id}" ${String(project.id) === String(state.filters.project_id) ? "selected" : ""}>${K.esc(project.name)}</option>`
          )
          .join("");
      const assigneeSelect = $("#task-assignee-filter");
      assigneeSelect.innerHTML =
        `<option value="">Anyone</option>` +
        state.meta.users
          .map((user) => `<option value="${user.id}">${K.esc(user.name)}</option>`)
          .join("");
    } catch (error) {
      K.toast(error.message, { type: "error" });
    }
  }

  function openTask(taskId) {
    window.KaryaTask.openDetail(Number(taskId), { onChange: load });
  }

  $$("[data-scope]").forEach((button) => {
    button.addEventListener("click", () => {
      state.mine = button.dataset.scope === "mine";
      $$("[data-scope]").forEach((node) => node.classList.toggle("is-active", node === button));
      $("#task-assignee-filter").classList.toggle("is-hidden", state.mine);
      toggleClear();
      load();
    });
  });

  function $$(selector) {
    return Array.from(document.querySelectorAll(selector));
  }

  const search = $("#task-search");
  search?.addEventListener(
    "input",
    K.debounce(() => {
      state.filters.q = search.value.trim();
      toggleClear();
      load();
    }, 220)
  );
  $("#task-project-filter")?.addEventListener("change", (event) => {
    state.filters.project_id = event.target.value;
    toggleClear();
    load();
  });
  $("#task-status-filter")?.addEventListener("change", (event) => {
    state.filters.status = event.target.value;
    toggleClear();
    load();
  });
  $("#task-priority-filter")?.addEventListener("change", (event) => {
    state.filters.priority = event.target.value;
    toggleClear();
    load();
  });
  $("#task-assignee-filter")?.addEventListener("change", (event) => {
    state.filters.assigned_to = event.target.value;
    toggleClear();
    load();
  });
  $("#task-sort")?.addEventListener("change", (event) => {
    state.filters.sort = event.target.value;
    load();
  });
  $("#overdue-toggle")?.addEventListener("click", (event) => {
    const button = event.currentTarget;
    state.filters.overdue = !state.filters.overdue;
    button.classList.toggle("is-active", state.filters.overdue);
    toggleClear();
    load();
  });
  $("#clear-filters")?.addEventListener("click", () => {
    Object.assign(state.filters, { q: "", project_id: "", status: "", priority: "", assigned_to: "", overdue: false });
    $("#task-search").value = "";
    $("#task-project-filter").value = "";
    $("#task-status-filter").value = "";
    $("#task-priority-filter").value = "";
    $("#task-assignee-filter").value = "";
    $("#overdue-toggle").classList.remove("is-active");
    toggleClear();
    load();
  });

  $("#new-task")?.addEventListener("click", () => {
    window.KaryaTask.openForm({
      projectId: state.filters.project_id ? Number(state.filters.project_id) : null,
      onSaved: load,
    });
  });

  $("#task-table-body")?.addEventListener("click", (event) => {
    const row = event.target.closest("tr[data-task-id]");
    if (!row) return;
    openTask(row.dataset.taskId);
  });

  async function boot() {
    await loadMeta();
    const count = await load();
    const unfiltered = !state.filters.q && !state.filters.project_id && !state.filters.status && !state.filters.priority && !state.filters.overdue;
    if (state.mine && count === 0 && unfiltered && !state.openedTask) {
      state.mine = false;
      $$("[data-scope]").forEach((node) => node.classList.toggle("is-active", node.dataset.scope === "all"));
      $("#task-assignee-filter").classList.remove("is-hidden");
      await load();
    }
    if (state.openedTask) {
      openTask(state.openedTask);
      const url = new URL(window.location.href);
      url.searchParams.delete("task");
      window.history.replaceState({}, "", url);
    }
  }

  boot();
})();
