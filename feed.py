#!/usr/bin/env python3
"""Weekly paper briefing, scored by watchlists built from the lab's curated feed.

Sources (all via OpenAlex): topic searches + searches derived from the lab's frequent phrases.
Scoring (no AI needed): journal tier, watched-author match, your own interest keywords, lab keywords,
minus penalties for exclude_terms. Every pick shows why it was selected.
Optional: set ANTHROPIC_API_KEY to also get AI-written 'why it matters' notes.
"""
import json, os, re, sys, time, unicodedata, urllib.parse, urllib.request, datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, "config.json")))
WL = json.load(open(os.path.join(HERE, "literature_profile", "data", "watchlists.json")))
AUTHOR_CACHE = os.path.join(HERE, "literature_profile", "data", "author_ids.json")
MAILTO = os.environ.get("CONTACT_EMAIL", "mzoerb@lbl.gov")
BAD_KW = ("abstract", "available", "science volume", "issue", "page")


def http_json(url, data=None, headers=None):
    for t in range(4):
        try:
            req = urllib.request.Request(url, data=data, headers=headers or {"User-Agent": f"weekly-feed (mailto:{MAILTO})"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503) and t < 3:
                time.sleep(2 ** (t + 1)); continue
            raise
    return None


def norm(s):
    s = "".join(c for c in unicodedata.normalize("NFKD", s or "") if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", s.lower().replace("&", "and"))


def name_key(full):
    toks = re.sub(r"[^A-Za-z\- ]", " ", "".join(c for c in unicodedata.normalize("NFKD", full or "") if not unicodedata.combining(c))).split()
    if len(toks) < 2:
        return ""
    return norm(toks[-1]) + "|" + norm(toks[0])


def abstract_text(inv):
    if not inv:
        return ""
    words = {}
    for w, pos in inv.items():
        for p in pos:
            words[p] = w
    return " ".join(words[i] for i in sorted(words))


# ---------- watchlists ----------
JOURNAL_TIER = {norm(j["name"]): j["tier"] for j in WL["journals"]}
AUTHOR_TIER = {}
for a in WL["authors"]:
    k = name_key(a["name"])
    if k and a.get("confidence") != "low":
        AUTHOR_TIER[k] = a["tier"]
LAB_KW = [k for k in WL["keywords"] if k["basis"] == "observed" and not any(b in k["keyword"].lower() for b in BAD_KW)]
GENERIC = {g.lower() for g in CFG.get("generic_keywords", [])}


def kw_hit(text, kw):
    kw = kw.lower()
    if len(kw) <= 4:  # short acronyms: whole-word to avoid 'SAM' matching 'sample'
        return re.search(r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])", text) is not None
    return kw in text


def score(c):
    text = (c["title"] + " " + c["abstract"]).lower()
    s, why = 0.0, []
    tier = JOURNAL_TIER.get(norm(c["journal"]))
    if tier:
        s += {1: 2.0, 2: 1.5, 3: 1.0}[tier]; why.append(f"watchlist journal (tier {tier})")
    best = None
    for pos, nm in c["positions"]:
        t = AUTHOR_TIER.get(name_key(nm))
        if t:
            pts = {1: 3.0, 2: 2.0, 3: 1.0}[t] * (1.0 if pos in ("first", "last") else 0.5)
            s += pts; why.append(f"watchlist author: {nm} ({pos})"); 
    mine = [k for k in CFG.get("my_keywords", []) if kw_hit(text, k)]
    if mine:
        s += min(6.0, 3.0 * len(mine)); why.append("your keywords: " + ", ".join(mine[:4]))
    lab, pts = [], 0.0
    for k in LAB_KW:
        if kw_hit(text, k["keyword"]):
            lab.append(k["keyword"]); pts += 0.3 if k["keyword"].lower() in GENERIC else 1.0
    if lab:
        s += min(4.0, pts); why.append("lab keywords: " + ", ".join(lab[:5]))
    bad = [t for t in CFG.get("exclude_terms", []) if kw_hit(text, t)]
    if bad:
        s -= 6.0 * len(bad); why.append("penalty: " + ", ".join(bad))
    return round(s, 2), why


# ---------- OpenAlex ----------
SELECT = "id,doi,title,publication_date,authorships,primary_location,abstract_inverted_index,relevance_score"


def to_cand(w):
    auths = w.get("authorships") or []
    if not auths or not w.get("doi"):
        return None
    auths = [a for a in auths if a.get("author")]
    if not auths:
        return None
    names = [a["author"].get("display_name") or "" for a in auths]
    positions = [("first" if i == 0 else "last" if i == len(names) - 1 else "middle", n) for i, n in enumerate(names)]
    src = (w.get("primary_location") or {}).get("source") or {}
    return {"doi": w["doi"], "title": (w.get("title") or "").strip(), "first_author": names[0], "last_author": names[-1],
            "journal": src.get("display_name", ""), "source_type": src.get("type", ""), "date": w.get("publication_date"),
            "abstract": abstract_text(w.get("abstract_inverted_index"))[:2000], "positions": positions,
            "author_ids": [a["author"]["id"].rsplit("/", 1)[-1] for a in auths if a["author"].get("id")]}


def safe_cand(w):
    try:
        return to_cand(w)
    except Exception as e:
        print(f"warn: skipped malformed record: {e}", file=sys.stderr)
        return None


def search_works(query, start, end, per_page):
    flt = f"from_publication_date:{start},to_publication_date:{end},type:article,has_doi:true"
    if CFG.get("journal_only", True):
        flt += ",primary_location.source.type:journal"
    p = {"search": query, "filter": flt, "per-page": per_page, "sort": "relevance_score:desc", "select": SELECT, "mailto": MAILTO}
    try:
        data = http_json("https://api.openalex.org/works?" + urllib.parse.urlencode(p))
    except Exception as e:
        print(f"warn: '{query}' failed: {e}", file=sys.stderr); return []
    return [c for c in (safe_cand(w) for w in (data or {}).get("results", [])) if c]


def fetch_candidates(start, end):
    queries = list(CFG["interests"])
    phrases = sorted((k for k in LAB_KW if " " in k["keyword"]), key=lambda k: -k["weight"])
    queries += [k["keyword"] for k in phrases][:8]
    seen = {}
    for q in queries:
        for c in search_works(q, start, end, CFG["candidates_per_topic"]):
            seen.setdefault(c["doi"], c)
        time.sleep(0.1)
    return list(seen.values())


def fetch_by_authors(id_to_label, start, end):
    out = {}
    ids = list(id_to_label)
    for i in range(0, len(ids), 20):
        chunk = ids[i:i + 20]
        flt = f"authorships.author.id:{'|'.join(chunk)},from_publication_date:{start},to_publication_date:{end},has_doi:true"
        p = {"filter": flt, "per-page": 100, "sort": "publication_date:desc", "select": SELECT, "mailto": MAILTO}
        try:
            data = http_json("https://api.openalex.org/works?" + urllib.parse.urlencode(p))
        except Exception as e:
            print(f"warn: author fetch failed: {e}", file=sys.stderr); continue
        for w in (data or {}).get("results", []):
            c = safe_cand(w)
            if not c: continue
            c["followed"] = sorted({id_to_label[a] for a in c["author_ids"] if a in id_to_label})
            out[c["doi"]] = c
    return list(out.values())


def fetch_by_names(label_to_name, start, end):
    """Followed authors without an OpenAlex profile yet: match the name as printed on the paper.
    Includes preprints (e.g. ChemRxiv, arXiv), like the ID-based follow."""
    out = {}
    for label, name in label_to_name.items():
        flt = f"raw_author_name.search:{name},from_publication_date:{start},to_publication_date:{end},has_doi:true"
        p = {"filter": flt, "per-page": 50, "sort": "publication_date:desc", "select": SELECT, "mailto": MAILTO}
        try:
            data = http_json("https://api.openalex.org/works?" + urllib.parse.urlencode(p))
        except Exception as e:
            print(f"warn: name fetch '{name}' failed: {e}", file=sys.stderr); continue
        for w in (data or {}).get("results", []):
            c = safe_cand(w)
            if not c: continue
            c["followed"] = [label]
            out[c["doi"]] = c
        time.sleep(0.1)
    return list(out.values())


def resolve_watchlist_authors():
    """Resolve tier 1-2 watchlist authors (that are not already followed) to OpenAlex IDs; cached in repo."""
    cache = json.load(open(AUTHOR_CACHE)) if os.path.exists(AUTHOR_CACHE) else {}
    changed = False
    for a in WL["authors"]:
        if a["tier"] > 2 or a.get("confidence") == "low" or a["name"] in cache or a.get("openalex_id"):
            continue
        key = name_key(a["name"])
        try:
            data = http_json("https://api.openalex.org/authors?" + urllib.parse.urlencode({"search": a["name"], "per-page": 5, "select": "id,display_name,works_count", "mailto": MAILTO}))
        except Exception as e:
            print(f"warn: author lookup {a['name']}: {e}", file=sys.stderr); continue
        exact = [r for r in (data or {}).get("results", []) if name_key(r["display_name"]) == key]
        big = [r for r in exact if r["works_count"] >= 30]
        cache[a["name"]] = big[0]["id"].rsplit("/", 1)[-1] if len(big) == 1 else ""  # ambiguous -> blank, never guess
        changed = True; time.sleep(0.1)
    if changed:
        json.dump(cache, open(AUTHOR_CACHE, "w"), indent=1)
    return {nm: i for nm, i in cache.items() if i}


def ask_claude(items):
    listing = "\n\n".join(f"[{i}] {c['title']} ({c['journal']})\nAbstract: {c['abstract'][:900] or 'N/A'}" for i, c in enumerate(items))
    prompt = (f"Reader profile: {CFG['interest_description']}\n\nFor each paper write a 2-3 sentence note on why the findings matter to this reader, "
              "based ONLY on the abstract (no invented results). Return ONLY JSON: [{\"index\": <int>, \"why\": \"<note>\"}].\n\n" + listing)
    body = json.dumps({"model": CFG["model"], "max_tokens": 4000, "messages": [{"role": "user", "content": prompt}]}).encode()
    resp = http_json("https://api.anthropic.com/v1/messages", data=body, headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01", "content-type": "application/json"})
    text = "".join(b.get("text", "") for b in resp["content"])
    return {p["index"]: p["why"] for p in json.loads(text[text.index("["): text.rindex("]") + 1])}


def snippet(text, limit=450):
    if not text: return "(No abstract available.)"
    if len(text) <= limit: return text
    cut = text[:limit]; end = max(cut.rfind(". "), cut.rfind("? "))
    return cut[: end + 1] if end > 150 else cut.rsplit(" ", 1)[0] + "..."


def render(c, n, note_label, note, why):
    lines = [f"## {n}. {c['title']}", f"**First author:** {c['first_author']} | **Last author:** {c['last_author']}  ", f"*{c['journal']}, {c['date']}*  "]
    if c.get("followed"):
        lines.append(f"**Followed author:** {', '.join(c['followed'])}  ")
    lines += [f"**DOI:** [{c['doi'].replace('https://doi.org/', '')}]({c['doi']})  ", f"**Score:** {c['score']} ({'; '.join(why) if why else 'no watchlist match'})", "", f"**{note_label}:** {note}", ""]
    return lines


def main():
    end = dt.date.today(); start = end - dt.timedelta(days=CFG["days_back"])
    S, E = start.isoformat(), end.isoformat()
    followed_ids = {v: k for k, v in CFG.get("watched_authors", {}).items()}
    followed = fetch_by_authors(followed_ids, S, E)
    by_doi = {c["doi"]: c for c in followed}
    for c in fetch_by_names(CFG.get("watched_author_names", {}), S, E):
        if c["doi"] in by_doi:
            by_doi[c["doi"]]["followed"] = sorted(set(by_doi[c["doi"]]["followed"]) | set(c["followed"]))
        else:
            by_doi[c["doi"]] = c
    followed = list(by_doi.values())
    seen = {c["doi"] for c in followed}
    lines = [f"# Weekly research briefing: {start} to {end}", "", "# Papers from authors you follow", ""]
    if followed:
        for n, c in enumerate(followed, 1):
            c["score"], why = score(c); lines += render(c, n, "Abstract excerpt", snippet(c["abstract"]), why)
    else:
        lines += ["No new papers from followed authors this week.", ""]

    wl_ids = {i: nm for nm, i in resolve_watchlist_authors().items() if i not in followed_ids}
    wl = [c for c in fetch_by_authors(wl_ids, S, E) if c["doi"] not in seen]
    for c in wl:
        c["score"], c["why"] = score(c)
    wl = sorted([c for c in wl if c["score"] >= CFG["min_score"]], key=lambda c: -c["score"])[:CFG["max_watchlist_author_papers"]]
    seen |= {c["doi"] for c in wl}
    lines += ["# From authors in the lab's curated feed", ""]
    if wl:
        for n, c in enumerate(wl, 1):
            lines += render(c, n, "Abstract excerpt", snippet(c["abstract"]), c["why"])
    else:
        lines += ["None this week above the relevance threshold.", ""]

    cands = []
    for c in fetch_candidates(S, E):
        if c["doi"] in seen: continue
        c["score"], c["why"] = score(c); cands.append(c)
    picks = sorted([c for c in cands if c["score"] >= CFG["min_score"]], key=lambda c: -c["score"])[:CFG["max_papers_in_briefing"]]
    print(f"{len(followed)} followed, {len(wl)} watchlist-author, {len(cands)} candidates -> {len(picks)} picks", file=sys.stderr)
    notes = {}
    if picks and os.environ.get("ANTHROPIC_API_KEY"):
        try: notes = ask_claude(picks)
        except Exception as e: print(f"warn: AI notes failed: {e}", file=sys.stderr)
    lines += ["# Topic highlights", ""]
    if picks:
        for n, c in enumerate(picks):
            lines += render(c, n + 1, "Why it matters" if n in notes else "Abstract excerpt", notes.get(n) or snippet(c["abstract"]), c["why"])
        lines.append(f"---\n*Ranked by watchlist score (min {CFG['min_score']}). Excerpts are from abstracts. Edit config.json to tune keywords, exclusions and the threshold.*")
    else:
        lines.append("No papers above the relevance threshold this week.")
    os.makedirs("briefings", exist_ok=True)
    path = f"briefings/{end}.md"
    open(path, "w").write("\n".join(lines))
    print(path)


if __name__ == "__main__":
    main()
