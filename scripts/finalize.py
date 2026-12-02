import csv, json, re, collections, datetime as dt
def rd(n): return list(csv.DictReader(open('out/' + n, encoding='utf-8')))
pubs, jr, au, gr, tp, kw = rd('publications.csv'), rd('journals.csv'), rd('authors.csv'), rd('groups.csv'), rd('topics.csv'), rd('keywords.csv')
N = len(pubs); stats = json.load(open('out/_stats.json'))
titles = [p['title'] for p in pubs if p['title']]
# ---- keyword watchlist: topic taxonomy terms with observed hits in titles + abstract-free frequent bigrams
src = open('analyze.py').read()
TOPSRC = src[src.index('TOP = collections.OrderedDict(['):src.index('RX = {k')]
ns = {'collections': collections}; exec(TOPSRC, ns); TOP = ns['TOP']
rows = []
for topic, rx in TOP.items():
    for term in rx.split('|'):
        pat = term.replace('\\b', r'\b')
        try: n = sum(1 for t in titles if re.search(pat, t, re.I))
        except re.error: continue
        label = re.sub(r'\(\?-i:|\\b|\(|\)|\?|\\', '', term).replace('.', ' ').strip()
        label = {'batter': 'battery', 'electroly[sz]er': 'electrolyzer', 'CO 2': 'CO2', 'IrO': 'IrOx', 'ions': 'ions', 'PEM': 'PEM', 'SAMs': 'SAM', 'AEM': 'AEM'}.get(label, label)
        if '[' in label or label.startswith('-i'): continue
        if n >= 3 and len(label) >= 3: rows.append(dict(keyword=label, topic=topic, n_titles=n, basis='observed', source='taxonomy_term_hit_count'))
for k in kw:
    if k['kind'] == 'bigram' and int(k['n_titles']) >= 4 and not any(r['keyword'] == k['keyword'] for r in rows):
        rows.append(dict(keyword=k['keyword'], topic='', n_titles=int(k['n_titles']), basis='observed', source='title_bigram_frequency'))
for k in kw:
    if k['basis'] == 'inferred': rows.append(dict(keyword=k['keyword'], topic=k['source'].split(':', 1)[1], n_titles=int(k['n_titles']), basis='inferred', source=k['source']))
mx = max(int(r['n_titles']) for r in rows if r['basis'] == 'observed')
for r in rows:
    r['n_titles'] = int(r['n_titles'])
    r['weight'] = round(r['n_titles'] / mx, 3) if r['basis'] == 'observed' else 0.1
    r['confidence'] = 'medium' if r['basis'] == 'observed' and r['n_titles'] >= 10 else 'low'
rows.sort(key=lambda r: (r['basis'] != 'observed', -r['n_titles']))
with open('out/keywords_watchlist.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=['keyword', 'topic', 'n_titles', 'weight', 'basis', 'confidence', 'source']); w.writeheader(); [w.writerow(r) for r in rows]
# ---- journal watchlist with confidence
for r in jr: r['confidence'] = 'high' if int(r['n_publications']) >= 20 else ('medium' if int(r['n_publications']) >= 8 else 'low')
with open('out/watchlist_journals.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(jr[0])); w.writeheader(); [w.writerow(r) for r in jr]
# ---- author watchlist: last-author/PI-style (observed) ; tiers by evidence
awl = []
for a in au:
    last, first, tot = int(a['last']), int(a['first']), int(a['total'])
    if int(a['score']) < 5 and last < 2: continue
    tier = 1 if last >= 4 or tot >= 6 else (2 if last >= 3 or tot >= 4 else 3)
    conf = 'low' if a['identity_ambiguity'] == 'high' else ('medium' if tot >= 3 else 'low')
    awl.append(dict(name=a['name'], author_id=a['author_id'], watch_tier=tier, last_author_n=last, first_author_n=first, middle_n=int(a['middle']), sole_listed_n=int(a['sole_listed']), total_appearances=tot, identity_ambiguity=a['identity_ambiguity'], confidence=conf, basis='observed(counts); tier=inferred', openalex_id=''))
# manually-followed authors (user-specified) get appended with observed counts, flagged
FOLLOWED = {'Yogesh Surendranath': 'A5021899292', 'Marc T. M. Koper': 'A5028485156', 'Kelsey A. Stoerzinger': 'A5037449353'}
have = {a['name']: a for a in awl}
for nme, oid in FOLLOWED.items():
    row = next((a for a in au if a['name'] == nme), None)
    if nme in have: have[nme]['openalex_id'] = oid; have[nme]['basis'] += '; also user-specified follow'
    else:
        awl.append(dict(name=nme, author_id=row['author_id'] if row else '', watch_tier=2, last_author_n=int(row['last']) if row else 0, first_author_n=int(row['first']) if row else 0, middle_n=int(row['middle']) if row else 0, sole_listed_n=0, total_appearances=int(row['total']) if row else 0, identity_ambiguity='low', confidence='user_specified', basis='user-specified follow (observed counts shown)', openalex_id=oid))
awl.sort(key=lambda a: (a['watch_tier'], -a['last_author_n'], -a['total_appearances']))
with open('out/watchlist_authors.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(awl[0])); w.writeheader(); [w.writerow(r) for r in awl]
# ---- profile.json
n_title = stats['title_present']
profile = dict(
  schema_version='1.0', generated=dt.date.today().isoformat(), source_file='Boettcher_Lab_Interesting_Recent_Articles.pdf.txt',
  source_description='Text extraction of a Feedly card view ("Boettcher Lab / Interesting Recent Articles"), all cards tagged source "teste"; multi-column PDF text with lossy layout.',
  counts=dict(raw_cards=stats['raw'], unique_publications=stats['uniq'], duplicates_removed=stats['raw'] - stats['uniq'],
              with_title_text=n_title, titles_truncated_in_source=stats['title_trunc'], with_complete_doi=stats['doi_complete'], with_truncated_doi=stats['doi_trunc'],
              with_resolved_journal=stats['resolved'], with_author_list=stats['uniq'] - stats['no_authors'], multi_author_lists=stats['role'].get('list_order_first_last', 0), single_author_lists=stats['role'].get('single_listed_author', 0)),
  time_coverage=dict(approx_scrape_month='2026-11', calibration_n=stats['n_cal'], calibration_sd_months=round(stats['sd'], 2), by_approx_year=dict(stats['years']),
                     note='Item ages are relative ("53mo"); dates derived from a scrape month calibrated on items with an explicit publication date. Treat as +/-1-2 months. Some items may be saved later than published.'),
  observed=dict(journal_ranking=[{k: r[k] for k in ('rank', 'journal', 'n_publications', 'share_of_resolved', 'watch_tier')} for r in jr],
                top_authors=awl[:25], topic_distribution=tp, recurring_groups=gr[:15]),
  inferred=dict(topic_labels='Rule-based keyword taxonomy applied to (mostly truncated) titles; cross-checked with unsupervised TF-IDF/KMeans (clusters_data_driven.csv).',
                publisher_hints=dict(stats['publishers']), groups='Research groups = recurring last authors plus their recurring co-authors. No affiliations in source.',
                watch_tiers='Tier cut-offs are analyst-defined (journals: cumulative share 50%/80%; authors: last-author and total counts).'),
  not_available=['institutions/affiliations', 'corresponding-author flags', 'full abstracts', 'complete author lists for single-name Springer-style cards', 'journal for ~54% of records', 'DOI for ~87% of records', 'who curated each item / why', 'full (untruncated) titles for ~74% of titled records'],
  confidence=dict(journal_ranking='medium (observed, but resolved for only 46% of records and skewed to ACS/Nature-style feeds)', author_ranking='medium for multi-author lists; low for single-name cards and common-surname identities',
                  topic_clusters='low-medium (truncated titles; 17% no usable text)', groups='low-medium', keywords='medium', institutions='none (not in data)'),
  sampling_biases=['Publisher/feed-format bias: ACS, Nature-portfolio, RSC (EES) and Joule items expose journal names; Wiley/Elsevier/other items mostly do not, so journal ranks undercount those publishers.',
                   'Author-position bias: ACS/Wiley cards list all authors; Springer-style cards list a single name, so first/last roles cannot be assigned for ~29% of records.',
                   '22% of records have no author field, concentrated in news/commentary-like items.',
                   'Feed is an automated Zapier/Feedly pipeline, not a record of what lab members read or valued; no ratings or read-state signal exists (only 1-2 "Read later" flags).',
                   'Items cluster by ingestion time (bursts from specific alerts); frequency may reflect alert settings more than preference.',
                   'Title truncation limits topic classification; abstract snippets are ~100 characters and mostly boilerplate.',
                   'Common-surname identities (Wang, Li, Zhang, Chen...) cannot be disambiguated without affiliations or ORCID/OpenAlex IDs.',
                   'Strong prominent-PI effect: top authors are well-known electrocatalysis/electrolysis group leaders; this may reflect alert sources rather than preference.'],
  files=dict(publications='publications.csv', journals='journals.csv', authors='authors.csv', groups='groups.csv', topics='topics.csv', keywords='keywords_watchlist.csv',
             clusters='clusters_data_driven.csv', watchlist_journals='watchlist_journals.csv', watchlist_authors='watchlist_authors.csv'))
json.dump(profile, open('out/literature_profile.json', 'w'), indent=1, ensure_ascii=False)
json.dump(dict(journals=[{'name': r['journal'], 'abbreviation': r['abbreviation'], 'tier': int(r['watch_tier']), 'weight': float(r['share_of_resolved']), 'confidence': r['confidence'], 'basis': r['basis']} for r in jr],
               authors=[{'name': a['name'], 'openalex_id': a['openalex_id'], 'tier': a['watch_tier'], 'confidence': a['confidence'], 'basis': a['basis']} for a in awl],
               keywords=[{'keyword': r['keyword'], 'topic': r['topic'], 'weight': r['weight'], 'basis': r['basis'], 'confidence': r['confidence']} for r in rows]),
          open('out/watchlists.json', 'w'), indent=1, ensure_ascii=False)
print(len(rows), 'keywords;', len(awl), 'watch authors;', len(jr), 'journals')
print([ (a['name'],a['watch_tier'],a['last_author_n'],a['total_appearances']) for a in awl[:14]])
print([ (r['keyword'],r['n_titles']) for r in rows[:30]])
