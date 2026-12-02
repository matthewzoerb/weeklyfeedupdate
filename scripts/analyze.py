import json, re, csv, unicodedata, collections, statistics, datetime as dt
cards = json.load(open('cards_raw.json'))
MONTHS = {m: i + 1 for i, m in enumerate(['January','February','March','April','May','June','July','August','September','October','November','December'])}

def strip_acc(s): return ''.join(c for c in unicodedata.normalize('NFKD', s) if not unicodedata.combining(c))
def clean_txt(s):
    s = s.replace('\x02', '-').replace('‐', '-').replace('‑', '-').replace('­', '')
    return re.sub(r'\s+', ' ', s).strip()

# ---------------- journal / publisher normalization ----------------
JOURNALS = [  # (regex on abstract snippet start, canonical, abbreviation)
 (r'^Journal of the American Chemical Society', 'Journal of the American Chemical Society', 'J. Am. Chem. Soc.'),
 (r'^ACS Catalysis', 'ACS Catalysis', 'ACS Catal.'),
 (r'^ACS Energy Letters', 'ACS Energy Letters', 'ACS Energy Lett.'),
 (r'^ACS Applied Energy Materials', 'ACS Applied Energy Materials', 'ACS Appl. Energy Mater.'),
 (r'^Chemistry of Materials', 'Chemistry of Materials', 'Chem. Mater.'),
 (r'^Nano Letters', 'Nano Letters', 'Nano Lett.'),
 (r'^The Journal of Physical Chemistry Letters', 'The Journal of Physical Chemistry Letters', 'J. Phys. Chem. Lett.'),
 (r'^The Journal of Physical Chemistry C', 'The Journal of Physical Chemistry C', 'J. Phys. Chem. C'),
 (r'^The Journal of Physical Chemistry B', 'The Journal of Physical Chemistry B', 'J. Phys. Chem. B'),
 (r'^The Journal of Physical Chemistry A', 'The Journal of Physical Chemistry A', 'J. Phys. Chem. A'),
 (r'^The Journal of Physical Chem', 'The Journal of Physical Chemistry (subjournal not shown)', 'J. Phys. Chem.'),
 (r'^Energy Environ\. ?Sci', 'Energy & Environmental Science', 'Energy Environ. Sci.'),
 (r'^Nature Energy', 'Nature Energy', 'Nat. Energy'),
 (r'^Nature Catalysis', 'Nature Catalysis', 'Nat. Catal.'),
 (r'^Nature Chemistry', 'Nature Chemistry', 'Nat. Chem.'),
 (r'^Nature Materials', 'Nature Materials', 'Nat. Mater.'),
 (r'^Nature Reviews Materials', 'Nature Reviews Materials', 'Nat. Rev. Mater.'),
 (r'^Nature Nanotechnology', 'Nature Nanotechnology', 'Nat. Nanotechnol.'),
 (r'^Nature Communications', 'Nature Communications', 'Nat. Commun.'),
 (r'^Nature Synthesis', 'Nature Synthesis', 'Nat. Synth.'),
 (r'^Nature Sustainability', 'Nature Sustainability', 'Nat. Sustain.'),
 (r'^Nature Reviews Chemistry', 'Nature Reviews Chemistry', 'Nat. Rev. Chem.'),
 (r'^Nature Electronics', 'Nature Electronics', 'Nat. Electron.'),
 (r'^Nature Physics', 'Nature Physics', 'Nat. Phys.'),
 (r'^Nature,', 'Nature', 'Nature'),
 (r'^Science, Volume', 'Science', 'Science'),
 (r'^Joule Available', 'Joule', 'Joule'),
]
def journal_of(snip, title):
    for pat, canon, abbr in JOURNALS:
        if re.match(pat, snip): return canon, abbr, 'observed', ''
    m = re.search(r'\|\s*(Science)\s*$', title)
    if m: return 'Science', 'Science', 'observed', ''
    return None, None, 'unresolved', ''

def publisher_hint(snip, title, journal):
    if journal:
        if journal.startswith(('Journal of the American', 'ACS', 'Chemistry of Materials', 'Nano Letters', 'The Journal of Physical')): return 'American Chemical Society', 'observed'
        if journal.startswith('Nature'): return 'Springer Nature', 'observed'
        if journal.startswith('Energy & Env'): return 'Royal Society of Chemistry', 'inferred'
        if journal == 'Joule': return 'Cell Press/Elsevier', 'inferred'
        if journal == 'Science': return 'AAAS', 'inferred'
    if re.search(r'\[ASAP\]', title): return 'American Chemical Society', 'inferred'
    if snip.startswith('About this article'): return 'Springer Nature (article-page format)', 'inferred'
    if snip.startswith('Comments By submitting'): return 'Springer Nature (nature.com comment-box format)', 'inferred'
    if snip.startswith('Publication date'): return 'Elsevier/ScienceDirect (RSS format)', 'inferred'
    return 'unknown', 'unresolved'

def observed_date(snip):
    m = re.search(r'(\d{1,2}) (January|February|March|April|May|June|July|August|September|October|November|December) (\d{4})', snip)
    if m: return int(m.group(3)), MONTHS[m.group(2)]
    return None

# ---------------- title cleaning ----------------
def clean_title(t):
    t = clean_txt(t)
    t = re.sub(r'^(•\s*Read later\s*)', '', t)
    t = re.sub(r'^\[ASAP\]\s*', '', t)
    t = re.sub(r'\s*\|\s*Science\s*$', '', t)
    trunc = t.endswith('…')
    t = t.rstrip('…').strip()
    return t, trunc
def title_key(t): return re.sub(r'[^a-z0-9]', '', strip_acc(t).lower())

# ---------------- author parsing ----------------
PARTICLES = {'van','von','de','der','den','da','di','del','le','la','du','dos','das','al','el','bin','ter','ten'}
COMMON_SURN = set('wang li zhang liu chen yang huang zhao wu zhou xu sun ma zhu hu guo lin he gao luo kim lee park choi jung kang cho yoon lu zheng liang xie tang han cao deng feng zeng peng xiao tian dong pan yuan cai jiang yu du ye cheng wei su lv ding ren shen yao lu lai'.split())
def parse_authors(raw):
    flags = []
    if not raw or raw.strip().lower() == 'unknown': return [], flags
    r = clean_txt(raw)
    if 'Editor' in r: flags.append('editorial_author_list')
    r = re.sub(r'\([^)]*\)', '', r)
    r = re.sub(r'\bet al\.?', '', r)
    r = r.replace(' & ', ', ')
    names = []
    if re.match(r'^[^,]+,\s*(?:[A-Z]\.[\s-]*)+(?:,|$)', r):  # "Surname, A.B., Surname2, C."
        for m in re.finditer(r'([^,]+?),\s*((?:[A-Z]\.[\s-]*)+)(?:,|$|\s)', r):
            names.append((m.group(1).strip(), m.group(2).replace(' ', '')))
        return [('initials', s, i) for s, i in names], flags + ['surname_initials_format']
    r = re.sub(r',?\s+and\s+', ', ', r)
    for p in r.split(','):
        p = p.strip(' .')
        if p and p.lower() != 'unknown': names.append(p)
    return [('full', p, None) for p in names], flags
def split_name(full):
    toks = full.split()
    if len(toks) == 1: return '', toks[0]
    j = len(toks) - 1
    while j > 0 and toks[j - 1].lower() in PARTICLES: j -= 1
    return ' '.join(toks[:j]), ' '.join(toks[j:])
def ident(kind, a, b):
    if kind == 'full':
        given, sur = split_name(clean_txt(a))
        first = re.sub(r'[^a-z]', '', strip_acc(given.split()[0] if given else '').lower())
        return re.sub(r'[^a-z]', '', strip_acc(sur).lower()) + '|' + first, clean_txt(a), re.sub(r'[^a-z]', '', strip_acc(sur).lower())
    sur = re.sub(r'[^a-z]', '', strip_acc(a).lower()); ini = b.replace('.', '').replace('-', '')[:1].lower()
    return sur + '|' + ini, f"{a}, {b}", sur

# ---------------- build records ----------------
recs = []
for c in cards:
    title, trunc = clean_title(c['trailing_text'])
    snip = clean_txt(c['abstract_snip'])
    j, abbr, jb, _ = journal_of(snip, c['trailing_text'])
    pub, pb = publisher_hint(snip, c['trailing_text'], j)
    authors, aflags = parse_authors(c['authors_raw'])
    doi = None; doi_status = 'absent'
    m = re.search(r'(10\.\d{4,9}/[A-Za-z0-9.\-_()]+[A-Za-z0-9])(?!\S*…)', snip)
    ms = re.search(r'(10\.\d{4,9}/\S*)', snip)
    if ms:
        d = ms.group(1)
        if '…' in d or snip.endswith(d) and snip.endswith('…'): doi_status = 'truncated_in_source'
        else: doi = d.rstrip('.,;'); doi_status = 'complete'
    od = observed_date(snip)
    recs.append(dict(card_id=c['card_id'], title=title, title_truncated=trunc, title_present=bool(title), authors_raw=c['authors_raw'],
        authors=authors, aflags=aflags, age=c['age_months'], journal=j, journal_abbr=abbr, journal_basis=jb, publisher=pub, publisher_basis=pb,
        doi=doi, doi_status=doi_status, obs_date=od, snip=snip, read_later=c['read_later']))

# ---------------- deduplicate ----------------
parent = list(range(len(recs)))
def find(x):
    while parent[x] != x: parent[x] = parent[parent[x]]; x = parent[x]
    return x
def union(a, b): parent[find(a)] = find(b)
seen = {}
for i, r in enumerate(recs):
    keys = []
    if r['doi']: keys.append('doi:' + r['doi'].lower())
    tk = title_key(r['title'])
    if len(tk) >= 25: keys.append('t:' + tk[:60])
    if not keys and r['authors'] and len(r['snip']) > 40: keys.append('as:' + title_key(r['authors_raw']) + title_key(r['snip'])[:60])
    for k in keys:
        if k in seen: union(i, seen[k])
        else: seen[k] = i
groups = collections.defaultdict(list)
for i in range(len(recs)): groups[find(i)].append(i)
dedup = []
for root, idxs in groups.items():
    members = [recs[i] for i in idxs]
    best = max(members, key=lambda r: (r['title_present'], bool(r['authors']), r['journal'] is not None, -r['age']))
    best = dict(best); best['dup_count'] = len(members); best['dup_ages'] = sorted(m['age'] for m in members)
    # fill gaps from other members
    for m in members:
        for f in ('journal', 'journal_abbr', 'doi'):
            if not best[f] and m[f]: best[f] = m[f]
        if not best['authors'] and m['authors']: best['authors'] = m['authors']; best['authors_raw'] = m['authors_raw']
    dedup.append(best)
dedup.sort(key=lambda r: r['card_id'])
print('raw cards', len(recs), '-> unique publications', len(dedup), '| duplicates removed', len(recs) - len(dedup))

# ---------------- calibrate dates ----------------
implied = [r['obs_date'][0] * 12 + r['obs_date'][1] - 1 + r['age'] for r in recs if r['obs_date']]
scrape_idx = round(statistics.median(implied)); sd = statistics.pstdev(implied)
print('scrape month index ->', scrape_idx // 12, scrape_idx % 12 + 1, '+/-sd', round(sd, 2), 'n', len(implied))
def approx_ym(r):
    if r['obs_date']: return r['obs_date'][0], r['obs_date'][1], 'observed'
    i = scrape_idx - r['age']; return i // 12, i % 12 + 1, 'approx_from_relative_age(+/-1-2mo)'

# ---------------- author identities ----------------
full_ids = collections.defaultdict(collections.Counter)  # ident -> display counter
init_only = set()
for r in dedup:
    for kind, a, b in r['authors']:
        k, disp, sur = ident(kind, a, b)
        (full_ids if kind == 'full' else {}).get(k) if False else None
        if kind == 'full': full_ids[k][disp] += 1
by_sur_ini = collections.defaultdict(set)
for k in full_ids:
    sur, first = k.split('|'); by_sur_ini[(sur, first[:1])].add(k)
merge_log = []
def resolve(kind, a, b):
    k, disp, sur = ident(kind, a, b)
    if kind == 'initials':
        cand = by_sur_ini.get((k.split('|')[0], k.split('|')[1]), set())
        if len(cand) == 1:
            tgt = next(iter(cand)); merge_log.append((disp, tgt)); return tgt, disp, 'merged_from_initials'
        return k, disp, 'initials_only'
    return k, disp, 'full_name'
author_rows = {}
role_counts = collections.defaultdict(lambda: collections.Counter())
display = collections.defaultdict(collections.Counter)
lists = []  # per record: list of (id)
for r in dedup:
    ids = []
    for kind, a, b in r['authors']:
        k, disp, how = resolve(kind, a, b); ids.append((k, how)); display[k][disp] += 1
    r['author_ids'] = ids
    editorial = 'editorial_author_list' in r['aflags']
    r['editorial'] = editorial
    n = len(ids)
    if n == 0 or editorial: r['role_basis'] = 'no_author_list' if n == 0 else 'editorial_excluded'; continue
    if n == 1:
        role_counts[ids[0][0]]['sole_listed'] += 1; r['role_basis'] = 'single_listed_author'
    else:
        role_counts[ids[0][0]]['first'] += 1; role_counts[ids[-1][0]]['last'] += 1
        for k, _ in ids[1:-1]: role_counts[k]['middle'] += 1
        r['role_basis'] = 'list_order_first_last'
def best_display(k):
    cands = display[k]
    full = [d for d in cands if ',' not in d]
    return (max(full, key=lambda d: cands[d]) if full else cands.most_common(1)[0][0])
authors_out = []
for k, rc in role_counts.items():
    total = sum(rc.values()); sur = k.split('|')[0]
    authors_out.append(dict(author_id=k, name=best_display(k), first=rc['first'], last=rc['last'], middle=rc['middle'], sole_listed=rc['sole_listed'], total=total,
        score=3 * rc['last'] + 2 * rc['first'] + rc['middle'] + rc['sole_listed'],
        identity_ambiguity='high' if sur in COMMON_SURN else ('medium' if len(k.split('|')[1]) <= 1 else 'low')))
authors_out.sort(key=lambda a: (-a['score'], -a['total'], a['name']))

# ---------------- topics ----------------
TOP = collections.OrderedDict([
 ('membrane_electrolyzers_fuel_cells', r'anion.exchange|\bAEM|bipolar|membrane|electroly[sz]er|electrolysis|water electrolysis|ionomer|nafion|\bPEM|polymer electrolyte|fuel cell|\bMEA\b|gas.diffusion|flow cell|catalyst.layer'),
 ('oxygen_evolution_water_oxidation', r'oxygen evolution|\bOER\b|water oxidation|oxyhydroxide|NiFe|iridium|(?-i:IrO)|ruthenium oxide|(?-i:RuO)|acidic water|water splitting|seawater|overall water'),
 ('hydrogen_evolution_oxidation', r'hydrogen evolution|\bHER\b|hydrogen oxidation|\bHOR\b|hydrogen production|hydrogen peroxide'),
 ('co2_co_reduction', r'\bCO ?2\b|carbon dioxide|CO reduction|\bCORR\b|formate|ethylene|multicarbon|\bC2\+|ethanol|carbon monoxide|electrocatalytic reduction of'),
 ('oxygen_reduction_pt_catalysts', r'oxygen reduction|\bORR\b|platinum|(?-i:\bPt\b)|(?-i:Pt-)|(?-i:Pt3)|(?-i:\bPd)|single.atom|M-N-C|Fe-N'),
 ('nitrogen_cycle_electrosynthesis', r'ammonia|nitrate|nitrogen reduction|\bNRR\b|\burea\b|nitrite|\bNH3'),
 ('electrode_electrolyte_interface_edl', r'double.layer|\bEDL\b|interfacial water|interfacial|\bcations?\b|solid.liquid|electrode.electrolyte|zero charge|\bPZC\b|water structure|ice.like|quasi.liquid|surface charge|hydrogen.bond|\bpH.dependent|interface|nanoconfine|proton transport|buffer|salt effects|\bions?\b|potential.dependent|adsorb|Helmholtz|Stern'),
 ('operando_spectroscopy_microscopy', r'operando|in situ|in.situ|Raman|\bSERS\b|spectroscop|X.ray|\bXAS\b|\bTEM\b|microscop|\bSECM\b|scanning electrochemical|imaging|sum.frequency|\bSFG\b|infrared|\bATR\b|\bAFM\b|photoemission|\bXPS\b|synchrotron|neutron|\bNMR\b|\bEQCM\b|tomography|reflectance|time.resolved|ultrafast|nanoscale'),
 ('battery_liquid_electrolytes_sei', r'lithium|LiCoO|insertion|energy storage|electrolyte|solvation|\bSEI\b|interphase|lithium.metal|sodium.ion|\banode|Li.ion|lithium.ion|batter|\bzinc|\bZn\b|dendrite|graphite|silicon|redox flow|flow batter|Li metal|potassium|magnesium'),
 ('solid_state_batteries_cathodes', r'solid.state|solid electrolyte|sulfide|argyrodite|garnet|cathode|Li.rich|layered oxide|high.voltage|\bNMC\b|intercalation|\bLLZO|halide electrolyte|fluoride'),
 ('photoelectrochemistry_solar', r'InP|photoelectro|photoanode|photocathode|solar|photovolt|photocatal|photon|BiVO|tandem|light.driven|semiconductor|perovskite solar|illuminat'),
 ('ceramic_ionics_proton_conductors', r'protonic|proton.conduct|ceramic|\bSOFC\b|\bSOEC\b|solid oxide|oxide.ion|mixed ionic|ionic conduct|iontronic|memristor|ion transport|nanofluid|ion.conducting|defect'),
 ('theory_modeling_ml', r'\bDFT\b|density functional|machine learning|molecular dynamics|simulation|first.principles|theor|computational|\bAI\b|autonomous|high.throughput|Sabatier|descriptor|microkinetic|data.driven|neural|\bab initio'),
 ('materials_synthesis_nanostructures', r'synthesis|nanoparticle|MXene|\bMOF\b|\bCOF\b|framework|nanosheet|heterostructure|nanowire|nanostructure|perovskite|spinel|alloy|\bhigh.entropy|oxide|sulfide|phosphide|carbide|2D '),
 ('energy_systems_policy_techno_economics', r'techno.economic|life.cycle|policy|emission|decarboni|green hydrogen|\bgrid\b|market|cost|sustainab|industrial|net.zero|scale.up|economy|renewable'),
 ('electroanalysis_kinetics_transport', r'voltammetr|faradaic|potentiometr|sensing|kinetics|mass transport|bubble|marangoni|convection|diffusion|impedance|chronoamper|rotating disk|ultramicroelectrode|nanoelectrode|current density|reference electrode|electrochemical measurement'),
 ('electrocatalyst_design_active_sites', r'electrocatalyst|active site|catalyst|Fe/N/C|\bspin\b|d.band|scaling relationship|binding energy|selectivity|dopant|vacanc|intermediate|\bOH\*|surface oxygen|reconstruction|dissolution'),
 ('molecular_surface_modification_sams', r'monolayer|\bSAMs?\b|self.assembled|ligand|molecular catalyst|carbene|thiol|organic adlayer|surface modification|functionali[sz]|molecular|organometallic|coordination'),
])
RX = {k: re.compile(v, re.I) for k, v in TOP.items()}
def topics_for(r):
    txt_t = r['title']; txt_a = r['snip'] if not re.match(r'^(Journal of|ACS|Nature|Science|Joule|Publication|Comments|About this|Energy Environ|Chemistry of|Nano Letters|The Journal)', r['snip']) else ''
    scores = {}
    for k, rx in RX.items():
        s = 2 * len(rx.findall(txt_t)) + len(rx.findall(txt_a))
        if s: scores[k] = s
    order = list(TOP)
    ranked = sorted(scores, key=lambda k: (-scores[k], order.index(k)))
    return ranked, scores
for r in dedup:
    ranked, sc = topics_for(r)
    r['topic_primary'] = ranked[0] if ranked else ('insufficient_text' if not r['title_present'] and not ranked else 'other_unclassified')
    r['topic_secondary'] = ';'.join(ranked[1:3])
    basis = 'title' if r['title_present'] else ('abstract_snippet' if r['snip'] else 'none')
    r['topic_basis'] = basis
    r['topic_conf'] = ('medium' if sc.get(ranked[0], 0) >= 4 else 'low') if ranked else 'none'
tcount = collections.Counter(r['topic_primary'] for r in dedup)

# ---------------- data-driven clusters (cross-check) ----------------
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.cluster import KMeans
tdocs = [(i, r['title']) for i, r in enumerate(dedup) if r['title_present']]
vec = TfidfVectorizer(stop_words='english', ngram_range=(1, 2), min_df=3, sublinear_tf=True)
X = vec.fit_transform([t for _, t in tdocs])
KM = KMeans(n_clusters=14, n_init=10, random_state=0).fit(X)
terms = vec.get_feature_names_out()
cl_rows = []
for c in range(14):
    top = KM.cluster_centers_[c].argsort()[::-1][:8]
    members = [tdocs[j][0] for j in range(len(tdocs)) if KM.labels_[j] == c]
    rule = collections.Counter(dedup[m]['topic_primary'] for m in members).most_common(2)
    cl_rows.append(dict(cluster_id=c, n_publications=len(members), top_terms=';'.join(terms[t] for t in top), dominant_rule_topics=';'.join(f'{a}:{b}' for a, b in rule), basis='inferred(unsupervised TF-IDF+KMeans on truncated titles)'))
for j, (i, _) in enumerate(tdocs): dedup[i]['km'] = int(KM.labels_[j])
# ---------------- journals ranking ----------------
jc = collections.Counter(r['journal'] for r in dedup if r['journal'])
resolved = sum(jc.values())
jabbr = {r['journal']: r['journal_abbr'] for r in dedup if r['journal']}
jpub = {r['journal']: r['publisher'] for r in dedup if r['journal']}
journals_out = []; cum = 0
for rank, (j, n) in enumerate(jc.most_common(), 1):
    cum += n; share = cum / resolved
    tier = 1 if (cum - n) / resolved < 0.5 else (2 if (cum - n) / resolved < 0.8 else 3)
    journals_out.append(dict(rank=rank, journal=j, abbreviation=jabbr[j], publisher=jpub[j], n_publications=n, share_of_resolved=round(n / resolved, 4), cumulative_share=round(share, 4), watch_tier=tier, basis='observed'))
publisher_counts = collections.Counter(r['publisher'] for r in dedup)

# ---------------- groups (last-author led) ----------------
group_rows = []
last_by_rec = {}
for r in dedup:
    if r.get('role_basis') == 'list_order_first_last':
        last_by_rec[r['card_id']] = r['author_ids'][-1][0]
lastc = collections.Counter(last_by_rec.values())
coauth = collections.defaultdict(collections.Counter)
for r in dedup:
    if r['card_id'] in last_by_rec:
        L = last_by_rec[r['card_id']]
        for k, _ in r['author_ids'][:-1]: coauth[L][k] += 1
for L, n in lastc.most_common():
    if n < 2: break
    rows_t = collections.Counter(r['topic_primary'] for r in dedup if last_by_rec.get(r['card_id']) == L)
    group_rows.append(dict(group_lead=best_display(L), lead_id=L, n_last_author_pubs=n, top_topics=';'.join(f"{t}:{c}" for t, c in rows_t.most_common(2)),
        recurring_coauthors=';'.join(f"{best_display(k)}:{c}" for k, c in coauth[L].most_common(5) if c >= 2), institution='', institution_basis='not_in_source', basis='inferred(last-author-led group)'))

# ---------------- keywords ----------------
STOP = set('the of and in for to with a an on by via from at as is are using use toward towards into its their over under through between during across new high low based during effect effects role study studies review insights insight enables enable enabling driven induced single multi after before beyond versus vs et al about this that these those can cannot not lead leads highly more most efficient efficiency stable stability performance properties property design designing enhanced enhancing improved improving understanding unlocking'.split())
def toks(t): return [w for w in re.findall(r"[a-z][a-z0-9\+\-]{2,}", strip_acc(t.lower())) if w not in STOP]
uni = collections.Counter(); bi = collections.Counter()
for r in dedup:
    if not r['title']: continue
    w = toks(r['title']); uni.update(set(w)); bi.update(set(zip(w, w[1:])))
kw = []
for w, n in uni.most_common(80):
    if n >= 6: kw.append(dict(keyword=w, kind='unigram', n_titles=n, basis='observed', source='title_ngram_frequency'))
for (a, b), n in bi.most_common(60):
    if n >= 4: kw.append(dict(keyword=f'{a} {b}', kind='bigram', n_titles=n, basis='observed', source='title_ngram_frequency'))
INFER = {  # analyst-added expansions: NOT observed as frequent terms; basis=inferred
 'membrane_electrolyzers_fuel_cells': ['anion exchange membrane electrolyzer', 'ionomer', 'catalyst-coated membrane', 'bipolar membrane'],
 'electrode_electrolyte_interface_edl': ['electrochemical double layer', 'interfacial water structure', 'cation effects electrocatalysis', 'potential of zero charge'],
 'operando_spectroscopy_microscopy': ['operando spectroscopy', 'surface-enhanced Raman electrochemistry', 'sum-frequency generation interface'],
 'molecular_surface_modification_sams': ['self-assembled monolayer electrode', 'N-heterocyclic carbene monolayer', 'molecular surface modification of electrodes'],
}
for t, terms in INFER.items():
    for term in terms:
        n = sum(1 for r in dedup if r['title'] and re.search(re.escape(term.split()[0]), r['title'], re.I) and all(re.search(re.escape(p), r['title'], re.I) for p in term.split()[:2]))
        kw.append(dict(keyword=term, kind='phrase', n_titles=n, basis='inferred', source=f'analyst_expansion_of:{t}'))
# topic-regex term hits (observed)
topic_terms = []
for t, rx in RX.items():
    for term in [x for x in TOP[t].split('|')]:
        pass
# ---------------- time distribution ----------------
yc = collections.Counter(approx_ym(r)[0] for r in dedup)

# ---------------- write outputs ----------------
import os; os.makedirs('out', exist_ok=True)
def wcsv(name, rows, fields):
    with open('out/' + name, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader()
        for r in rows: w.writerow({k: r.get(k, '') for k in fields})
pub_rows = []
for r in dedup:
    ids = r.get('author_ids', []); y, m, yb = approx_ym(r)
    first = best_display(ids[0][0]) if ids and r.get('role_basis') == 'list_order_first_last' else ''
    last = best_display(ids[-1][0]) if ids and r.get('role_basis') == 'list_order_first_last' else ''
    sole = best_display(ids[0][0]) if ids and r.get('role_basis') == 'single_listed_author' else ''
    pub_rows.append(dict(record_id=f"B{r['card_id']:04d}", title=r['title'], title_truncated_in_source=r['title_truncated'], first_author=first, last_author=last,
        sole_listed_author=sole, n_listed_authors=len(ids), author_role_basis=r.get('role_basis', ''), corresponding_author='', corresponding_author_basis='not_in_source',
        journal=r['journal'] or '', journal_basis=r['journal_basis'], publisher_hint=r['publisher'], publisher_basis=r['publisher_basis'],
        doi=r['doi'] or '', doi_status=r['doi_status'], doi_url=('https://doi.org/' + r['doi']) if r['doi'] else '',
        approx_year=y, approx_month=m, date_basis=yb, age_months_at_scrape=r['age'], duplicate_count=r['dup_count'],
        topic_primary=r['topic_primary'], topic_secondary=r['topic_secondary'], topic_basis=r['topic_basis'], topic_confidence=r['topic_conf'], data_driven_cluster=r.get('km', ''), editorial=r['editorial']))
wcsv('publications.csv', pub_rows, list(pub_rows[0]))
wcsv('journals.csv', journals_out, list(journals_out[0]))
wcsv('authors.csv', authors_out, list(authors_out[0]))
wcsv('groups.csv', group_rows, list(group_rows[0]))
tr = [dict(topic=t, n_publications=n, share=round(n / len(dedup), 4), basis='inferred(rule-based keyword taxonomy)') for t, n in tcount.most_common()]
wcsv('topics.csv', tr, list(tr[0]))
wcsv('keywords.csv', kw, list(kw[0]))
wcsv('clusters_data_driven.csv', cl_rows, list(cl_rows[0]))
json.dump(dict(scrape_idx=scrape_idx, sd=sd, n_cal=len(implied), raw=len(recs), uniq=len(dedup), resolved=resolved, jc=jc.most_common(30),
    publishers=publisher_counts.most_common(), topics=tcount.most_common(), years=sorted(yc.items()),
    title_present=sum(1 for r in dedup if r['title_present']), title_trunc=sum(1 for r in dedup if r['title_truncated']),
    doi_complete=sum(1 for r in dedup if r['doi_status'] == 'complete'), doi_trunc=sum(1 for r in dedup if r['doi_status'] == 'truncated_in_source'),
    no_authors=sum(1 for r in dedup if not r['authors']), editorial=sum(1 for r in dedup if r['editorial']),
    role=collections.Counter(r.get('role_basis') for r in dedup), merges=len(merge_log)), open('out/_stats.json', 'w'), default=str, indent=1)
print(json.dumps(json.load(open('out/_stats.json')), indent=1)[:3500])
print('\nTOP AUTHORS'); [print(a) for a in authors_out[:15]]
print('\nGROUPS'); [print(g['group_lead'], g['n_last_author_pubs'], g['top_topics']) for g in group_rows[:12]]
