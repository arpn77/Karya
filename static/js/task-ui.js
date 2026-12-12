/* Shared task detail modal and task create/edit form. */
(function () {
  "use strict";

  const K = window.Karya;
  const { fmtDate, fmtDateFull, timeAgo, todayISO, daysBetween } = K.dates;
  const $ = (selector, root) => (root || document).querySelector(selector);
  const $$ = (selector, root) => Array.from((root || document).querySelectorAll(selector));

  function emptyState(icon, title, text) {
    return `<div class="empty-state" style="padding:30px 16px">
        <span class="empty-icon" style="width:44px;height:44px"><i data-lucide="${icon}"></i></span>
        <strong>${K.esc(title)}</strong>
        <p>${K.esc(text)}</p>
      </div>`;
  }

  function dueChip(task) {
    if (!task.due_date) return `<span class="chip"><i data-lucide="calendar-x"></i> No due date</span>`;
    const days = daysBetween(task.due_date);
    const overdue = task.is_overdue;
    const label = overdue
      ? `Overdue · ${fmtDate(task.due_date)}`
      : days === 0
        ? "Due today"
        : `${fmtDate(task.due_date)} · ${days}d`;
    return `<span class="chip ${overdue ? "is-alert" : days <= 2 ? "is-warn" : ""}"><i data-lucide="calendar-days"></i> ${K.esc(label)}</span>`;
  }

  /* ------------------------------------------------------------------ */
  /* Task detail                                                         */
  /* ------------------------------------------------------------------ */
  function openDetail(taskId, options) {
    const settings = Object.assign({ onChange: null }, options || {});
    let data = null;
    let activeTab = "details";

    const handle = K.openModal({
      size: "lg",
      hero: `<div class="task-hero" data-hero><div class="skeleton skeleton-line" style="width:60%;height:18px"></div></div>`,
      body: `<div class="task-tabs" data-tabs></div><div class="task-tab-body" data-panel></div>`,
      footer: `<div class="left" data-foot-left></div>
               <button class="btn btn-secondary" type="button" data-modal-close>Close</button>
               <button class="btn btn-primary" type="button" data-edit-task hidden><i data-lucide="pencil"></i> Edit task</button>`,
      onMount({ modal }) {
        load();
      },
    });

    const modal = handle.modal;

    function notifyChange() {
      if (typeof settings.onChange === "function") settings.onChange();
    }

    async function load() {
      try {
        const result = await K.api(`/api/tasks/${taskId}`);
        if (result.task.can_manage) {
          try {
            const list = await K.api(`/api/tasks?project_id=${result.task.project_id}`);
            result.project_tasks = list.tasks;
          } catch (error) {
            result.project_tasks = [];
          }
        } else {
          result.project_tasks = [];
        }
        data = result;
        renderShell();
        renderTab();
      } catch (error) {
        K.toast(error.message, { type: "error", title: "Task could not load" });
        handle.close();
      }
    }

    function renderShell() {
      const task = data.task;
      const blocked = data.blockers.length
        ? `<div class="task-blocked-alert">
             <i data-lucide="lock-keyhole"></i>
             <div><strong>Blocked by ${data.blockers.length} unfinished dependenc${data.blockers.length === 1 ? "y" : "ies"}:</strong>
             ${data.blockers.map((blocker) => K.esc(blocker.title)).join(", ")}.
             This task cannot be completed until those tasks are done.</div>
           </div>`
        : "";
      $("[data-hero]", modal).innerHTML = `
        <div class="task-hero-top">
          <span class="task-hero-icon"><i data-lucide="list-checks"></i></span>
          <div style="min-width:0">
            <h2>${K.esc(task.title)}</h2>
            <div class="task-hero-meta">
              ${K.statusBadge(task.status)}
              ${K.priorityBadge(task.priority)}
              <a class="chip" href="/projects/${task.project_id}"><i data-lucide="folder-kanban"></i> ${K.esc(task.project_name)}</a>
              ${dueChip(task)}
              ${task.is_blocked ? `<span class="chip is-alert"><i data-lucide="lock-keyhole"></i> Blocked</span>` : ""}
            </div>
          </div>
          <button class="modal-close" type="button" data-modal-close aria-label="Close dialog"><i data-lucide="x"></i></button>
        </div>
        ${blocked}`;
      $("[data-modal-close]", $("[data-hero]", modal)).addEventListener("click", () => handle.close());

      const tabs = [
        { key: "details", label: "Details", icon: "file-text" },
        { key: "comments", label: "Comments", icon: "message-square", count: data.comments.length },
        { key: "dependencies", label: "Dependencies", icon: "git-branch", count: data.dependencies.length },
        { key: "activity", label: "Activity", icon: "history" },
      ];
      $("[data-tabs]", modal).innerHTML = `<div class="tabs">${tabs
        .map(
          (tab) => `<button class="tab ${tab.key === activeTab ? "is-active" : ""}" type="button" data-tab="${tab.key}">
            <i data-lucide="${tab.icon}"></i>${tab.label}
            ${tab.count !== undefined ? `<span class="tab-count" data-tab-count="${tab.key}">${tab.count}</span>` : ""}
          </button>`
        )
        .join("")}</div>`;
      $$("[data-tab]", modal).forEach((button) =>
        button.addEventListener("click", () => {
          activeTab = button.dataset.tab;
          $$("[data-tab]", modal).forEach((node) => node.classList.toggle("is-active", node === button));
          renderTab();
        })
      );

      const footLeft = $("[data-foot-left]", modal);
      footLeft.innerHTML = data.task.can_manage
        ? `<button class="btn btn-danger btn-sm" type="button" data-delete-task><i data-lucide="trash-2"></i> Delete</button>`
        : "";
      $("[data-delete-task]", modal)?.addEventListener("click", deleteTask);
      const editButton = $("[data-edit-task]", modal);
      editButton.hidden = !data.task.can_manage;
      editButton.onclick = () => {
        handle.close();
        openForm({
          task: Object.assign({}, data.task, {
            dependency_ids: data.dependencies.map((dependency) => dependency.id),
          }),
          onSaved: () => {
            notifyChange();
            openDetail(taskId, settings);
          },
        });
      };
      K.icons(modal);
    }

    function renderTab() {
      const panel = $("[data-panel]", modal);
      const task = data.task;
      if (activeTab === "details") {
        const info = [
          { label: "Assignee", value: task.assignee_name ? `${K.avatar(task.assignee_name, task.assignee_color, "xs")} ${K.esc(task.assignee_name)}` : "Unassigned" },
          { label: "Project", value: K.esc(task.project_name) },
          { label: "Priority", value: K.priorityBadge(task.priority) },
          { label: "Status", value: K.statusBadge(task.status) },
          { label: "Start date", value: fmtDateFull(task.start_date) },
          { label: "Due date", value: fmtDateFull(task.due_date) },
          { label: "Estimated", value: task.estimated_hours ? `${task.estimated_hours}h` : "—" },
          { label: "Actual", value: task.actual_hours !== null && task.actual_hours !== undefined ? `${task.actual_hours}h` : "—" },
          { label: "Created", value: fmtDateFull(task.created_at) },
        ];
        panel.innerHTML = `
          <div class="task-description">${K.esc(task.description || "No description has been added to this task yet.")}</div>
          <div class="task-info-grid">
            ${info.map((item) => `<div class="task-info-item"><span>${item.label}</span><strong>${item.value}</strong></div>`).join("")}
          </div>
          ${
            task.can_edit
              ? `<div class="task-quick-update">
                   <div class="field" style="max-width:170px">
                     <label for="quick-status">Update status</label>
                     <select class="select" id="quick-status">
                       ${Object.entries(K.LABELS.status)
                         .map(([key, label]) => `<option value="${key}" ${task.status === key ? "selected" : ""}>${label}</option>`)
                         .join("")}
                     </select>
                   </div>
                   <div class="field" style="max-width:130px">
                     <label for="quick-hours">Actual hours</label>
                     <input class="input" id="quick-hours" type="number" min="0" step="0.5" value="${task.actual_hours ?? ""}" placeholder="0">
                   </div>
                   <button class="btn btn-primary" type="button" data-quick-save><i data-lucide="check"></i> Save</button>
                 </div>
                 <p class="help-text mt-8">${task.can_manage ? "You can update status and effort quickly, or open Edit task for every field." : "Team members can update the status and actual effort of their own tasks."}</p>`
              : ""
          }`;
        $("[data-quick-save]", panel)?.addEventListener("click", async (event) => {
          const status = $("#quick-status", panel).value;
          const hours = $("#quick-hours", panel).value;
          const button = event.currentTarget;
          K.setBusy(button, true, "Saving…");
          try {
            if (status !== task.status) {
              await K.api(`/api/tasks/${task.id}/status`, { method: "PATCH", body: { status } });
            }
            if (hours !== "" && Number(hours) !== task.actual_hours) {
              await K.api(`/api/tasks/${task.id}`, { method: "PUT", body: { actual_hours: Number(hours) } });
            }
            K.toast("Task updated.");
            notifyChange();
            await load();
          } catch (error) {
            K.toast(error.message, { type: "error" });
            K.setBusy(button, false);
          }
        });
      } else if (activeTab === "comments") {
        panel.innerHTML = `
          <form class="comment-form" data-comment-form>
            ${K.avatar(K.user.name, K.user.color, "sm")}
            <div style="flex:1">
              <textarea class="textarea" name="body" maxlength="2000" placeholder="Add context, a decision or a blocker…" required></textarea>
            </div>
            <button class="btn btn-primary" type="submit"><i data-lucide="send"></i> Post</button>
          </form>
          <div class="comment-list" data-comment-list>
            ${
              data.comments.length
                ? data.comments
                    .map(
                      (comment) => `<div class="comment-item">
                        ${K.avatar(comment.name, comment.avatar_color, "sm")}
                        <div class="comment-body">
                          <div class="comment-head"><strong>${K.esc(comment.name)}</strong><time>${timeAgo(comment.created_at)}</time></div>
                          <p>${K.esc(comment.body)}</p>
                        </div>
                      </div>`
                    )
                    .join("")
                : `<div class="comment-empty">No comments yet. Start the discussion above.</div>`
            }
          </div>`;
        $("[data-comment-form]", panel).addEventListener("submit", async (event) => {
          event.preventDefault();
          const form = event.currentTarget;
          const body = form.body.value.trim();
          if (!body) return;
          const button = $("button[type=submit]", form);
          K.setBusy(button, true, "Posting…");
          try {
            await K.api(`/api/tasks/${task.id}/comments`, { method: "POST", body: { body } });
            K.toast("Comment added.");
            notifyChange();
            await load();
          } catch (error) {
            K.toast(error.message, { type: "error" });
            K.setBusy(button, false);
          }
        });
      } else if (activeTab === "dependencies") {
        const depOptions = data.project_tasks || [];
        panel.innerHTML = `
          <div class="dependency-section-title"><strong>Depends on</strong><span>${data.dependencies.length} prerequisite${data.dependencies.length === 1 ? "" : "s"}</span></div>
          <div class="dependency-list">
            ${
              data.dependencies.length
                ? data.dependencies
                    .map(
                      (dependency) => `<div class="dependency-item">
                        <span class="dependency-item-copy">
                          <strong>${K.esc(dependency.title)}</strong>
                          <small>${K.esc(dependency.assignee_name || "Unassigned")} · due ${fmtDate(dependency.due_date)}</small>
                        </span>
                        ${K.statusBadge(dependency.status)}
                        ${
                          task.can_manage
                            ? `<button class="icon-btn" type="button" data-remove-dependency="${dependency.id}" aria-label="Remove dependency"><i data-lucide="x"></i></button>`
                            : ""
                        }
                      </div>`
                    )
                    .join("")
                : `<div class="dep-list-empty" style="margin-bottom:10px">This task has no prerequisites.</div>`
            }
          </div>
          ${
            task.can_manage
              ? `<div class="dependency-add">
                   <select class="select" data-dependency-select>
                     <option value="">Add a prerequisite…</option>
                     ${depOptions
                       .filter((item) => item.id !== task.id && !data.dependencies.some((dependency) => dependency.id === item.id))
                       .map((item) => `<option value="${item.id}">${K.esc(item.title)}</option>`)
                       .join("")}
                   </select>
                   <button class="btn btn-soft" type="button" data-add-dependency><i data-lucide="plus"></i> Add</button>
                 </div>
                 <p class="help-text mt-8">Circular dependencies are rejected by the server. A blocked task cannot be completed until every prerequisite is complete.</p>`
              : ""
          }
          <div class="dependency-section-title mt-20"><strong>Blocks</strong><span>${data.dependents.length} downstream task${data.dependents.length === 1 ? "" : "s"}</span></div>
          <div class="dependency-list">
            ${
              data.dependents.length
                ? data.dependents
                    .map(
                      (dependent) => `<div class="dependency-item">
                        <span class="dependency-item-copy">
                          <strong>${K.esc(dependent.title)}</strong>
                          <small>${K.esc(dependent.assignee_name || "Unassigned")} · due ${fmtDate(dependent.due_date)}</small>
                        </span>
                        ${K.statusBadge(dependent.status)}
                      </div>`
                    )
                    .join("")
                : `<div class="dep-list-empty">No other task depends on this one.</div>`
            }
          </div>`;
        $("[data-add-dependency]", panel)?.addEventListener("click", async (event) => {
          const select = $("[data-dependency-select]", panel);
          if (!select.value) {
            K.toast("Choose a task to depend on.", { type: "error" });
            return;
          }
          const button = event.currentTarget;
          K.setBusy(button, true, "Adding…");
          try {
            await K.api(`/api/tasks/${task.id}/dependencies`, {
              method: "POST",
              body: { depends_on_task_id: Number(select.value) },
            });
            K.toast("Dependency added.");
            notifyChange();
            await load();
          } catch (error) {
            K.toast(error.message, { type: "error" });
            K.setBusy(button, false);
          }
        });
        $$("[data-remove-dependency]", panel).forEach((button) =>
          button.addEventListener("click", async () => {
            const removed = await K.confirm({
              title: "Remove dependency?",
              message: "The task will no longer wait for this prerequisite.",
              confirmLabel: "Remove dependency",
            });
            if (!removed) return;
            try {
              await K.api(`/api/tasks/${task.id}/dependencies/${button.dataset.removeDependency}`, { method: "DELETE" });
              K.toast("Dependency removed.");
              notifyChange();
              await load();
            } catch (error) {
              K.toast(error.message, { type: "error" });
            }
          })
        );
      } else {
        panel.innerHTML = `
          <div class="task-activity-list">
            ${
              data.activity.length
                ? data.activity
                    .map(
                      (row) => `<div class="task-activity-item">
                        <span>${K.esc(row.details)}</span>
                        <time>${timeAgo(row.created_at)}</time>
                      </div>`
                    )
                    .join("")
                : `<div class="comment-empty">No recorded activity for this task yet.</div>`
            }
          </div>`;
      }
      K.icons(panel);
    }

    async function deleteTask() {
      const confirmed = await K.confirm({
        title: `Delete “${data.task.title}”?`,
        message: "This removes the task, its comments and its dependency links permanently.",
        confirmLabel: "Delete task",
      });
      if (!confirmed) return;
      try {
        await K.api(`/api/tasks/${taskId}`, { method: "DELETE" });
        K.toast("Task deleted.");
        handle.close();
        notifyChange();
      } catch (error) {
        K.toast(error.message, { type: "error" });
      }
    }

    return handle;
  }

  /* ------------------------------------------------------------------ */
  /* Task create / edit                                                   */
  /* ------------------------------------------------------------------ */
  function formHtml(projects, task, presetProjectId) {
    const editing = Boolean(task);
    const chosenProject = task ? task.project_id : presetProjectId || projects[0]?.id;
    return `<form id="task-form" novalidate>
      <div class="task-form-section">
        <h4><i data-lucide="list-checks"></i> Task details</h4>
        <div class="field mb-12">
          <label for="task-title">Task title</label>
          <input class="input" id="task-title" name="title" type="text" maxlength="200" required autofocus placeholder="e.g. Implement checkout validation" value="${K.esc(task?.title || "")}">
        </div>
        <div class="field">
          <label for="task-description">Description</label>
          <textarea class="textarea" id="task-description" name="description" maxlength="5000" placeholder="Add acceptance criteria, context or links.">${K.esc(task?.description || "")}</textarea>
        </div>
      </div>

      <div class="task-form-section">
        <h4><i data-lucide="layout-grid"></i> Placement</h4>
        <div class="field-grid">
          <div class="field">
            <label for="task-project">Project</label>
            ${
              editing
                ? `<input class="input" id="task-project" value="${K.esc(task.project_name)}" disabled>
                   <input type="hidden" name="project_id" value="${task.project_id}">`
                : `<select class="select" id="task-project" name="project_id" required>
                     ${projects.map((project) => `<option value="${project.id}" ${project.id === Number(chosenProject) ? "selected" : ""}>${K.esc(project.name)}</option>`).join("")}
                   </select>`
            }
          </div>
          <div class="field">
            <label for="task-assignee">Assignee</label>
            <select class="select" id="task-assignee" name="assigned_to">
              <option value="">Unassigned</option>
            </select>
          </div>
        </div>
        <div class="field-grid mt-12">
          <div class="field">
            <label for="task-priority">Priority</label>
            <select class="select" id="task-priority" name="priority">
              ${Object.entries(K.LABELS.priority)
                .map(([key, label]) => `<option value="${key}" ${(task?.priority || "medium") === key ? "selected" : ""}>${label}</option>`)
                .join("")}
            </select>
          </div>
          <div class="field">
            <label for="task-status">Status</label>
            <select class="select" id="task-status" name="status">
              ${Object.entries(K.LABELS.status)
                .map(([key, label]) => `<option value="${key}" ${(task?.status || "todo") === key ? "selected" : ""}>${label}</option>`)
                .join("")}
            </select>
          </div>
        </div>
      </div>

      <div class="task-form-section">
        <h4><i data-lucide="calendar-range"></i> Schedule & effort</h4>
        <div class="field-grid">
          <div class="field">
            <label for="task-start">Start date</label>
            <input class="input" id="task-start" name="start_date" type="date" value="${task?.start_date?.slice(0, 10) || todayISO()}">
          </div>
          <div class="field">
            <label for="task-due">Due date</label>
            <input class="input" id="task-due" name="due_date" type="date" value="${task?.due_date?.slice(0, 10) || ""}">
          </div>
        </div>
        <div class="field-grid mt-12">
          <div class="field">
            <label for="task-estimate">Estimated hours</label>
            <input class="input" id="task-estimate" name="estimated_hours" type="number" min="0" step="0.5" value="${task?.estimated_hours ?? ""}" placeholder="0">
          </div>
          <div class="field">
            <label for="task-actual">Actual hours</label>
            <input class="input" id="task-actual" name="actual_hours" type="number" min="0" step="0.5" value="${task?.actual_hours ?? ""}" placeholder="Logged so far">
          </div>
        </div>
      </div>

      <div class="task-form-section">
        <h4><i data-lucide="git-branch"></i> Dependencies</h4>
        <p class="help-text mb-8">A task with unfinished prerequisites is blocked and cannot be completed. Cycles are rejected.</p>
        <div class="dependency-picker" id="dependency-picker">
          <div class="help-text" style="padding:8px">Loading project tasks…</div>
        </div>
      </div>
    </form>`;
  }

  async function openForm(options) {
    const settings = Object.assign({ projectId: null, task: null, presetStatus: null, onSaved: null }, options || {});
    let projects;
    try {
      const data = await K.api("/api/projects");
      projects = data.projects.filter((project) => project.can_manage);
    } catch (error) {
      K.toast(error.message, { type: "error" });
      return;
    }
    if (!projects.length) {
      K.toast("You need to manage a project before creating tasks.", { type: "error", title: "No manageable project" });
      return;
    }
    if (settings.task) {
      projects = projects.some((project) => project.id === settings.task.project_id)
        ? projects
        : projects.concat([{ id: settings.task.project_id, name: settings.task.project_name }]);
    }

    let selectedDependencies = new Set(
      settings.task && settings.task.dependency_ids ? settings.task.dependency_ids.map(Number) : []
    );
    let projectTasks = [];
    let members = [];

    const handle = K.openModal({
      title: settings.task ? "Edit task" : "New task",
      subtitle: settings.task ? "Update the plan, ownership and dependencies." : "Add work to a project you manage.",
      size: "md",
      body: formHtml(projects, settings.task, settings.projectId),
      footer: `<button class="btn btn-secondary" type="button" data-modal-close>Cancel</button>
               <button class="btn btn-primary" type="submit" form="task-form" id="task-save">${settings.task ? "Save changes" : "Create task"}</button>`,
      onMount({ modal }) {
        const form = $("#task-form", modal);
        const projectSelect = $("#task-project", modal);
        const assigneeSelect = $("#task-assignee", modal);
        const picker = $("#dependency-picker", modal);
        const saveButton = $("#task-save", modal);
        if (settings.presetStatus) $("#task-status", modal).value = settings.presetStatus;

        async function loadProjectContext(projectId) {
          try {
            const [userData, taskData] = await Promise.all([
              K.api(`/api/users?project_id=${projectId}`),
              K.api(`/api/tasks?project_id=${projectId}`),
            ]);
            members = userData.users;
            projectTasks = taskData.tasks;
            const currentAssignee = settings.task?.assigned_to || null;
            assigneeSelect.innerHTML =
              `<option value="">Unassigned</option>` +
              members
                .map(
                  (member) =>
                    `<option value="${member.id}" ${Number(currentAssignee) === member.id ? "selected" : ""}>${K.esc(member.name)}${member.project_role === "manager" ? " (manager)" : ""}</option>`
                )
                .join("");
            const candidates = projectTasks.filter((item) => item.id !== settings.task?.id);
            picker.innerHTML = candidates.length
              ? candidates
                  .map(
                    (item) => `<label class="dependency-option">
                      <input type="checkbox" name="dependency_ids[]" value="${item.id}" ${selectedDependencies.has(item.id) ? "checked" : ""}>
                      <span class="truncate">${K.esc(item.title)}</span>
                      ${K.statusBadge(item.status)}
                    </label>`
                  )
                  .join("")
              : `<div class="help-text" style="padding:8px">No other tasks exist in this project yet.</div>`;
            K.icons(picker);
          } catch (error) {
            picker.innerHTML = `<div class="help-text" style="padding:8px">${K.esc(error.message)}</div>`;
          }
        }

        if (projectSelect && projectSelect.tagName === "SELECT") {
          projectSelect.addEventListener("change", () => {
            selectedDependencies = new Set();
            loadProjectContext(Number(projectSelect.value));
          });
        }
        const activeProjectId = settings.task ? settings.task.project_id : Number(projectSelect.value);
        loadProjectContext(activeProjectId);

        form.addEventListener("submit", async (event) => {
          event.preventDefault();
          const payload = K.serializeForm(form);
          if (!(payload.title || "").trim()) {
            K.toast("Give the task a title.", { type: "error" });
            return;
          }
          if (payload.start_date && payload.due_date && payload.due_date < payload.start_date) {
            K.toast("The due date must be on or after the start date.", { type: "error" });
            return;
          }
          payload.project_id = Number(payload.project_id || activeProjectId);
          payload.assigned_to = payload.assigned_to ? Number(payload.assigned_to) : null;
          payload.estimated_hours = payload.estimated_hours === "" ? 0 : Number(payload.estimated_hours);
          payload.actual_hours = payload.actual_hours === "" ? null : Number(payload.actual_hours);
          payload.start_date = payload.start_date || null;
          payload.due_date = payload.due_date || null;
          payload.dependency_ids = (payload.dependency_ids || []).map(Number);
          K.setBusy(saveButton, true, settings.task ? "Saving…" : "Creating…");
          try {
            if (settings.task) {
              await K.api(`/api/tasks/${settings.task.id}`, { method: "PUT", body: payload });
              K.toast("Task updated.");
            } else {
              await K.api("/api/tasks", { method: "POST", body: payload });
              K.toast("Task created.");
            }
            handle.close();
            if (typeof settings.onSaved === "function") settings.onSaved();
          } catch (error) {
            K.toast(error.message, { type: "error" });
            K.setBusy(saveButton, false);
          }
        });
      },
    });
    return handle;
  }

  window.KaryaTask = { openDetail, openForm };
})();
