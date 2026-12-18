/* About and contact pages: tabs that walk through what HISN does, and a live
   preview of the contact message. No network, no storage. */
(function () {
  "use strict";
  var still = window.matchMedia("(prefers-reduced-motion: reduce)");

  function motionPaused() {
    return still.matches || document.documentElement.hasAttribute("data-motion-paused");
  }

  // ---- About: an ARIA tab list. It steps on its own until the visitor touches it.
  var tabs = document.querySelector("[data-tabs]");
  if (tabs) {
    var buttons = Array.prototype.slice.call(tabs.querySelectorAll("[role=tab]"));
    var timer = null;

    function show(index, focus) {
      buttons.forEach(function (button, i) {
        var on = i === index;
        var panel = document.getElementById(button.getAttribute("aria-controls"));
        button.setAttribute("aria-selected", on ? "true" : "false");
        button.tabIndex = on ? 0 : -1;
        panel.hidden = !on;
        if (on) {
          panel.classList.remove("is-in");
          void panel.offsetWidth;  // restart the entrance animation
          panel.classList.add("is-in");
        }
      });
      if (focus) buttons[index].focus();
    }
    function current() {
      return buttons.findIndex(function (b) { return b.getAttribute("aria-selected") === "true"; });
    }
    function stop() {
      if (timer) clearInterval(timer);
      timer = null;
    }

    buttons.forEach(function (button, i) {
      button.addEventListener("click", function () { stop(); show(i, false); });
      button.addEventListener("keydown", function (event) {
        var rtl = document.documentElement.dir === "rtl";
        var step = { ArrowDown: 1, ArrowUp: -1, ArrowRight: rtl ? -1 : 1, ArrowLeft: rtl ? 1 : -1 }[event.key];
        if (event.key === "Home") step = -current();
        if (event.key === "End") step = buttons.length - 1 - current();
        if (step === undefined) return;
        event.preventDefault();
        stop();
        show((current() + step + buttons.length) % buttons.length, true);
      });
    });
    tabs.addEventListener("pointerenter", stop);
    tabs.addEventListener("focusin", stop);
    show(0, false);
    if (!still.matches) {
      timer = setInterval(function () {
        if (!document.hidden && !motionPaused()) show((current() + 1) % buttons.length, false);
      }, 4500);
    }
  }

  // ---- Contact: live preview, a character count and a hint for the chosen topic.
  var form = document.querySelector("[data-contact-form]");
  if (form) {
    var letter = document.querySelector("[data-letter]");
    var hints = {};
    var template = document.querySelector("template[data-hints]");
    if (template) {
      Array.prototype.forEach.call(template.content.querySelectorAll("[data-for]"), function (node) {
        hints[node.getAttribute("data-for")] = node.textContent;
      });
    }
    var name = form.querySelector("[name=name]");
    var message = form.querySelector("[name=message]");
    var count = form.querySelector("[data-count]");
    var hint = form.querySelector("[data-topic-hint]");

    function fill(key, value) {
      var target = letter && letter.querySelector('[data-preview="' + key + '"]');
      if (!target) return;
      var text = value.trim();
      target.textContent = text || target.getAttribute("data-empty") || "";
      target.classList.toggle("is-empty", !text);
    }
    function update() {
      var topic = form.querySelector("[name=topic]:checked");
      var label = topic ? topic.parentNode.textContent : "";
      fill("name", name ? name.value : "");
      fill("topic", label);
      fill("message", message ? message.value : "");
      if (count && message) count.textContent = message.value.length + " / 2000";
      if (hint) hint.textContent = topic ? hints[topic.value] || "" : "";
      if (letter) letter.classList.toggle("is-written", !!(message && message.value.trim()));
    }
    form.addEventListener("input", update);
    form.addEventListener("change", update);
    form.addEventListener("submit", function () {
      if (letter && !motionPaused()) letter.classList.add("is-sealed");
    });
    update();
    var invalid = form.querySelector('[aria-invalid="true"]');
    if (invalid) invalid.focus();
  }
})();
