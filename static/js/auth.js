/* Login and registration flows. */
(function () {
  "use strict";

  const K = window.Karya;
  const errorBox = document.getElementById("auth-error");

  function showError(message) {
    if (!errorBox) return;
    errorBox.textContent = message;
    errorBox.hidden = false;
  }

  function hideError() {
    if (errorBox) errorBox.hidden = true;
  }

  function busy(button, isBusy, idleLabel) {
    if (!button) return;
    button.disabled = isBusy;
    button.classList.toggle("is-loading", isBusy);
    const label = button.querySelector("span");
    if (label) label.textContent = isBusy ? "Please wait…" : idleLabel;
  }

  const loginForm = document.getElementById("login-form");
  if (loginForm) {
    const submit = document.getElementById("login-submit");
    loginForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      hideError();
      const email = loginForm.email.value.trim();
      const password = loginForm.password.value;
      if (!email || !password) {
        showError("Enter your email and password to continue.");
        return;
      }
      busy(submit, true);
      try {
        await K.api("/api/auth/login", { method: "POST", body: { email, password } });
        const next = document.body.dataset.next;
        window.location.href = next && next.startsWith("/") && !next.startsWith("//") ? next : "/";
      } catch (error) {
        showError(error.message);
        busy(submit, false, "Sign in");
      }
    });

    const demo = document.getElementById("use-demo");
    demo?.addEventListener("click", () => {
      loginForm.email.value = "demo@karya.app";
      loginForm.password.value = "Demo@123";
      hideError();
      loginForm.requestSubmit();
    });
  }

  const registerForm = document.getElementById("register-form");
  if (registerForm) {
    const submit = document.getElementById("register-submit");
    registerForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      hideError();
      const payload = {
        name: registerForm.name.value.trim(),
        email: registerForm.email.value.trim(),
        password: registerForm.password.value,
        job_title: registerForm.job_title.value.trim(),
      };
      if (!payload.name || !payload.email || !payload.password) {
        showError("Name, email and password are required.");
        return;
      }
      if (payload.password.length < 8 || !/[A-Za-z]/.test(payload.password) || !/\d/.test(payload.password)) {
        showError("Use at least 8 characters including one letter and one number.");
        return;
      }
      busy(submit, true);
      try {
        await K.api("/api/auth/register", { method: "POST", body: payload });
        window.location.href = "/";
      } catch (error) {
        showError(error.message);
        busy(submit, false, "Create account");
      }
    });
  }
})();
