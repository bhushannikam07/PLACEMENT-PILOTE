/* PlacementPilot Core Client Interactions (Vanilla JS, CSRF-safe, Accessible) */

(function () {
  "use strict";

  function getCookie(name) {
    const match = document.cookie.match(new RegExp("(^| )" + name + "=([^;]+)"));
    return match ? decodeURIComponent(match[2]) : "";
  }

  window.PP = {
    getCsrfToken: function () {
      return getCookie("pp_csrf");
    },

    apiFetch: async function (url, options) {
      const opts = Object.assign({ headers: {} }, options || {});
      const method = (opts.method || "GET").toUpperCase();
      if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
        opts.headers["X-CSRF-Token"] = window.PP.getCsrfToken();
      }
      if (opts.body && !(opts.body instanceof FormData) && !opts.headers["Content-Type"]) {
        opts.headers["Content-Type"] = "application/json";
      }
      const res = await fetch(url, opts);
      const isJson = (res.headers.get("content-type") || "").includes("application/json");
      const data = isJson ? await res.json() : await res.text();
      if (!res.ok) {
        const msg = data && data.detail ? data.detail : "Request failed (" + res.status + ")";
        throw new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
      }
      return data;
    },

    showAlert: function (container, message, type) {
      if (!container) return;
      container.className = "alert " + (type === "success" ? "alert-success" : "alert-error");
      container.textContent = message;
      container.hidden = false;
    },

    clearAlert: function (container) {
      if (!container) return;
      container.hidden = true;
      container.textContent = "";
    },
  };

  // Theme Toggle
  function initTheme() {
    const toggleBtn = document.getElementById("theme-toggle-btn");
    if (!toggleBtn) return;

    function syncLabel() {
      const isDark = document.documentElement.classList.contains("dark");
      toggleBtn.textContent = isDark ? "Light Theme" : "Dark Theme";
      toggleBtn.setAttribute("aria-pressed", String(isDark));
    }

    syncLabel();
    toggleBtn.addEventListener("click", function () {
      const isDark = document.documentElement.classList.toggle("dark");
      try {
        localStorage.setItem("pp_theme", isDark ? "dark" : "light");
      } catch (_e) {}
      syncLabel();
      document.dispatchEvent(new CustomEvent("pp:theme-changed", { detail: { dark: isDark } }));
    });
  }

  // Mobile Navigation Drawer
  function initMobileNav() {
    const btn = document.getElementById("mobile-menu-btn");
    const sidebar = document.getElementById("app-sidebar");
    if (!btn || !sidebar) return;

    btn.addEventListener("click", function () {
      const open = sidebar.classList.toggle("open");
      btn.setAttribute("aria-expanded", String(open));
    });

    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && sidebar.classList.contains("open")) {
        sidebar.classList.remove("open");
        btn.setAttribute("aria-expanded", "false");
        btn.focus();
      }
    });
  }

  // Logout Button
  function initLogout() {
    const logoutBtn = document.getElementById("logout-btn");
    if (!logoutBtn) return;
    logoutBtn.addEventListener("click", async function () {
      try {
        await window.PP.apiFetch("/api/auth/logout", { method: "POST" });
      } catch (_e) {}
      window.location.href = "/login";
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    initTheme();
    initMobileNav();
    initLogout();
  });
})();
