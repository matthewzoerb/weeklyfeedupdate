#!/usr/bin/env python3
"""Look up DOIs in OpenAlex for publications that lack a complete DOI.

Input : literature_profile/data/publications.csv
Output: literature_profile/data/publications.csv (updated in place) + doi_lookup_cache.json

A DOI is only filled in when the OpenAlex match passes strict checks (title prefix
similarity AND author agreement, or very high similarity plus journal/date agreement).
Everything else stays blank with doi_status='not_found' / 'ambiguous'. Nothing is guessed.
"""
import csv, json, os, re, sys, time, unicodedata, difflib, urllib.parse, urllib.request, urllib.error

DATA = os.path.join(os.path.dirname(__file__), '..', 'literature_profile', 'data')
PUB = os.path.join(DATA, 'publications.csv')
CACHE = os.path.join(DATA, 'doi_lookup_cache.json')
MAILTO = os.environ.get('CONTACT_EMAIL', 'mzoerb@lbl.gov')
LIMIT = int(os.environ.get('LOOKUP_LIMIT', '0'))  # 0 = all


def norm(s):
    s = ''.join(c for c in unicodedata.normalize('NFKD', s or '') if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]', '', s.lower())


def surname(name):
    toks = re.sub(r'[^A-Za-z\- ]', ' ', unicodedata.normalize('NFKD', name or '')).split()
    return norm(toks[-1]) if toks else ''


def month_window(y, m, observed):
    pad = 1 if observed else 4
    idx = int(y) * 12 + int(m) - 1
    lo, hi = idx - pad, idx + pad
    return f"{lo // 12}-{lo % 12 + 1:02d}-01", f"{hi // 12}-{hi % 12 + 1:02d}-28"


def title_score(rec_title, cand_title, truncated):
    a, b = norm(rec_title), norm(cand_title)
    if not a or not b:
        return 0.0
    b = b[:len(a)] if truncated or len(b) > len(a) else b  # truncated titles are prefixes
    return difflib.SequenceMatcher(None, a, b).ratio()


def judge(rec, cands):
    """Return (best_candidate, score, basis, status)."""
    truncated = rec['title_truncated_in_source'] == 'True'
    people = {surname(rec[k]) for k in ('first_author', 'last_author', 'sole_listed_author') if rec.get(k)} - {''}
    scored = []
    for c in cands:
        ts = title_score(rec['title'], c.get('title'), truncated)
        auths = [surname(a['author']['display_name']) for a in (c.get('authorships') or [])]
        auth_hit = bool(people & set(auths[:1] + auths[-1:])) if people else False
        any_hit = bool(people & set(auths)) if people else False
        scored.append((ts, auth_hit, any_hit, c))
    scored.sort(key=lambda x: (-x[0], -x[1]))
    if not scored:
        return None, 0, '', 'not_found'
    ts, auth_hit, any_hit, c = scored[0]
    second = scored[1][0] if len(scored) > 1 else 0
    if ts >= 0.93 and auth_hit:
        return c, ts, 'title_prefix+first/last_author', 'openalex_matched'
    if ts >= 0.97 and any_hit:
        return c, ts, 'title_prefix+author_in_list', 'openalex_matched'
    if ts >= 0.97 and not people and rec['journal'] and norm(rec['journal']) in norm(((c.get('primary_location') or {}).get('source') or {}).get('display_name')):
        return c, ts, 'title_prefix+journal', 'openalex_matched'
    if ts >= 0.93 and second < ts - 0.05 and len(norm(rec['title'])) >= 45 and not people:
        return c, ts, 'title_prefix_only(long,unique)', 'openalex_matched_low_confidence'
    return None, ts, '', 'ambiguous' if ts >= 0.85 else 'not_found'


def get(url, tries=4):
    for t in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': f'lit-profile/1.0 (mailto:{MAILTO})'}), timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503): time.sleep(2 ** t * 2); continue
            raise
        except Exception:
            time.sleep(2 ** t)
    return None


def query(rec):
    q = re.sub(r'\s+', ' ', rec['title'])
    observed = rec['date_basis'] == 'observed'
    lo, hi = month_window(rec['approx_year'], rec['approx_month'], observed)
    p = {'search': q, 'filter': f'from_publication_date:{lo},to_publication_date:{hi}', 'per-page': 5,
         'select': 'doi,title,publication_date,authorships,primary_location', 'mailto': MAILTO}
    return get('https://api.openalex.org/works?' + urllib.parse.urlencode(p))


def main():
    rows = list(csv.DictReader(open(PUB, encoding='utf-8')))
    cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    fields = list(rows[0].keys())
    for f in ('doi_match_score', 'doi_match_basis', 'openalex_doi_title'):
        if f not in fields: fields.append(f)
    done = 0
    for r in rows:
        r.setdefault('doi_match_score', ''); r.setdefault('doi_match_basis', ''); r.setdefault('openalex_doi_title', '')
        if r['doi'] or len(norm(r['title'])) < 20:
            if not r['doi'] and not r['doi_status'].startswith('truncated'): r['doi_status'] = r['doi_status'] or 'absent'
            continue
        rid = r['record_id']
        if rid not in cache:
            if LIMIT and done >= LIMIT: continue
            data = query(r); done += 1; time.sleep(0.12)
            cache[rid] = (data or {}).get('results', []) if data else None
            if done % 50 == 0:
                json.dump(cache, open(CACHE, 'w'))
                print(f'{done} looked up', file=sys.stderr)
        cands = cache.get(rid)
        if cands is None: continue
        c, score, basis, status = judge(r, cands)
        r['doi_match_score'] = round(score, 3)
        if c and c.get('doi'):
            r['doi'] = c['doi'].replace('https://doi.org/', '')
            r['doi_url'] = c['doi']
            r['doi_status'] = status
            r['doi_match_basis'] = basis
            r['openalex_doi_title'] = c.get('title', '')
        else:
            r['doi_status'] = status
    json.dump(cache, open(CACHE, 'w'))
    with open(PUB, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)
    from collections import Counter
    print(Counter(r['doi_status'] for r in rows))


if __name__ == '__main__':
    main()
