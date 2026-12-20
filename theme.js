// Runs in <head> before first paint so the saved theme applies without a flash.
(function () {
  try {
    var t = localStorage.getItem("profilecraft-theme");
    if (!t) t = window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", t);
  } catch (e) {}
})();
