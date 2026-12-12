/* Dashboard: database-backed stats, charts and Pulse signals. */
(function () {
  "use strict";

  const K = window.Karya;
  const page = document.querySelector('[data-page="dashboard"]');
  if (!page) return;
  const { fmtDate, timeAgo, daysBetween } = K.dates;

  const state = {
    projectId: new URLSearchParams(window.location.search).get("project_id") || "",
    trendChart: null,
    statusChart: null,
  };

  const $ = (selector) => document.querySelector(selector);

  function greeting() {
    const hour = new Date().getHours();
    const word = hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
    const first = (K.user.name || "").split(" ")[0];
    return first ? `${word}, ${first}` : word;
  }

  function emptyState(icon, title, text) {
    return `<div class="empty-state">
        <span class="empty-icon"><i data-lucide="${icon}"></i></span>
        <strong>${K.esc(title)}</strong>
        <p>${K.esc(text)}</p>
      </div>`;
  }

  function renderFilter(projects) {
    const select = $("#dash-project-filter");
    if (!select) return;
    select.innerHTML =
      `<option value="">All projects</option>` +
      projects
        .map(
          (project) =>
            `<option value="${project.id}" ${String(project.id) === String(state.projectId) ? "selected" : ""}>${K.esc(project.name)}</option>`
        )
        .join("");
  }

  function renderStats(stats) {
    const cards = [
      {
        icon: "folder-kanban",
        tone: "stat-violet",
        value: stats.active_projects,
        suffix: "active",
        label: "Active projects",
        foot: `${stats.total_projects} total · ${stats.planning_projects} planning · ${stats.on_hold_projects} on hold`,
      },
      {
        icon: "list-checks",
        tone: "stat-amber",
        value: stats.pending_tasks,
        suffix: "open",
        label: "Open tasks",
        foot: `${stats.overdue_tasks} overdue · ${stats.my_open_tasks} assigned to you`,
      },
      {
        icon: "circle-check-big",
        tone: "stat-green",
        value: stats.completion_percentage + "%",
        suffix: "complete",
        label: "Task completion",
        foot: `${stats.completed_tasks} of ${stats.total_tasks} tasks completed`,
      },
      {
        icon: "users-round",
        tone: "stat-blue",
        value: stats.team_size,
        suffix: "people",
        label: "Team in scope",
        foot: `${stats.completed_projects} completed project${stats.completed_projects === 1 ? "" : "s"}`,
      },
    ];
    $("#stat-grid").innerHTML = cards
      .map(
        (card) => `<div class="stat-card">
          <div class="stat-top">
            <span class="stat-icon ${card.tone}"><i data-lucide="${card.icon}"></i></span>
            <span class="stat-chip"><i data-lucide="database"></i> Live data</span>
          </div>
          <div class="stat-value"><strong>${K.esc(card.value)}</strong><span>${K.esc(card.suffix)}</span></div>
          <div class="stat-label">${K.esc(card.label)}</div>
          <div class="stat-foot">${K.esc(card.foot)}</div>
        </div>`
      )
      .join("");
    K.icons($("#stat-grid"));
  }

  function renderBanner(alerts, stats) {
    const banner = $("#pulse-banner");
    if (!banner) return;
    if (alerts.length) {
      const top = alerts[0];
      banner.innerHTML = `
        <span class="pulse-banner-icon"><i data-lucide="sparkles"></i></span>
        <div class="pulse-banner-copy">
          <strong>${alerts.length} project${alerts.length === 1 ? "" : "s"} need attention — start with ${K.esc(top.project_name)}</strong>
          <span>${K.esc(top.reason)}</span>
        </div>
        <div class="pulse-banner-tags">
          <span class="badge badge-risk-${top.level}">${K.esc(top.label)} · ${top.score}</span>
          <span class="badge no-dot">${stats.overdue_tasks} overdue</span>
        </div>
        <a class="pulse-banner-arrow" href="/pulse?project=${top.project_id}" aria-label="Open Karya Pulse"><i data-lucide="arrow-right"></i></a>`;
    } else {
      banner.innerHTML = `
        <span class="pulse-banner-icon"><i data-lucide="shield-check"></i></span>
        <div class="pulse-banner-copy">
          <strong>No immediate delivery risks detected</strong>
          <span>Karya Pulse evaluates overdue work, blocked dependencies and workload overload on every load.</span>
        </div>
        <div class="pulse-banner-tags">
          <span class="badge badge-risk-low">Portfolio stable</span>
        </div>
        <a class="pulse-banner-arrow" href="/pulse" aria-label="Open Karya Pulse"><i data-lucide="arrow-right"></i></a>`;
    }
    K.icons(banner);
  }

  function renderTrend(trend, weeks) {
    const canvas = $("#trend-chart");
    if (!canvas) return;
    $("#trend-period").textContent = `Last ${weeks} weeks`;
    if (!window.Chart) {
      canvas.parentElement.innerHTML = emptyState("chart-line", "Chart library unavailable", "The vendored Chart.js bundle could not be loaded.");
      return;
    }
    const context = canvas.getContext("2d");
    const gradient = context.createLinearGradient(0, 0, 0, 250);
    gradient.addColorStop(0, "rgba(107, 92, 246, 0.26)");
    gradient.addColorStop(1, "rgba(107, 92, 246, 0.01)");
    state.trendChart?.destroy();
    state.trendChart = new window.Chart(context, {
      type: "line",
      data: {
        labels: trend.labels,
        datasets: [
          {
            label: "Completed tasks",
            data: trend.completed,
            borderColor: "#6b5cf6",
            backgroundColor: gradient,
            borderWidth: 2.4,
            fill: true,
            tension: 0.38,
            pointRadius: 0,
            pointHoverRadius: 5,
            pointHoverBackgroundColor: "#6b5cf6",
            pointHoverBorderColor: "#fff",
            pointHoverBorderWidth: 2,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: "#171a33",
            padding: 10,
            cornerRadius: 8,
            displayColors: false,
            titleFont: { size: 11, weight: "700" },
            bodyFont: { size: 11 },
            callbacks: {
              label: (item) => `${item.parsed.y} task${item.parsed.y === 1 ? "" : "s"} completed`,
            },
          },
        },
        scales: {
          x: {
            grid: { display: false },
            border: { display: false },
            ticks: { color: "#a2a6c0", font: { size: 10, weight: "600" } },
          },
          y: {
            beginAtZero: true,
            suggestedMax: Math.max(4, ...trend.completed) + 1,
            grid: { color: "#f1eff8" },
            border: { display: false },
            ticks: { color: "#a2a6c0", font: { size: 10, weight: "600" }, precision: 0, stepSize: 1 },
          },
        },
      },
    });
  }

  function renderStatus(chart, counts) {
    const colors = { todo: "#a5a9c2", in_progress: "#3b82f6", in_review: "#f59e0b", completed: "#10b981" };
    const total = chart.reduce((sum, row) => sum + row.count, 0);
    const legend = $("#status-legend");
    legend.innerHTML = chart
      .map(
        (row) => `<div class="legend-row">
            <span class="legend-dot" style="background:${colors[row.key]}"></span>
            <span>${K.esc(row.label)}</span>
            <strong>${row.count}</strong>
          </div>`
      )
      .join("");
    const canvas = $("#status-chart");
    if (!window.Chart) return;
    state.statusChart?.destroy();
    state.statusChart = new window.Chart(canvas.getContext("2d"), {
      type: "doughnut",
      data: {
        labels: chart.map((row) => row.label),
        datasets: [
          {
            data: chart.map((row) => row.count),
            backgroundColor: chart.map((row) => colors[row.key]),
            borderWidth: 0,
            hoverOffset: 4,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "72%",
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: "#171a33",
            padding: 10,
            cornerRadius: 8,
            bodyFont: { size: 11 },
            titleFont: { size: 11, weight: "700" },
            callbacks: {
              label: (item) => `${item.label}: ${item.parsed} (${total ? Math.round((item.parsed / total) * 100) : 0}%)`,
            },
          },
        },
      },
    });
  }

  function renderWorkload(members) {
    const root = $("#workload-list");
    if (!members.length) {
      root.innerHTML = emptyState("users-round", "No active workload", "Assign tasks to see utilisation against capacity.");
      K.icons(root);
      return;
    }
    root.innerHTML = members
      .slice(0, 6)
      .map((member) => {
        const status = member.status === "overloaded" ? "is-red" : member.status === "balanced" ? "is-green" : "is-amber";
        const pct = Math.min(100, member.utilization);
        return `<div class="workload-row">
            ${K.avatar(member.name, member.avatar_color, "sm")}
            <div class="workload-person-copy" style="width:34%">
              <strong>${K.esc(member.name)}</strong>
              <small>${member.task_count} task${member.task_count === 1 ? "" : "s"} · ${member.active_hours}h</small>
            </div>
            <div class="workload-meter">
              <div class="workload-value"><span>${member.status === "overloaded" ? "Over capacity" : member.status === "balanced" ? "Balanced" : "Spare capacity"}</span><strong>${member.utilization}%</strong></div>
              <div class="progress progress-sm ${status}"><span style="width:${pct}%"></span></div>
            </div>
          </div>`;
      })
      .join("");
    K.icons(root);
  }

  function renderProjects(projects) {
    const root = $("#project-progress-list");
    if (!projects.length) {
      root.innerHTML = emptyState("folder-kanban", "No projects in this view", "Create a project or clear the dashboard filter.");
      K.icons(root);
      return;
    }
    const tones = { high: "is-red", medium: "is-amber", low: "is-green" };
    root.innerHTML = projects
      .slice(0, 6)
      .map(
        (project) => `<div class="project-progress-row">
          <div class="project-progress-top">
            <a class="project-progress-name" href="/projects/${project.id}">${K.esc(project.name)}</a>
            <span class="badge badge-risk-${project.risk_level}">${K.esc(K.LABELS.risk[project.risk_level])}</span>
            <div class="project-progress-meta">
              <small>${project.completed_tasks}/${project.total_tasks} tasks</small>
              <strong>${project.progress}%</strong>
            </div>
          </div>
          <div class="progress ${tones[project.risk_level] || ""}"><span style="width:${project.progress}%"></span></div>
        </div>`
      )
      .join("");
  }

  function renderRiskAlerts(alerts) {
    const root = $("#risk-alert-list");
    if (!alerts.length) {
      root.innerHTML = emptyState("shield-check", "No risk alerts", "No project is currently in the medium or high risk band.");
      K.icons(root);
      return;
    }
    root.innerHTML = alerts
      .map(
        (alert) => `<a class="risk-alert ${alert.level === "high" ? "is-high" : ""}" href="/pulse?project=${alert.project_id}">
          <span class="risk-score"><strong>${alert.score}</strong><small>${K.esc(alert.level)}</small></span>
          <span class="risk-alert-copy">
            <strong>${K.esc(alert.project_name)}</strong>
            <span>${K.esc(alert.reason)}</span>
            <span class="badge badge-risk-${alert.level}">${K.esc(alert.label)}</span>
          </span>
        </a>`
      )
      .join("");
    K.icons(root);
  }

  function renderDeadlines(rows) {
    const root = $("#deadline-list");
    if (!rows.length) {
      root.innerHTML = emptyState("calendar-clock", "Nothing due soon", "No open tasks are due in the next two weeks.");
      K.icons(root);
      return;
    }
    root.innerHTML = rows
      .map((task) => {
        const days = task.days_remaining;
        const date = K.dates.toDate(task.due_date);
        return `<a class="deadline-item ${days <= 2 ? "is-soon" : ""}" href="/tasks?task=${task.id}">
          <span class="deadline-date"><strong>${date.getDate()}</strong><small>${date.toLocaleDateString(undefined, { month: "short" })}</small></span>
          <span class="deadline-copy">
            <strong>${K.esc(task.title)}</strong>
            <small>${K.esc(task.project_name)} · ${K.esc(task.assignee_name || "Unassigned")}</small>
          </span>
          <span class="deadline-days ${days <= 2 ? "is-urgent" : ""}">${days === 0 ? "Today" : days === 1 ? "1 day" : days + " days"}</span>
        </a>`;
      })
      .join("");
    K.icons(root);
  }

  function activityIcon(action) {
    if (action.startsWith("project.created")) return "folder-plus";
    if (action.startsWith("project.members")) return "users-round";
    if (action.startsWith("project.")) return "folder-kanban";
    if (action.startsWith("task.created")) return "plus";
    if (action.startsWith("task.status")) return "arrow-right-left";
    if (action.startsWith("task.deleted")) return "trash-2";
    if (action.startsWith("task.")) return "pencil";
    if (action.startsWith("comment.")) return "message-square";
    if (action.startsWith("dependency.")) return "git-branch";
    return "activity";
  }

  function renderActivity(rows) {
    const root = $("#activity-list");
    if (!rows.length) {
      root.innerHTML = emptyState("history", "No activity yet", "Project and task changes will appear here as your team works.");
      K.icons(root);
      return;
    }
    root.innerHTML = rows
      .map(
        (row) => `<div class="activity-item">
          <span class="activity-icon"><i data-lucide="${activityIcon(row.action)}"></i></span>
          <div class="activity-copy">
            <p>${K.esc(row.details)}</p>
            <time>${K.esc(row.user_name || "System")} · ${timeAgo(row.created_at)}${row.project_name ? " · " + K.esc(row.project_name) : ""}</time>
          </div>
        </div>`
      )
      .join("");
    K.icons(root);
  }

  function renderInsight(data) {
    const insight = $("#pulse-insight");
    if (!insight) return;
    const high = data.risk_alerts.filter((alert) => alert.level === "high");
    const overloaded = (data.workload || []).filter((member) => member.status === "overloaded");
    let title = "Your delivery signals are stable";
    let detail = "No high-risk project or over-capacity member is flagged in this scope. Keep reviewing at your weekly checkpoint.";
    if (high.length) {
      title = `${high.length} high-risk project${high.length === 1 ? "" : "s"}`;
      detail = `${high[0].project_name} is at ${high[0].score}/100. Open Karya Pulse to inspect the contributing tasks before committing new work.`;
    } else if (overloaded.length) {
      title = `${overloaded.length} member${overloaded.length === 1 ? "" : "s"} over capacity`;
      detail = `${overloaded[0].name} is at ${overloaded[0].utilization}% utilisation. Pulse can suggest a capacity-backed reassignment.`;
    } else if (data.stats.overdue_tasks) {
      title = `${data.stats.overdue_tasks} overdue task${data.stats.overdue_tasks === 1 ? "" : "s"}`;
      detail = "Rebaseline or reassign overdue work so the schedule stays trustworthy.";
    }
    insight.innerHTML = `
      <div class="flex gap-8 mb-8">
        <span class="stat-icon stat-violet" style="width:30px;height:30px;border-radius:9px"><i data-lucide="sparkles"></i></span>
        <strong style="font-size:12px">${K.esc(title)}</strong>
      </div>
      <p class="text-sm muted">${K.esc(detail)}</p>`;
    K.icons(insight);
  }

  function render(data) {
    renderFilter(data.filter_projects);
    renderStats(data.stats);
    renderBanner(data.risk_alerts, data.stats);
    renderTrend(data.charts.trend, data.scope.weeks);
    renderStatus(data.charts.status, data.charts.status);
    renderWorkload(data.workload || []);
    renderProjects(data.projects || []);
    renderRiskAlerts(data.risk_alerts || []);
    renderDeadlines(data.upcoming_deadlines || []);
    renderActivity(data.recent_activity || []);
    renderInsight(data);
    $("#dash-subtitle").textContent = `${data.stats.active_projects} active project${data.stats.active_projects === 1 ? "" : "s"} · ${data.stats.pending_tasks} open tasks · ${data.stats.overdue_tasks} overdue`;
  }

  async function load() {
    const button = $("#dash-refresh");
    button?.classList.add("is-loading");
    if (button) button.disabled = true;
    try {
      const query = new URLSearchParams();
      if (state.projectId) query.set("project_id", state.projectId);
      const data = await K.api(`/api/dashboard?${query.toString()}`);
      render(data);
    } catch (error) {
      K.toast(error.message, { type: "error", title: "Dashboard could not load" });
    } finally {
      button?.classList.remove("is-loading");
      if (button) button.disabled = false;
    }
  }

  const greetingNode = $("#dash-greeting");
  if (greetingNode) greetingNode.textContent = greeting();

  $("#dash-project-filter")?.addEventListener("change", (event) => {
    state.projectId = event.target.value;
    const url = new URL(window.location.href);
    if (state.projectId) url.searchParams.set("project_id", state.projectId);
    else url.searchParams.delete("project_id");
    window.history.replaceState({}, "", url);
    load();
  });
  $("#dash-refresh")?.addEventListener("click", load);

  load();
})();
