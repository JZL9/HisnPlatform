/* Demo install: Site Guard's own script on this page answers the Add button once the demo launcher
   has preloaded it. When nothing answers, the browser does not have it, so show how to get it. */
document.querySelectorAll("[data-extension-install]").forEach((button) => {
  button.addEventListener("click", () => {
    const panel = button.closest("[data-install-panel]");
    if (panel && panel.dataset.state === "idle") panel.dataset.state = "missing";
  });
});
