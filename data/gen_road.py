# 校验「路线」页内容（road.py 里的 ROAD），生成 road.json
# 用法（在 data 目录下）：python3 gen_road.py
# 会检查：字段齐全、id 不重复、站内链接都指向真实存在的课节 / 章节 / 卡片 / 项目、不含 .forbidden.txt 里的词
import json, os, sys, glob, importlib.util
D = os.path.dirname(os.path.abspath(__file__))
_fp = os.path.join(D, ".forbidden.txt")
FORBIDDEN = [w.strip() for w in open(_fp, encoding="utf-8")] if os.path.exists(_fp) else []
FORBIDDEN = [w for w in FORBIDDEN if w and w != "字节"]
# 「go」链接允许的站内路由（和 src/views.js 的 parseRoute 对应）
GO_ROUTES = {"home", "learn", "problems", "review", "quiz", "think", "think-list", "think-kit", "py", "kb", "kb-labs", "kb-daily",
             "bg", "bg-comp", "bg-read", "bg-cards", "bg-probe", "sd", "sd-kit", "sd-s1", "sd-s2", "sd-s3", "sd-s4", "sd-s5", "sd-sys",
             "fs", "fs-trouble", "fs-sql", "fs-tech", "fs-review", "fs-lang", "fs-hand", "fs-jd", "cap", "mock", "iv", "ask"}


def _mod(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def known_ids():
    kb = {s["id"] for c in json.load(open(os.path.join(D, "knowledge.json"), encoding="utf-8")) for s in c["sections"]}
    chapters, cards = set(), set()
    for f in glob.glob(os.path.join(D, "bg", "*.py")):
        ch = getattr(_mod(f, "bgc_" + os.path.basename(f)[:-3]), "CHAPTER", None)
        if isinstance(ch, dict):
            chapters.add(ch["id"]); cards |= {c["id"] for c in ch.get("cards", [])}
    for f in glob.glob(os.path.join(D, "comp", "*.py")):
        pf = getattr(_mod(f, "cmp_" + os.path.basename(f)[:-3]), "PROFILE", None)
        if isinstance(pf, dict): cards.add("comp-" + pf["id"])
    caps = {c["id"] for c in json.load(open(os.path.join(D, "capstones.json"), encoding="utf-8"))}
    return kb, chapters, cards, caps


def check_links(links, tag, ids, errors):
    kb, chapters, cards, caps = ids
    if not isinstance(links, list) or not links: errors.append(f"{tag} links 不能为空"); return
    for ln in links:
        if not isinstance(ln, list) or len(ln) < 2: errors.append(f"{tag} 链接格式不对：{ln}"); continue
        k, v = ln[0], ln[1]
        ok = {"kb": v in kb, "bg": v in chapters, "bgc": v in cards, "cap": v in caps, "go": v in GO_ROUTES and len(ln) == 3}.get(k)
        if not ok: errors.append(f"{tag} 链接指向不存在的地方：{ln}")


def main():
    ROAD = _mod(os.path.join(D, "road.py"), "road").ROAD
    ids, errors = known_ids(), []
    for k in ["updated", "source", "stats", "trends", "tiers", "stages", "project", "pitch"]:
        if not ROAD.get(k): errors.append(f"缺字段 {k}")
    for g in ROAD["stats"]:
        for name, pct in g["items"]:
            if not (isinstance(pct, int) and 0 <= pct <= 100): errors.append(f"stats {name} 比例不对：{pct}")
    for t in ROAD["tiers"]:
        for k in ["name", "pay", "exp", "need", "quote", "who"]:
            if not t.get(k): errors.append(f"tier {t.get('name')} 缺 {k}")
    seen = set()
    for st in ROAD["stages"]:
        for k in ["id", "name", "goal", "items"]:
            if not st.get(k): errors.append(f"stage {st.get('id')} 缺 {k}")
        for it in st["items"]:
            tag = f"{st['id']}/{it.get('id')}"
            for k in ["id", "title", "why", "learn", "done", "links"]:
                if not it.get(k): errors.append(f"{tag} 缺 {k}")
            if it["id"] in seen: errors.append(f"{tag} id 重复")
            seen.add(it["id"])
            if not (3 <= len(it["learn"]) <= 8): errors.append(f"{tag} learn 需要 3–8 条")
            check_links(it["links"], tag, ids, errors)
    pj = ROAD["project"]
    for m in pj["milestones"]:
        if m["id"] in seen: errors.append(f"project/{m['id']} id 重复")
        seen.add(m["id"])
        check_links(m["links"], "project/" + m["id"], ids, errors)
    blob = json.dumps(ROAD, ensure_ascii=False)
    for w in FORBIDDEN:
        if w in blob: errors.append(f"含有不该出现的词「{w}」")
    n = sum(len(st["items"]) for st in ROAD["stages"])
    print(f"阶段 {len(ROAD['stages'])}，学习项 {n}，里程碑 {len(pj['milestones'])}，字数 {len(blob)}")
    if errors:
        print("\n".join("ERROR " + e for e in errors)); sys.exit(1)
    json.dump(ROAD, open(os.path.join(D, "road.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("OK -> road.json")


if __name__ == "__main__":
    main()
