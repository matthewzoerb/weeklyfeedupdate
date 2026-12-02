#!/usr/bin/env python3
"""Weekly paper briefing: OpenAlex search -> Claude ranking/summary -> markdown."""
import json, os, sys, urllib.parse, urllib.request, datetime as dt

CFG = json.load(open(os.path.join(os.path.dirname(__file__), "config.json")))
MAILTO = os.environ.get("CONTACT_EMAIL", "mzoerb@lbl.gov")


def http_json(url, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def abstract_text(inv):
    if not inv:
        return ""
    words = {}
    for w, pos in inv.items():
        for p in pos:
            words[p] = w
    return " ".join(words[i] for i in sorted(words))


def fetch_candidates(start, end):
    seen = {}
    for topic in CFG["interests"]:
        params = {
            "search": topic,
            "filter": f"from_publication_date:{start},to_publication_date:{end},type:article,has_doi:true",
            "per-page": CFG["candidates_per_topic"],
            "sort": "relevance_score:desc",
            "mailto": MAILTO,
        }
        url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
        try:
            data = http_json(url)
        except Exception as e:
            print(f"warn: topic '{topic}' failed: {e}", file=sys.stderr)
            continue
        for w in data.get("results", []):
            doi = w.get("doi")
            if not doi or doi in seen:
                continue
            auths = w.get("authorships") or []
            if not auths:
                continue
            seen[doi] = {
                "doi": doi,
                "title": (w.get("title") or "").strip(),
                "first_author": auths[0]["author"]["display_name"],
                "last_author": auths[-1]["author"]["display_name"],
                "journal": ((w.get("primary_location") or {}).get("source") or {}).get("display_name", ""),
                "date": w.get("publication_date"),
                "abstract": abstract_text(w.get("abstract_inverted_index"))[:1800],
                "score": w.get("relevance_score") or 0,
            }
    return list(seen.values())


def ask_claude(cands):
    listing = "\n\n".join(
        f"[{i}] {c['title']} ({c['journal']})\nAbstract: {c['abstract'] or 'N/A'}"
        for i, c in enumerate(cands)
    )
    prompt = f"""Reader profile: {CFG['interest_description']}

Below are candidate papers published in the last week. Select the {CFG['max_papers_in_briefing']} (or fewer, if few are genuinely relevant) most relevant and impactful for this reader. Skip papers with no abstract unless the title is clearly on point.

For each, write a 2-3 sentence note on why the findings matter. Base it ONLY on the abstract; do not invent results, numbers, or claims.

Return ONLY JSON: [{{"index": <int>, "why": "<note>"}}, ...] ordered most to least relevant.

{listing}"""
    body = json.dumps({
        "model": CFG["model"],
        "max_tokens": 4000,
        "messages": [{"role": "user", "content": prompt}],
    }).encode()
    resp = http_json(
        "https://api.anthropic.com/v1/messages",
        data=body,
        headers={
            "x-api-key": os.environ["ANTHROPIC_API_KEY"],
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
    )
    text = "".join(b.get("text", "") for b in resp["content"])
    text = text[text.index("["): text.rindex("]") + 1]
    return json.loads(text)


def fetch_watched(start, end):
    """All new works by followed authors, no relevance filtering."""
    ids = CFG.get("watched_authors", {})
    if not ids:
        return []
    by_id = {v: k for k, v in ids.items()}
    params = {
        "filter": f"authorships.author.id:{'|'.join(ids.values())},from_publication_date:{start},to_publication_date:{end},has_doi:true",
        "per-page": 100,
        "sort": "publication_date:desc",
        "mailto": MAILTO,
    }
    try:
        data = http_json("https://api.openalex.org/works?" + urllib.parse.urlencode(params))
    except Exception as e:
        print(f"warn: watched authors failed: {e}", file=sys.stderr)
        return []
    out = []
    for w in data.get("results", []):
        auths = w.get("authorships") or []
        if not auths or not w.get("doi"):
            continue
        followed = [by_id[a["author"]["id"].rsplit("/", 1)[-1]] for a in auths
                    if a["author"]["id"].rsplit("/", 1)[-1] in by_id]
        out.append({
            "doi": w["doi"],
            "title": (w.get("title") or "").strip(),
            "first_author": auths[0]["author"]["display_name"],
            "last_author": auths[-1]["author"]["display_name"],
            "journal": ((w.get("primary_location") or {}).get("source") or {}).get("display_name", ""),
            "date": w.get("publication_date"),
            "abstract": abstract_text(w.get("abstract_inverted_index"))[:1800],
            "followed": followed,
        })
    return out


def render(c, n, label, note):
    lines = [
        f"## {n}. {c['title']}",
        f"**First author:** {c['first_author']} | **Last author:** {c['last_author']}  ",
        f"*{c['journal']}, {c['date']}*  ",
    ]
    if c.get("followed"):
        lines.append(f"**Followed author:** {', '.join(c['followed'])}  ")
    lines += [f"**DOI:** [{c['doi'].replace('https://doi.org/', '')}]({c['doi']})", "",
              f"**{label}:** {note}", ""]
    return lines


def snippet(text, limit=450):
    if not text:
        return "(No abstract available.)"
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("? "))
    return (cut[: end + 1] if end > 150 else cut.rsplit(" ", 1)[0] + "...")


def fallback_picks(cands):
    """No API key: rank by OpenAlex relevance, show abstract excerpt."""
    ranked = sorted(range(len(cands)), key=lambda i: cands[i]["score"], reverse=True)
    return [{"index": i, "why": snippet(cands[i]["abstract"]), "label": "Abstract excerpt"}
            for i in ranked[: CFG["max_papers_in_briefing"]]]


def main():
    end = dt.date.today()
    start = end - dt.timedelta(days=CFG["days_back"])
    lines = [f"# Weekly research briefing: {start} to {end}", ""]

    watched = fetch_watched(start.isoformat(), end.isoformat())
    lines += ["# Papers from authors you follow", ""]
    if watched:
        for n, c in enumerate(watched, 1):
            lines += render(c, n, "Abstract excerpt", snippet(c["abstract"]))
    else:
        lines += ["No new papers from followed authors this week.", ""]
    seen = {c["doi"] for c in watched}

    cands = [c for c in fetch_candidates(start.isoformat(), end.isoformat()) if c["doi"] not in seen]
    print(f"{len(watched)} watched, {len(cands)} candidates", file=sys.stderr)
    lines += ["# Topic highlights", ""]
    if not cands:
        lines.append("No candidate papers found this week.")
    else:
        picks = ask_claude(cands) if os.environ.get("ANTHROPIC_API_KEY") else fallback_picks(cands)
        for n, p in enumerate(picks, 1):
            lines += render(cands[p["index"]], n, p.get("label", "Why it matters"), p["why"])
        lines.append("---\n*Topic picks ranked by OpenAlex relevance; excerpts are from abstracts. Read the paper before relying on them.*")
    out = "\n".join(lines)
    os.makedirs("briefings", exist_ok=True)
    path = f"briefings/{end}.md"
    open(path, "w").write(out)
    print(path)


if __name__ == "__main__":
    main()
