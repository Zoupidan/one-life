(function () {
  "use strict";
  var doc = document.documentElement;
  var DATA = __LIFE_JSON__;
  var G = {
    mind: { W: 1080, H: 488, L: 56, R: 150, T: 96, B: 46, x0: 0, x1: 92 },
    wealth: { W: 540, H: 330, L: 64, R: 82, T: 36, B: 40, x0: 0, x1: 92 },
    income: { W: 540, H: 330, L: 64, R: 30, T: 40, B: 40, x0: 0, x1: 92 }
  };
  var reduce = false;
  try { reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches; } catch (e) {}

  /* ---- 顶部进度与当前章节 ---- */
  var prog = document.getElementById("prog");
  var navLinks = [].slice.call(document.querySelectorAll(".nav a"));
  var secs = navLinks.map(function (a) { return document.querySelector(a.getAttribute("href")); }).filter(Boolean);
  var ticking = false;
  function onScroll() {
    ticking = false;
    var y = window.pageYOffset || doc.scrollTop || 0;
    var h = Math.max(1, doc.scrollHeight - window.innerHeight);
    if (prog) prog.style.width = Math.min(100, Math.max(0, (y / h) * 100)) + "%";
    var cur = "";
    for (var i = 0; i < secs.length; i++) {
      if (secs[i].offsetTop - 90 <= y) cur = secs[i].id;
    }
    for (var j = 0; j < navLinks.length; j++) {
      var on = navLinks[j].getAttribute("href") === "#" + cur;
      if (on) { if (!navLinks[j].classList.contains("on")) navLinks[j].classList.add("on"); }
      else if (navLinks[j].classList.contains("on")) navLinks[j].classList.remove("on");
    }
  }
  function requestScroll() { if (!ticking) { ticking = true; window.requestAnimationFrame(onScroll); } }
  window.addEventListener("scroll", requestScroll, { passive: true });
  window.addEventListener("resize", requestScroll);
  onScroll();

  /* ---- 滚动淡入（仅在支持且未要求减少动态时启用） ---- */
  if (!reduce && "IntersectionObserver" in window) {
    doc.classList.add("anim");
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting) { en.target.classList.add("in"); io.unobserve(en.target); }
      });
    }, { rootMargin: "0px 0px -5% 0px", threshold: 0.03 });
    [].slice.call(document.querySelectorAll(".rv")).forEach(function (el) { io.observe(el); });
  }

  /* ---- 数字格式 ---- */
  function pad2(n) { return (n < 10 ? "0" : "") + n; }
  function fmtW(v) {
    v = Number(v) || 0;
    if (Math.abs(v) >= 10000) return (v / 10000).toFixed(1) + " 万";
    return Math.round(v).toLocaleString("en-US");
  }
  function fmtInt(v) { return Math.round(Number(v) || 0).toLocaleString("en-US"); }
  var COLORS = { health: "#1f6f68", happiness: "#b5432a", knowledge: "#2f4f7a", bonds: "#8f6520", wealth: "#225e56", income: "#8a5a1e" };
  function trow(color, label, val) {
    return '<div class="t-row"><span><i style="background:' + color + '"></i>' + label + '</span><b>' + val + '</b></div>';
  }
  function thead(p) { return '<div class="t-head">' + p.age + ' 岁 <span>· ' + p.year + ' 年</span></div>'; }
  function tfoot(p) { return '<div class="t-foot">第 ' + pad2(p.n) + ' 回合</div>'; }

  /* ---- 图表悬停读数 ---- */
  function setupChart(opts) {
    var wrap = document.getElementById(opts.wrap);
    if (!wrap) return;
    var svg = wrap.querySelector("svg");
    var tip = document.getElementById(opts.tip);
    if (!svg || !tip) return;
    var xh = svg.querySelector(".xhair");
    var hvs = [].slice.call(svg.querySelectorAll(".hv"));
    var g = G[opts.key];
    var pts = DATA.pts;
    var idx = -1, pinned = false;

    function xs(a) { return g.L + ((a - g.x0) / (g.x1 - g.x0)) * (g.W - g.L - g.R); }
    function ysY(v) { return g.T + (1 - v / 100) * (g.H - g.B - g.T); }
    function ysW(v) { return g.T + (1 - Math.log10(1 + Math.max(v, 0)) / 7) * (g.H - g.B - g.T); }
    function ysI(v) { return g.T + (1 - Math.min(Math.max(v, 0), 130000) / 130000) * (g.H - g.B - g.T); }

    function place(clientX) {
      var wr = wrap.getBoundingClientRect();
      var tw = tip.offsetWidth;
      var onLeftHalf = (clientX - wr.left) < wr.width / 2;
      var left = onLeftHalf ? (wr.width - tw - 6) : 6;
      left = Math.max(6, Math.min(left, wr.width - tw - 6));
      tip.style.left = left + "px";
      tip.style.top = (opts.tipTop || 6) + "px";
    }

    function render(i, clientX) {
      var p = pts[i];
      var px = xs(p.age);
      if (xh) { xh.setAttribute("x1", px); xh.setAttribute("x2", px); xh.classList.add("on"); }
      if (opts.key === "mind") {
        for (var k = 0; k < hvs.length; k++) {
          var key = hvs[k].getAttribute("data-k");
          hvs[k].setAttribute("cx", px);
          hvs[k].setAttribute("cy", ysY(p[key]));
          hvs[k].classList.add("on");
        }
      } else if (opts.key === "wealth") {
        hvs[0].setAttribute("cx", px);
        hvs[0].setAttribute("cy", ysW(p.wealth));
        hvs[0].classList.add("on");
      } else if (opts.key === "income") {
        var y = ysI(p.income);
        hvs[0].setAttribute("x", px - 3.5);
        hvs[0].setAttribute("y", y);
        hvs[0].setAttribute("height", Math.max(0, g.H - g.B - y));
        hvs[0].classList.add("on");
      }
      tip.innerHTML = opts.render(p);
      tip.classList.add("on");
      place(clientX);
      idx = i;
    }
    function hide() {
      if (pinned) return;
      tip.classList.remove("on");
      if (xh) xh.classList.remove("on");
      hvs.forEach(function (h) { h.classList.remove("on"); });
    }
    function nearest(clientX) {
      var r = svg.getBoundingClientRect();
      var vx = ((clientX - r.left) / r.width) * g.W;
      var best = 0, bd = 1e9;
      for (var i = 0; i < pts.length; i++) {
        var d = Math.abs(xs(pts[i].age) - vx);
        if (d < bd) { bd = d; best = i; }
      }
      return best;
    }
    function onMove(e) {
      if (e.pointerType === "touch") return;
      render(nearest(e.clientX), e.clientX);
    }
    svg.addEventListener("pointermove", onMove);
    svg.addEventListener("pointerdown", function (e) {
      if (e.pointerType === "touch") { pinned = true; render(nearest(e.clientX), e.clientX); }
    });
    svg.addEventListener("pointerleave", hide);
    document.addEventListener("pointerdown", function (e) {
      if (pinned && !wrap.contains(e.target)) { pinned = false; hide(); }
    });

    wrap.addEventListener("keydown", function (e) {
      var k = e.key;
      if (k !== "ArrowLeft" && k !== "ArrowRight" && k !== "Home" && k !== "End" && k !== "Escape") return;
      e.preventDefault();
      if (k === "Escape") { pinned = false; hide(); return; }
      pinned = true;
      var i = idx;
      if (i < 0) i = pts.length - 1;
      else if (k === "ArrowLeft") i = Math.max(0, i - 1);
      else if (k === "ArrowRight") i = Math.min(pts.length - 1, i + 1);
      else if (k === "Home") i = 0;
      else if (k === "End") i = pts.length - 1;
      var wr = wrap.getBoundingClientRect();
      render(i, wr.left + wr.width * 0.75);
    });
    wrap.addEventListener("blur", function () { if (pinned) { pinned = false; hide(); } });
  }

  setupChart({
    key: "mind", wrap: "mindWrap", tip: "mindTip", tipTop: 62,
    render: function (p) {
      return thead(p) +
        trow(COLORS.health, "健康", p.health) +
        trow(COLORS.happiness, "幸福", p.happiness) +
        trow(COLORS.knowledge, "知识", p.knowledge) +
        trow(COLORS.bonds, "羁绊", p.bonds) + tfoot(p);
    }
  });
  setupChart({
    key: "wealth", wrap: "wealthWrap", tip: "wealthTip", tipTop: 62,
    render: function (p) {
      return thead(p) +
        trow(COLORS.wealth, "净财富", fmtW(p.wealth)) +
        '<div class="t-sub">' + fmtInt(p.wealth) + ' PPP$ · 对数刻度</div>' +
        '<div style="margin-top:6px">' + trow(COLORS.income, "当年收入", fmtW(p.income)) + "</div>" + tfoot(p);
    }
  });
  setupChart({
    key: "income", wrap: "incomeWrap", tip: "incomeTip", tipTop: 62,
    render: function (p) {
      return thead(p) +
        trow(COLORS.income, "年收入", fmtW(p.income)) +
        '<div class="t-sub">' + fmtInt(p.income) + ' PPP$ · 当年</div>' +
        '<div style="margin-top:6px">' + trow(COLORS.health, "健康", p.health) + "</div>" + tfoot(p);
    }
  });

  /* ---- 六十个回合索引：悬停/聚焦读数 ---- */
  var grid = document.querySelector(".turngrid");
  var ro = document.getElementById("turnReadout");
  if (grid && ro) {
    var def = ro.textContent;
    var cells = [].slice.call(grid.querySelectorAll(".cell"));
    function show(el) { if (el && el.getAttribute("data-tip")) ro.textContent = el.getAttribute("data-tip"); }
    grid.addEventListener("mouseover", function (e) { show(e.target.closest ? e.target.closest(".cell") : null); });
    grid.addEventListener("mouseleave", function () { ro.textContent = def; });
    grid.addEventListener("focusin", function (e) { show(e.target.closest ? e.target.closest(".cell") : null); });
    grid.addEventListener("focusout", function () { ro.textContent = def; });
    cells.forEach(function (c) {
      c.addEventListener("touchstart", function () { show(c); }, { passive: true });
    });
  }
})();
