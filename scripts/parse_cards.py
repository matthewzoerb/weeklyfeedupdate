import re, json, sys, collections
SRC = sys.argv[1]
lines = [l.rstrip() for l in open(SRC, encoding='utf-8')]
AGE = re.compile(r'/\s*(\d+)mo')
DATE = re.compile(r'^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{1,2}, \d{4}$')
cards = []
i = 0
n = len(lines)
by_idx = [k for k, l in enumerate(lines) if l.startswith('by ') ]
# keep only by-lines whose author block closes with "/ Nmo" within 8 lines
valid = []
LONE = re.compile(r'^(?:/\s*)?(\d+)mo(?:\s*•\s*Read later)?$')
k = 0
while k < n:
    l = lines[k]
    if l.startswith('by '):
        for j in range(k, min(k + 25, n)):
            if AGE.search(' '.join(lines[k:j + 1])):
                valid.append((k, j, False)); k = j; break
    elif LONE.match(l.strip()):
        valid.append((k, k, True))
    k += 1
for idx, (k, j, noauth) in enumerate(valid):
    auth_txt = ' '.join(lines[k:j + 1])
    if noauth:
        authors_raw, age = '', int(LONE.match(lines[k].strip()).group(1))
    else:
        m = re.match(r'by (.*?)\s*/\s*(\d+)mo', auth_txt)
        authors_raw, age = m.group(1).strip(), int(m.group(2))
    nxt = valid[idx + 1][0] if idx + 1 < len(valid) else n
    body = lines[j + 1:nxt]
    # abstract
    abs_lines, rest, in_abs, done = [], [], False, False
    for l in body:
        if not in_abs and l.startswith('Abstract (if available)'):
            in_abs = True; abs_lines.append(l.split(':', 1)[1].strip() if ':' in l else ''); 
            if l.rstrip().endswith('…'): in_abs, done = False, True
            continue
        if in_abs and not done:
            abs_lines.append(l.strip())
            if l.rstrip().endswith('…') or len(' '.join(abs_lines)) > 140:
                in_abs, done = False, True
            continue
        rest.append(l)
    dates = [l.strip() for l in rest if DATE.match(l.strip())]
    blocks = [l.strip() for l in rest if l.strip() and not DATE.match(l.strip()) and l.strip() not in ('teste •', 'Today') and not l.startswith('teste')]
    read_later = 'Read later' in auth_txt
    cards.append(dict(card_id=idx, authors_raw=authors_raw, age_months=age, abstract_snip=re.sub(r'\s+', ' ', ' '.join(abs_lines)).strip(),
                      trailing_text=re.sub(r'\s+', ' ', ' '.join(blocks)).strip(), dates_seen=dates, read_later=read_later))
json.dump(cards, open('cards_raw.json', 'w'), ensure_ascii=False, indent=1)
print(len(cards), 'cards;', sum(1 for c in cards if c['authors_raw'].lower() == 'unknown'), 'unknown-author;',
      sum(1 for c in cards if c['abstract_snip']), 'with abstract;', sum(1 for c in cards if c['trailing_text']), 'with trailing text')
for c in cards[300:306]: print(json.dumps(c, ensure_ascii=False)[:420])
