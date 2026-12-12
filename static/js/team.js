/* Team directory: capacity overview plus member administration. */
(function () {
  "use strict";

  const K = window.Karya;
  if (document.body.dataset.page !== "team") return;
  const $ = (selector, root) => (root || document).querySelector(selector);
  const $$ = (selector, root) => Array.from((root || document).querySelectorAll(selector));

  const params = new URLSearchParams(window.location.search);
  const state = {
    members: [],
    summary: null,
    canManage: false,
    filters: { q: "", role: "", scope: "all" },
    highlightId: params.get("member") ? Number(params.get("member")) : null,
  };

  const STATUS_LABELS = { overloaded: "Over capacity", balanced: "Balanced", underutilized: "Spare capacity" };
  const STATUS_BADGE = { overloaded: "badge-risk-high", balanced: "badge-risk-low", underutilized: "badge-risk-medium" };

  function emptyState(icon, title, text) {
    return `<div class="empty-state team-empty">
        <span class="empty-icon"><i data-lucide="${icon}"></i></span>
        <strong>${K.esc(title)}</strong>
        <p>${K.esc(text)}</p>
      </div>`;
  }

  function renderSummary(summary) {
    const cards = [
      { label: "Team members", value: summary.total, foot: `${summary.active} active`, icon: "users-round", tone: "" },
      { label: "Managers", value: summary.managers, foot: "administer the workspace", icon: "shield-check", tone: "" },
      { label: "Project seats", value: summary.project_seats ?? 0, foot: "member-project assignments", icon: "folder-kanban", tone: "" },
      { label: "Over capacity", value: summary.overloaded, foot: "above 100% utilisation", icon: "flame", tone: "is-red" },
    ];
    $("#team-summary").innerHTML = cards
      .map(
        (card) => `<div class="mini-stat ${card.tone}">
          <span class="mini-stat-icon"><i data-lucide="${card.icon}"></i></span>
          <div><strong>${card.value}</strong><span>${K.esc(card.label)}</span><small>${K.esc(card.foot)}</small></div>
        </div>`
      )
      .join("");
    K.icons($("#team-summary"));
  }

  function cardHtml(member) {
    const util = Math.min(100, Math.round(member.utilization));
    const barTone =
      member.workload_status === "overloaded" ? "is-red" : member.workload_status === "balanced" ? "is-green" : "is-amber";
    const inactive = !member.is_active;
    return `<article class="member-card ${inactive ? "is-inactive" : ""} ${state.highlightId === member.id ? "is-highlight" : ""}"
        data-member-id="${member.id}">
      <div class="member-head">
        ${K.avatar(member.name, member.avatar_color, "md")}
        <div class="member-head-copy">
          <h3>${K.esc(member.name)}</h3>
          <p>${K.esc(member.job_title || "Team member")}</p>
          ${member.role === "manager" ? `<span class="badge badge-manager">Manager</span>` : `<span class="badge badge-member">Member</span>`}
          ${inactive ? `<span class="badge badge-deactivated">Deactivated</span>` : ""}
        </div>
        ${
          state.canManage
            ? `<button class="icon-btn member-edit" type="button" data-action="edit" data-id="${member.id}" title="Edit member" aria-label="Edit ${K.esc(member.name)}"><i data-lucide="pencil"></i></button>`
            : ""
        }
      </div>
      <div class="member-workload-head">
        <span>Workload</span>
        <span class="badge ${STATUS_BADGE[member.workload_status]}">${STATUS_LABELS[member.workload_status]}</span>
        <strong>${member.utilization}%</strong>
      </div>
      <div class="progress progress-sm ${barTone}"><span style="width:${util}%"></span></div>
      <div class="member-stats">
        <div class="member-stat"><strong>${member.active_task_count}</strong><span>Active tasks</span></div>
        <div class="member-stat"><strong>${member.active_hours}h</strong><span>Active hours</span></div>
        <div class="member-stat"><strong>${member.weekly_capacity}h</strong><span>Capacity</span></div>
      </div>
      <div class="flex-between mt-12">
        <span class="member-email"><i data-lucide="mail"></i> ${K.esc(member.email)}</span>
        <span class="member-email"><i data-lucide="folder-kanban"></i> ${member.project_count} project${member.project_count === 1 ? "" : "s"}</span>
      </div>
    </article>`;
  }

  function visibleMembers() {
    const f = state.filters;
    return state.members.filter((member) => {
      if (f.scope === "active" && !member.is_active) return false;
      if (f.scope === "inactive" && member.is_active) return false;
      if (f.role && member.role !== f.role) return false;
      if (f.q) {
        const haystack = `${member.name} ${member.email} ${member.job_title || ""}`.toLowerCase();
        if (!haystack.includes(f.q.toLowerCase())) return false;
      }
      return true;
    });
  }

  function renderGrid() {
    const grid = $("#team-grid");
    if (!grid) return;
    const rows = visibleMembers();
    grid.innerHTML = rows.length
      ? rows.map(cardHtml).join("")
      : emptyState(
          "users-round",
          state.filters.scope === "inactive" ? "No deactivated members" : "No members match this view",
          "Try a different search term or clear the role filter."
        );
    $("#team-count").textContent = `${rows.length} of ${state.members.length} member${state.members.length === 1 ? "" : "s"}`;
    K.icons(grid);

    if (state.highlightId) {
      const card = grid.querySelector(`[data-member-id="${state.highlightId}"]`);
      if (card) {
        card.scrollIntoView({ behavior: "smooth", block: "center" });
        setTimeout(() => card.classList.remove("is-highlight"), 2600);
      }
      state.highlightId = null;
    }
  }

  async function load() {
    try {
      const data = await K.api("/api/team");
      state.members = data.members;
      state.canManage = data.can_manage;
      state.summary = Object.assign({}, data.summary, {
        project_seats: data.members.reduce((sum, member) => sum + member.project_count, 0),
      });
      renderSummary(state.summary);
      renderGrid();
    } catch (error) {
      K.toast(error.message, { type: "error", title: "Team could not load" });
    }
  }

  function formHtml(member) {
    const editing = Boolean(member);
    return `<form id="member-form" novalidate>
      <div class="task-form-section">
        <h4><i data-lucide="user-round"></i> Identity</h4>
        <div class="field mb-12">
          <label for="member-name">Full name</label>
          <input class="input" id="member-name" name="name" type="text" maxlength="120" required autofocus value="${K.esc(member?.name || "")}">
        </div>
        <div class="field mb-12">
          <label for="member-email">Work email</label>
          <input class="input" id="member-email" name="email" type="email" maxlength="190" required value="${K.esc(member?.email || "")}" placeholder="name@company.com">
        </div>
        <div class="field">
          <label for="member-job">Job title</label>
          <input class="input" id="member-job" name="job_title" type="text" maxlength="120" value="${K.esc(member?.job_title || "")}" placeholder="e.g. Product Designer">
        </div>
      </div>
      <div class="task-form-section">
        <h4><i data-lucide="shield-check"></i> Access & capacity</h4>
        <div class="field-grid">
          <div class="field">
            <label for="member-role">Workspace role</label>
            <select class="select" id="member-role" name="role">
              <option value="member" ${(member?.role || "member") === "member" ? "selected" : ""}>Member</option>
              <option value="manager" ${member?.role === "manager" ? "selected" : ""}>Manager</option>
            </select>
            <span class="field-hint">Managers can create projects and administer the team.</span>
          </div>
          <div class="field">
            <label for="member-capacity">Weekly capacity (hours)</label>
            <input class="input" id="member-capacity" name="weekly_capacity" type="number" min="0" max="168" step="1" required value="${member?.weekly_capacity ?? 40}">
            <span class="field-hint">Used by Pulse to calculate utilisation.</span>
          </div>
        </div>
        ${
          editing
            ? `<div class="field mt-12">
                 <label for="member-active">Account status</label>
                 <select class="select" id="member-active" name="is_active">
                   <option value="1" ${member.is_active ? "selected" : ""}>Active</option>
                   <option value="0" ${!member.is_active ? "selected" : ""}>Deactivated</option>
                 </select>
                 <span class="field-hint">Members with open tasks or managed projects must be reassigned before deactivation.</span>
               </div>`
            : ""
        }
      </div>
      <div class="task-form-section">
        <h4><i data-lucide="key-round"></i> ${editing ? "Reset password (optional)" : "Temporary password"}</h4>
        <div class="field">
          <label for="member-password">${editing ? "New password" : "Password"}</label>
          <input class="input" id="member-password" name="password" type="password" minlength="8" ${editing ? "" : "required"} placeholder="${editing ? "Leave blank to keep the current password" : "At least 8 characters, one letter and one number"}">
        </div>
      </div>
    </form>`;
  }

  function openForm(member) {
    const editing = Boolean(member);
    const handle = K.openModal({
      title: editing ? "Edit team member" : "Add team member",
      subtitle: editing ? `Update ${member.name}'s access and capacity.` : "Create an account for a new teammate.",
      size: "md",
      body: formHtml(member),
      footer: `<button class="btn btn-secondary" type="button" data-modal-close>Cancel</button>
               <button class="btn btn-primary" type="submit" form="member-form" id="member-save">${editing ? "Save changes" : "Create member"}</button>`,
      onMount({ modal }) {
        const form = $("#member-form", modal);
        form.addEventListener("submit", async (event) => {
          event.preventDefault();
          const payload = K.serializeForm(form);
          payload.name = (payload.name || "").trim();
          payload.email = (payload.email || "").trim();
          if (!payload.name || !payload.email) {
            K.toast("Name and email are required.", { type: "error" });
            return;
          }
          if (!editing && (!payload.password || payload.password.length < 8)) {
            K.toast("Set a temporary password of at least 8 characters.", { type: "error" });
            return;
          }
          payload.weekly_capacity = Number(payload.weekly_capacity);
          if (editing) {
            payload.is_active = payload.is_active === "1";
            if (!payload.password) delete payload.password;
          }
          const button = $("#member-save", modal);
          K.setBusy(button, true, editing ? "Saving…" : "Creating…");
          try {
            if (editing) {
              await K.api(`/api/team/${member.id}`, { method: "PUT", body: payload });
              K.toast("Team member updated.");
            } else {
              await K.api("/api/team", { method: "POST", body: payload });
              K.toast("Team member created.");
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

  $("#new-member")?.addEventListener("click", () => openForm(null));

  $("#team-grid")?.addEventListener("click", (event) => {
    const action = event.target.closest("[data-action]");
    if (!action) return;
    const member = state.members.find((row) => row.id === Number(action.dataset.id));
    if (!member) return;
    if (action.dataset.action === "edit") openForm(member);
  });

  const search = $("#team-search");
  search?.addEventListener(
    "input",
    K.debounce(() => {
      state.filters.q = search.value.trim();
      renderGrid();
    }, 180)
  );

  $("#team-role-filter")?.addEventListener("change", (event) => {
    state.filters.role = event.target.value;
    renderGrid();
  });

  $$("[data-scope]").forEach((button) => {
    button.addEventListener("click", () => {
      state.filters.scope = button.dataset.scope;
      $$("[data-scope]").forEach((node) => node.classList.toggle("is-active", node === button));
      renderGrid();
    });
  });

  load();
})();
