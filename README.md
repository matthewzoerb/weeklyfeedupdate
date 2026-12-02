# Weekly research feed

Every Monday a GitHub Action searches OpenAlex for papers from the past 7 days matching the interests in `config.json`, scores them (see below) (optionally has Claude pick and annotate them if an `ANTHROPIC_API_KEY` secret is set; otherwise shows an abstract excerpt), saves the briefing to `briefings/YYYY-MM-DD.md`, and opens a GitHub Issue (which emails you).

Each entry: title, first and last author, journal/date, hyperlinked DOI, and a short "why it matters" note.

## Setup
1. (Optional) Add repo secret `ANTHROPIC_API_KEY` for AI-written 'why it matters' notes.
2. Settings > Actions > General > Workflow permissions: allow read and write.
3. Actions tab > "Weekly research briefing" > Run workflow to test.
4. Edit `config.json` to tune interests, window, and number of papers.

## Literature preference profile
`literature_profile/` holds the profile built from the lab's curated Feedly feed (see `literature_profile/README_profile.md`): journal, author and keyword watchlists (`watchlists.json`) and `publications.csv`. Only 13% of records have a DOI in the source, so run **Actions > Enrich DOIs from OpenAlex** to fill them in. Matches require title-prefix similarity plus author agreement; uncertain ones stay blank (`doi_status` = `ambiguous` / `not_found`) and weak ones are labeled `openalex_matched_low_confidence`. Scripts: `scripts/parse_cards.py`, `analyze.py`, `finalize.py`, `enrich_dois.py`.

## How papers are scored (no API key needed)
`feed.py` scores each candidate from `literature_profile/data/watchlists.json` and `config.json`:
journal tier (+1 to +2), watched author in first/last position (+1 to +3), your own `my_keywords` (+3 each, cap 6), lab keywords (+1 each, generic ones +0.3, cap 4), and `exclude_terms` (-6 each). Papers need `min_score` (default 3). Journal-only by default (drops Zenodo/repositories). Each entry prints its score and reasons. Tier 1-2 watchlist authors are resolved to OpenAlex IDs on the first run (cached in `literature_profile/data/author_ids.json`; ambiguous names stay blank). Edit `config.json` to tune everything.
