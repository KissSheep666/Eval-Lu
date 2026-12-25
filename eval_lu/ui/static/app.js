(function () {
  "use strict";

  // ---- theme toggle (persists in localStorage) ----
  var themeBtn = document.getElementById("themeBtn");
  function applyTheme(t) {
    document.documentElement.setAttribute("data-theme", t);
    try { localStorage.setItem("eval-lu-theme", t); } catch (e) {}
  }
  if (themeBtn) {
    themeBtn.addEventListener("click", function () {
      var cur = document.documentElement.getAttribute("data-theme") || "dark";
      applyTheme(cur === "dark" ? "light" : "dark");
    });
  }

  // ---- toast ----
  var toast = document.getElementById("toast");
  function showToast(msg) {
    if (!toast) return;
    toast.textContent = msg;
    toast.classList.add("show");
    window.setTimeout(function () { toast.classList.remove("show"); }, 1800);
  }
  if (window.location.search.indexOf("saved=1") !== -1) {
    showToast("Label saved");
  }

  // ---- runs feed: segmented filter + search ----
  var posts = Array.prototype.slice.call(document.querySelectorAll(".run-post"));
  var feed = document.getElementById("feedList");
  var search = document.getElementById("search");
  var seg = document.getElementById("filterSeg");
  var currentFilter = "all";

  function applyFilters() {
    if (!feed) return;
    var q = search ? search.value.trim().toLowerCase() : "";
    posts.forEach(function (p) {
      var okFilter = true;
      if (currentFilter === "pass") okFilter = p.dataset.result === "PASS";
      else if (currentFilter === "fail") okFilter = p.dataset.result === "FAIL";
      else if (currentFilter === "todo") okFilter = p.dataset.labeled === "0";
      var okSearch = !q || (p.dataset.search || "").indexOf(q) !== -1;
      p.classList.toggle("is-hidden", !(okFilter && okSearch));
    });
  }

  if (search) {
    search.addEventListener("input", applyFilters);
    document.addEventListener("keydown", function (e) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        search.focus();
      } else if (e.key === "Escape" && document.activeElement === search) {
        search.blur();
      }
    });
  }

  if (seg) {
    var indicator = seg.querySelector(".seg-indicator");
    var items = Array.prototype.slice.call(seg.querySelectorAll(".seg-item"));

    function moveIndicator() {
      var active = seg.querySelector(".seg-item.active");
      if (!active || !indicator) return;
      indicator.style.left = active.offsetLeft + "px";
      indicator.style.width = active.offsetWidth + "px";
    }
    items.forEach(function (btn) {
      btn.addEventListener("click", function () {
        items.forEach(function (b) {
          b.classList.toggle("active", b === btn);
          b.setAttribute("aria-selected", b === btn ? "true" : "false");
        });
        currentFilter = btn.dataset.filter || "all";
        moveIndicator();
        applyFilters();
      });
    });
    window.addEventListener("resize", moveIndicator);
    window.requestAnimationFrame(moveIndicator);
  }
})();
