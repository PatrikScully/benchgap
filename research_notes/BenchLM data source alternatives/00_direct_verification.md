# Direct verification, 2027-01-01 (takes precedence over the other notes where they conflict)
User constraint: free of charge, site must keep updating automatically.

## Epoch AI  https://epoch.ai/data/benchmark_data.zip
- HTTP 200, no key, 2.5 MB; files stamped 2027-01-01; page says "Updated Jan. 1, 2027". 90+ CSVs, 1,375 model-metadata rows. About 9,700 result rows once index/metadata files are excluded (13,435 rows including them).
- README: "free to use, distribute, and reproduce provided the source and authors are credited under the Creative Commons Attribution license". Site FAQ: data from external projects "retains its original licensing". `*_external.csv` = external; the rest = Epoch's own runs.
- Value-level match with the site's current scores (same model, same score within 0.6 pp), OWN RUNS (clean CC BY): matched / models in common / site's current scores
  Chess Puzzles 86/87/97; Mystery Game Puzzles 78/79/87; FrontierMath v2 T1-3 74/77/81; FrontierMath v2 T4 61/64/68; Furniture Assembly 45/46/52; MirrorCode 41/41/47; EBR-bench 35/35/40; SpireClimb 18/19/20. Sum 438/448/492 (5.5% of 8,935). So BenchLM evidently carried these same results.
  Also own runs of GPQA Diamond (364 rows) but a different measurement: only 14 of 29 common models agree with the site's "GPQA Diamond".
- EXTERNAL files that match (origin's licence applies): ARC-AGI-1 38/38/44; ARC-AGI-2 39/40/49; FrontierSWE v2 25/25/30; PostTrainBench 22/22/26; cursorBench41 16/16/23; FrontierCode 1.1 14/15/17; OSWorld 2.0 8/9/24.
- EXTERNAL files originating from Artificial Analysis (do NOT republish without AA consent): critpt 95/102/201, scicode 67/73/109, aa_omniscience 50/58/188.
- Matching used simple name normalisation: 224 of the site's 635 measured models matched; better name mapping would raise this. Epoch model versions carry effort suffixes (_max, _high).

## Vals AI
- JSON-LD on results pages for LiveCodeBench, Terminal-Bench 4.0 and Terminal-Bench 4.1 says @type Dataset, license https://creativecommons.org/licenses/by/4.0/, isAccessibleForFree true. Confirmed directly.
- LiveCodeBench archived ("we no longer run this benchmark on new model releases"), TB 4.0 archived 2026-12-09; TB 4.1 ACTIVE, dateModified 2026-12-31. Many active boards updated late December 2026.
- robots.txt allows all pages except a few /api/ paths. /terms and /terms-of-service return 404. No API found; data would be read from public pages, so fragile.

## Artificial Analysis
- Terms of Use PDF read: use is "for your own personal, noncommercial use"; "you shall not license, sell, rent, lease, transfer, assign, distribute, host ... any content displayed on the Site"; no derivative works; no access "in order to build a similar or competitive website, product"; no scraping.
- Separate data-platform terms are hosted on artificialanalysiscdn.com (not opened). Conclusion stands: needs written consent.

## Every Eval Ever (HF evaleval/EEE_datastore)
- MIT collection licence, not gated, lastModified 2027-01-01 11:07 UTC. README: "Individual records describe results produced elsewhere and remain subject to the terms of their original sources".
- File listing seen was cut off alphabetically (about 10,400 files, ends near "arena"), and 6,619 of those are artificial-analysis-llms. Full coverage NOT measured.

## BenchLM
- 410 Gone; message "This public export has been retired". CC BY-NC ended prospectively on 2026-12-31; earlier copies keep the grant. Live site data retrieved 2026-12-31, generated 05:27 UTC.

## models.dev and Hugging Face, measured directly
- models.dev: cloned 2027-01-01 (MIT licence; last commit same day). 1,817 entries, 304 models, 166 of them on the site. For 75 name-matched benchmarks: 504 model/benchmark pairs in common with the site, 441 with the same value. Largest: DeepSWE 48/69, Terminal-Bench 4.1 48/60, SWE-bench Pro 41/84, TB 2.1 36/89, GPQA Diamond 32/89, SWE-bench Verified 21/117 (pairs in common / site's current). Has GPT-6.3 Astra, Gemini 4 Carbon and Claude Fable 5.2; no scores for Claude Opus 5.6 or Sonnet 5.6 yet. Exclude the 77 artificialanalysis.ai-sourced entries. Code MIT licence; says nothing separate about data.
- Hugging Face /api/datasets/{id}/leaderboard works with no key. In common with site / site's current: GPQA Diamond 23/89, HLE 28/77, MMLU-Pro 16/73, SWE-bench Verified 30/117. Self-reported and unverified: the top GPQA row claims a score of 100 with verified=false. No licence found.
- UNION of model/benchmark pairs these free sources hold today vs the site's 8,935 measured scores (simple name matching, a lower bound; does not count additional models or new benchmarks they would add, nor Vals):
  epoch own 448 epoch ext 165 models.dev 487 hf 154
  own+md 935 +ext 1088 +hf 1211 of 8935 models 167 benchmarks 75
