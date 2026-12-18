/* Hisn Noir sky: twinkling stars, shooting stars and drifting soft clouds
   behind every page. Pure decoration: aria-hidden, no clicks, no network.
   Colours of the clouds follow the current data-bs-theme. */
(function () {
  "use strict";

  var NIGHT = ["#2c313c", "#1a1d24", "#262a33", "#1f232b"];
  var DAY = ["#dfe3ea", "#e6e3ee", "#e9ecf0", "#d9dee8"];
  var root = document.documentElement;

  function configureMotionToggle() {
    var button = document.querySelector("[data-motion-toggle]");
    if (!button) return;
    var paused = false;
    try { paused = sessionStorage.getItem("hisn.motionPaused") === "true"; } catch (error) {}

    function apply() {
      root.toggleAttribute("data-motion-paused", paused);
      button.setAttribute("aria-pressed", String(paused));
      document.dispatchEvent(new Event("hisn:motionchange"));
    }

    apply();
    button.hidden = false;
    button.addEventListener("click", function () {
      paused = !paused;
      apply();
      try { sessionStorage.setItem("hisn.motionPaused", String(paused)); } catch (error) {}
    });
  }

  function seeded(seed) {
    return function () {
      seed = (seed * 16807) % 2147483647;
      return seed / 2147483647;
    };
  }

  function build() {
    if (document.querySelector(".hisn-sky")) return;
    configureMotionToggle();
    var rnd = seeded(7);
    var sky = document.createElement("div");
    sky.className = "hisn-sky";
    sky.setAttribute("aria-hidden", "true");

    var spots = [["60%", "-4%", 760], ["-10%", "18%", 640], ["55%", "45%", 700], ["0%", "72%", 620]];
    spots.forEach(function (s, i) {
      var c = document.createElement("div");
      c.className = "cloud";
      c.style.left = s[0];
      c.style.top = s[1];
      c.style.width = c.style.height = s[2] + "px";
      c.style.animationDelay = -i * 9 + "s";
      sky.appendChild(c);
    });

    var stars = document.createElement("div");
    stars.className = "stars";
    for (var i = 0; i < 140; i++) {
      var st = document.createElement("span");
      var size = (1 + rnd() * 2.2).toFixed(1) + "px";
      st.className = "star";
      st.style.left = (rnd() * 100).toFixed(2) + "%";
      st.style.top = (rnd() * 100).toFixed(2) + "%";
      st.style.width = st.style.height = size;
      st.style.setProperty("--d", (2.5 + rnd() * 4).toFixed(1) + "s");
      st.style.setProperty("--l", (rnd() * 6).toFixed(1) + "s");
      stars.appendChild(st);
    }
    [["82%", "6%", "2s"], ["40%", "30%", "8s"], ["70%", "60%", "11s"]].forEach(function (s) {
      var sh = document.createElement("span");
      sh.className = "shoot";
      sh.style.left = s[0];
      sh.style.top = s[1];
      sh.style.animationDelay = s[2];
      stars.appendChild(sh);
    });
    sky.appendChild(stars);

    document.body.insertBefore(sky, document.body.firstChild);
    paint();
  }

  function paint() {
    var dark = document.documentElement.getAttribute("data-bs-theme") === "dark";
    var set = dark ? NIGHT : DAY;
    document.querySelectorAll(".hisn-sky .cloud").forEach(function (c, i) {
      c.style.background = set[i % set.length];
    });
  }

  new MutationObserver(paint).observe(document.documentElement, {
    attributes: true,
    attributeFilter: ["data-bs-theme"]
  });

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", build);
  } else {
    build();
  }
})();
