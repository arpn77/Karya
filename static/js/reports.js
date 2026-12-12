/* Reports: live previews and CSV export of exactly the previewed scope. */
(function () {
  "use strict";

  const K = window.Karya;
  if (document.body.dataset.page !== "reports") return;
  const $ = (selector, root) => (root || document).querySelector(selector);
  const $$ = (selector, root) => Array.from((root || document).querySelectorAll(selector));

  const state = {
    type: "project_completion",
    projectId: "",
    report: null,
  };

  function emptyState(icon, title, text) {
    return `<div class="empty-state">
        <span class="empty-icon"><i data-lucide="${icon}"></i></span>
        <strong>${K.esc(title)}</strong>
        <p>${K.esc(text)}</p>
      </div>`;
  }

  function badgeFor(key, value) {
    const text = String(value);
    const lower = text.toLowerCase();
    if (key === "risk_level" || key === "level") {
      const level = lower.includes("high") ? "high" : lower.includes("medium") ? "medium" : "low";
      return `<span class="badge badge-risk-${level}">${K.esc(text)}</span>`;
    }
    if (key === "status" && ["todo", "in progress", "in review", "completed", "planning", "active", "on hold"].includes(lower)) {
      const slug = lower.replace(/ /g, "_");
      return `<span class="badge badge-${slug}">${K.esc(text)}</span>`;
    }
    if (key === "priority") {
      return `<span class="badge badge-${lower}">${K.esc(text)}</span>`;
    }
    return K.esc(text);
  }

  function renderSummary(summary) {
    const root = $("#report-summary");
    const entries = Object.entries(summary || {});
    if (!entries.length) {
      root.innerHTML = "";
      return;
    }
    const labels = {
      projects: "Projects",
      average_progress: "Avg. progress",
      completed_projects: "Completed",
      overdue_tasks: "Overdue tasks",
      oldest_days: "Oldest (days)",
      high_risk: "High risk",
      average_score: "Avg. risk score",
      members: "Members",
      active_hours: "Active hours",
      overloaded: "Overloaded",
      rows: "Rows",
    };
    root.innerHTML =
      entries
        .map(([key, value]) => {
          const suffix = key === "average_progress" || key === "average_score" ? "%" : "";
          return `<div class="report-summary-chip">
            <span>${K.esc(labels[key] || K.titleCase(key))}</span>
            <strong>${K.esc(value)}${suffix}</strong>
          </div>`;
        })
        .join("") + `<span class="report-generated" id="report-generated"></span>`;
  }

  function renderTable(report) {
    const table = $("#report-table");
    const thead = $("thead", table);
    const tbody = $("tbody", table);
    const empty = $("#report-empty");
    $("#report-title").textContent = report.title;
    $("#report-row-count").textContent = `${report.row_count} row${report.row_count === 1 ? "" : "s"}`;
    $("#report-subtitle").textContent = `${report.rows.length} record${report.rows.length === 1 ? "" : "s"} in the current scope`;
    thead.innerHTML = `<tr>${report.columns.map((column) => `<th>${K.esc(column.label)}</th>`).join("")}</tr>`;

    renderSummary(report.summary);
    const generated = $("#report-generated");
    if (generated && report.generated_at) {
      generated.textContent = `Generated ${K.dates.fmtDateTime(report.generated_at)}`;
    }

    if (!report.rows.length) {
      tbody.innerHTML = "";
      empty.innerHTML = emptyState(
        "file-search",
        "No records in this scope",
        "Try another report type or clear the project filter. Exports will contain only headers."
      );
      K.icons(empty);
      return;
    }
    empty.innerHTML = "";
    tbody.innerHTML = report.rows
      .map(
        (row) => `<tr>${report.columns
          .map((column) => {
            const value = row[column.key];
            return `<td>${badgeFor(column.key, value === null || value === undefined ? "" : value)}</td>`;
          })
          .join("")}</tr>`
      )
      .join("");
  }

  function updateExportLink() {
    const query = new URLSearchParams({ type: state.type });
    if (state.projectId) query.set("project_id", state.projectId);
    $("#report-export").href = `/api/reports/export?${query.toString()}`;
  }

  async function load() {
    updateExportLink();
    const query = new URLSearchParams({ type: state.type });
    if (state.projectId) query.set("project_id", state.projectId);
    const subtitle = $("#report-subtitle");
    subtitle.textContent = "Loading report…";
    try {
      const report = await K.api(`/api/reports?${query.toString()}`);
      state.report = report;
      renderTable(report);
    } catch (error) {
      K.toast(error.message, { type: "error", title: "Report could not load" });
      subtitle.textContent = "The report could not be generated.";
    }
  }

  async function loadProjects() {
    try {
      const data = await K.api("/api/meta");
      $("#report-project").innerHTML =
        `<option value="">All accessible projects</option>` +
        data.projects.map((project) => `<option value="${project.id}">${K.esc(project.name)}</option>`).join("");
    } catch (error) {
      K.toast(error.message, { type: "error" });
    }
  }

  $$("[data-report]").forEach((button) => {
    button.addEventListener("click", () => {
      state.type = button.dataset.report;
      $$("[data-report]").forEach((node) => {
        node.classList.toggle("is-active", node === button);
        node.setAttribute("aria-selected", String(node === button));
      });
      load();
    });
  });

  $("#report-project")?.addEventListener("change", (event) => {
    state.projectId = event.target.value;
    load();
  });

  loadProjects().then(load);
})();
