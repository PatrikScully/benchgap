# Open multi-benchmark datasets that could replace BenchLM.ai (checked 2027-01-01)

Ranking rule (user constraint): free of charge, redistributable, and fetchable by an unattended daily job. Paid sources get a brief mention only.

**How things were verified.** [V] = I read the file or counted the data myself (GitHub clone or raw file). [S] = search-result summary of the page only, because the host is blocked here. Blocked by this session's network policy: epoch.ai, huggingface.co, llm-stats.com, models.dev, openrouter.ai, arena/lmarena, crfm.stanford.edu, scale.com, kaggle.com, artificialanalysis.ai. I did not use mirror sites of blocked hosts. **The live Epoch zip and all Hugging Face data were therefore not downloaded.**

## Which sources rank best under "free, redistributable, automatic"?

### Takeaway
Epoch AI's zip plus models.dev is the cleanest base. Every Eval Ever (EEE) is the largest, but has to be filtered by original source. No open source replaces the full 270-benchmark set.

### Cited Findings

| Rank | Source | Machine-readable access | Key? | Data licence | Size | Freshness | Overlap with current list |
|---|---|---|---|---|---|---|---|
| 1 | Epoch AI Benchmarking Hub | `https://epoch.ai/data/benchmark_data.zip` | No | CC BY 4.0 for Epoch's own data; external rows keep their original licence | Index subset: 292 models, 59 benchmarks, 3,301 scores [V]. Full zip not counted | Subset retrieved 2026-12-24 has models dated 2026-12-21 [V] | 25 labels |
| 2 | models.dev | GitHub repo TOML; `https://models.dev/models.json` | No | MIT (repo) | 305 models with scores, 226 benchmark names, 1,817 scores, all with a source URL [V] | Commits on 2027-01-01 [V] | ~52 labels |
| 3 | Every Eval Ever datastore | HF dataset `evaleval/EEE_datastore` | No key to read, as far as known [S] | MIT for the collection; records stay under original terms [S] | ~22,000 models, ~2,200 benchmarks [S] | Daily ingestion job [V]; live output not seen | Not counted; potentially the widest |
| 4 | HF official benchmark leaderboards | `GET /api/datasets/{id}/leaderboard` | Token for gated sets | None found | 66-68 boards [S] | Live, self-reported | Not counted |
| 5 | LiveBench | Results behind livebench.ai | No | CC BY 4.0, explicitly covers APIs [V] | Old site repo: 28 models x 23 tasks [V] | Code repo active 2026-12-17; old table 2026-06-25 [V] | 0 |
| 6 | Arena (LMArena) | HF dataset `lmarena-ai/leaderboard-dataset` | No | CC BY 4.0 [S, and V in a consumer's README] | ~10 arenas [S] | Frequent | 0 (preference ratings) |
| 7 | OpenRouter benchmarks | `GET https://openrouter.ai/api/v1/benchmarks` | Free account key | CC BY 4.0 for Data API [V]; upstream conflict, see below | Few benchmarks | `meta.as_of` in response | Few |

Not usable or not recommended:

| Source | Why |
|---|---|
| dgrieser/ai-bench `llm.json` | Best technical match, but **no licence file**, so no reuse right |
| llm-stats.com | API docs bar redistribution without a Commercial contract [S] |
| Old llm-stats GitHub repo | CC BY 4.0 but deprecated, last commit 2025-10-24 [V] |
| Artificial Analysis | Free tier is internal use only; redistribution is a commercial licence [S] |
| Stanford HELM | Maintenance mode since 2026-06-01 [V] |
| OpenCompass | No open data feed or data licence found |
| Scale/SEAL | No data licence or download found |
| ALL-Bench | 42 LLMs, static since 2026-03-08 [V] |
| AI-Stats (gmh5225 copy) | CC BY-NC, last commit 2025-07-10 [V] |

Sources: [Epoch fetcher in ai-bench](https://github.com/dgrieser/ai-bench/blob/main/fetch_epoch.py), [republished Epoch index files](https://github.com/datasets/ai-benchmark-difficulty), [models.dev repo](https://github.com/sst/models.dev), [EEE repo](https://github.com/evaleval/every_eval_ever), [HF leaderboard guide](https://github.com/huggingface/hub-docs/blob/main/docs/hub/leaderboard-data-guide.md), [LiveBench README](https://github.com/LiveBench/LiveBench), [OpenRouter Data API doc](https://github.com/OpenRouterTeam/docs/blob/main/cookbook/administration/data-api.mdx)

### Inferences
- A GitHub Actions job could fetch ranks 1-3 without keys. This session's network would need the hosts allowed first.

### Gaps
- Overlap figures are my manual name matches, counted by label. They are not matched model-by-model.

## Epoch AI Benchmarking Hub

### Takeaway
Best single source: one unauthenticated zip, a clear CC BY 4.0 grant on Epoch's own data, and very recent frontier models. Rows from `*_external.csv` need a per-source licence check.

### Cited Findings
- The zip holds one CSV per benchmark, one row per model configuration, plus `model_metadata.csv`; `*_external.csv` files mirror other boards. — [ai-bench fetch_epoch.py](https://github.com/dgrieser/ai-bench/blob/main/fetch_epoch.py)
- `benchmark_metadata.csv` names each benchmark's file, headline score column and scale. — [EEE Epoch adapter](https://github.com/evaleval/every_eval_ever/tree/main/every_eval_ever/adapters/epoch_ai)
- Licence wording, quoted by a republisher that read it on 2026-12-24: "Epoch AI's data is free to use, distribute, and reproduce provided the source and authors are credited under the Creative Commons Attribution license." — [PROVENANCE.md](https://github.com/datasets/ai-benchmark-difficulty/blob/main/archive/PROVENANCE.md)
- External rows: data "sourced from external projects ... retains its original licensing". EEE tags only Epoch-run records CC-BY-4.0. — [EEE Epoch adapter README](https://github.com/evaleval/every_eval_ever/blob/main/every_eval_ever/adapters/epoch_ai/README.md); page itself: [Epoch, Use this data](https://epoch.ai/benchmarks/use-this-data) [S]
- Attribution string in use: "Epoch AI, 'Capabilities & Benchmarking'. Published online at epoch.ai. Retrieved from 'https://epoch.ai/benchmarks' [online resource]." — [ai-bench fetch_epoch.py](https://github.com/dgrieser/ai-bench/blob/main/fetch_epoch.py)
- Counted in `processed_data_for_eci.csv` (retrieved 2026-12-24, republished on GitHub): 3,301 scores, 292 models, 638 model versions, 59 benchmarks; 1,663 scores belong to 114 models dated 2026. Includes Claude Opus 5.6, GPT-6.3 Astra, Gemini Helium, Kimi/GLM/Qwen4-class models. — [file](https://github.com/datasets/ai-benchmark-difficulty/blob/main/archive/processed_data_for_eci.csv)
- Scores in that file are normalised to one 0-100% scale, so use the zip for published values. — [dataset README](https://github.com/datasets/ai-benchmark-difficulty)
- The zip is larger than that subset. It also holds HLE, DeepSWE, SciCode, ALE-Bench and Vending-Bench 2 (external mirrors), and SWE-bench Verified (Epoch runs; 35 rows in the 2026-11-28 zip). — [ai-bench fetcher](https://github.com/dgrieser/ai-bench/blob/main/fetch_epoch.py), [EEE adapter README](https://github.com/evaleval/every_eval_ever/blob/main/every_eval_ever/adapters/epoch_ai/README.md)
- Two independent projects fetch this zip automatically, EEE on a daily schedule. — [EEE catalogue](https://github.com/evaleval/every_eval_ever/blob/main/every_eval_ever/adapters/catalog.py), [ai-bench](https://github.com/dgrieser/ai-bench)
- The PyPI client `epochai` is not a shortcut: it needs a personal copy of an Airtable base and an Airtable key. — [PyPI epochai](https://pypi.org/project/epochai/)

Overlapping labels (25; row counts from the index subset where present): GPQA Diamond (207), Chess Puzzles (114), FrontierMath v2 Tiers 1-3 (112), Mystery Game Puzzles (105), ARC-AGI-1 (102), ARC-AGI-2 (101), MMLU (97), FrontierMath v2 Tier 4 (93), APEX-Agents (69), Furniture Assembly (58), MirrorCode (51), EBR-bench (43), FrontierCode 1.1 (42), BBH (41), Terminal-Bench 2.0 (33), FrontierSWE v2 (27), PostTrainBench (25), MazeBench (25), SpireClimb (20), OSWorld 2.0 (9), OSWorld-Verified (8), ExploitBench is also present but its variant is unclear so it is not counted. Zip only: HLE, SWE-bench Verified, DeepSWE, SciCode.

Extra benchmarks not in the current list include OTIS Mock AIME (202), DTBench (161), LMCA (133), WeirdML (117), SimpleQA Verified (113), SimpleBench (104), CritPt v2 (64), METR Time Horizons (33).

### Inferences
- These 25 labels hold 1,259 of the 8,935 current scores (14%). That is a ceiling for refreshable existing cells, not a match count.
- Chess Puzzles, Mystery Game Puzzles, Furniture Assembly, MirrorCode, EBR-bench and SpireClimb carry no external source in the subset, so BenchLM may have taken them from Epoch. A blank source does not prove an Epoch run: ARC-AGI-2 is blank there but is an external mirror.

### Gaps
- Update frequency of the zip is not confirmed. Secondary pages gave 2 and 8 October 2026 as update dates [S], while the index files contain 21 December models [V].
- Total models and rows in the live zip: not counted (host blocked).
- A third-party issue reports SWE-bench data as CC BY-NC 4.0 ([issue](https://github.com/umutcanapaydin/Model_Ranking/issues/124)) [S]. METR was dropped by the same project because its "page reserves all rights" ([README](https://github.com/umutcanapaydin/Model_Ranking)) [V].

## models.dev

### Takeaway
An easily missed source: besides prices, the repo now stores benchmark scores with a source URL on each. It adds the agentic and coding benchmarks Epoch lacks, but coverage per model is patchy.

### Cited Findings
- Entry format: `[[benchmarks]]` with name, score, metric, source, and optionally version, variant, harness, dataset, date. — [README](https://github.com/sst/models.dev/blob/dev/README.md)
- Counted: 1,212 model files, 305 with scores, 1,817 entries, 226 distinct names; all 1,817 have a source; 772 have no date. — [repo](https://github.com/sst/models.dev)
- Main origins: huggingface.co 572, epoch.ai 160, openai.com 138, labs.scale.com 119, anthropic.com 106, tbench.ai 90, artificialanalysis.ai 77, openrouter.ai 75. — [repo](https://github.com/sst/models.dev)
- Licence is MIT, a repo-wide file with no separate data statement. — [LICENSE](https://github.com/sst/models.dev/blob/dev/LICENSE)
- Very active: 30 commits within about six hours on 2027-01-01, mostly automatic price/catalogue syncs. — [commits](https://github.com/sst/models.dev/commits)
- New-model lag is uneven: Kimi K3.2 Flash (2026-12-22) has 28 scores, Muse Glimmer 1.5 has 14; Claude Opus 5.6 and Sonnet 5.6 (2026-12-21) have none yet. — [models folder](https://github.com/sst/models.dev/tree/dev/models)

Largest overlaps (models): GPQA Diamond 205, Terminal-Bench 112 (by version entries: 2.1 93, 4.1 65, 4.0 59, 3.0 12, 2.0 10), DeepSWE 92, HLE 90, SWE-bench Pro 83, SWE-bench Verified 44, BrowseComp 39, SciCode 33, AutomationBench 32, OSWorld-Verified 21, Agents' Last Exam 20, SWE-Atlas QnA 19, MCP Atlas 17, NL2Repo 17, SWE Multilingual 16, CharXiv 13, JobBench 13. Smaller: FrontierCode, Toolathlon, ProgramBench, ZeroBench, IFBench, CyberGym, ExploitGym, OmniDocBench, BabyVision, AIME 2026, and others.

### Inferences
- About 52 labels overlap; they hold 1,947 current scores (22%, a ceiling). models.dev itself has only 1,817 entries in total, including effort and variant duplicates, so true coverage is lower.
- Drop entries whose source is artificialanalysis.ai to stay clear of its terms.
- Parse the repo rather than the API if in doubt: I did not fetch `models.json`, so I have not confirmed that it exposes the benchmark field.

### Gaps
- Scores are contributor-entered vendor claims; I did not audit accuracy.

## Every Eval Ever (EvalEval coalition)

### Takeaway
Largest and broadest, healthy, and already pulls from most sources of interest every day. The MIT label does not clear the underlying records, so use an allow-list of collections.

### Cited Findings
- Dataset card: collection is MIT; individual records "remain subject to the terms of their original sources". — [EEE_datastore card](https://huggingface.co/datasets/evaleval/EEE_datastore) [S]
- Code is MIT. — [LICENSE](https://github.com/evaleval/every_eval_ever/blob/main/LICENSE)
- Scale: more than 22,000 model results across 2,200 benchmarks (IBM wording); another summary says 22,235 models and 2,273 benchmarks. The two disagree on what the 22,000 counts. — [IBM Research](https://research.ibm.com/blog/every-evaluation-ever) [S], [paper](https://huggingface.co/papers/2606.14516) [S]
- Ingestion is scheduled daily at 03:17 UTC, with a flat-view rebuild afterwards; some adapters are weekly. — [workflow](https://github.com/evaleval/every_eval_ever/blob/main/.github/workflows/adapter_cron.yml)
- Raw `data/` is about 15 GB, so use the flat view or selected folders. — [flat-rebuild workflow](https://github.com/evaleval/every_eval_ever/blob/main/.github/workflows/flat-rebuild.yml)
- Scheduled collections include Epoch, Vals.ai, Artificial Analysis, LLM Stats, LiveBench, MathArena, HLE, MMLU-Pro, ARC-AGI, Terminal-Bench, Terminal-Bench-Science, SWE-bench Verified, SWE-rebench, SkillsBench, tau-bench, HAL, Kaggle. APEX-Agents, BFCL, CritPt v2 and CWE-bench are not scheduled. — [catalogue](https://github.com/evaleval/every_eval_ever/blob/main/every_eval_ever/adapters/catalog.py)
- Artificial Analysis permitted EEE's website scrape; that permission is EEE's. — [adapters README](https://github.com/evaleval/every_eval_ever/blob/main/every_eval_ever/adapters/README.md)
- At least 30 commits since 2026-12-01, including new adapters on 2026-12-27. — [commits](https://github.com/evaleval/every_eval_ever/commits)

### Inferences
- EEE is the easiest free route to Vals.ai, Terminal-Bench, HLE, MMLU-Pro and SWE-rebench. Vals alone is 5 labels and 415 current scores.
- Exclude the `artificial-analysis-llms` and `llm-stats` collections unless those publishers give permission.

### Gaps
- Actual freshness, row counts and overlap in the datastore: not checked (huggingface.co blocked).

## Hugging Face official benchmarks and model-card results

### Takeaway
Well-documented free API, useful for open-weight models. Scores are mostly self-reported, closed models are largely missing, and I found no licence on the results.

### Cited Findings
- List boards: `GET https://huggingface.co/api/datasets?filter=benchmark:official`. Board: `GET https://huggingface.co/api/datasets/{dataset_id}/leaderboard`. Per model: `expand=["evalResults"]`. — [guide](https://github.com/huggingface/hub-docs/blob/main/docs/hub/leaderboard-data-guide.md) [V]
- Fields include rank, model_id, value, verified, source, notes. — [guide](https://github.com/huggingface/hub-docs/blob/main/docs/hub/leaderboard-data-guide.md) [V]
- Docs call it "a work in progress feature"; anyone can submit results by pull request. — [eval-results doc](https://github.com/huggingface/hub-docs/blob/main/docs/hub/eval-results.md) [V]
- Board count: 66-68 according to blog posts. — [DEV post](https://dev.to/ai_openfree_b23025ef075cf/hugging-face-now-lists-68-official-benchmark-boards-a-daily-diff-script-and-how-to-read-a-new-board-102a) [S]
- `OpenEvals/leaderboard-data` (one parquet) had 105 rows and its organisation page showed a March 2026 update, so it looks stale. — [dataset](https://huggingface.co/datasets/OpenEvals/leaderboard-data) [S]

### Inferences
- Confirmed overlap by example boards: HLE, GPQA, MMLU-Pro, SWE-bench Verified.

### Gaps
- No licence statement for eval results found. Treat as facts with attribution, or ask.

## Other sources

### Takeaway
LiveBench and Arena are cleanly licensed but add new columns rather than refreshing existing ones. OpenRouter is free, with a licence conflict on its Artificial Analysis rows.

### Cited Findings
- **LiveBench**: results are CC BY 4.0: "you can display, copy, redistribute and build on them, including in derived indexes and APIs, as long as you credit LiveBench and link to livebench.ai." The clearest wording of any source here. — [README](https://github.com/LiveBench/LiveBench) [V]
- LiveBench 2.0 is now an agent benchmark and v1 is frozen. The old site repo's last table is 2026-06-25; the 2.0 result file URL was not found. — [README](https://github.com/LiveBench/LiveBench), [site repo](https://github.com/LiveBench/livebench.github.io) [V]
- **Arena**: dataset with `full` and `latest` splits, reported as CC BY 4.0. — [dataset](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset) [S]; a consumer also states CC BY 4.0 — [ai-bench README](https://github.com/dgrieser/ai-bench) [V]
- Arena GitHub JSON snapshots exist (near-daily, last 2026-12-30). MIT is the scraper author's licence, not Arena's. — [repo](https://github.com/oolong-tea-2026/arena-ai-leaderboards) [V]
- **OpenRouter**: "You may copy, redistribute, and build on it, including commercially, with attribution to OpenRouter." Limits: 30 requests/minute, 500/day. Sources: Artificial Analysis, Design Arena, own GPQA Diamond, tau-bench and search evals (BrowseComp, HLE, DSQA, WideSearch). — [doc](https://github.com/OpenRouterTeam/docs/blob/main/cookbook/administration/data-api.mdx) [V]
- The same doc says "It is not intended to be re-served as a competing free API", in the rankings-daily section rather than the benchmarks section. — [doc](https://github.com/OpenRouterTeam/docs/blob/main/cookbook/administration/data-api.mdx) [V]
- **Vals.ai**: public API at `benchmcp.vals.ai` — [EEE adapters README](https://github.com/evaleval/every_eval_ever/blob/main/every_eval_ever/adapters/README.md) [V]; leaderboard pages tagged CC BY 4.0 in metadata — [Vals Index](https://www.vals.ai/benchmarks/vals_index) [S]
- **Kaggle**: EEE has an adapter for Community Benchmarks; I found no licence for results. — [EEE catalogue](https://github.com/evaleval/every_eval_ever/blob/main/every_eval_ever/adapters/catalog.py) [V]
- **HELM**: "entered maintenance mode on June 1, 2026". — [README](https://github.com/stanford-crfm/helm) [V]
- **OpenCompass**: toolkit active; rankings at rank.opencompass.org.cn, no data feed documented in the README. — [README](https://github.com/open-compass/opencompass) [V]
- **ai-bench**: 234 models, 149 columns, 8,493 non-null scores (954 are its own derived indexes), refreshed roughly every three hours, latest 2026-12-31. 4,835 scores come from Artificial Analysis and some from a BenchLM mirror. No LICENSE file. — [repo](https://github.com/dgrieser/ai-bench) [V]
- **Paid or restricted**: llm-stats.com has two conflicting texts. Its general terms allow republishing with attribution ([terms](https://llm-stats.com/legal/terms-of-service)) [S], but its API docs say only a Commercial contract grants redistribution ([developer page](https://llm-stats.com/developer)) [S]. Artificial Analysis lists the free tier as internal use only ([Data API](https://artificialanalysis.ai/data-api)) [S].

### Inferences
- OpenRouter's CC BY grant may not bind Artificial Analysis. Use OpenRouter's own evals (`source=openrouter`) and skip the Artificial Analysis rows unless it confirms.
- ai-bench is useful as a blueprint: its README lists which original leaderboards publish fetchable JSON or CSV. Its data should not be copied.

### Gaps
- No Scale/SEAL or OpenCompass data licence found. Kaggle results terms not found.

## Which 2-3 combined give the best coverage?

### Takeaway
Use Epoch + models.dev + a filtered EEE. The first two cover about 65 of 270 labels; EEE adds Vals.ai and several original boards. About a quarter of today's scores, those from Artificial Analysis, have no free, clearly redistributable replacement.

### Cited Findings
- Current list by harness (my count of `current_benchmarks.txt`): published 235 labels / 6,305 scores; artificial-analysis 30 / 2,215; vals-ai 5 / 415.
- Epoch and models.dev sizes as counted above. — [Epoch subset](https://github.com/datasets/ai-benchmark-difficulty), [models.dev](https://github.com/sst/models.dev)

### Inferences
- Epoch ∪ models.dev: 65 labels holding 2,607 current scores (29%, a ceiling). Adding Vals via EEE: 70 labels, 3,022 scores (34%, a ceiling).
- Some Artificial Analysis-style benchmarks can continue under other harnesses (GPQA Diamond and SciCode via Epoch), but these are different runs and must not be merged into the same columns.
- Many small "published" labels (for example JevBench, StealthMark, Decision Index parts) appear in none of the sources I could inspect. Their existing values would have to be frozen with a date.
- Suggested daily job: fetch the Epoch zip and the models.dev repo; read EEE allow-listed collections; store source URL, licence and retrieval date per score; remove duplicates, because models.dev and EEE both contain Epoch rows; keep the last good copy if a fetch fails.
- LiveBench and Arena are good optional additions as new columns.

### Gaps
- Model-level matching against the 654 current models was not done.
- Before building: allow epoch.ai and huggingface.co, then confirm the zip's row count and licence page, and EEE's flat-view paths and freshness.
