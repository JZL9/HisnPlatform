(function () {
  var storageKey = "hisn-theme";
  var root = document.documentElement;

  function storedTheme() {
    try {
      return localStorage.getItem(storageKey);
    } catch (error) {
      return null;
    }
  }

  function preferredTheme() {
    var saved = storedTheme();
    if (saved === "light" || saved === "dark") {
      return saved;
    }
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }

  function syncToggles(theme) {
    document.querySelectorAll("[data-theme-toggle]").forEach(function (button) {
      button.setAttribute("aria-pressed", theme === "dark" ? "true" : "false");
      var lightLabel = button.querySelector("[data-theme-label-light]");
      var darkLabel = button.querySelector("[data-theme-label-dark]");
      if (lightLabel && darkLabel) {
        lightLabel.hidden = theme === "dark";
        darkLabel.hidden = theme !== "dark";
      }
    });
  }

  function applyTheme(theme) {
    root.setAttribute("data-bs-theme", theme);
    syncToggles(theme);
  }

  root.setAttribute("data-bs-theme", preferredTheme());

  document.addEventListener("DOMContentLoaded", function () {
    syncToggles(root.getAttribute("data-bs-theme"));
    document.querySelectorAll("[data-theme-toggle]").forEach(function (button) {
      button.addEventListener("click", function () {
        var next = root.getAttribute("data-bs-theme") === "dark" ? "light" : "dark";
        try {
          localStorage.setItem(storageKey, next);
        } catch (error) {}
        applyTheme(next);
      });
    });
    document.querySelectorAll("[data-print]").forEach(function (button) {
      button.addEventListener("click", function () {
        window.print();
      });
    });

    // Show/hide password (one field, no confirm).
    document.querySelectorAll("[data-password-toggle]").forEach(function (button) {
      var input = document.getElementById(button.getAttribute("data-password-toggle"));
      if (!input) {
        return;
      }
      button.hidden = false;
      button.addEventListener("click", function () {
        var show = input.type === "password";
        input.type = show ? "text" : "password";
        button.setAttribute("aria-pressed", show ? "true" : "false");
      });
    });

    // In-place reveal (compare table): no request, no modal.
    document.querySelectorAll("[data-reveal]").forEach(function (button) {
      var target = document.getElementById(button.getAttribute("data-reveal"));
      if (!target) {
        return;
      }
      button.addEventListener("click", function () {
        var open = button.getAttribute("aria-expanded") !== "true";
        button.setAttribute("aria-expanded", open ? "true" : "false");
        target.hidden = !open;
      });
    });
  });

  // Skeleton only when a swap takes longer than 300 ms.
  document.addEventListener("htmx:beforeRequest", function (event) {
    var target = event.detail.target;
    if (!target) {
      return;
    }
    target._hisnTimer = window.setTimeout(function () {
      target.classList.add("is-waiting");
    }, 300);
  });
  document.addEventListener("htmx:afterRequest", function (event) {
    var target = event.detail.target;
    if (target) {
      window.clearTimeout(target._hisnTimer);
      target.classList.remove("is-waiting");
    }
  });
})();
