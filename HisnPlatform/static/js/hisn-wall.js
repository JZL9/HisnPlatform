/* The landing wall: a flashlight the visitor moves over a fortress wall to find
   the cracks an attacker would see. Decoration only: no network, no storage.
   The same facts are in the figcaption and the aim buttons. */
(function () {
  "use strict";

  var wall = document.querySelector("[data-wall]");
  if (!wall) return;
  var stage = wall.querySelector("[data-wall-stage]");
  var say = wall.querySelector("[data-wall-say]");
  var aims = Array.prototype.slice.call(wall.querySelectorAll("[data-aim]"));
  var cracks = Array.prototype.slice.call(wall.querySelectorAll("[data-crack]"));
  var still = window.matchMedia("(prefers-reduced-motion: reduce)");
  var pos = { x: 0.3, y: 0.34 };
  var touched = false;
  var tween = null;
  var wander = null;
  var next = 0;

  function motionPaused() {
    return still.matches || document.documentElement.hasAttribute("data-motion-paused");
  }

  function cancelTween() {
    if (tween !== null) cancelAnimationFrame(tween);
    tween = null;
  }

  function bricks(into) {
    for (var row = 0; row < 8; row++) {
      var odd = row % 2 === 1;
      var count = odd ? 6 : 7;
      if (odd) into.appendChild(brick(true));
      for (var i = 0; i < count; i++) into.appendChild(brick(false));
      if (odd) into.appendChild(brick(true));
    }
  }
  function brick(half) {
    var b = document.createElement("span");
    b.className = half ? "brick half" : "brick";
    return b;
  }

  bricks(wall.querySelector("[data-wall-bricks]"));
  var lit = document.createElement("div");
  lit.className = "wall-lit";
  bricks(lit);
  stage.insertBefore(lit, wall.querySelector("[data-crack]"));

  function centre(crack) {
    var box = stage.getBoundingClientRect();
    var c = crack.getBoundingClientRect();
    return { x: (c.left + c.width / 2 - box.left) / box.width, y: (c.top + c.height / 2 - box.top) / box.height };
  }

  function place(x, y) {
    pos.x = Math.min(1, Math.max(0, x));
    pos.y = Math.min(1, Math.max(0, y));
    stage.style.setProperty("--lx", (pos.x * 100).toFixed(2) + "%");
    stage.style.setProperty("--ly", (pos.y * 100).toFixed(2) + "%");
    var box = stage.getBoundingClientRect();
    var radius = parseFloat(getComputedStyle(wall).getPropertyValue("--lr")) || 92;
    cracks.forEach(function (crack) {
      var c = centre(crack);
      var dx = (c.x - pos.x) * box.width;
      var dy = (c.y - pos.y) * box.height;
      crack.classList.toggle("is-lit", Math.sqrt(dx * dx + dy * dy) < radius * 0.7);
    });
  }

  function glide(to, done) {
    cancelTween();
    if (motionPaused()) {
      place(to.x, to.y);
      if (done) done();
      return;
    }
    var from = { x: pos.x, y: pos.y };
    var start = null;
    function step(now) {
      if (start === null) start = now;
      var t = Math.min(1, (now - start) / 650);
      var e = 1 - Math.pow(1 - t, 3);
      place(from.x + (to.x - from.x) * e, from.y + (to.y - from.y) * e);
      if (t < 1) {
        tween = requestAnimationFrame(step);
      } else {
        tween = null;
        if (done) done();
      }
    }
    tween = requestAnimationFrame(step);
  }

  function aim(index, announce) {
    var crack = cracks[index];
    aims.forEach(function (button, i) {
      if (i === index) button.setAttribute("aria-current", "true");
      else button.removeAttribute("aria-current");
    });
    glide(centre(crack));
    if (announce && say) {
      var tip = crack.querySelector(".wall-tip");
      say.textContent = tip ? tip.innerText : "";
    }
  }

  function stopWander() {
    touched = true;
    if (wander) clearInterval(wander);
    wander = null;
  }

  stage.addEventListener("pointermove", function (event) {
    if (event.pointerType === "touch") return;
    stopWander();
    cancelTween();
    aims.forEach(function (button) { button.removeAttribute("aria-current"); });
    var box = stage.getBoundingClientRect();
    place((event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height);
  });
  stage.addEventListener("pointerdown", function (event) {
    stopWander();
    var box = stage.getBoundingClientRect();
    glide({ x: (event.clientX - box.left) / box.width, y: (event.clientY - box.top) / box.height });
  });

  aims.forEach(function (button, i) {
    button.addEventListener("click", function () {
      stopWander();
      aim(i, true);
    });
  });

  window.addEventListener("resize", function () { place(pos.x, pos.y); });
  document.addEventListener("hisn:motionchange", function () {
    if (motionPaused()) cancelTween();
  });
  still.addEventListener("change", function () {
    if (motionPaused()) cancelTween();
  });

  // Until the visitor takes the light, it drifts from one crack to the next.
  aim(0, false);
  if (!still.matches) {
    wander = setInterval(function () {
      if (touched || document.hidden || motionPaused()) return;
      next = (next + 1) % cracks.length;
      aim(next, false);
    }, 3200);
  }
})();
