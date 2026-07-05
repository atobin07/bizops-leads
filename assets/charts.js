/* BizOps dashboards — minimal inline-SVG chart library. No dependencies.
   Every chart reads CSS custom properties so it themes with light/dark. */
(function (global) {
  const NS = "http://www.w3.org/2000/svg";
  const SERIES = ["--s1","--s2","--s3","--s4","--s5","--s6","--s7","--s8"];
  const cssVar = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const seriesColor = (i) => cssVar(SERIES[i % SERIES.length]);

  function el(tag, attrs, parent) {
    const n = document.createElementNS(NS, tag);
    if (attrs) for (const k in attrs) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n);
    return n;
  }

  // ---- shared tooltip ----
  let tip;
  function tipEl() {
    if (!tip) { tip = document.createElement("div"); tip.className = "viz-tip"; document.body.appendChild(tip); }
    return tip;
  }
  function showTip(html, x, y) {
    const t = tipEl(); t.innerHTML = html; t.style.opacity = "1";
    const w = t.offsetWidth, h = t.offsetHeight;
    let left = x + 14, top = y - h - 10;
    if (left + w > window.innerWidth - 8) left = x - w - 14;
    if (top < 8) top = y + 16;
    t.style.left = left + "px"; t.style.top = top + "px";
  }
  function hideTip() { if (tip) tip.style.opacity = "0"; }
  const sw = (c) => `<span class="swatch" style="background:${c}"></span>`;

  // ---- number formatting ----
  const fmt = {
    usd: (v) => "$" + Math.round(v).toLocaleString(),
    usdK: (v) => v >= 1000 ? "$" + (v/1000).toFixed(v>=10000?0:1) + "k" : "$" + Math.round(v),
    usdM: (v) => "$" + (v/1e6).toFixed(2) + "M",
    int: (v) => Math.round(v).toLocaleString(),
    pct: (v) => v.toFixed(1) + "%",
    compact: (v) => v >= 1e6 ? (v/1e6).toFixed(1)+"M" : v >= 1e3 ? (v/1e3).toFixed(v>=1e4?0:1)+"k" : String(Math.round(v)),
  };

  function niceMax(v) {
    if (v <= 0) return 1;
    const p = Math.pow(10, Math.floor(Math.log10(v)));
    const n = v / p;
    const step = n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10;
    return step * p;
  }

  // ---- Vertical / grouped bar chart ----
  // opts: {labels:[], series:[{name,color,data:[]}], format, height}
  function barChart(node, opts) {
    node.innerHTML = "";
    const W = 720, H = opts.height || 300, m = { t: 14, r: 10, b: 34, l: 46 };
    const iw = W - m.l - m.r, ih = H - m.t - m.b;
    const format = opts.format || fmt.compact;
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img" }, node);
    const g = el("g", { transform: `translate(${m.l},${m.t})` }, svg);

    const maxV = niceMax(Math.max(...opts.series.flatMap(s => s.data)));
    const y = (v) => ih - (v / maxV) * ih;

    // gridlines + y ticks
    const ticks = 4;
    const ga = el("g", { class: "grid" }, g);
    for (let i = 0; i <= ticks; i++) {
      const val = (maxV / ticks) * i, yy = y(val);
      el("line", { x1: 0, x2: iw, y1: yy, y2: yy }, ga);
      const tx = el("text", { x: -8, y: yy + 3, "text-anchor": "end", class: "" }, g);
      tx.setAttribute("fill", cssVar("--muted")); tx.setAttribute("font-size", "11");
      tx.textContent = format(val);
    }
    el("line", { x1: 0, x2: iw, y1: ih, y2: ih, class: "baseline" }, g);

    const n = opts.labels.length, ns = opts.series.length;
    const bandW = iw / n, groupPad = bandW * 0.24;
    const innerW = bandW - groupPad;
    const barW = ns > 1 ? (innerW - (ns - 1) * 3) / ns : innerW;

    opts.labels.forEach((lab, i) => {
      const bx = i * bandW + groupPad / 2;
      opts.series.forEach((s, si) => {
        const v = s.data[i];
        const color = s.color ? cssVar(s.color) : seriesColor(si);
        const x = bx + si * (barW + 3);
        const bh = ih - y(v);
        const r = el("rect", {
          x, y: y(v), width: barW, height: Math.max(bh, 0.5), rx: 4, fill: color
        }, g);
        r.style.cursor = "default";
        r.addEventListener("mousemove", (e) => {
          const rows = opts.series.map((ss, k) =>
            `<div class="t-row"><span class="k">${sw(ss.color?cssVar(ss.color):seriesColor(k))}${ss.name}</span><span class="v">${format(ss.data[i])}</span></div>`
          ).join("");
          showTip(`<div class="t-title">${lab}</div>${rows}`, e.clientX, e.clientY);
        });
        r.addEventListener("mouseleave", hideTip);
      });
      // x label
      const tx = el("text", { x: i * bandW + bandW / 2, y: ih + 20, "text-anchor": "middle" }, g);
      tx.setAttribute("fill", cssVar("--muted")); tx.setAttribute("font-size", "11");
      tx.textContent = lab;
    });
  }

  // ---- Horizontal bar chart (ranked) ----
  // opts: {rows:[{label,value,color?}], format, height, colorByIndex}
  function hBarChart(node, opts) {
    node.innerHTML = "";
    const rows = opts.rows;
    const rowH = 34, m = { t: 6, r: 54, b: 6, l: 4 };
    const labelW = opts.labelW || 120;
    const W = 720, H = rows.length * rowH + m.t + m.b;
    const iw = W - m.l - m.r - labelW;
    const format = opts.format || fmt.compact;
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}` }, node);
    const g = el("g", { transform: `translate(${m.l},${m.t})` }, svg);
    const maxV = niceMax(Math.max(...rows.map(r => r.value)));

    rows.forEach((row, i) => {
      const yy = i * rowH;
      const color = row.color ? cssVar(row.color) : (opts.colorByIndex ? seriesColor(i) : cssVar("--s1"));
      const lt = el("text", { x: labelW - 10, y: yy + rowH/2 + 4, "text-anchor": "end" }, g);
      lt.setAttribute("fill", cssVar("--text-secondary")); lt.setAttribute("font-size", "12.5");
      lt.textContent = row.label;
      const bw = Math.max((row.value / maxV) * iw, 2);
      const track = el("rect", { x: labelW, y: yy + 8, width: iw, height: rowH - 16, rx: 4, fill: cssVar("--gridline"), opacity: .5 }, g);
      const bar = el("rect", { x: labelW, y: yy + 8, width: bw, height: rowH - 16, rx: 4, fill: color }, g);
      const vt = el("text", { x: labelW + bw + 8, y: yy + rowH/2 + 4, "text-anchor": "start" }, g);
      vt.setAttribute("fill", cssVar("--text-secondary")); vt.setAttribute("font-size", "12"); vt.setAttribute("font-weight","600");
      vt.textContent = format(row.value);
      [bar, track].forEach(elm => {
        elm.addEventListener("mousemove", (e) => showTip(`<div class="t-title">${row.label}</div><div class="t-row"><span class="k">${sw(color)}${opts.metric||"Value"}</span><span class="v">${format(row.value)}</span></div>`, e.clientX, e.clientY));
        elm.addEventListener("mouseleave", hideTip);
      });
    });
  }

  // ---- Line / area chart with crosshair ----
  // opts: {labels:[], series:[{name,color,data:[]}], format, height, area}
  function lineChart(node, opts) {
    node.innerHTML = "";
    const W = 720, H = opts.height || 300, m = { t: 14, r: 16, b: 30, l: 46 };
    const iw = W - m.l - m.r, ih = H - m.t - m.b;
    const format = opts.format || fmt.compact;
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}` }, node);
    const g = el("g", { transform: `translate(${m.l},${m.t})` }, svg);
    const n = opts.labels.length;
    const maxV = niceMax(Math.max(...opts.series.flatMap(s => s.data)));
    const x = (i) => n === 1 ? iw/2 : (i / (n - 1)) * iw;
    const y = (v) => ih - (v / maxV) * ih;

    const ticks = 4, ga = el("g", { class: "grid" }, g);
    for (let i = 0; i <= ticks; i++) {
      const val = (maxV / ticks) * i, yy = y(val);
      el("line", { x1: 0, x2: iw, y1: yy, y2: yy }, ga);
      const tx = el("text", { x: -8, y: yy + 3, "text-anchor": "end" }, g);
      tx.setAttribute("fill", cssVar("--muted")); tx.setAttribute("font-size", "11");
      tx.textContent = format(val);
    }
    el("line", { x1: 0, x2: iw, y1: ih, y2: ih, class: "baseline" }, g);

    // x labels (thin out if many)
    const stride = Math.ceil(n / 12);
    opts.labels.forEach((lab, i) => {
      if (i % stride !== 0 && i !== n - 1) return;
      const tx = el("text", { x: x(i), y: ih + 18, "text-anchor": "middle" }, g);
      tx.setAttribute("fill", cssVar("--muted")); tx.setAttribute("font-size", "11");
      tx.textContent = lab;
    });

    opts.series.forEach((s, si) => {
      const color = s.color ? cssVar(s.color) : seriesColor(si);
      const line = s.data.map((v, i) => `${i ? "L" : "M"}${x(i)},${y(v)}`).join(" ");
      if (opts.area && opts.series.length === 1) {
        const areaP = `${line} L${x(n-1)},${ih} L${x(0)},${ih} Z`;
        const grad = el("linearGradient", { id: "ag"+si, x1:0,y1:0,x2:0,y2:1 }, svg);
        el("stop", { offset: "0%", "stop-color": color, "stop-opacity": .22 }, grad);
        el("stop", { offset: "100%", "stop-color": color, "stop-opacity": 0 }, grad);
        el("path", { d: areaP, fill: `url(#ag${si})` }, g);
      }
      el("path", { d: line, fill: "none", stroke: color, "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }, g);
    });

    // crosshair + hover
    const focus = el("g", { opacity: 0 }, g);
    const vline = el("line", { y1: 0, y2: ih, stroke: cssVar("--baseline"), "stroke-width": 1 }, focus);
    const dots = opts.series.map((s, si) => el("circle", { r: 4, fill: s.color ? cssVar(s.color) : seriesColor(si), stroke: cssVar("--surface-1"), "stroke-width": 2 }, focus));
    const hit = el("rect", { x: 0, y: 0, width: iw, height: ih, fill: "transparent" }, g);
    hit.addEventListener("mousemove", (e) => {
      const pt = svg.createSVGPoint(); pt.x = e.clientX; pt.y = e.clientY;
      const loc = pt.matrixTransform(g.getScreenCTM().inverse());
      let i = Math.round((loc.x / iw) * (n - 1)); i = Math.max(0, Math.min(n - 1, i));
      focus.setAttribute("opacity", 1);
      vline.setAttribute("x1", x(i)); vline.setAttribute("x2", x(i));
      opts.series.forEach((s, si) => { dots[si].setAttribute("cx", x(i)); dots[si].setAttribute("cy", y(s.data[i])); });
      const rows = opts.series.map((s, si) => `<div class="t-row"><span class="k">${sw(s.color?cssVar(s.color):seriesColor(si))}${s.name}</span><span class="v">${format(s.data[i])}</span></div>`).join("");
      showTip(`<div class="t-title">${opts.labels[i]}</div>${rows}`, e.clientX, e.clientY);
    });
    hit.addEventListener("mouseleave", () => { focus.setAttribute("opacity", 0); hideTip(); });
  }

  // ---- Funnel ----
  // opts: {stages:[{label,value}], format}
  function funnel(node, opts) {
    node.innerHTML = "";
    const rowH = 46, gap = 6, m = { t: 8, r: 8, b: 8, l: 8 };
    const W = 720, H = opts.stages.length * (rowH + gap) + m.t + m.b;
    const iw = W - m.l - m.r;
    const format = opts.format || fmt.int;
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}` }, node);
    const g = el("g", { transform: `translate(${m.l},${m.t})` }, svg);
    const top = opts.stages[0].value;
    opts.stages.forEach((s, i) => {
      const yy = i * (rowH + gap);
      const w = Math.max((s.value / top) * iw, 26);
      const cx = iw / 2, color = seriesColor(i);
      el("rect", { x: cx - w/2, y: yy, width: w, height: rowH, rx: 6, fill: color }, g);
      const conv = i === 0 ? 100 : (s.value / opts.stages[i-1].value) * 100;
      const mainTxt = `${s.label} · ${format(s.value)}`;
      const subTxt = i === 0 ? `${(s.value/top*100).toFixed(0)}% of top` : `${conv.toFixed(0)}% step · ${(s.value/top*100).toFixed(0)}% overall`;
      const inside = w > mainTxt.length * 7.2 + 20; // fits centered inside the bar?
      const tx = inside ? cx : cx + w/2 + 12;
      const anchor = inside ? "middle" : "start";
      const mainFill = inside ? "#fff" : cssVar("--text-primary");
      const subFill = inside ? "rgba(255,255,255,.85)" : cssVar("--muted");
      const lt = el("text", { x: tx, y: yy + rowH/2 - 3, "text-anchor": anchor }, g);
      lt.setAttribute("fill", mainFill); lt.setAttribute("font-size", "13"); lt.setAttribute("font-weight", "650");
      lt.textContent = mainTxt;
      const st = el("text", { x: tx, y: yy + rowH/2 + 13, "text-anchor": anchor }, g);
      st.setAttribute("fill", subFill); st.setAttribute("font-size", "11");
      st.textContent = subTxt;
    });
  }

  // ---- Donut ----
  // opts: {data:[{label,value}], format, centerLabel}
  function donut(node, opts) {
    node.innerHTML = "";
    const size = 220, r = 92, ir = 60, cx = size/2, cy = size/2;
    const svg = el("svg", { viewBox: `0 0 ${size} ${size}`, style: "max-width:240px;margin:0 auto" }, node);
    const total = opts.data.reduce((a, d) => a + d.value, 0);
    const format = opts.format || fmt.int;
    let a0 = -Math.PI / 2;
    opts.data.forEach((d, i) => {
      const frac = d.value / total, a1 = a0 + frac * 2 * Math.PI;
      const large = frac > 0.5 ? 1 : 0;
      const p = (ang, rad) => [cx + rad * Math.cos(ang), cy + rad * Math.sin(ang)];
      const [x0,y0] = p(a0, r), [x1,y1] = p(a1, r), [x2,y2] = p(a1, ir), [x3,y3] = p(a0, ir);
      const path = el("path", {
        d: `M${x0},${y0} A${r},${r} 0 ${large} 1 ${x1},${y1} L${x2},${y2} A${ir},${ir} 0 ${large} 0 ${x3},${y3} Z`,
        fill: seriesColor(i), stroke: cssVar("--surface-1"), "stroke-width": 2
      }, svg);
      path.addEventListener("mousemove", (e) => showTip(`<div class="t-row"><span class="k">${sw(seriesColor(i))}${d.label}</span><span class="v">${format(d.value)} · ${(frac*100).toFixed(0)}%</span></div>`, e.clientX, e.clientY));
      path.addEventListener("mouseleave", hideTip);
      a0 = a1;
    });
    if (opts.centerLabel) {
      const t1 = el("text", { x: cx, y: cy - 2, "text-anchor": "middle" }, svg);
      t1.setAttribute("fill", cssVar("--text-primary")); t1.setAttribute("font-size", "22"); t1.setAttribute("font-weight", "700");
      t1.textContent = opts.centerLabel.value;
      const t2 = el("text", { x: cx, y: cy + 16, "text-anchor": "middle" }, svg);
      t2.setAttribute("fill", cssVar("--muted")); t2.setAttribute("font-size", "11.5");
      t2.textContent = opts.centerLabel.label;
    }
  }

  // ---- Sparkline (for KPI tiles) ----
  function sparkline(node, data, colorVar) {
    node.innerHTML = "";
    const W = 120, H = 30;
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, style: "width:120px;height:30px" }, node);
    const min = Math.min(...data), max = Math.max(...data);
    const rng = max - min || 1;
    const x = (i) => (i / (data.length - 1)) * W;
    const y = (v) => H - 3 - ((v - min) / rng) * (H - 6);
    const color = cssVar(colorVar || "--s1");
    const line = data.map((v, i) => `${i ? "L" : "M"}${x(i)},${y(v)}`).join(" ");
    el("path", { d: `${line} L${W},${H} L0,${H} Z`, fill: color, opacity: .12 }, svg);
    el("path", { d: line, fill: "none", stroke: color, "stroke-width": 1.8, "stroke-linecap": "round", "stroke-linejoin": "round" }, svg);
    el("circle", { cx: x(data.length-1), cy: y(data[data.length-1]), r: 2.6, fill: color }, svg);
  }

  // ---- Legend helper ----
  function legend(node, items) {
    node.innerHTML = items.map(it =>
      `<span class="item"><span class="swatch" style="background:${it.color ? cssVar(it.color) : ''}"></span>${it.name}</span>`
    ).join("");
  }

  global.Viz = { barChart, hBarChart, lineChart, funnel, donut, sparkline, legend, fmt, seriesColor, cssVar };
})(window);
