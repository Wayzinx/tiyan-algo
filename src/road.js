// ---------- 路线：AI 应用开发 / AI 全栈要学什么 ----------
// 内容来自 data/road.py → gen_road.py → road.json。进度只存在本机：tiyan:road（学习项状态 0/1/2）、tiyan:road:ms（作品集里程碑）。
const ROAD = (() => { try { return JSON.parse(document.getElementById("road-data").textContent); } catch (e) { return { stages: [] }; } })();
const ROAD_ITEMS = (ROAD.stages || []).flatMap(st => st.items.map(it => Object.assign({ stage: st.id }, it)));
const ROAD_STATUS = ["没开始", "在学", "达标"];
const ROAD_OPEN = new Set();

function roadState() { return LS.get("tiyan:road", {}); }
function roadMs() { return LS.get("tiyan:road:ms", {}); }
function roadNext() {
  const s = roadState();
  return ROAD_ITEMS.find(it => s[it.id] === 1) || ROAD_ITEMS.find(it => !s[it.id]) || null;
}
function roadSummary() {
  const s = roadState(), ms = roadMs();
  const pj = (ROAD.project && ROAD.project.milestones) || [];
  return { done: ROAD_ITEMS.filter(it => s[it.id] === 2).length, doing: ROAD_ITEMS.filter(it => s[it.id] === 1).length, total: ROAD_ITEMS.length,
           ms: pj.filter(m => ms[m.id]).length, msTotal: pj.length };
}

// 站内链接：["kb", 课节] / ["bg", 章节] / ["bgc", 卡片] / ["cap", 项目] / ["go", 路由, 文字]
function roadLink(ln) {
  const [k, v, label] = ln;
  const a = (kind, text, href, before) => h("a", { class: "road-link", href, onclick: before ? e => { e.preventDefault(); before(); } : null }, h("small", null, kind), text);
  if (k === "kb") {
    const sec = KNOW.flatMap(c => c.sections.map(s => ({ s, c }))).find(x => x.s.id === v);
    return a("AI 知识", sec ? sec.s.title : v, "#kb", () => { LS.set("tiyan:sec:ai", v); go("kb"); });
  }
  if (k === "bg") {
    const ch = BG.chapters.find(c => c.id === v);
    return a("八股", ch ? ch.name : v, "#bg-read", () => { LS.set("tiyan:sec:bg", v + "-map"); go("bg-read"); });
  }
  if (k === "bgc") {
    const c = BG_CARDS.find(x => x.id === v);
    return a("八股", c ? (c.profile ? "组件画像 · " + c.profile.name : clip(c.q, 22)) : v, "#bg-read", () => { LS.set("tiyan:sec:bg", v); go("bg-read"); });
  }
  if (k === "cap") {
    const c = (typeof CAPS !== "undefined" ? CAPS : []).find(x => x.id === v);
    return a("项目实战", c ? c.title : v, "#cap-" + v);
  }
  return a("站内", label || v, "#" + v);
}

function viewRoad() {
  const root = h("div", { class: "page" });
  const redraw = () => { const y = window.scrollY; draw(); window.scrollTo(0, y); };
  const setStatus = (id, v) => { const s = roadState(); if (v) s[id] = v; else delete s[id]; LS.set("tiyan:road", s); if (v === 1) ROAD_OPEN.add(id); redraw(); };

  function itemCard(it) {
    const st = roadState()[it.id] || 0;
    const det = h("details", { class: "road-item" + (st === 2 ? " is-done" : ""), open: ROAD_OPEN.has(it.id) });
    det.addEventListener("toggle", () => { if (det.open) ROAD_OPEN.add(it.id); else ROAD_OPEN.delete(it.id); });
    det.append(
      h("summary", null,
        h("span", { class: "road-dot s" + st, title: ROAD_STATUS[st] }),
        h("span", { class: "road-it" }, it.title),
        h("span", { class: "pill " + ["todo", "trying", "passed"][st] }, ROAD_STATUS[st])),
      h("div", { class: "road-body" },
        h("p", { class: "small" }, h("b", null, "为什么要学："), it.why),
        h("div", null, h("b", { class: "small" }, "要掌握："), h("ul", { class: "road-learn" }, it.learn.map(x => h("li", null, x)))),
        h("div", { class: "callout blue" }, h("b", null, "达标标准："), it.done),
        h("div", { class: "road-links" }, it.links.map(roadLink)),
        h("div", { class: "row" }, h("span", { class: "small faint" }, "我的进度"),
          h("div", { class: "seg" }, ROAD_STATUS.map((t, i) => h("button", { type: "button", class: i === st ? "on" : "", onclick: () => setStatus(it.id, i) }, t))))));
    return det;
  }

  function draw() {
    root.textContent = "";
    const sm = roadSummary(), nx = roadNext(), s = roadState();
    if (nx && !ROAD_OPEN.size) ROAD_OPEN.add(nx.id);
    root.append(
      h("section", { class: "hero" },
        h("div", { class: "eyebrow" }, `学习路线 · 更新于 ${ROAD.updated || ""}`),
        h("h1", null, "AI 应用开发：要学什么，", h("span", { class: "circ" }, "先学什么", h("span", { html: CIRCLE }))),
        h("p", { class: "lede" }, "根据招聘 JD 整理：岗位要什么、分几档，再按 P0 / P1 / P2 排好要补的能力。每一项都写了达标标准，并链到站里对应的课、八股和项目。"),
        h("div", { class: "row" }, h("a", { class: "btn primary", href: "#kb-roadmap" }, "打开大厂实操讲义 →"),
          h("span", { class: "small muted" }, "按章节学原理、做任务、验收，再完成一个两周项目。")),
        h("div", { class: "stats" },
          h("div", { class: "stat" }, h("b", null, `${sm.done}`, h("small", { class: "faint", style: "font-size:14px" }, ` / ${sm.total}`)), h("span", null, "已达标")),
          h("div", { class: "stat" }, h("b", null, sm.doing), h("span", null, "在学")),
          h("div", { class: "stat" }, h("b", null, `${sm.ms}`, h("small", { class: "faint", style: "font-size:14px" }, ` / ${sm.msTotal}`)), h("span", null, "作品集里程碑")))),
      nx ? h("div", { class: "callout blue road-next" }, h("b", null, s[nx.id] === 1 ? "正在学：" : "下一步："), nx.title, " ",
        h("a", { href: "#road-" + nx.id, onclick: e => { e.preventDefault(); ROAD_OPEN.add(nx.id); redraw(); const el = document.getElementById("road-" + nx.id); if (el) el.scrollIntoView({ behavior: "smooth", block: "start" }); } }, "展开看 →"))
         : h("div", { class: "callout blue road-next" }, "清单上的每一项都达标了。去「模拟面试」按目标 JD 让 AI 面试官考一轮。"));

    // 岗位要什么
    const statPanels = ROAD.stats.map(g => h("section", { class: "panel" },
      h("h3", null, g.group),
      h("div", { class: "road-bars" }, g.items.map(([name, pct]) => h("div", { class: "road-bar" },
        h("span", null, name), h("span", { class: "track" }, h("i", { style: `width:${pct}%` })), h("b", null, pct + "%"))))));
    const trends = h("div", { class: "md" }); renderMd(trends, ROAD.trends.map(t => "- " + t).join("\n"));
    root.append(
      h("section", { class: "stack" },
        h("div", { class: "panel-h" }, h("h2", null, "岗位要什么"), h("span", { class: "small faint" }, "49 个开发岗 JD 里提到这一项的比例")),
        h("div", { class: "road-stats" }, statPanels),
        h("section", { class: "panel" }, h("h3", null, "读 JD 时看到的四个趋势"), trends),
        h("p", { class: "small faint" }, ROAD.source)));

    // 三档岗位
    root.append(h("section", { class: "stack" },
      h("h2", null, "三档岗位"),
      h("div", { class: "road-tiers" }, ROAD.tiers.map(t => h("section", { class: "panel road-tier" },
        h("div", { class: "spread" }, h("h3", null, t.name), h("span", { class: "tag" }, t.pay)),
        h("div", { class: "small faint" }, t.exp),
        h("ul", { class: "road-learn" }, t.need.map(x => h("li", null, x))),
        h("blockquote", null, "「" + t.quote + "」", h("br"), h("span", { class: "small faint" }, "—— " + t.who)))))));

    // 学习清单
    for (const st of ROAD.stages) {
      const n = st.items.length, d = st.items.filter(it => s[it.id] === 2).length;
      root.append(h("section", { class: "stack" },
        h("div", { class: "panel-h" }, h("h2", null, st.name), h("span", { class: "small faint num" }, `达标 ${d} / ${n}`)),
        h("p", { class: "muted" }, st.goal),
        h("div", { class: "bar" }, h("i", { style: `width:${n ? d / n * 100 : 0}%` })),
        h("div", { class: "road-items" }, st.items.map(it => { const c = itemCard(it); c.id = "road-" + it.id; return c; }))));
    }

    // 作品集项目
    const pj = ROAD.project, ms = roadMs();
    root.append(h("section", { class: "panel" },
      h("div", { class: "panel-h" }, h("h2", null, pj.title), h("span", { class: "small faint num" }, `完成 ${sm.ms} / ${sm.msTotal}`)),
      h("p", { class: "muted" }, pj.why),
      h("div", { class: "road-ms" }, pj.milestones.map((m, i) => {
        const cb = h("input", { type: "checkbox", checked: !!ms[m.id], onchange: () => { const x = roadMs(); if (cb.checked) x[m.id] = Date.now(); else delete x[m.id]; LS.set("tiyan:road:ms", x); redraw(); } });
        return h("div", { class: "road-m" + (ms[m.id] ? " done" : "") },
          h("label", null, cb, h("span", null, h("b", { class: "t" }, `M${i + 1} · ${m.title}`), h("br"), h("span", { class: "small muted" }, m.desc))),
          h("div", { class: "road-links" }, m.links.map(roadLink)));
      }))));

    // 测开经历怎么讲
    const pt = ROAD.pitch;
    root.append(h("section", { class: "panel" },
      h("h2", null, pt.title),
      h("p", { class: "muted" }, pt.intro),
      h("div", { class: "scroll-x" }, h("table", { class: "ptable" },
        h("thead", null, h("tr", null, h("th", null, "做过的事"), h("th", null, "AI 应用开发岗位的说法"))),
        h("tbody", null, pt.rows.map(r => h("tr", null, h("td", null, r[0]), h("td", null, r[1]))))))));
  }
  draw();
  return root;
}
