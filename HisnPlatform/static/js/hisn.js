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

// Quality-of-life helpers: quick jump, busy buttons, unsaved-text guard, self-clearing notices, back to top.
(function () {
  var still = function () {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  };

  // ---- Quick jump: Ctrl/Cmd+K or "/" opens a search over the sidebar's pages plus a few actions.
  function fold(text) {
    // Case, Arabic diacritics and letter variants should not stop a match.
    return (text || "").toLowerCase().normalize("NFKD")
      .replace(/[̀-ًͯ-ٰٟـ]/g, "")
      .replace(/[آأإ]/g, "ا").replace(/ة/g, "ه").replace(/ى/g, "ي").trim();
  }

  function setUpQuickJump() {
    var dialog = document.querySelector("[data-quick-jump]");
    if (!dialog || typeof dialog.showModal !== "function") {
      return;
    }
    var input = dialog.querySelector("input");
    var list = dialog.querySelector("ul");
    var sprite = (document.querySelector("svg.icon use") || {}).getAttribute
      ? document.querySelector("svg.icon use").getAttribute("href").split("#")[0] : "";
    var pages = [];
    var seen = {};
    document.querySelectorAll(".app-sidebar a[href]").forEach(function (link) {
      var label = link.textContent.replace(/\s+/g, " ").trim();
      var href = link.getAttribute("href");
      if (!label || seen[href] || href.charAt(0) === "#") {
        return;
      }
      seen[href] = true;
      var use = link.querySelector("svg use");
      pages.push({ label: label, href: href, icon: use ? use.getAttribute("href").split("#")[1] : "arrow" });
    });
    var results = [];
    var active = 0;

    function icon(name) {
      return '<svg class="icon" aria-hidden="true" focusable="false"><use href="' + sprite + "#" + name + '"></use></svg>';
    }

    function render() {
      var query = input.value.trim();
      var wanted = fold(query);
      results = pages.filter(function (page) {
        return !wanted || fold(page.label).indexOf(wanted) !== -1;
      });
      if (query) {
        results.push({ label: dialog.dataset.findingsLabel + " “" + query + "”", icon: "alert",
                       href: dialog.dataset.findingsUrl + "?q=" + encodeURIComponent(query) });
        results.push({ label: dialog.dataset.domainsLabel + " “" + query + "”", icon: "globe",
                       href: dialog.dataset.domainsUrl + "?q=" + encodeURIComponent(query) });
      }
      if (!wanted || fold(dialog.dataset.themeLabel).indexOf(wanted) !== -1) {
        results.push({ label: dialog.dataset.themeLabel, icon: "moon", action: "theme" });
      }
      active = Math.min(active, Math.max(results.length - 1, 0));
      list.innerHTML = "";
      if (!results.length) {
        var empty = document.createElement("li");
        empty.className = "quick-jump-empty";
        empty.textContent = dialog.dataset.empty;
        list.appendChild(empty);
      }
      results.forEach(function (item, index) {
        var option = document.createElement("li");
        option.id = "quickJumpOption" + index;
        option.setAttribute("role", "option");
        option.setAttribute("aria-selected", index === active ? "true" : "false");
        option.innerHTML = icon(item.icon) + "<span></span>";
        option.querySelector("span").textContent = item.label;
        option.addEventListener("mousemove", function () {
          if (active !== index) {
            active = index;
            mark();
          }
        });
        option.addEventListener("click", function () {
          choose(index);
        });
        list.appendChild(option);
      });
      mark();
    }

    function mark() {
      list.querySelectorAll("[role=option]").forEach(function (option, index) {
        option.setAttribute("aria-selected", index === active ? "true" : "false");
        if (index === active) {
          input.setAttribute("aria-activedescendant", option.id);
          option.scrollIntoView({ block: "nearest" });
        }
      });
      if (!results.length) {
        input.removeAttribute("aria-activedescendant");
      }
    }

    function choose(index) {
      var item = results[index];
      if (!item) {
        return;
      }
      dialog.close();
      if (item.action === "theme") {
        var toggle = document.querySelector("[data-theme-toggle]");
        if (toggle) {
          toggle.click();
        }
        return;
      }
      window.location.href = item.href;
    }

    function open() {
      if (dialog.open) {
        return;
      }
      input.value = "";
      active = 0;
      render();
      dialog.showModal();
      input.focus();
    }

    document.querySelectorAll("[data-quick-jump-open]").forEach(function (button) {
      button.addEventListener("click", function () {
        var drawer = document.querySelector(".offcanvas.show");
        if (drawer && window.bootstrap) {
          window.bootstrap.Offcanvas.getOrCreateInstance(drawer).hide();
        }
        open();
      });
    });
    input.addEventListener("input", function () {
      active = 0;
      render();
    });
    input.addEventListener("keydown", function (event) {
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        if (results.length) {
          active = (active + (event.key === "ArrowDown" ? 1 : -1) + results.length) % results.length;
          mark();
        }
      } else if (event.key === "Enter") {
        event.preventDefault();
        choose(active);
      }
    });
    dialog.addEventListener("click", function (event) {
      if (event.target === dialog) {
        dialog.close();  // a click on the backdrop
      }
    });
    document.addEventListener("keydown", function (event) {
      var typing = /^(input|textarea|select)$/i.test(event.target.tagName) || event.target.isContentEditable;
      if ((event.key === "k" || event.key === "K") && (event.ctrlKey || event.metaKey) && !event.altKey) {
        event.preventDefault();
        if (dialog.open) {
          dialog.close();
        } else {
          open();
        }
      } else if (event.key === "/" && !typing && !event.ctrlKey && !event.metaKey && !event.altKey) {
        event.preventDefault();
        open();
      }
    });
  }

  // ---- Busy buttons: a sent form shows a spinner on its button and ignores a second click.
  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (event.defaultPrevented || (form.getAttribute("method") || "get").toLowerCase() !== "post" ||
        form.hasAttribute("hx-post") || form.hasAttribute("data-no-busy") || form.target === "_blank") {
      return;
    }
    if (form.hasAttribute("data-busy")) {
      event.preventDefault();
      return;
    }
    form.setAttribute("data-busy", "");
    form.removeAttribute("data-dirty");
    var button = event.submitter;
    if (button) {
      button.classList.add("is-busy");
      button.setAttribute("aria-busy", "true");
    }
    // A file download never leaves the page, so the form wakes up again.
    window.setTimeout(function () {
      settle(form);
    }, 8000);
  });

  function settle(form) {
    form.removeAttribute("data-busy");
    form.querySelectorAll(".is-busy").forEach(function (button) {
      button.classList.remove("is-busy");
      button.removeAttribute("aria-busy");
    });
  }

  window.addEventListener("pageshow", function (event) {
    if (event.persisted) {
      document.querySelectorAll("form[data-busy]").forEach(settle);
    }
  });

  // ---- Unsaved text: leaving a page with a typed but unsent comment or message asks first.
  document.addEventListener("input", function (event) {
    var form = event.target.form;
    if (event.target.tagName === "TEXTAREA" && form && (form.getAttribute("method") || "").toLowerCase() === "post") {
      if (event.target.value.trim() && event.target.value !== event.target.defaultValue) {
        form.setAttribute("data-dirty", "");
      } else {
        form.removeAttribute("data-dirty");
      }
    }
  });
  window.addEventListener("beforeunload", function (event) {
    if (document.querySelector("form[data-dirty]")) {
      event.preventDefault();
      event.returnValue = "";
    }
  });

  document.addEventListener("DOMContentLoaded", function () {
    setUpQuickJump();

    // ---- Notices: success and info notes clear themselves when their timer bar runs out.
    // Hover or focus pauses the bar; errors and warnings stay until closed.
    document.querySelectorAll(".alert[data-autohide]").forEach(function (alert) {
      if (still()) {
        alert.removeAttribute("data-autohide");
        return;
      }
      alert.addEventListener("animationend", function (event) {
        if (event.pseudoElement === "::after" && window.bootstrap) {
          window.bootstrap.Alert.getOrCreateInstance(alert).close();
        }
      });
    });

    // ---- Back to top: appears once a full screen has scrolled by.
    var top = document.querySelector("[data-to-top]");
    if (top) {
      var ticking = false;
      var update = function () {
        ticking = false;
        var show = window.scrollY > window.innerHeight;
        if (show && top.hidden) {
          top.hidden = false;
        } else if (!show && !top.hidden) {
          top.hidden = true;
        }
      };
      window.addEventListener("scroll", function () {
        if (!ticking) {
          ticking = true;
          window.requestAnimationFrame(update);
        }
      }, { passive: true });
      top.addEventListener("click", function (event) {
        event.preventDefault();
        window.scrollTo({ top: 0, behavior: still() ? "auto" : "smooth" });
        var main = document.getElementById("main");
        if (main) {
          main.focus({ preventScroll: true });
        }
      });
      update();
    }

    // ---- Site header: tucks away while scrolling down, returns on any scroll up.
    var header = document.querySelector(".site-header");
    if (header) {
      var lastY = window.scrollY;
      var headerTicking = false;
      var keepShown = function () {
        return header.contains(document.activeElement) || header.querySelector(".navbar-collapse.show, .navbar-collapse.collapsing");
      };
      var tuck = function () {
        headerTicking = false;
        var y = Math.max(window.scrollY, 0);
        var delta = y - lastY;
        if (Math.abs(delta) < 6) {
          return;
        }
        var hide = delta > 0 && y > header.offsetHeight + 40 && !keepShown();
        header.classList.toggle("is-tucked", hide);
        lastY = y;
      };
      window.addEventListener("scroll", function () {
        if (!headerTicking) {
          headerTicking = true;
          window.requestAnimationFrame(tuck);
        }
      }, { passive: true });
      header.addEventListener("focusin", function () {
        header.classList.remove("is-tucked");
      });
    }

    document.querySelectorAll("[data-soft-scroll]").forEach(setUpSoftScroll);
    setUpDialogButtons();
  });

  // ---- Popups opened by <button commandfor command="show-modal|close">. Browsers that already support
  // these buttons do it themselves; this fills in for older ones, and closes a popup on a backdrop click.
  function setUpDialogButtons() {
    var native = "commandForElement" in HTMLButtonElement.prototype;
    if (!native) {
      document.addEventListener("click", function (event) {
        var button = event.target.closest("button[commandfor][command]");
        if (!button) {
          return;
        }
        var dialog = document.getElementById(button.getAttribute("commandfor"));
        if (!dialog || dialog.tagName !== "DIALOG") {
          return;
        }
        var command = button.getAttribute("command");
        if (command === "show-modal" && !dialog.open) {
          dialog.showModal();
        } else if (command === "close" && dialog.open) {
          dialog.close();
        }
      });
    }
    // A whole plan card opens its popup, not just the button at the bottom.
    document.addEventListener("click", function (event) {
      var card = event.target.closest(".plan-card.is-choosable");
      if (!card || event.target.closest("a, button, input, label, select, textarea")) {
        return;
      }
      var selection = window.getSelection && window.getSelection();
      if (selection && String(selection).length) {
        return;
      }
      var open = card.querySelector(".plan-open");
      if (open) {
        open.click();
      }
    });
    document.querySelectorAll("dialog[closedby='any']").forEach(function (dialog) {
      if ("closedBy" in dialog) {
        return;
      }
      dialog.addEventListener("click", function (event) {
        if (event.target !== dialog) {
          return;
        }
        var box = dialog.getBoundingClientRect();
        var inside = event.clientX >= box.left && event.clientX <= box.right && event.clientY >= box.top && event.clientY <= box.bottom;
        if (!inside) {
          dialog.close();
        }
      });
    });
  }

  // ---- Soft scrolling: a floating thumb instead of the system scrollbar (see hisn.css).
  function setUpSoftScroll(area) {
    var host = area.parentElement;
    var thumb = document.createElement("span");
    thumb.className = "soft-thumb";
    thumb.setAttribute("aria-hidden", "true");
    host.setAttribute("data-soft-host", "");
    host.appendChild(thumb);
    var pad = 8;
    var size = 0;
    var track = 0;
    var hideTimer = 0;
    var frame = 0;

    function measure() {
      frame = 0;
      var view = area.clientHeight;
      var full = area.scrollHeight;
      var scrollable = full > view + 1;
      host.toggleAttribute("data-scrollable", scrollable);
      area.toggleAttribute("data-more-above", scrollable && area.scrollTop > 2);
      area.toggleAttribute("data-more-below", scrollable && area.scrollTop + view < full - 2);
      if (!scrollable) {
        return;
      }
      track = view - pad * 2;
      size = Math.max(32, Math.round(track * view / full));
      var travel = track - size;
      var at = full - view > 0 ? area.scrollTop / (full - view) : 0;
      thumb.style.blockSize = size + "px";
      thumb.style.transform = "translateY(" + (area.offsetTop + pad + Math.round(travel * at)) + "px)";
    }
    function schedule() {
      if (!frame) {
        frame = window.requestAnimationFrame(measure);
      }
    }
    function flash() {
      host.classList.add("is-scrolling");
      window.clearTimeout(hideTimer);
      hideTimer = window.setTimeout(function () {
        host.classList.remove("is-scrolling");
      }, 900);
    }

    area.addEventListener("scroll", function () {
      schedule();
      flash();
    }, { passive: true });
    window.addEventListener("resize", schedule);
    if ("ResizeObserver" in window) {
      var observer = new ResizeObserver(schedule);
      observer.observe(area);
      Array.prototype.forEach.call(area.children, function (child) {
        observer.observe(child);
      });
    }

    // Dragging the thumb scrolls the area, like a native scrollbar.
    thumb.addEventListener("pointerdown", function (event) {
      if (event.button !== 0) {
        return;
      }
      event.preventDefault();
      var startY = event.clientY;
      var startTop = area.scrollTop;
      var ratio = (area.scrollHeight - area.clientHeight) / Math.max(1, track - size);
      thumb.setPointerCapture(event.pointerId);
      thumb.classList.add("is-dragging");
      document.documentElement.classList.add("soft-dragging");
      function move(moveEvent) {
        area.scrollTop = startTop + (moveEvent.clientY - startY) * ratio;
      }
      function stop() {
        thumb.classList.remove("is-dragging");
        document.documentElement.classList.remove("soft-dragging");
        thumb.removeEventListener("pointermove", move);
        thumb.removeEventListener("pointerup", stop);
        thumb.removeEventListener("pointercancel", stop);
        flash();
      }
      thumb.addEventListener("pointermove", move);
      thumb.addEventListener("pointerup", stop);
      thumb.addEventListener("pointercancel", stop);
    });

    // Keep the current page's link in view when the menu is taller than the window.
    var current = area.querySelector("[aria-current='page'], .active");
    if (current && area.scrollHeight > area.clientHeight) {
      var box = current.getBoundingClientRect();
      var frameBox = area.getBoundingClientRect();
      if (box.bottom > frameBox.bottom || box.top < frameBox.top) {
        area.scrollTop += box.top - frameBox.top - area.clientHeight / 3;
      }
    }
    measure();
  }
})();

/* Ticket conversations: keep the newest message in view, and do not refresh the thread while
   someone is writing a report or a reply (the poll would wipe what they typed). */
(function () {
  function toBottom(thread) {
    if (thread) thread.scrollTop = thread.scrollHeight;
  }
  document.addEventListener("DOMContentLoaded", function () {
    toBottom(document.querySelector("[data-chat-thread]"));
  });
  document.addEventListener("htmx:beforeRequest", function (event) {
    var thread = event.detail.elt;
    if (!thread.matches || !thread.matches("[data-chat-thread]")) return;
    var compose = document.querySelector("[data-chat-compose] textarea");
    if (thread.querySelector("details[open]") || (compose && document.activeElement === compose && compose.value)) {
      event.preventDefault();
      return;
    }
    thread.dataset.atBottom = thread.scrollHeight - thread.scrollTop - thread.clientHeight < 40 ? "1" : "";
  });
  document.addEventListener("htmx:afterSwap", function (event) {
    var thread = event.detail.elt;
    if (thread.matches && thread.matches("[data-chat-thread]") && thread.dataset.atBottom) toBottom(thread);
  });
})();
