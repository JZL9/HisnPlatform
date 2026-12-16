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

  // Dusk over Najd: the new theme spreads from the toggle like a soft horizon while the old page
  // warms to sunset (going dark) or brightens to first light (going light). Plain switch when the
  // browser has no View Transitions or the visitor prefers reduced motion.
  function shiftTheme(next, button) {
    var still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (still || !document.startViewTransition) {
      applyTheme(next);
      return;
    }
    var box = button.getBoundingClientRect();
    var x = box.left + box.width / 2;
    var y = box.top + box.height / 2;
    var reach = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));
    root.style.setProperty("--shift-x", x + "px");
    root.style.setProperty("--shift-y", y + "px");
    root.style.setProperty("--shift-reach", Math.ceil(reach) + "px");
    root.setAttribute("data-theme-shift", next === "dark" ? "dusk" : "dawn");
    var shift = document.startViewTransition(function () {
      applyTheme(next);
    });
    shift.finished.finally(function () {
      root.removeAttribute("data-theme-shift");
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    syncToggles(root.getAttribute("data-bs-theme"));
    document.querySelectorAll("[data-theme-toggle]").forEach(function (button) {
      button.addEventListener("click", function () {
        var next = root.getAttribute("data-bs-theme") === "dark" ? "light" : "dark";
        try {
          localStorage.setItem(storageKey, next);
        } catch (error) {}
        shiftTheme(next, button);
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

  // Copy buttons: <button data-copy="id-of-element"> copies that element's text and says so.
  document.addEventListener("click", function (event) {
    var button = event.target.closest("[data-copy]");
    if (!button) {
      return;
    }
    var source = document.getElementById(button.getAttribute("data-copy"));
    if (!source) {
      return;
    }
    var label = button.querySelector("[data-copy-label]");
    var original = label ? label.textContent : "";
    function flash(text) {
      if (!label) {
        return;
      }
      label.textContent = text;
      button.classList.add("is-copied");
      window.clearTimeout(button._hisnCopy);
      button._hisnCopy = window.setTimeout(function () {
        label.textContent = original;
        button.classList.remove("is-copied");
      }, 2000);
    }
    function selectSource() {
      var range = document.createRange();
      range.selectNodeContents(source);
      var selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
    }
    var text = source.textContent.trim();
    if (!navigator.clipboard) {
      selectSource();
      return;
    }
    navigator.clipboard.writeText(text).then(function () {
      flash(button.getAttribute("data-copied") || original);
    }, selectSource);
  });

  // The score counts up while the fortress wall builds, unless the person prefers less motion.
  var counter = document.querySelector("[data-count-up]");
  if (counter && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    var target = parseInt(counter.getAttribute("data-count-up"), 10);
    if (target > 0) {
      var started = null;
      var duration = 1100;
      counter.textContent = "0";
      var step = function (now) {
        if (started === null) {
          started = now;
        }
        var progress = Math.min(1, (now - started) / duration);
        var eased = 1 - Math.pow(1 - progress, 3);
        counter.textContent = String(Math.round(target * eased));
        if (progress < 1) {
          window.requestAnimationFrame(step);
        }
      };
      window.requestAnimationFrame(step);
    }
  }
})();
