// ---------- AI 知识 · 大厂实操讲义 ----------
const ROADMAP_DATA = JSON.parse(document.getElementById("roadmap-data").textContent || "[]");

function roadmapText(s) {
  return [`### ${s.title}`, s.summary, s.md, "动手任务：" + s.task,
    "掌握标准：\n- " + s.checks.join("\n- "),
    (s.interview || []).map(x => `面试问：${x.q}\n答：${x.a}`).join("\n\n")].join("\n\n");
}

function roadmapPractice(s) {
  const links = [...(s.practice || []).map(([label, href]) => h("a", { class: "chip", href }, label))];
  for (const id of s.course || []) {
    const section = KNOW.flatMap(c => c.sections).find(x => x.id === id);
    if (section) links.push(h("a", { class: "chip", href: "#kb", onclick: () => LS.set("tiyan:sec:ai", id) }, "精读：" + section.title));
  }
  for (const id of s.labs || []) {
    const lab = LABS.find(x => x.id === id);
    if (lab) links.push(h("a", { class: "chip", href: "#" + id }, "手写：" + lab.title));
  }
  for (const id of s.bg || []) {
    const ch = (typeof BG !== "undefined" ? BG.chapters : []).find(c => c.id === id);
    if (ch) links.push(h("a", { class: "chip", href: "#bg-read", onclick: () => LS.set("tiyan:sec:bg", id + "-map") }, "八股：" + ch.name));
    else {
      const card = (typeof BG_CARDS !== "undefined" ? BG_CARDS : []).find(x => x.id === id);
      if (card) links.push(h("a", { class: "chip", href: "#bg-read", onclick: () => LS.set("tiyan:sec:bg", id) }, "八股卡：" + clip(card.q, 24)));
    }
  }
  return h("div", { class: "stack", style: "gap:18px" },
    h("section", { class: "panel" }, h("h3", null, "动手任务"), h("p", null, s.task)),
    h("section", { class: "stack", style: "gap:8px" }, h("h3", null, "掌握标准"),
      h("ul", { class: "signals" }, s.checks.map(text => h("li", null, h("span", null, text))))),
    qaList("面试自测", s.interview),
    links.length ? h("section", { class: "stack", style: "gap:8px" }, h("h3", null, "站内学习与练习"), h("div", { class: "row" }, links)) : "");
}

function viewRoadmap() {
  return viewCourse({
    key: "roadmap", eyebrow: "AI 知识 · 大厂实操讲义", title: "AI 应用开发与全栈：学什么，怎么验证",
    lede: "按社招岗位拆成 Agent、Harness、RAG、评测、全栈交付与 Java 核心八股速学。每节用动手任务和掌握标准验收；‘读完’只记录阅读进度，不等于掌握。",
    pageTabs: h("div", { class: "stack", style: "gap:8px" }, kbPageTabs("kb-roadmap"),
      h("div", { class: "row" }, h("a", { class: "btn sm", href: "#road" }, "← 返回岗位清单"))),
    groups: () => ROADMAP_DATA.map(g => ({ name: g.name, sections: g.sections.map(s => Object.assign({ course: g.name }, s)) })),
    text: roadmapText,
    searchHint: "搜知识点：断点恢复、RAG、HashMap、AQS、JVM、Spring",
    teacher: KNOW_TEACHER + "把本模块的动手任务与掌握标准作为验收依据；优先追问实现、失败场景和可出示的证据。",
    placeholder: "例如：如何验证 Agent 重启后不会重复执行工具？",
    intro: "选一节阅读，再做它的动手任务。可以用右侧问取舍；没有配置 AI 时也能看讲解、练习链接和自测答案。",
    sectionActions: [
      ["拆解动手任务", "请把本节动手任务拆为最小实现、失败用例、验收证据，不要直接给整份答案。"],
      ["面试追问我", "按本节掌握标准模拟面试，先问一个实现或排障问题，收到我的回答再继续。"],
    ],
    extra: roadmapPractice,
  });
}
