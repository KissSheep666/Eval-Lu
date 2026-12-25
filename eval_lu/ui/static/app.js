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
      var cur = document.documentElement.getAttribute("data-theme") || "light";
      applyTheme(cur === "light" ? "dark" : "light");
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

  // ---- blind labeling: judge verdicts are hidden until "Reveal judge" (or R) ----
  var revealBtn = document.getElementById("revealJudgeBtn");
  var verdictCard = document.querySelector(".verdict-card");

  function toggleJudge() {
    if (!verdictCard) return;
    var shown = verdictCard.classList.toggle("show-judge");
    if (revealBtn) {
      revealBtn.setAttribute("aria-pressed", shown ? "true" : "false");
      revealBtn.textContent = shown ? "Hide judge" : "Reveal judge";
      if (window.evalLuApply) window.evalLuApply();
    }
  }
  if (revealBtn) revealBtn.addEventListener("click", toggleJudge);

  // ---- trace-linked scoring: jump from a failed check to its tool step ----
  var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  document.addEventListener("click", function (e) {
    var jb = e.target.closest ? e.target.closest("[data-jump-seq]") : null;
    if (!jb) return;
    var seq = jb.getAttribute("data-jump-seq");
    var step = document.querySelector('.tool-step[data-seq="' + seq + '"]');
    if (!step) return;
    step.open = true;
    step.classList.add("flash");
    step.scrollIntoView({ block: "center", behavior: reduceMotion ? "auto" : "smooth" });
    window.setTimeout(function () { step.classList.remove("flash"); }, 1600);
  });

  // ---- keyboard: Cmd/Ctrl+Enter save, J/K switch conversation, R reveal judge, Cmd/Ctrl+K search ----
  function isTyping(el) {
    return !!el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "SELECT" || el.isContentEditable);
  }
  document.addEventListener("keydown", function (e) {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k" && search) {
      e.preventDefault();
      search.focus();
      return;
    }
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
      var form = document.querySelector(".verdict-form");
      if (form && !form.querySelector("button[type=submit]:disabled")) {
        e.preventDefault();
        if (form.requestSubmit) form.requestSubmit(); else form.submit();
      }
      return;
    }
    if (e.key === "Escape" && document.activeElement === search && search) {
      search.blur();
      return;
    }
    if (e.metaKey || e.ctrlKey || e.altKey || isTyping(document.activeElement)) return;
    var k = e.key.toLowerCase();
    if ((k === "j" || k === "k") && convItems.length) {
      var idx = convItems.findIndex(function (a) { return a.classList.contains("active"); });
      if (idx === -1) return;
      var next = k === "j" ? idx + 1 : idx - 1;
      if (next >= 0 && next < convItems.length) {
        window.location.href = convItems[next].getAttribute("href");
      }
    } else if (k === "r" && revealBtn) {
      toggleJudge();
    }
  });
})();
