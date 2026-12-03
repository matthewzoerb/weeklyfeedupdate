# Weekly research feed

Every Monday a GitHub Action searches OpenAlex for papers from the past 7 days matching the interests in `config.json`, scores them (see below) (optionally has Claude pick and annotate them if an `ANTHROPIC_API_KEY` secret is set; otherwise shows an abstract excerpt), saves the briefing to `briefings/YYYY-MM-DD.md`, and opens a GitHub Issue (which emails you).

Each entry: title, first and last author, journal/date, hyperlinked DOI, and a short "why it matters" note.

## Setup
1. (Optional) Add repo secret `ANTHROPIC_API_KEY` for AI-written 'why it matters' notes.
2. Settings > Actions > General > Workflow permissions: allow read and write.
3. Actions tab > "Weekly research briefing" > Run workflow to test.
4. Edit `config.json` to tune interests, window, and number of papers.

## Literature preference profile
`literature_profile/` holds the profile built from the lab's curated Feedly feed (see `literature_profile/README_profile.md`): journal, author and keyword watchlists (`watchlists.json`) and `publications.csv`. Only 13% of records have a DOI in the source. DOI enrichment is paused: `scripts/enrich_dois.py` is kept for later but has no workflow, and it is not needed by the weekly feed. To resume, restore `.github/workflows/enrich-dois.yml` from git history (commit 4b2e0a8). Scripts: `scripts/parse_cards.py`, `analyze.py`, `finalize.py`, `enrich_dois.py`.

## How papers are scored (no API key needed)
`feed.py` scores each candidate from `literature_profile/data/watchlists.json` and `config.json`:
journal tier (+1 to +2), watched author in first/last position (+1 to +3), your own `my_keywords` (+3 each, cap 6), lab keywords (+1 each, generic ones +0.3, cap 4), and `exclude_terms` (-6 each). Papers need `min_score` (default 3). Journal-only by default (drops Zenodo/repositories). Each entry prints its score and reasons. Tier 1-2 watchlist authors are resolved to OpenAlex IDs on the first run (cached in `literature_profile/data/author_ids.json`; ambiguous names stay blank). Edit `config.json` to tune everything.

## Following authors
`watched_authors` in `config.json` follows authors by OpenAlex ID (`"Label": "A50..."`). For someone with no OpenAlex profile yet (e.g. a student before their first paper), add them to `watched_author_names` instead (`"Label": "Full Name"`); the feed then matches the name as printed on the paper. Both show up under "Papers from authors you follow", preprints included. Once the person has an OpenAlex ID you can move them to `watched_authors`.

## Email delivery
Add these repo secrets (Settings > Secrets and variables > Actions) and each briefing is emailed after it is generated: `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, optionally `SMTP_PORT` (default 587), `EMAIL_TO` (default Matthew.zoerb@berkeley.edu), `EMAIL_FROM`. For Gmail use `smtp.gmail.com`, your address, and an app password. Without them the workflow opens a GitHub issue instead (GitHub emails that to your account).
