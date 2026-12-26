(function () {
  var h = location.hash || "";
  var s = location.search || "";
  if (h.indexOf("tgWebAppThemeParams") !== -1 || s.indexOf("tgWebAppThemeParams") !== -1) return;
  var mode = "";
  try {
    mode = localStorage.getItem("extera-theme") || "";
  } catch (e) {}
  if (mode !== "light" && mode !== "dark") {
    mode = window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
  }
  var root = document.documentElement;
  root.dataset.theme = mode;
  root.style.colorScheme = mode;
  var meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.content = mode === "light" ? "#f2eef6" : "#0e0d14";
})();
