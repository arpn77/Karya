/* =====================================================================
   Karya core: API client, UI primitives, shared shell behaviour
   Exposed on window.Karya for the page modules.
   ===================================================================== */
(function () {
  "use strict";

  const CSRF = document.querySelector('meta[name="csrf-token"]')?.content || "";
  const body = document.body;

  const STATUS_LABELS = {
    todo: "To Do",
    in_progress: "In Progress",
    in_review: "In Review",
    completed: "Completed",
  };
  const PRIORITY_LABELS = { low: "Low", medium: "Medium", high: "High", urgent: "Urgent" };
  const PROJECT_STATUS_LABELS = {
    planning: "Planning",
    active: "Active",
    on_hold: "On Hold",
    completed: "Completed",
  };
  const RISK_LABELS = { low: "Low Risk", medium: "Medium Risk", high: "High Risk" };

  /* ------------------------------------------------------------------ */
  /* Tiny DOM + text helpers                                             */
  /* ------------------------------------------------------------------ */
  function $(selector, root) {
    return (root || document).querySelector(selector);
  }
  function $$(selector, root) {
    return Array.from((root || document).querySelectorAll(selector));
  }
  function el(tag, className, html) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (html !== undefined) node.innerHTML = html;
    return node;
  }
  function esc(value) {
    if (value === null || value === undefined) return "";
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }
  function debounce(fn, wait) {
    let timer;
    return function (...args) {
      clearTimeout(timer);
      timer = setTimeout(() => fn.apply(this, args), wait);
    };
  }
  function icons(root) {
    if (window.lucide && typeof window.lucide.createIcons === "function") {
      window.lucide.createIcons({ nameAttr: "data-lucide", root: root || document });
    }
  }
  function titleCase(value) {
    return String(value || "")
      .replace(/_/g, " ")
      .replace(/\b\w/g, (character) => character.toUpperCase());
  }

  /* ------------------------------------------------------------------ */
  /* Dates                                                               */
  /* ------------------------------------------------------------------ */
  function toDate(value) {
    if (!value) return null;
    if (value instanceof Date) return value;
    const text = String(value);
    if (/^\d{4}-\d{2}-\d{2}$/.test(text)) return new Date(text + "T00:00:00");
    const parsed = new Date(text);
    return Number.isNaN(parsed.getTime()) ? null : parsed;
  }
  function fmtDate(value, opts) {
    const date = toDate(value);
    if (!date) return "—";
    return date.toLocaleDateString(undefined, opts || { day: "numeric", month: "short" });
  }
  function fmtDateFull(value) {
    const date = toDate(value);
    if (!date) return "—";
    return date.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
  }
  function fmtDateTime(value) {
    const date = toDate(value);
    if (!date) return "—";
    return date.toLocaleString(undefined, {
      day: "numeric",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
    });
  }
  function timeAgo(value) {
    const date = toDate(value);
    if (!date) return "";
    const seconds = Math.round((Date.now() - date.getTime()) / 1000);
    if (seconds < 60) return "just now";
    if (seconds < 3600) return Math.floor(seconds / 60) + "m ago";
    if (seconds < 86400) return Math.floor(seconds / 3600) + "h ago";
    if (seconds < 604800) return Math.floor(seconds / 86400) + "d ago";
    return fmtDate(date);
  }
  function todayISO() {
    const now = new Date();
    const offset = now.getTimezoneOffset();
    return new Date(now.getTime() - offset * 60000).toISOString().slice(0, 10);
  }
  function daysBetween(dateValue) {
    const date = toDate(dateValue);
    if (!date) return null;
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    return Math.round((date.getTime() - today.getTime()) / 86400000);
  }

  /* ------------------------------------------------------------------ */
  /* Badges & avatars                                                    */
  /* ------------------------------------------------------------------ */
  function initials(name) {
    const parts = String(name || "?").trim().split(/\s+/).slice(0, 2);
    return parts.map((part) => part.charAt(0)).join("").toUpperCase() || "?";
  }
  function avatar(name, color, size) {
    const tone = color && /^#[0-9a-fA-F]{6}$/.test(color) ? color : "#8b8fb0";
    return `<span class="avatar avatar-${size || "sm"}" style="background:${esc(tone)}" title="${esc(name)}">${esc(initials(name))}</span>`;
  }
  function statusBadge(status) {
    return `<span class="badge badge-${esc(status)}">${esc(STATUS_LABELS[status] || titleCase(status))}</span>`;
  }
  function priorityBadge(priority) {
    return `<span class="badge badge-${esc(priority)}">${esc(PRIORITY_LABELS[priority] || titleCase(priority))}</span>`;
  }
  function projectStatusBadge(status) {
    return `<span class="badge badge-${esc(status)}">${esc(PROJECT_STATUS_LABELS[status] || titleCase(status))}</span>`;
  }
  function riskBadge(level, label) {
    return `<span class="badge badge-risk-${esc(level)}">${esc(label || RISK_LABELS[level] || "Risk")}</span>`;
  }

  /* ------------------------------------------------------------------ */
  /* HTTP                                                                */
  /* ------------------------------------------------------------------ */
  async function request(path, options) {
    const opts = Object.assign({ method: "GET" }, options || {});
    const headers = Object.assign({ Accept: "application/json" }, opts.headers || {});
    if (opts.body !== undefined) headers["Content-Type"] = "application/json";
    if (!["GET", "HEAD", "OPTIONS"].includes(opts.method.toUpperCase())) {
      headers["X-CSRF-Token"] = CSRF;
    }
    opts.headers = headers;
    if (opts.body !== undefined && typeof opts.body !== "string") {
      opts.body = JSON.stringify(opts.body);
    }
    const response = await fetch(path, opts);
    let data = null;
    try {
      data = await response.json();
    } catch (error) {
      data = null;
    }
    if (!response.ok) {
      if (response.status === 401 && !/\/login/.test(window.location.pathname)) {
        window.location.href = "/login?next=" + encodeURIComponent(window.location.pathname + window.location.search);
      }
      const err = new Error((data && data.error) || `Request failed (${response.status})`);
      err.status = response.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  /* ------------------------------------------------------------------ */
  /* Toasts                                                              */
  /* ------------------------------------------------------------------ */
  function toast(message, options) {
    const settings = Object.assign({ type: "success", title: "" }, options || {});
    const root = $("#toast-root");
    if (!root) return;
    const iconName = settings.type === "error" ? "circle-alert" : settings.type === "info" ? "info" : "circle-check";
    const node = el(
      "div",
      `toast is-${settings.type}`,
      `<span class="toast-icon"><i data-lucide="${iconName}"></i></span>
       <div>${settings.title ? `<strong>${esc(settings.title)}</strong>` : ""}<span>${esc(message)}</span></div>`
    );
    root.appendChild(node);
    icons(node);
    const remove = () => {
      node.classList.add("is-leaving");
      setTimeout(() => node.remove(), 190);
    };
    const timer = setTimeout(remove, settings.type === "error" ? 5600 : 3800);
    node.addEventListener("click", () => {
      clearTimeout(timer);
      remove();
    });
  }

  /* ------------------------------------------------------------------ */
  /* Modal                                                               */
  /* ------------------------------------------------------------------ */
  const modalStack = [];

  function openModal(options) {
    const settings = Object.assign(
      { title: "", subtitle: "", body: "", footer: "", size: "", hero: "", className: "" },
      options || {}
    );
    const root = $("#modal-root");
    if (!root) return { close() {} };

    const backdrop = el("div", "modal-backdrop");
    const modal = el("div", ("modal " + (settings.size ? "modal-" + settings.size : "") + " " + settings.className).trim());
    modal.setAttribute("role", "dialog");
    modal.setAttribute("aria-modal", "true");

    const showHead = !settings.hero;
    modal.innerHTML =
      (showHead
        ? `<div class="modal-head">
             <div><h2>${esc(settings.title)}</h2>${settings.subtitle ? `<p>${esc(settings.subtitle)}</p>` : ""}</div>
             <button class="modal-close" type="button" data-modal-close aria-label="Close dialog"><i data-lucide="x"></i></button>
           </div>`
        : settings.hero) +
      `<div class="modal-body${settings.hero ? " no-pad" : ""}" data-modal-body></div>` +
      (settings.footer ? `<div class="modal-foot">${settings.footer}</div>` : "");

    backdrop.appendChild(modal);
    root.appendChild(backdrop);
    icons(backdrop);

    const previousFocus = document.activeElement;
    const modalBody = $("[data-modal-body]", modal);
    modalBody.innerHTML = settings.body || "";

    let closed = false;
    function close(result) {
      if (closed) return;
      closed = true;
      backdrop.remove();
      const index = modalStack.indexOf(entry);
      if (index >= 0) modalStack.splice(index, 1);
      if (previousFocus && typeof previousFocus.focus === "function") previousFocus.focus();
      if (typeof settings.onClose === "function") settings.onClose(result);
    }
    const entry = { close, modal };
    modalStack.push(entry);

    backdrop.addEventListener("mousedown", (event) => {
      if (event.target === backdrop && settings.dismissible !== false) close();
    });
    $$("[data-modal-close]", modal).forEach((button) => button.addEventListener("click", () => close()));
    document.addEventListener("keydown", function onKey(event) {
      if (event.key === "Escape" && modalStack[modalStack.length - 1] === entry) {
        close();
      }
      if (closed) document.removeEventListener("keydown", onKey);
    });

    const autofocus = $("[autofocus]", modal);
    if (autofocus) setTimeout(() => autofocus.focus(), 40);

    if (typeof settings.onMount === "function") {
      settings.onMount({ modal, body: modalBody, close, backdrop });
    }
    return { modal, body: modalBody, close, backdrop };
  }

  function confirmDialog(options) {
    const settings = Object.assign(
      {
        title: "Are you sure?",
        message: "",
        confirmLabel: "Confirm",
        cancelLabel: "Cancel",
        tone: "danger",
        requireText: "",
        note: "",
      },
      options || {}
    );
    return new Promise((resolve) => {
      let settled = false;
      const finish = (value) => {
        if (settled) return;
        settled = true;
        handle.close();
        resolve(value);
      };
      const handle = openModal({
        title: "",
        size: "sm",
        hero: "",
        body: `<div class="confirm-body">
            <div class="confirm-icon"><i data-lucide="${settings.tone === "danger" ? "triangle-alert" : "help-circle"}"></i></div>
            <h3>${esc(settings.title)}</h3>
            <p>${esc(settings.message)}</p>
            ${
              settings.requireText
                ? `<div class="field mt-16" style="text-align:left">
                     <label for="confirm-text">${esc(settings.note || "Type to confirm")}</label>
                     <input class="input" id="confirm-text" type="text" autocomplete="off" spellcheck="false" autofocus>
                     <span class="field-hint">This action cannot be undone.</span>
                   </div>`
                : ""
            }
          </div>`,
        footer: `<button class="btn btn-secondary" type="button" data-cancel>${esc(settings.cancelLabel)}</button>
                 <button class="btn ${settings.tone === "danger" ? "btn-danger-solid" : "btn-primary"}" type="button" data-confirm>${esc(settings.confirmLabel)}</button>`,
        dismissible: true,
        onClose: () => finish(false),
      });
      const modal = handle.modal;
      const confirmButton = $("[data-confirm]", modal);
      const input = $("#confirm-text", modal);
      $("[data-cancel]", modal).addEventListener("click", () => finish(false));
      const submit = () => {
        if (settings.requireText) {
          const typed = (input.value || "").trim();
          if (typed !== settings.requireText) {
            input.classList.add("is-invalid");
            input.style.borderColor = "#e5484d";
            input.style.boxShadow = "0 0 0 4px rgba(229,72,77,0.14)";
            input.focus();
            toast(`Type “${settings.requireText}” exactly to continue.`, { type: "error" });
            return;
          }
          finish(typed);
          return;
        }
        finish(true);
      };
      confirmButton.addEventListener("click", submit);
      if (input) {
        input.addEventListener("keydown", (event) => {
          if (event.key === "Enter") {
            event.preventDefault();
            submit();
          }
        });
      }
    });
  }

  /* ------------------------------------------------------------------ */
  /* Modal forms                                                         */
  /* ------------------------------------------------------------------ */
  function setBusy(button, busy, label) {
    if (!button) return;
    if (busy) {
      button.dataset.originalHtml = button.innerHTML;
      button.disabled = true;
      button.innerHTML = `<i data-lucide="loader-circle"></i><span>${esc(label || "Saving…")}</span>`;
      button.classList.add("is-loading");
    } else {
      button.disabled = false;
      if (button.dataset.originalHtml) button.innerHTML = button.dataset.originalHtml;
      button.classList.remove("is-loading");
    }
    icons(button);
  }

  function serializeForm(form) {
    const data = {};
    $$("input, select, textarea", form).forEach((field) => {
      if (!field.name) return;
      if (field.type === "checkbox") {
        if (field.name.endsWith("[]")) {
          const key = field.name.slice(0, -2);
          data[key] = data[key] || [];
          if (field.checked) data[key].push(field.value);
        } else {
          data[field.name] = field.checked;
        }
      } else if (field.type === "radio") {
        if (field.checked) data[field.name] = field.value;
      } else {
        data[field.name] = field.value;
      }
    });
    return data;
  }

  /* ------------------------------------------------------------------ */
  /* Shell: sidebar, popovers, search, notifications                     */
  /* ------------------------------------------------------------------ */
  function initSidebar() {
    if (!$("#app-shell")) return;
    const STORAGE_KEY = "karya.sidebar.collapsed";
    let collapsed = false;
    try {
      collapsed = localStorage.getItem(STORAGE_KEY) === "1";
    } catch (error) {
      collapsed = false;
    }
    if (collapsed) body.classList.add("sidebar-collapsed");

    const collapseButton = $("#sidebar-collapse");
    if (collapseButton) {
      collapseButton.addEventListener("click", () => {
        body.classList.toggle("sidebar-collapsed");
        try {
          localStorage.setItem(STORAGE_KEY, body.classList.contains("sidebar-collapsed") ? "1" : "0");
        } catch (error) {
          /* storage unavailable */
        }
        window.dispatchEvent(new Event("resize"));
      });
    }

    const openMobile = () => body.classList.add("nav-open");
    const closeMobile = () => body.classList.remove("nav-open");
    $("#mobile-menu")?.addEventListener("click", openMobile);
    $("#sidebar-scrim")?.addEventListener("click", closeMobile);
    $$(".sidebar-nav .nav-item").forEach((link) => link.addEventListener("click", closeMobile));
    window.addEventListener("keydown", (event) => {
      if (event.key === "Escape") closeMobile();
    });
  }

  function initPopovers() {
    const pairs = [
      { trigger: "#notification-btn", popover: "#notification-popover" },
      { trigger: "#profile-btn", popover: "#profile-popover" },
    ];
    pairs.forEach(({ trigger, popover }) => {
      const button = $(trigger);
      const panel = $(popover);
      if (!button || !panel) return;
      button.addEventListener("click", (event) => {
        event.stopPropagation();
        const willOpen = panel.hidden;
        pairs.forEach(({ popover: other }) => {
          const node = $(other);
          if (node) node.hidden = true;
        });
        panel.hidden = !willOpen;
        button.setAttribute("aria-expanded", String(willOpen));
        if (willOpen) icons(panel);
      });
      panel.addEventListener("click", (event) => event.stopPropagation());
    });
    document.addEventListener("click", () => {
      pairs.forEach(({ trigger, popover }) => {
        const node = $(popover);
        if (node) node.hidden = true;
        const button = $(trigger);
        if (button) button.setAttribute("aria-expanded", "false");
      });
    });
    document.addEventListener("keydown", (event) => {
      if (event.key !== "Escape") return;
      pairs.forEach(({ trigger, popover }) => {
        const node = $(popover);
        if (node) node.hidden = true;
        const button = $(trigger);
        if (button) button.setAttribute("aria-expanded", "false");
      });
    });

    $$("[data-logout]").forEach((button) => {
      button.addEventListener("click", async () => {
        try {
          await request("/api/auth/logout", { method: "POST" });
        } catch (error) {
          /* proceed to login regardless */
        }
        window.location.href = "/login";
      });
    });
  }

  function initNotifications() {
    const list = $("#notification-list");
    if (!list) return;

    const refreshBadge = (unread) => {
      const dot = $("#notification-dot");
      const label = $("#notification-unread-label");
      if (dot) {
        if (unread > 0) {
          dot.textContent = unread;
          dot.classList.remove("is-hidden");
        } else {
          dot.classList.add("is-hidden");
        }
      }
      if (label) label.textContent = `${unread} unread`;
    };

    $("#mark-all-read")?.addEventListener("click", async () => {
      try {
        await request("/api/notifications/read-all", { method: "POST" });
        $$(".notification-item", list).forEach((item) => item.classList.remove("is-unread"));
        refreshBadge(0);
        icons(list);
        toast("All notifications marked as read.");
      } catch (error) {
        toast(error.message, { type: "error" });
      }
    });

    list.addEventListener("click", async (event) => {
      const item = event.target.closest(".notification-item");
      if (!item) return;
      const id = item.dataset.notificationId;
      const href = item.getAttribute("href") || "#";
      if (!id) return;
      if (item.classList.contains("is-unread")) {
        try {
          await request(`/api/notifications/${id}/read`, { method: "POST" });
          item.classList.remove("is-unread");
          const remaining = $$(".notification-item.is-unread", list).length;
          refreshBadge(remaining);
        } catch (error) {
          /* navigation still allowed */
        }
      }
      if (!href || href === "#") event.preventDefault();
    });
  }

  function initSearch() {
    const overlay = $("#search-overlay");
    const input = $("#global-search-input");
    const results = $("#search-results");
    if (!overlay || !input || !results) return;
    let items = [];
    let focusIndex = -1;
    let lastTerm = "";

    function setFocus(index) {
      items.forEach((node) => node.classList.remove("is-focused"));
      if (!items.length) return;
      focusIndex = ((index % items.length) + items.length) % items.length;
      items[focusIndex].classList.add("is-focused");
      items[focusIndex].scrollIntoView({ block: "nearest" });
    }

    function open() {
      overlay.hidden = false;
      document.body.style.overflow = "hidden";
      input.value = "";
      lastTerm = "";
      results.innerHTML = `<div class="search-hint"><span>Start typing to search your workspace.</span><span class="search-shortcuts"><kbd>↑</kbd><kbd>↓</kbd> to navigate</span></div>`;
      setTimeout(() => input.focus(), 20);
    }
    function close() {
      overlay.hidden = true;
      document.body.style.overflow = "";
    }
    function resultHtml(item) {
      return `<a class="search-result" href="${esc(item.href)}">
          <span class="search-result-icon"><i data-lucide="${esc(item.icon)}"></i></span>
          <span class="search-result-copy"><strong>${esc(item.title)}</strong><small>${esc(item.meta)}</small></span>
        </a>`;
    }
    function render(data, term) {
      const groups = [];
      if (data.projects?.length) {
        groups.push(
          `<div class="search-group"><div class="search-group-label">Projects</div>${data.projects
            .map((project) =>
              resultHtml({
                href: `/projects/${project.id}`,
                icon: "folder-kanban",
                title: project.name,
                meta: `Project · ${titleCase(project.status)}`,
              })
            )
            .join("")}</div>`
        );
      }
      if (data.tasks?.length) {
        groups.push(
          `<div class="search-group"><div class="search-group-label">Tasks</div>${data.tasks
            .map((task) =>
              resultHtml({
                href: `/tasks?task=${task.id}`,
                icon: "list-checks",
                title: task.title,
                meta: `${task.project_name} · ${STATUS_LABELS[task.status] || titleCase(task.status)}`,
              })
            )
            .join("")}</div>`
        );
      }
      if (data.members?.length) {
        groups.push(
          `<div class="search-group"><div class="search-group-label">People</div>${data.members
            .map((member) =>
              resultHtml({
                href: `/team?member=${member.id}`,
                icon: "user-round",
                title: member.name,
                meta: `${member.job_title || "Team member"} · ${titleCase(member.role)}`,
              })
            )
            .join("")}</div>`
        );
      }
      results.innerHTML = groups.length
        ? groups.join("")
        : `<div class="search-empty">No matches for “${esc(term)}”. Try a project, task or teammate name.</div>`;
      items = $$(".search-result", results);
      focusIndex = -1;
      icons(results);
    }

    const runSearch = debounce(async (term) => {
      if (term.length < 2) {
        results.innerHTML = `<div class="search-hint"><span>Keep typing to search…</span></div>`;
        items = [];
        return;
      }
      try {
        const data = await request(`/api/search?q=${encodeURIComponent(term)}`);
        if (input.value.trim() !== term) return;
        render(data, term);
      } catch (error) {
        results.innerHTML = `<div class="search-empty">${esc(error.message)}</div>`;
      }
    }, 190);

    input.addEventListener("input", () => {
      const term = input.value.trim();
      lastTerm = term;
      runSearch(term);
    });
    input.addEventListener("keydown", (event) => {
      if (event.key === "ArrowDown") {
        event.preventDefault();
        setFocus(focusIndex + 1);
      } else if (event.key === "ArrowUp") {
        event.preventDefault();
        setFocus(focusIndex - 1);
      } else if (event.key === "Enter") {
        if (items[focusIndex]) {
          event.preventDefault();
          items[focusIndex].click();
        }
      } else if (event.key === "Escape") {
        close();
      }
    });
    results.addEventListener("click", (event) => {
      if (event.target.closest(".search-result")) close();
    });
    overlay.addEventListener("mousedown", (event) => {
      if (event.target === overlay) close();
    });
    $("#search-trigger")?.addEventListener("click", open);
    document.addEventListener("keydown", (event) => {
      const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName || "");
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        overlay.hidden ? open() : close();
      } else if (event.key === "/" && !typing && overlay.hidden) {
        event.preventDefault();
        open();
      }
    });
  }

  function initPasswordToggles() {
    $$("[data-toggle-password]").forEach((button) => {
      button.addEventListener("click", () => {
        const input = document.getElementById(button.dataset.togglePassword);
        if (!input) return;
        const show = input.type === "password";
        input.type = show ? "text" : "password";
        button.innerHTML = `<i data-lucide="${show ? "eye-off" : "eye"}"></i>`;
        button.setAttribute("aria-label", show ? "Hide password" : "Show password");
        icons(button);
      });
    });
  }

  function initScrollTopOnNav() {
    $$("[data-scroll-target]").forEach((link) => {
      link.addEventListener("click", (event) => {
        const target = document.querySelector(link.dataset.scrollTarget);
        if (!target) return;
        event.preventDefault();
        target.scrollIntoView({ behavior: "smooth", block: "start" });
      });
    });
  }

  /* ------------------------------------------------------------------ */
  /* Boot                                                                */
  /* ------------------------------------------------------------------ */
  function boot() {
    icons();
    initSidebar();
    initPopovers();
    initNotifications();
    initSearch();
    initPasswordToggles();
    initScrollTopOnNav();
    document.documentElement.classList.add("is-ready");
  }

  document.addEventListener("DOMContentLoaded", boot);

  window.Karya = {
    api: request,
    request,
    toast,
    openModal,
    confirm: confirmDialog,
    setBusy,
    serializeForm,
    icons,
    esc,
    debounce,
    titleCase,
    avatar,
    initials,
    statusBadge,
    priorityBadge,
    projectStatusBadge,
    riskBadge,
    LABELS: {
      status: STATUS_LABELS,
      priority: PRIORITY_LABELS,
      projectStatus: PROJECT_STATUS_LABELS,
      risk: RISK_LABELS,
    },
    dates: { toDate, fmtDate, fmtDateFull, fmtDateTime, timeAgo, todayISO, daysBetween },
    user: {
      id: Number(body.dataset.userId || 0),
      name: body.dataset.userName || "",
      role: body.dataset.userRole || "member",
      email: body.dataset.userEmail || "",
      color: body.dataset.userColor || "#6b5cf6",
    },
  };
})();
