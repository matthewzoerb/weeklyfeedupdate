# Weekly research feed

Every Monday a GitHub Action searches OpenAlex for papers from the past 7 days matching the interests in `config.json`, has Claude pick and annotate the most relevant ones, saves the briefing to `briefings/YYYY-MM-DD.md`, and opens a GitHub Issue (which emails you).

Each entry: title, first and last author, journal/date, hyperlinked DOI, and a short "why it matters" note.

## Setup
1. Add repo secret `ANTHROPIC_API_KEY` (Settings > Secrets and variables > Actions).
2. Settings > Actions > General > Workflow permissions: allow read and write.
3. Actions tab > "Weekly research briefing" > Run workflow to test.
4. Edit `config.json` to tune interests, window, and number of papers.
