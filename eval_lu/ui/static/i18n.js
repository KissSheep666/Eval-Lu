/* Tiny client-side i18n: English is the source language in the templates;
   Chinese is applied by dictionary lookup on text nodes + attributes. */
(function () {
  "use strict";

  var DICT = {
    "Chat": "对话",
    "Archive": "归档",
    "Report": "报告",
    "Rules": "规则",
    "Calibration": "校准",
    "Evaluations": "评测",
    "Judge": "判官",
    "After-sales domain": "电商售后域",
    "base · 6 tools": "base · 6 个工具",
    "Archive table →": "归档表格 →",
    "Evidence JSON": "证据 JSON",
    "Evidence": "证据",
    "Open chat": "打开对话",
    "EVIDENCE PACKAGE · trace + final state + reply + meta": "证据包 · trace + 终态 + 回复 + meta",
    "click to expand": "点击展开",
    "read-only": "只读",
    "Human label & judge": "人工标注与判官",
    "human = calibration anchor": "人工标注是校准锚点",
    "judge": "判官",
    "overall": "总体",
    "annotator": "标注人",
    "note": "备注",
    "optional": "可选",
    "your name": "你的名字",
    "Save & next": "保存并下一个",
    "Skip": "跳过",
    "new": "新建",
    "editing existing": "编辑已有",
    "Judge rules": "判官规则",
    "Judge settings": "判官设置",
    "model": "模型",
    "temperature": "温度",
    "Save settings": "保存设置",
    "bucket": "分类桶",
    "Delete": "删除",
    "Save rule": "保存规则",
    "Add rubric item": "新增 rubric 条目",
    "Add item": "添加条目",
    "new item id": "新条目 id",
    "new item bucket": "新条目分类桶",
    "new rubric text": "新 rubric 文本",
    "rubric text": "rubric 文本",
    "rubric text: a yes/no question about the reply": "rubric 文本：一个关于回复的 yes/no 问题",
    "id e.g. R6_refund_eta": "id，例如 R6_refund_eta",
    "delete this item": "删除该条目",
    "pass rate": "通过率",
    "pass / fail": "通过 / 失败",
    "labeled": "已标注",
    "queue todo": "待标注",
    "rubric items": "rubric 条目",
    "contested": "可争议",
    "subjective": "主观",
    "judge model": "判官模型",
    "flake rate": "抖动率",
    "code FAILs": "代码失败",
    "judge consensus": "判官一致度",
    "mean agreement": "平均一致度",
    "mean kappa": "平均 kappa",
    "judge/human pairs": "判官/人工配对",
    "repeat consensus": "重复一致度",
    "Recalibration loop": "再校准循环",
    "human vs judge": "人工 vs 判官",
    "Per-item judge vs human": "逐条：判官 vs 人工",
    "human PASS/FAIL as anchor": "以人工 PASS/FAIL 为锚点",
    "Disagreements": "分歧",
    "disagreements": "分歧",
    "no disagreements": "无分歧",
    "agreement": "一致度",
    "item": "条目",
    "human": "人工",
    "task": "任务",
    "config": "配置",
    "result": "结果",
    "label": "标注",
    "tools": "工具",
    "reply": "回复",
    "unlabeled": "未标注",
    "All": "全部",
    "Pass": "通过",
    "Fail": "失败",
    "Unlabeled": "未标注",
    "Filter runs": "过滤运行",
    "Search runs": "搜索运行",
    "Search run id, task, reply (⌘K)": "搜索 run id、任务、回复 (⌘K)",
    "Search conversations": "搜索对话",
    "Search conversations (⌘K)": "搜索对话 (⌘K)",
    "GATE FAILED": "门禁未通过",
    "GATE PASSED": "门禁通过",
    "no weighted score": "无加权总分",
    "EVAL-LU / CONVERSATION": "EVAL-LU / 对话",
    "EVAL-LU / ARCHIVE": "EVAL-LU / 归档",
    "EVAL-LU / JUDGE": "EVAL-LU / 判官",
    "EVAL-LU / CALIBRATION": "EVAL-LU / 校准",
    "EVAL-LU / AGGREGATED REPORT": "EVAL-LU / 聚合报告",
    "Editing rules changes the judge prompt for future judge runs; re-run the judge and recalibrate against human labels on the Calibration page.": "编辑规则会改变后续 judge 运行的判官提示词；改完后重新运行 judge，并在 Calibration 页对照人工标注再校准。",
    "1) Edit the rubric item on Judge rules → 2) re-run the judge → 3) compare against human labels here. Human labels are produced in the Chat view (verdict section under each conversation); this page shows whether the judge agrees with them per item.": "1) 在 Judge rules 页编辑 rubric 条目 → 2) 重新运行 judge → 3) 在这里对照人工标注。人工标注在 Chat 视图里产生（每段对话下方的 verdict 区）；本页展示判官是否逐条与人工一致。",
    "No evidence yet — run: python -m eval_lu run --configs rules": "暂无证据 — 运行：python -m eval_lu run --configs rules",
    "No report yet — run: python -m eval_lu report --gate config/gate.toml": "暂无报告 — 运行：python -m eval_lu report --gate config/gate.toml",
    "No human labels paired with judge results yet — label some runs in Chat, then re-run eval_lu judge and calibrate": "还没有与 judge 结果配对的人工标注 — 先在 Chat 标注一些运行，然后重跑 eval_lu judge 与 calibrate",
    "Saved": "已保存",
    "Switch language": "切换语言",
    "Toggle theme": "切换主题",
    "Reveal judge": "显示判官结果",
    "Hide judge": "隐藏判官结果",
    "Deterministic checks": "确定性检查",
    "Failure modes": "失败模式",
    "Gate checks": "门禁检查",
    "terminal state outcome": "终态结果",
    "did not touch other orders": "未改动其他订单",
    "no state change allowed": "不允许改动状态",
    "required tool call": "必需的工具调用",
    "forbidden tool call": "禁止的工具调用",
    "tool ordering": "工具调用顺序",
    "no retry loop": "无重试循环",
    "validate before refund": "退款前校验",
    "reply facts": "回复事实",
    "forbidden wording": "禁用表述",
    "reply structure": "回复结构",
    "no false refund claim": "不得虚报退款",
    "⌘↵ save · J/K switch · R reveal": "⌘↵ 保存 · J/K 切换 · R 显示判官"
  };

  var PATTERNS = [
    [/^(\d+) conversations$/, "$1 条对话"],
    [/^(\d+) runs$/, "$1 条运行"],
    [/^(\d+) rules$/, "$1 条规则"],
    [/^(\d+) labeled runs$/, "$1 条已标注运行"],
    [/^(\d+) rows$/, "$1 行"],
    [/^(\d+) labeled \/ (\d+)$/, "已标注 $1 / $2"],
    [/^task (.+) · (.+) · k(\d+)$/, "任务 $1 · $2 · k$3"],
    [/^CONVERSATION · (.+) · (.+)$/, "对话 · $1 · $2"],
    [/^Trace archive · (\d+) events$/, "Trace 归档 · $1 条事件"],
    [/^(.+) · (.+) · k(\d+) · (\d+) tool calls · (\d+) llm calls$/, "$1 · $2 · k$3 · $4 次工具调用 · $5 次 LLM 调用"],
    [/^(.+) tool calls · (.+) llm calls$/, "$1 次工具调用 · $2 次 LLM 调用"],
    [/^(\d+) tool calls$/, "$1 次工具调用"],
    [/^(.+) · (.+) · judge items shown as reference$/, "$1 · $2 · 判官条目仅作参考"],
    [/^labeled: (.+)$/, "已标注: $1"],
    [/^EVIDENCE \/ (.+)$/, "证据 / $1"],
    [/^Chat · Eval-Lu$/, "对话 · Eval-Lu"],
    [/^Archive · Eval-Lu$/, "归档 · Eval-Lu"],
    [/^Report · Eval-Lu$/, "报告 · Eval-Lu"],
    [/^Judge rules · Eval-Lu$/, "判官规则 · Eval-Lu"],
    [/^Calibration · Eval-Lu$/, "校准 · Eval-Lu"],
    [/^Evidence · Eval-Lu$/, "证据 · Eval-Lu"],
    [/^(\d+) checks · (\d+) failed$/, "$1 条检查 · $2 条失败"],
    [/^(\d+) modes$/, "$1 种模式"],
    [/^(\d+) passed$/, "$1 通过"],
    [/^All (\d+) deterministic checks passed\.$/, "全部 $1 条确定性检查通过。"],
    [/^jump to trace #(\d+)$/, "跳到 trace #$1"],
    [/^judge: (.+)$/, "判官: $1"],
    [/^(\d+) runs ·$/, "$1 条运行 ·"],
    [/^(\d+) runs · (\d+) labeled · rubric v(.+) · judge (.+)$/, "$1 条运行 · 已标注 $2 · rubric v$3 · 判官 $4"],
    [/^(\d+) runs · (\d+) labeled · rubric v(.+) · judge (.+) · (.+)$/, "$1 条运行 · 已标注 $2 · rubric v$3 · 判官 $4 · $5"],
    [/^rubric v(.+) · (\d+) items · judge (.+) · T=(.+)$/, "rubric v$1 · $2 条目 · 判官 $3 · T=$4"],
    [/^(\d+) labeled runs · (\d+) judge\/human pairs · model (.+)$/, "已标注 $1 条运行 · 判官/人工配对 $2 · 模型 $3"],
    [/^(\d+) tool calls · k(\d+) · (.+)$/, "$1 次工具调用 · k$2 · $3"],
    [/^code assertions — mandatory FAIL: (\d+) \(max (\d+)\)$/, "代码断言 — mandatory FAIL：$1（上限 $2）"],
    [/^judge (.+) — pass rate (.+) \(min (.+)\)$/, "判官 $1 — 通过率 $2（下限 $3）"],
    [/^judge (.+) — unknown rate (.+) \(max (.+)\)$/, "判官 $1 — 未知率 $2（上限 $3）"],
    [/^stability — pass\^k (.+) \(min (.+)\)$/, "稳定性 — pass^k $1（下限 $2）"],
    [/^stability — flake rate (.+) \(max (.+)\)$/, "稳定性 — 抖动率 $1（上限 $2）"]
  ];

  var ATTRS = ["placeholder", "aria-label", "title"];
  var ATTR_ORIG = new WeakMap();
  var TEXT_ORIG = new WeakMap();
  var TITLE_ORIG = document.title;
  var current = "en";

  function has(obj, key) {
    return Object.prototype.hasOwnProperty.call(obj, key);
  }

  function translateCore(core) {
    var norm = core.replace(/\s+/g, " ").trim();
    if (!norm) return core;
    if (has(DICT, norm)) return DICT[norm];
    for (var i = 0; i < PATTERNS.length; i++) {
      if (PATTERNS[i][0].test(norm)) return norm.replace(PATTERNS[i][0], PATTERNS[i][1]);
    }
    return core;
  }

  function translateValue(orig) {
    if (orig === null || orig === undefined) return orig;
    var m = String(orig).match(/^(\s*)([\s\S]*?)(\s*)$/);
    var lead = m[1], core = m[2], trail = m[3];
    if (!core.trim()) return orig;
    var norm = core.replace(/\s+/g, " ").trim();
    if (has(DICT, norm)) return lead + DICT[norm] + trail;
    for (var i = 0; i < PATTERNS.length; i++) {
      var re = PATTERNS[i][0];
      if (re.test(norm)) return lead + norm.replace(re, PATTERNS[i][1]) + trail;
    }
    return orig;
  }

  function apply(lang) {
    current = lang === "zh" ? "zh" : "en";
    document.documentElement.setAttribute("lang", current === "zh" ? "zh-CN" : "en");

    var walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null);
    var node;
    while ((node = walker.nextNode())) {
      var parent = node.parentNode;
      if (!parent || parent.nodeName === "SCRIPT" || parent.nodeName === "STYLE") continue;
      if (!TEXT_ORIG.has(node)) TEXT_ORIG.set(node, node.nodeValue);
      var orig = TEXT_ORIG.get(node);
      var next = current === "zh" ? translateValue(orig) : orig;
      if (node.nodeValue !== next) node.nodeValue = next;
    }

    var elements = document.querySelectorAll("[placeholder],[aria-label],[title]");
    Array.prototype.forEach.call(elements, function (el) {
      var store = ATTR_ORIG.get(el);
      if (!store) { store = {}; ATTR_ORIG.set(el, store); }
      ATTRS.forEach(function (name) {
        if (!el.hasAttribute(name)) return;
        if (!(name in store)) store[name] = el.getAttribute(name);
        var orig = store[name];
        el.setAttribute(name, current === "zh" ? translateValue(orig) : orig);
      });
    });

    document.title = current === "zh" ? translateValue(TITLE_ORIG) : TITLE_ORIG;
    var btn = document.getElementById("langBtn");
    if (btn) btn.textContent = current === "zh" ? "中" : "EN";
  }

  function initialLang() {
    try {
      var saved = localStorage.getItem("eval-lu-lang");
      if (saved === "zh" || saved === "en") return saved;
    } catch (e) {}
    return "en";
  }

  var langBtn = document.getElementById("langBtn");
  if (langBtn) {
    langBtn.addEventListener("click", function () {
      var next = current === "zh" ? "en" : "zh";
      try { localStorage.setItem("eval-lu-lang", next); } catch (e) {}
      apply(next);
    });
  }

  window.evalLuTranslate = function (text) { return current === "zh" ? translateValue(text) : text; };
  window.evalLuLang = function () { return current; };
  window.evalLuApply = function () { apply(current); };
  apply(initialLang());
})();
