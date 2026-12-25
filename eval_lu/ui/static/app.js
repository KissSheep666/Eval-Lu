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
    showToast("Saved");
  }

  // ---- search: filters conversation list (chat) or archive rows ----
  var rows = Array.prototype.slice.call(document.querySelectorAll(".data-row"));
  var convItems = Array.prototype.slice.call(document.querySelectorAll(".conv-item"));
  var search = document.getElementById("search");
  var seg = document.getElementById("filterSeg");
  var currentFilter = "all";

  rows.forEach(function (row) {
    row.addEventListener("click", function (e) {
      if (e.target.closest("a")) return;
      if (row.dataset.href) window.location.href = row.dataset.href;
    });
  });

  function applyFilters() {
    var q = search ? search.value.trim().toLowerCase() : "";
    if (convItems.length) {
      convItems.forEach(function (item) {
        var ok = !q || (item.dataset.search || "").indexOf(q) !== -1;
        item.classList.toggle("is-hidden", !ok);
      });
      return;
    }
    rows.forEach(function (row) {
      var okFilter = true;
      if (currentFilter === "pass") okFilter = row.dataset.result === "PASS";
      else if (currentFilter === "fail") okFilter = row.dataset.result === "FAIL";
      else if (currentFilter === "todo") okFilter = row.dataset.labeled === "0";
      var okSearch = !q || (row.dataset.search || "").indexOf(q) !== -1;
      row.classList.toggle("is-hidden", !(okFilter && okSearch));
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
