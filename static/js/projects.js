/* Projects portfolio: filters plus project CRUD and membership. */
(function () {
  "use strict";

  const K = window.Karya;
  if (document.body.dataset.page !== "projects") return;
  const { fmtDate, daysBetween, todayISO } = K.dates;
  const $ = (selector, root) => (root || document).querySelector(selector);

  const state = {
    projects: [],
    meta: null,
    filters: { q: "", status: "", sort: "deadline" },
  };

  const PALETTE = [
    { accent: "#6b5cf6", soft: "#efebff" },
    { accent: "#3b82f6", soft: "#eaf2ff" },
    { accent: "#10b981", soft: "#e8f8f2" },
    { accent: "#f59e0b", soft: "#fff5e4" },
    { accent: "#ec4899", soft: "#fdecf5" },
    { accent: "#14b8a6", soft: "#e6fbf8" },
  ];

  function tone(id) {
    return PALETTE[Number(id) % PALETTE.length];
  }

  function emptyState(icon, title, text, action) {
    return `<div class="empty-state project-empty">
        <span class="empty-icon"><i data-lucide="${icon}"></i></span>
        <strong>${K.esc(title)}</strong>
        <p>${K.esc(text)}</p>
        ${action || ""}
      </div>`;
  }

  function riskLabel(level) {
    return K.LABELS.risk[level] || "Low Risk";
  }

  function cardHtml(project) {
    const color = tone(project.id);
    const members = project.members || [];
    const manager = members.find((member) => member.id === project.manager_id);
    const stack = members
      .slice(0, 4)
      .map((member) => K.avatar(member.name, member.avatar_color, "xs"))
      .join("");
    const extra = members.length - Math.min(4, members.length);
    const dueIn = daysBetween(project.deadline);
    const dueText = dueIn === null ? "No deadline" : dueIn < 0 ? `${Math.abs(dueIn)}d overdue` : dueIn === 0 ? "Due today" : `${dueIn}d left`;
    return `<article class="project-card" data-project-id="${project.id}" style="--project-accent:${color.accent};--project-soft:${color.soft}">
      <div class="project-card-top">
        <span class="project-mark">${K.esc(K.initials(project.name))}</span>
        <div class="project-card-tools">
          ${project.can_manage
            ? `<button class="icon-btn" type="button" data-action="edit" data-id="${project.id}" title="Edit project" aria-label="Edit ${K.esc(project.name)}"><i data-lucide="pencil"></i></button>
               <button class="icon-btn" type="button" data-action="delete" data-id="${project.id}" title="Delete project" aria-label="Delete ${K.esc(project.name)}"><i data-lucide="trash-2"></i></button>`
            : `<span class="badge badge-risk-${project.risk_level}">${K.esc(riskLabel(project.risk_level))}</span>`}
        </div>
      </div>
      <h3><a href="/projects/${project.id}">${K.esc(project.name)}</a></h3>
      <div class="project-manager">
        ${K.avatar(project.manager_name, project.manager_color, "xs")}
        <span>${K.esc(manager ? "Managed by " + project.manager_name : project.manager_name)}</span>
      </div>
      <p class="project-desc clamp-2">${K.esc(project.description || "No description has been added yet.")}</p>
      <div class="project-progress-block">
        <div class="project-progress-label"><span>Progress · ${project.completed_tasks}/${project.total_tasks} tasks</span><strong>${project.progress}%</strong></div>
        <div class="progress ${project.risk_level === "high" ? "is-red" : project.risk_level === "medium" ? "is-amber" : "is-green"}"><span style="width:${project.progress}%"></span></div>
      </div>
      <div class="project-meta-row">
        <i data-lucide="calendar-days"></i>
        <span>${fmtDate(project.deadline, { day: "numeric", month: "short", year: "numeric" })}</span>
        <span class="dot-sep"></span>
        <span>${K.esc(dueText)}</span>
        ${project.overdue_tasks ? `<span class="dot-sep"></span><span style="color:#d13b3b;font-weight:700">${project.overdue_tasks} overdue</span>` : ""}
      </div>
      <div class="project-card-foot">
        <div class="project-team">
          <span class="avatar-stack">${stack}${extra > 0 ? `<span class="avatar avatar-xs avatar-more">+${extra}</span>` : ""}</span>
          <span class="project-team-more">${members.length} member${members.length === 1 ? "" : "s"}</span>
        </div>
        <div class="flex gap-6">
          <span class="badge badge-risk-${project.risk_level}">${K.esc(riskLabel(project.risk_level))}</span>
          ${K.projectStatusBadge(project.status)}
        </div>
      </div>
    </article>`;
  }

  function render() {
    const grid = $("#project-grid");
    const count = $("#project-count");
    if (!state.projects.length) {
      grid.innerHTML = emptyState(
        "folder-kanban",
        state.filters.q || state.filters.status ? "No projects match this view" : "No projects yet",
        state.filters.q || state.filters.status
          ? "Try a different search term or clear the status filter."
          : "Create your first project to start planning work and tracking delivery.",
        document.body.dataset.userRole === "manager"
          ? `<button class="btn btn-primary btn-sm" type="button" data-open-new><i data-lucide="plus"></i> New project</button>`
          : ""
      );
    } else {
      grid.innerHTML = state.projects.map(cardHtml).join("");
    }
    count.textContent = state.projects.length
      ? `${state.projects.length} project${state.projects.length === 1 ? "" : "s"}`
      : "0 projects";
    K.icons(grid);
  }

  async function load() {
    const query = new URLSearchParams();
    if (state.filters.q) query.set("q", state.filters.q);
    if (state.filters.status) query.set("status", state.filters.status);
    if (state.filters.sort) query.set("sort", state.filters.sort);
    try {
      const data = await K.api(`/api/projects?${query.toString()}`);
      state.projects = data.projects;
      render();
    } catch (error) {
      K.toast(error.message, { type: "error", title: "Projects could not load" });
    }
  }

  async function loadMeta() {
    if (state.meta) return state.meta;
    state.meta = await K.api("/api/meta");
    return state.meta;
  }

  function memberPicker(users, selectedIds) {
    const selected = new Set((selectedIds || []).map(Number));
    return `<div class="member-picker">
      ${users
        .filter((user) => user.id !== K.user.id)
        .map(
          (user) => `<label class="member-option ${selected.has(user.id) ? "is-selected" : ""}">
            <input type="checkbox" name="member_ids[]" value="${user.id}" ${selected.has(user.id) ? "checked" : ""}>
            ${K.avatar(user.name, user.avatar_color, "xs")}
            <span class="member-option-copy">
              <strong>${K.esc(user.name)}</strong>
              <small>${K.esc(user.job_title || "Team member")}</small>
            </span>
            ${user.role === "manager" ? `<span class="badge badge-manager">Manager</span>` : ""}
          </label>`
        )
        .join("")}
    </div>`;
  }

  function formHtml(project, users) {
    const editing = Boolean(project);
    const selected = (project?.members || []).map((member) => member.id);
    const start = project?.start_date?.slice(0, 10) || todayISO();
    const end = project?.deadline?.slice(0, 10) || (() => {
      const date = new Date();
      date.setDate(date.getDate() + 30);
      return date.toISOString().slice(0, 10);
    })();
    const statuses = ["planning", "active", "on_hold"];
    if (editing) statuses.push("completed");
    return `<form id="project-form" novalidate>
      <div class="task-form-section">
        <h4><i data-lucide="folder-kanban"></i> Project details</h4>
        <div class="field mb-12">
          <label for="project-name">Project name</label>
          <input class="input" id="project-name" name="name" type="text" maxlength="160" required placeholder="e.g. Nova mobile release" value="${K.esc(project?.name || "")}" autofocus>
        </div>
        <div class="field">
          <label for="project-description">Description</label>
          <textarea class="textarea" id="project-description" name="description" maxlength="5000" placeholder="What outcome does this project deliver?">${K.esc(project?.description || "")}</textarea>
        </div>
      </div>
      <div class="task-form-section">
        <h4><i data-lucide="calendar-range"></i> Schedule & status</h4>
        <div class="field-grid">
          <div class="field">
            <label for="project-start">Start date</label>
            <input class="input" id="project-start" name="start_date" type="date" required value="${start}">
          </div>
          <div class="field">
            <label for="project-deadline">Deadline</label>
            <input class="input" id="project-deadline" name="deadline" type="date" required value="${end}">
          </div>
        </div>
        <div class="field mt-12">
          <label for="project-status">Status</label>
          <select class="select" id="project-status" name="status">
            ${statuses
              .map(
                (status) =>
                  `<option value="${status}" ${(project?.status || "planning") === status ? "selected" : ""}>${K.LABELS.projectStatus[status]}</option>`
              )
              .join("")}
          </select>
          ${editing ? `<span class="field-hint">A project can only be marked completed when every task is complete.</span>` : ""}
        </div>
      </div>
      <div class="task-form-section">
        <h4><i data-lucide="users-round"></i> Project team</h4>
        <p class="help-text mb-8">You are added automatically as the project manager. Select the teammates who should see this project.</p>
        ${memberPicker(users, selected)}
      </div>
    </form>`;
  }

  async function openForm(project) {
    let meta;
    try {
      meta = await loadMeta();
    } catch (error) {
      K.toast(error.message, { type: "error" });
      return;
    }
    const handle = K.openModal({
      title: project ? "Edit project" : "New project",
      subtitle: project ? `Update ${project.name}` : "Set up a new delivery initiative.",
      size: "md",
      body: formHtml(project, meta.users),
      footer: `<button class="btn btn-secondary" type="button" data-modal-close>Cancel</button>
               <button class="btn btn-primary" type="submit" form="project-form" id="project-save">${project ? "Save changes" : "Create project"}</button>`,
      onMount({ modal }) {
        const form = $("#project-form", modal);
        form.addEventListener("change", (event) => {
          const option = event.target.closest(".member-option");
          if (option) option.classList.toggle("is-selected", event.target.checked);
        });
        form.addEventListener("submit", async (event) => {
          event.preventDefault();
          const payload = K.serializeForm(form);
          const name = (payload.name || "").trim();
          if (!name) {
            K.toast("Give the project a name.", { type: "error" });
            return;
          }
          if (payload.deadline < payload.start_date) {
            K.toast("The deadline must be on or after the start date.", { type: "error" });
            return;
          }
          payload.member_ids = (payload.member_ids || []).map(Number);
          const button = $("#project-save", modal);
          K.setBusy(button, true, project ? "Saving…" : "Creating…");
          try {
            if (project) {
              await K.api(`/api/projects/${project.id}`, { method: "PUT", body: payload });
              K.toast("Project updated.");
            } else {
              await K.api("/api/projects", { method: "POST", body: payload });
              K.toast("Project created.");
            }
            handle.close();
            await load();
          } catch (error) {
            K.toast(error.message, { type: "error" });
            K.setBusy(button, false);
          }
        });
      },
    });
  }

  async function deleteProject(project) {
    const proceed = await K.confirm({
      title: `Delete “${project.name}”?`,
      message: project.total_tasks
        ? `This project has ${project.total_tasks} task${project.total_tasks === 1 ? "" : "s"}. Deleting it removes the project and all of its tasks, comments and dependencies.`
        : "This removes the project permanently. This action cannot be undone.",
      confirmLabel: "Delete project",
    });
    if (!proceed) return;
    try {
      await K.api(`/api/projects/${project.id}`, { method: "DELETE" });
      K.toast("Project deleted.");
      await load();
    } catch (error) {
      if (error.status === 409 && error.data?.requires_confirmation) {
        const typed = await K.confirm({
          title: "Confirm deletion",
          message: `Type the project name to confirm deleting ${project.name} and all of its tasks.`,
          confirmLabel: "Permanently delete",
          requireText: project.name,
          note: `Type “${project.name}”`,
        });
        if (!typed) return;
        try {
          await K.api(`/api/projects/${project.id}`, {
            method: "DELETE",
            body: { confirm_name: typed },
          });
          K.toast("Project deleted.");
          await load();
        } catch (secondError) {
          K.toast(secondError.message, { type: "error" });
        }
      } else {
        K.toast(error.message, { type: "error" });
      }
    }
  }

  const search = $("#project-search");
  search?.addEventListener(
    "input",
    K.debounce(() => {
      state.filters.q = search.value.trim();
      load();
    }, 220)
  );
  $("#project-status-filter")?.addEventListener("change", (event) => {
    state.filters.status = event.target.value;
    load();
  });
  $("#project-sort")?.addEventListener("change", (event) => {
    state.filters.sort = event.target.value;
    load();
  });
  $("#new-project")?.addEventListener("click", () => openForm(null));

  $("#project-grid")?.addEventListener("click", (event) => {
    const openNew = event.target.closest("[data-open-new]");
    if (openNew) {
      openForm(null);
      return;
    }
    const action = event.target.closest("[data-action]");
    if (!action) return;
    const project = state.projects.find((row) => row.id === Number(action.dataset.id));
    if (!project) return;
    if (action.dataset.action === "edit") openForm(project);
    if (action.dataset.action === "delete") deleteProject(project);
  });

  load();
})();
