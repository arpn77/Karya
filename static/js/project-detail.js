/* Project detail: hero, tabs, team management and risk summary. */
(function () {
  "use strict";

  const K = window.Karya;
  const $ = (selector, root) => (root || document).querySelector(selector);
  const { fmtDate, fmtDateFull, timeAgo, daysBetween, todayISO } = K.dates;

  const pathParts = window.location.pathname.split("/").filter(Boolean);
  const projectId = Number(pathParts[pathParts.length - 1]);
  if (!projectId) return;

  const state = { detail: null, tasks: [], tab: "overview", allUsers: null };

  function emptyState(icon, title, text) {
    return `<div class="empty-state" style="padding:34px 16px">
        <span class="empty-icon"><i data-lucide="${icon}"></i></span>
        <strong>${K.esc(title)}</strong>
        <p>${K.esc(text)}</p>
      </div>`;
  }

  function renderHero() {
    const { project, members, risk, task_counts, can_manage } = state.detail;
    const dueIn = daysBetween(project.deadline);
    const dueText = dueIn < 0 ? `${Math.abs(dueIn)} days overdue` : dueIn === 0 ? "Due today" : `${dueIn} days remaining`;
    const stack = members
      .slice(0, 5)
      .map((member) => K.avatar(member.name, member.avatar_color, "sm"))
      .join("");
    $("#detail-hero").innerHTML = `
      <div class="detail-hero-top">
        <div class="detail-title-block">
          <div class="detail-title-row">
            <h1>${K.esc(project.name)}</h1>
            ${K.projectStatusBadge(project.status)}
            ${K.riskBadge(risk.level, risk.label)}
          </div>
          <p class="detail-desc">${K.esc(project.description || "No project description has been added yet.")}</p>
          <div class="detail-meta">
            <span class="chip">${K.avatar(project.manager_name, project.manager_color, "xs")} ${K.esc(project.manager_name)}</span>
            <span class="chip"><i data-lucide="calendar-days"></i> ${fmtDateFull(project.start_date)} → ${fmtDateFull(project.deadline)}</span>
            <span class="chip"><i data-lucide="users-round"></i> ${members.length} member${members.length === 1 ? "" : "s"}</span>
            <span class="chip ${dueIn < 0 ? "is-alert" : dueIn <= 5 ? "is-warn" : ""}"><i data-lucide="clock"></i> ${K.esc(dueText)}</span>
          </div>
        </div>
        <div class="detail-actions">
          <a class="btn btn-secondary" href="/kanban?project=${project.id}"><i data-lucide="columns-3"></i> Board</a>
          <a class="btn btn-secondary" href="/pulse?project=${project.id}"><i data-lucide="activity"></i> Pulse</a>
          ${can_manage ? `<button class="btn btn-secondary" type="button" data-edit-project><i data-lucide="pencil"></i> Edit</button>
          <button class="btn btn-primary" type="button" data-add-task><i data-lucide="plus"></i> Add task</button>` : ""}
        </div>
      </div>
      <div class="detail-hero-bottom">
        <div class="detail-progress">
          <div class="detail-progress-top"><span>Delivery progress</span><strong>${project.progress}%</strong></div>
          <div class="progress progress-lg ${risk.level === "high" ? "is-red" : risk.level === "medium" ? "is-amber" : "is-green"}"><span style="width:${project.progress}%"></span></div>
        </div>
        <div class="detail-stats">
          <div class="detail-stat"><strong>${task_counts.total}</strong><span>Tasks</span></div>
          <div class="detail-stat"><strong>${task_counts.completed}</strong><span>Completed</span></div>
          <div class="detail-stat ${task_counts.overdue ? "is-danger" : ""}"><strong>${task_counts.overdue}</strong><span>Overdue</span></div>
          <div class="detail-stat"><strong>${risk.score}</strong><span>Risk score</span></div>
        </div>
        <div class="detail-team"><span class="avatar-stack">${stack}</span></div>
      </div>`;
    $("[data-add-task]", $("#detail-hero"))?.addEventListener("click", addTask);
    $("[data-edit-project]", $("#detail-hero"))?.addEventListener("click", openEdit);
    K.icons($("#detail-hero"));
  }

  function renderCounts() {
    const taskCount = $('[data-tab-count="tasks"]');
    const teamCount = $('[data-tab-count="team"]');
    if (taskCount) taskCount.textContent = state.detail.task_counts.total;
    if (teamCount) teamCount.textContent = state.detail.members.length;
  }

  function overviewHtml() {
    const { project, members, risk } = state.detail;
    const openTasks = state.tasks.filter((task) => task.status !== "completed").slice(0, 6);
    return `<div class="detail-grid">
      <div>
        <div class="card card-pad mb-16">
          <div class="flex-between mb-12"><h2 style="font-size:14px">About this project</h2>${K.projectStatusBadge(project.status)}</div>
          <p class="text-sm" style="line-height:1.7;color:var(--ink-soft)">${K.esc(project.description || "No description has been added yet.")}</p>
          <div class="info-list mt-16">
            <div class="info-row"><span>Project manager</span><strong>${K.esc(project.manager_name)}</strong></div>
            <div class="info-row"><span>Timeline</span><strong>${fmtDateFull(project.start_date)} → ${fmtDateFull(project.deadline)}</strong></div>
            <div class="info-row"><span>Task progress</span><strong>${project.completed_tasks} of ${project.total_tasks} completed</strong></div>
            <div class="info-row"><span>Overdue tasks</span><strong style="${project.overdue_tasks ? "color:#d13b3b" : ""}">${project.overdue_tasks}</strong></div>
            <div class="info-row"><span>Created</span><strong>${fmtDateFull(project.created_at)}</strong></div>
          </div>
        </div>
        <div class="card card-pad">
          <div class="flex-between mb-12">
            <h2 style="font-size:14px">Open work</h2>
            <button class="text-btn" type="button" data-goto-tasks>View all tasks</button>
          </div>
          <div class="detail-task-list">
            ${
              openTasks.length
                ? openTasks
                    .map(
                      (task) => `<div class="detail-task" data-open-task="${task.id}" style="cursor:pointer">
                        <span class="detail-task-check ${task.status === "completed" ? "is-done" : ""}"><i data-lucide="check"></i></span>
                        <span class="detail-task-copy">
                          <strong>${K.esc(task.title)}</strong>
                          <small>${K.esc(task.assignee_name || "Unassigned")} · due ${fmtDate(task.due_date)}${task.open_blockers ? " · blocked" : ""}</small>
                        </span>
                        ${K.priorityBadge(task.priority)}
                        ${K.statusBadge(task.status)}
                      </div>`
                    )
                    .join("")
                : emptyState("circle-check-big", "No open tasks", "Every task in this project is complete.")
            }
          </div>
        </div>
      </div>
      <div>
        <div class="card card-pad mb-16">
          <div class="flex-between mb-12">
            <h2 style="font-size:14px">Delivery risk</h2>
            ${K.riskBadge(risk.level, risk.label)}
          </div>
          <div class="risk-factor mb-12">
            <div class="risk-factor-top"><strong>Risk score</strong><b>${risk.score}/100</b></div>
            <div class="progress ${risk.level === "high" ? "is-red" : risk.level === "medium" ? "is-amber" : "is-green"}"><span style="width:${risk.score}%"></span></div>
          </div>
          <div class="risk-factors">
            ${risk.factors
              .map(
                (factor) => `<div class="risk-factor">
                  <div class="risk-factor-top"><strong>${K.esc(factor.label)}</strong><span>${factor.weight}% weight</span><b>${factor.points} pts</b></div>
                  <div class="risk-factor-bar"><i class="is-${factor.key}" style="width:${Math.min(100, factor.points / factor.weight * 100)}%"></i></div>
                </div>`
              )
              .join("")}
          </div>
          <div class="risk-reasons mt-12">
            ${risk.reasons.slice(0, 2).map((reason) => `<div class="risk-reason"><i data-lucide="circle-alert"></i><span>${K.esc(reason)}</span></div>`).join("")}
          </div>
          <a class="btn btn-soft btn-sm btn-block" href="/pulse?project=${project.id}"><i data-lucide="activity"></i> Open Karya Pulse analysis</a>
        </div>
        <div class="card card-pad">
          <div class="flex-between mb-12"><h2 style="font-size:14px">Project team</h2><button class="text-btn" type="button" data-goto-team>Manage</button></div>
          <div class="member-manage-list">
            ${members
              .map(
                (member) => `<div class="member-manage-item">
                  ${K.avatar(member.name, member.avatar_color, "sm")}
                  <span class="member-manage-copy"><strong>${K.esc(member.name)}</strong><small>${K.esc(member.job_title || "Team member")}</small></span>
                  ${member.role === "manager" || member.project_role === "manager" ? `<span class="badge badge-manager">Manager</span>` : `<span class="badge badge-member">Member</span>`}
                </div>`
              )
              .join("")}
          </div>
        </div>
      </div>
    </div>`;
  }

  function tasksHtml() {
    const canManage = state.detail.can_manage;
    return `<div class="flex-between mb-16">
        <div>
          <h2 style="font-size:14px">Project tasks</h2>
          <p class="help-text">${state.tasks.length} task${state.tasks.length === 1 ? "" : "s"} · ${state.detail.task_counts.overdue} overdue</p>
        </div>
        ${canManage ? `<button class="btn btn-primary btn-sm" type="button" data-add-task><i data-lucide="plus"></i> Add task</button>` : ""}
      </div>
      <div class="detail-task-list">
        ${
          state.tasks.length
            ? state.tasks
                .map(
                  (task) => `<div class="detail-task" data-open-task="${task.id}" style="cursor:pointer">
                    <span class="detail-task-check ${task.status === "completed" ? "is-done" : ""}"><i data-lucide="check"></i></span>
                    <span class="detail-task-copy">
                      <strong>${K.esc(task.title)}</strong>
                      <small>${K.esc(task.assignee_name || "Unassigned")} · due ${fmtDate(task.due_date)} · ${task.estimated_hours || 0}h estimate${task.is_blocked ? " · blocked" : ""}</small>
                    </span>
                    ${K.priorityBadge(task.priority)}
                    ${K.statusBadge(task.status)}
                    <span class="icon-btn" style="width:26px;height:26px"><i data-lucide="chevron-right"></i></span>
                  </div>`
                )
                .join("")
            : emptyState("list-checks", "No tasks yet", "Add the first task to start tracking delivery.")
        }
      </div>`;
  }

  async function teamHtml() {
    const { members, can_manage, project } = state.detail;
    let addForm = "";
    if (can_manage) {
      try {
        if (!state.allUsers) state.allUsers = (await K.api("/api/users")).users;
        const memberIds = new Set(members.map((member) => member.id));
        const candidates = state.allUsers.filter((user) => !memberIds.has(user.id));
        addForm = `<div class="soft-panel mt-16">
            <div class="field">
              <label for="add-member-select">Add a teammate</label>
              <div class="dependency-add">
                <select class="select" id="add-member-select" ${candidates.length ? "" : "disabled"}>
                  ${candidates.length ? candidates.map((user) => `<option value="${user.id}">${K.esc(user.name)} · ${K.esc(user.job_title || "Team member")}</option>`).join("") : `<option value="">Everyone is already on this project</option>`}
                </select>
                <button class="btn btn-soft" type="button" data-add-member ${candidates.length ? "" : "disabled"}><i data-lucide="user-plus"></i> Add</button>
              </div>
            </div>
            <p class="help-text mt-8">Members can view the project, comment and update their own tasks. Managers own project changes.</p>
          </div>`;
      } catch (error) {
        addForm = `<p class="help-text mt-12">${K.esc(error.message)}</p>`;
      }
    }
    return `<div class="flex-between mb-16">
        <div><h2 style="font-size:14px">Project team</h2><p class="help-text">${members.length} member${members.length === 1 ? "" : "s"} · manager ${K.esc(project.manager_name)}</p></div>
      </div>
      <div class="member-manage-list">
        ${members
          .map(
            (member) => `<div class="member-manage-item">
              ${K.avatar(member.name, member.avatar_color, "sm")}
              <span class="member-manage-copy">
                <strong>${K.esc(member.name)}${member.id === K.user.id ? " (you)" : ""}</strong>
                <small>${K.esc(member.job_title || "Team member")} · ${member.weekly_capacity}h/week</small>
              </span>
              ${member.project_role === "manager" ? `<span class="badge badge-manager">Manager</span>` : `<span class="badge badge-member">Member</span>`}
              ${
                can_manage && member.id !== project.manager_id
                  ? `<button class="icon-btn" type="button" data-remove-member="${member.id}" title="Remove from project" aria-label="Remove ${K.esc(member.name)}"><i data-lucide="user-minus"></i></button>`
                  : ""
              }
            </div>`
          )
          .join("")}
      </div>
      ${addForm}`;
  }

  function activityHtml() {
    const activity = state.detail.activity || [];
    return `<h2 style="font-size:14px" class="mb-12">Project activity</h2>
      <div class="activity-list">
        ${
          activity.length
            ? activity
                .map(
                  (row) => `<div class="activity-item">
                    <span class="activity-icon"><i data-lucide="history"></i></span>
                    <div class="activity-copy">
                      <p>${K.esc(row.details)}</p>
                      <time>${K.esc(row.user_name || "System")} · ${timeAgo(row.created_at)}</time>
                    </div>
                  </div>`
                )
                .join("")
            : emptyState("history", "No activity yet", "Project changes will be recorded here.")
        }
      </div>`;
  }

  async function renderTab() {
    const panel = $("#detail-panel");
    let html = "";
    if (state.tab === "overview") html = overviewHtml();
    else if (state.tab === "tasks") html = tasksHtml();
    else if (state.tab === "team") html = await teamHtml();
    else html = activityHtml();
    panel.innerHTML = html;
    K.icons(panel);

    panel.querySelectorAll("[data-open-task]").forEach((row) =>
      row.addEventListener("click", () => {
        KaryaTask.openDetail(Number(row.dataset.openTask), { onChange: reload });
      })
    );
    panel.querySelectorAll("[data-goto-tasks]").forEach((button) =>
      button.addEventListener("click", () => switchTab("tasks"))
    );
    panel.querySelectorAll("[data-goto-team]").forEach((button) =>
      button.addEventListener("click", () => switchTab("team"))
    );
    panel.querySelectorAll("[data-add-task]").forEach((button) => button.addEventListener("click", addTask));
    panel.querySelector("[data-add-member]")?.addEventListener("click", addMember);
    panel.querySelectorAll("[data-remove-member]").forEach((button) =>
      button.addEventListener("click", () => removeMember(Number(button.dataset.removeMember)))
    );
  }

  function switchTab(tab) {
    state.tab = tab;
    document.querySelectorAll("#detail-tabs .tab").forEach((button) =>
      button.classList.toggle("is-active", button.dataset.tab === tab)
    );
    renderTab();
  }

  function addTask() {
    KaryaTask.openForm({ projectId, onSaved: reload });
  }

  async function addMember() {
    const select = $("#add-member-select");
    if (!select || !select.value) return;
    const button = $("[data-add-member]");
    K.setBusy(button, true, "Adding…");
    try {
      await K.api(`/api/projects/${projectId}/members`, {
        method: "POST",
        body: { user_id: Number(select.value) },
      });
      K.toast("Member added to the project.");
      state.allUsers = null;
      await reload();
    } catch (error) {
      K.toast(error.message, { type: "error" });
      K.setBusy(button, false);
    }
  }

  async function removeMember(memberId) {
    const member = state.detail.members.find((row) => row.id === memberId);
    const confirmed = await K.confirm({
      title: `Remove ${member?.name || "this member"}?`,
      message: "They will lose access to this project. Their open tasks must be reassigned first.",
      confirmLabel: "Remove from project",
    });
    if (!confirmed) return;
    try {
      await K.api(`/api/projects/${projectId}/members/${memberId}`, { method: "DELETE" });
      K.toast("Member removed.");
      await reload();
    } catch (error) {
      K.toast(error.message, { type: "error" });
    }
  }

  function openEdit() {
    const project = state.detail.project;
    const statuses = ["planning", "active", "on_hold", "completed"];
    const handle = K.openModal({
      title: "Edit project",
      subtitle: "Update the plan, schedule and status.",
      size: "md",
      body: `<form id="project-edit-form">
        <div class="field mb-12"><label for="edit-name">Project name</label>
          <input class="input" id="edit-name" name="name" type="text" maxlength="160" required value="${K.esc(project.name)}" autofocus>
        </div>
        <div class="field mb-12"><label for="edit-description">Description</label>
          <textarea class="textarea" id="edit-description" name="description" maxlength="5000">${K.esc(project.description || "")}</textarea>
        </div>
        <div class="field-grid">
          <div class="field"><label for="edit-start">Start date</label><input class="input" id="edit-start" name="start_date" type="date" required value="${project.start_date?.slice(0, 10) || todayISO()}"></div>
          <div class="field"><label for="edit-deadline">Deadline</label><input class="input" id="edit-deadline" name="deadline" type="date" required value="${project.deadline?.slice(0, 10) || ""}"></div>
        </div>
        <div class="field mt-12"><label for="edit-status">Status</label>
          <select class="select" id="edit-status" name="status">
            ${statuses.map((status) => `<option value="${status}" ${project.status === status ? "selected" : ""}>${K.LABELS.projectStatus[status]}</option>`).join("")}
          </select>
          <span class="field-hint">A project can only be completed when all of its tasks are complete.</span>
        </div>
      </form>`,
      footer: `<button class="btn btn-secondary" type="button" data-modal-close>Cancel</button>
               <button class="btn btn-primary" type="submit" form="project-edit-form" id="edit-save">Save changes</button>`,
      onMount({ modal }) {
        const form = $("#project-edit-form", modal);
        form.addEventListener("submit", async (event) => {
          event.preventDefault();
          const payload = K.serializeForm(form);
          if (!payload.name.trim()) {
            K.toast("Give the project a name.", { type: "error" });
            return;
          }
          if (payload.deadline < payload.start_date) {
            K.toast("The deadline must be on or after the start date.", { type: "error" });
            return;
          }
          const button = $("#edit-save", modal);
          K.setBusy(button, true, "Saving…");
          try {
            await K.api(`/api/projects/${projectId}`, { method: "PUT", body: payload });
            K.toast("Project updated.");
            handle.close();
            await reload();
          } catch (error) {
            K.toast(error.message, { type: "error" });
            K.setBusy(button, false);
          }
        });
      },
    });
  }

  async function reload() {
    try {
      const [detail, tasks] = await Promise.all([
        K.api(`/api/projects/${projectId}`),
        K.api(`/api/tasks?project_id=${projectId}&sort=due`),
      ]);
      state.detail = detail;
      state.tasks = tasks.tasks;
      renderHero();
      renderCounts();
      await renderTab();
    } catch (error) {
      K.toast(error.message, { type: "error", title: "Project could not load" });
    }
  }

  document.querySelectorAll("#detail-tabs .tab").forEach((button) =>
    button.addEventListener("click", () => switchTab(button.dataset.tab))
  );

  reload();
})();
