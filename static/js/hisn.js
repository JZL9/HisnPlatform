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
  });
})();
