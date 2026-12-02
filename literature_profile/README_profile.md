# Boettcher Lab curated-literature preference profile

Source: Feedly card view "Boettcher Lab / Interesting Recent Articles" (text extraction). 1,220 cards -> 1,210 unique publications (10 duplicates removed by title key / full DOI). Approx. coverage 2021 to Nov 2026 (scrape ~Nov 2026).

## What the source does and does not contain
- Available: card author line (full list for ACS/Wiley-style cards, one name for Springer-style cards), relative age, ~100-char abstract snippet, usually-truncated title.
- Journal is named in the snippet for 562 of 1,210 records (46%); complete DOI for 155 (13%); title text for 998 (82%), 74% of those truncated.
- NOT available: institutions/affiliations, corresponding authors, full abstracts, ratings, who curated an item. Those columns are present but empty, with basis = not_in_source. Nothing was filled from outside knowledge.
- Titles lose some spaces ("ofthe") from PDF extraction; matching keys ignore spaces/case.

## Files
- publications.csv: one row per unique publication (first/last/sole author, journal, DOI link where complete, approx date, topic, data-driven cluster). Every inferred field has a *_basis/_confidence column.
- journals.csv, watchlist_journals.csv: journal ranking and tiers (observed counts; tier cut-offs = cumulative share 50% / 80%, analyst-defined).
- authors.csv (all 4,311 identities), watchlist_authors.csv (top 97 + 3 user-followed). Score = 3*last + 2*first + 1*middle/sole. identity_ambiguity flags common surnames.
- groups.csv: recurring last authors (>=2 papers) with recurring co-authors. Institution empty.
- topics.csv, clusters_data_driven.csv: rule-based taxonomy and an independent TF-IDF/KMeans cross-check.
- keywords_watchlist.csv: observed terms (title hit counts; some are stems, use substring matching) plus labeled inferred expansions (weight 0.1).
- literature_profile.json (everything + confidence + biases), watchlists.json (compact, for the recommender).
- parse_cards.py, analyze.py, finalize.py: reproducible pipeline.

## Observed vs inferred
Observed: counts of journals (where named in the snippet), author appearances and list positions, title/abstract terms, relative ages.
Inferred: publisher hints for unresolved journals, topic labels, groups (last-author-led), tiers/weights, approximate dates, merged initial-only author names (28 merges), and all `basis=inferred` keywords.

## Confidence
Journals: medium (observed but 54% unresolved, biased toward ACS/Nature feeds). Authors: medium for multi-author lists, low for single-name cards and common surnames. Topics: low-medium (truncated titles; 180 records have no usable text). Groups: low-medium. Keywords: medium. Institutions: none.

## Sampling biases
See `sampling_biases` in literature_profile.json. Key ones: publisher-format bias in journal resolution; first/last roles unavailable for ~29% of records; 22% have no author field; feed is an automated alert stream (not a read/rating signal); prominent-PI effect; common-surname ambiguity; time clustering from ingestion bursts.
