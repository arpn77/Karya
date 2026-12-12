/* Settings: self-service profile, avatar colour and password. */
(function () {
  "use strict";

  const K = window.Karya;
  if (document.body.dataset.page !== "settings") return;
  const $ = (selector, root) => (root || document).querySelector(selector);

  const COLORS = [
    "#6b5cf6", "#3b82f6", "#0ea5a4", "#10b981",
    "#f59e0b", "#ef6b6b", "#ec4899", "#8b5cf6",
    "#0f766e", "#475569",
  ];

  const state = { user: null };

  function renderColors(selected) {
    const root = $("#color-options");
    if (!root) return;
    root.innerHTML = COLORS.map(
      (color) =>
        `<button class="color-option ${color.toLowerCase() === String(selected).toLowerCase() ? "is-selected" : ""}"
           type="button" data-color="${color}" style="background:${color}"
           aria-label="Choose avatar colour ${color}" aria-pressed="${color.toLowerCase() === String(selected).toLowerCase()}"></button>`
    ).join("");
  }

  function syncIdentity(user) {
    const avatar = $("#settings-avatar");
    if (avatar) {
      avatar.style.background = user.avatar_color;
      avatar.textContent = K.initials(user.name);
    }
    const name = $("#settings-avatar-name");
    const email = $("#settings-avatar-email");
    if (name) name.textContent = user.name;
    if (email) email.textContent = user.email;
    const side = $("#side-capacity");
    const sideCopy = $("#side-capacity-copy");
    if (side) side.textContent = `${user.weekly_capacity}h`;
    if (sideCopy) sideCopy.textContent = `${user.weekly_capacity}h`;

    const headerAvatar = $(".profile-trigger .avatar");
    if (headerAvatar) {
      headerAvatar.style.background = user.avatar_color;
      headerAvatar.textContent = K.initials(user.name);
    }
    const popoverAvatar = $(".profile-popover-head .avatar");
    if (popoverAvatar) {
      popoverAvatar.style.background = user.avatar_color;
      popoverAvatar.textContent = K.initials(user.name);
    }
    const triggerName = $(".profile-trigger-copy strong");
    if (triggerName) triggerName.textContent = user.name;
    const triggerRole = $(".profile-trigger-copy small");
    if (triggerRole) triggerRole.textContent = user.job_title || "Team Member";
    const popoverName = $(".profile-popover-head strong");
    if (popoverName) popoverName.textContent = user.name;
  }

  function fill(user) {
    state.user = user;
    $("#profile-name").value = user.name || "";
    $("#profile-job").value = user.job_title || "";
    $("#profile-email").value = user.email || "";
    $("#profile-capacity").value = user.weekly_capacity ?? 40;
    $("#profile-color").value = user.avatar_color || COLORS[0];
    renderColors(user.avatar_color || COLORS[0]);
    syncIdentity(user);
  }

  async function load() {
    try {
      const data = await K.api("/api/auth/me");
      fill(data.user);
    } catch (error) {
      K.toast(error.message, { type: "error", title: "Profile could not load" });
    }
  }

  $("#color-options")?.addEventListener("click", (event) => {
    const option = event.target.closest("[data-color]");
    if (!option) return;
    const color = option.dataset.color;
    $("#profile-color").value = color;
    syncIdentity(Object.assign({}, state.user || {}, { avatar_color: color }));
    renderColors(color);
  });

  $("#profile-form")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const payload = {
      name: ($("#profile-name").value || "").trim(),
      job_title: ($("#profile-job").value || "").trim(),
      weekly_capacity: Number($("#profile-capacity").value),
      avatar_color: $("#profile-color").value,
    };
    if (!payload.name) {
      K.toast("Your name cannot be empty.", { type: "error" });
      return;
    }
    if (Number.isNaN(payload.weekly_capacity) || payload.weekly_capacity < 0) {
      K.toast("Weekly capacity must be zero or more.", { type: "error" });
      return;
    }
    const button = $("#profile-save");
    K.setBusy(button, true, "Saving…");
    try {
      const data = await K.api("/api/auth/profile", { method: "PUT", body: payload });
      state.user = Object.assign({}, state.user, data.user);
      fill(state.user);
      K.toast("Profile updated. Capacity changes apply to the next Pulse calculation.");
    } catch (error) {
      K.toast(error.message, { type: "error" });
    } finally {
      K.setBusy(button, false);
    }
  });

  $("#profile-reset")?.addEventListener("click", (event) => {
    event.preventDefault();
    if (state.user) fill(state.user);
  });

  $("#password-form")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const currentPassword = $("#current-password").value;
    const newPassword = $("#new-password").value;
    const confirmPassword = $("#confirm-password").value;
    if (!currentPassword || !newPassword) {
      K.toast("Enter your current and new password.", { type: "error" });
      return;
    }
    if (newPassword.length < 8 || !/[A-Za-z]/.test(newPassword) || !/\d/.test(newPassword)) {
      K.toast("Use at least 8 characters including one letter and one number.", { type: "error" });
      return;
    }
    if (newPassword !== confirmPassword) {
      K.toast("The new passwords do not match.", { type: "error" });
      return;
    }
    const button = $("#password-save");
    K.setBusy(button, true, "Updating…");
    try {
      await K.api("/api/auth/password", {
        method: "POST",
        body: { current_password: currentPassword, new_password: newPassword },
      });
      $("#password-form").reset();
      K.toast("Password updated.");
    } catch (error) {
      K.toast(error.message, { type: "error" });
    } finally {
      K.setBusy(button, false);
    }
  });

  load();
})();
