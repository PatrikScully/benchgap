# Primary benchmark leaderboards: what can be fetched at the source

Checked 1 January 2027. Constraint added mid-task: free of charge, script-only, daily job, smallest adapter set.

How to read the evidence labels:
- **FETCHED**: I downloaded the file or licence in this session.
- **SEARCH**: seen only in search-result extracts. The host was blocked by this session's network policy.
- Blocked here (so never opened): huggingface.co, epoch.ai, arcprize.org, tbench.ai, matharena.ai, labs.scale.com, gertlabs.com, deepswe.datacurve.ai, openrouter.ai, artificialanalysis.ai, lastexam.ai. The GitHub API also refused these repositories, so commit dates and repository metadata were not read. Public files on raw.githubusercontent.com worked.
- "Share" is always of the 6,305 "published" scores in `current_benchmarks.txt`.

## Which benchmarks have a results file, where, under what licence, how fresh, how many models?

### Takeaway
Only a small part of the "published" block comes from benchmark owners. The best single free source is Epoch AI (8 benchmarks, 492 scores, 7.8%). Openly licensed, scriptable sources total about 11%. Adding owner boards whose licence I could not confirm gives a ceiling of about 29%.

### Cited Findings

**Tier A: scriptable, open licence found**

| Source | Benchmarks (current scores) | File | Licence | Freshness / size | Evidence |
|---|---|---|---|---|---|
| Epoch AI | Chess Puzzles 97, Mystery Game 87, FrontierMath v2 T1-3 81 and T4 68, Furniture Assembly 52, MirrorCode 47, EBR-bench 40, SpireClimb 20 = **492** | [benchmarks.csv](https://epoch.ai/data/benchmarks.csv), [download page](https://epoch.ai/benchmarks/use-this-data) | CC BY for Epoch's data; external data keeps its original licence | CSV has dates into December 2026 | SEARCH only. Presence of each of the 8 in the CSV not confirmed |
| JevBench | JevBench 1.4 = **89** | [results JSON](https://github.com/fstandhartinger/jevbench/blob/5b405e7e4efff2cfbbb2fe67db9b0cbad0704b8d/results/v1.4.2.2/jevbench-v1.4.2.2-results.json) | [MIT](https://raw.githubusercontent.com/fstandhartinger/jevbench/HEAD/LICENSE) | 95 systems, 91 ranked; v1.5 now exists | Licence and JSON FETCHED (623 KB). File path changes with each version |
| ParseBench | ParseBench-1 41, ParseBench-2 26 = **67** | [leaderboard.csv](https://raw.githubusercontent.com/run-llama/ParseBench/main/leaderboard.csv) | [Apache-2.0 repo](https://raw.githubusercontent.com/run-llama/ParseBench/HEAD/LICENSE) | 159 lines | FETCHED, as is [leaderboard-v2.csv](https://raw.githubusercontent.com/run-llama/ParseBench/main/leaderboard-v2.csv) (70 lines) |
| τ-bench | τ² 139, τ³ 32; only **20** match | [manifest.json](https://raw.githubusercontent.com/sierra-research/tau2-bench/main/web/leaderboard/public/submissions/manifest.json), then one `submission.json` per entry | [repo LICENSE](https://raw.githubusercontent.com/sierra-research/tau2-bench/HEAD/LICENSE) (MIT, FETCHED) | 35 text entries, newest 2026-10-20; voice entries to 2026-12-16 | FETCHED |
| MMMU-Pro | 59; only **17** match | [leaderboard_data.json](https://raw.githubusercontent.com/MMMU-Benchmark/mmmu-benchmark.github.io/main/leaderboard_data.json) | [CC BY-SA 4.0 website](https://raw.githubusercontent.com/MMMU-Benchmark/mmmu-benchmark.github.io/main/README.md) | 237 rows, 92 with a Pro score, newest 2026-12-19 | FETCHED |
| OSWorld-Verified | 36; at most **8** match | [xlsx](https://raw.githubusercontent.com/os-world/os-world.github.io/main/static/data/osworld_verified_results.xlsx) | [CC BY-SA 4.0 website](https://raw.githubusercontent.com/os-world/os-world.github.io/main/README.md) | 1,077 spreadsheet rows; date not extracted | FETCHED |

**Tier A-minus: scriptable, but non-commercial or stale**

| Source | File | Problem |
|---|---|---|
| SWE-bench Verified 117, SWE Multilingual 63 | [leaderboards.json](https://raw.githubusercontent.com/SWE-bench/swe-bench.github.io/master/data/leaderboards.json) (FETCHED) | Site licence is [CC BY-**NC** 4.0](https://raw.githubusercontent.com/SWE-bench/swe-bench.github.io/HEAD/LICENSE). Verified has 177 entries but only 1 since July 2026 (2026-09-01); Multilingual has 14. Only 19 of 117 Verified models match |
| BFCL v4 26 | [data_overall.csv](https://raw.githubusercontent.com/ShishirPatil/gorilla/gh-pages/data_overall.csv) (FETCHED) | [Apache-2.0 licence](https://raw.githubusercontent.com/ShishirPatil/gorilla/HEAD/LICENSE), about 108 rows, but the leader is still Claude Opus 4.5, so it looks stale |
| CharXiv 50 | [val_result.csv](https://raw.githubusercontent.com/charxiv/charxiv.github.io/main/data/val_result.csv) (FETCHED) | 97 lines, old models (o3, Claude 3.7); 0 matches. No website licence found |
| SciCode 35 | [leaderboard.md](https://raw.githubusercontent.com/scicode-bench/scicode-bench.github.io/main/docs/leaderboard.md) (FETCHED) | 20 models, o3-mini era; 0 matches. Skip |
| LiveCodeBench v6 57 | File path not found | [Site is CC BY-SA 4.0](https://raw.githubusercontent.com/LiveCodeBench/livecodebench.github.io/HEAD/README.md); freshness unknown |

**Tier B: owner board exists, reuse terms not confirmed**

| Source | Scores | What is known |
|---|---|---|
| Decision Index | 6 columns x 109 = **654** | One board supplies all six. BenchLM tracks it by [source commit, now edition 0.4.1, 443 systems](https://benchlm.ai/md/benchmarks/jev-decision-index-03-arts.md). It is a [Hugging Face community board](https://aiweekly.co/alerts/jev-decision-index-ranks-30-open-weight-decision-models) for decision models. No licence found |
| ARC-AGI-1/2/3 | 44+49+27, plus provider adapter 14 = **134** | ARC Prize [publishes test results to Hugging Face](https://arcprize.org/policy) (SEARCH). Its [site terms](https://arcprize.org/terms) grant only a limited, revocable licence. Data licence unverified |
| Gert Labs | **123** | [Owner page](https://gertlabs.com/rankings) exists; no export or licence found. BenchLM's page now shows [suite 2.0 with 35 models](https://benchlm.ai/md/benchmarks/gertLabs.md), so the 123 are probably an older suite |
| Terminal-Bench 3.0/4.0/4.1 | 13+31+60 = **104** | Owner board at [tbench.ai](https://www.tbench.ai/news/terminal-bench-4-1). Official [HF submissions repo](https://huggingface.co/datasets/harborframework/terminal-bench-2-leaderboard) is for 2.0. No export confirmed for 4.x |
| NYT Connections | 93; **81** match | [README table](https://raw.githubusercontent.com/lechmazur/nyt-connections/HEAD/README.md) (FETCHED), updated 2026-12-21, best freshness seen. No LICENSE file at the three usual names, so default copyright applies |
| DeepSWE | **69** | BenchLM says it [mirrors a public leaderboard JSON](https://benchlm.ai/md/benchmarks/deepswe.md). An HF dataset [datacurve/deep-swe-leaderboard](https://huggingface.co/datacurve) was updated 8 days before its page was indexed. The [Apache-2.0 repo licence](https://raw.githubusercontent.com/datacurve-ai/deep-swe/main/PROVENANCE.md) covers the code and tasks; leaderboard licence unverified. Epoch also [carries DeepSWE](https://epoch.ai/benchmarks/deepswe) |

**No usable owner file found**
- SWE-bench Pro and MCP Atlas: only [Scale's web leaderboards](https://labs.scale.com/leaderboard). The GitHub repositories hold code. Scale's [SWE-bench Pro README](https://raw.githubusercontent.com/scaleapi/SWE-bench_Pro-os/HEAD/README.md) says it found issues with the leaderboard on 05/18 and was working on them.
- HLE: the [official repository](https://raw.githubusercontent.com/centerforaisafety/hle/HEAD/README.md) has no results table.
- IFBench: the [official README](https://raw.githubusercontent.com/allenai/IFBench/HEAD/README.md) gives code and data licences; no results table found.
- BrowseComp: OpenAI's [simple-evals](https://raw.githubusercontent.com/openai/simple-evals/HEAD/README.md) stopped adding models and results in July 2025.
- MMLU-Pro: the [repository](https://raw.githubusercontent.com/TIGER-AI-Lab/MMLU-Pro/HEAD/README.md) has a mini-table and points to a Hugging Face Space (blocked here).
- MathArena: AIME 2026 is [marked deprecated, 32 models](https://matharena.ai/competitions). Its [outputs dataset](https://huggingface.co/datasets/MathArena/aime_2026_outputs/blob/main/README.md) is CC BY-**NC**-SA 4.0 (SEARCH). Scores would have to be computed from raw outputs.

### Inferences
- "Match" counts come from my rough name normaliser (lowercase, strip brackets, dates and effort words). They measure model overlap, not equal scores, and a better alias table would raise them. The OSWorld figure is an upper bound because it compared every text cell.
- Having an official file does not mean it contains the scores the site shows. SWE-bench is the clearest case: 177 official entries, 19 matching models.

### Gaps
- Whether Epoch's CSV holds all eight benchmarks, its refresh interval, and exact columns. This is the most important thing to verify, and takes one download from an unrestricted machine.
- I did not check the remaining ~175 smaller benchmarks individually.

## How is provider-reported data obtained, and how risky is it?

### Takeaway
About two thirds of the "published" rows I could trace are numbers reported by the model's own maker, not by a benchmark owner. The only free structured feed is Hugging Face's leaderboard API, and it is self-reported and tied to model repositories, so it probably misses most closed models.

### Cited Findings
- BenchLM's public pages label who ran each row. Across 36 "published" benchmarks (2,132 scores, 34% of the block) I counted 2,138 rows: 1,419 provider-reported (66%), 532 run by the benchmark owner (25%), 147 carried from an upstream page (7%), 40 from another lab's comparison table (2%). Examples: [GPQA](https://benchlm.ai/md/benchmarks/gpqa.md) 135 of 150 provider-reported, [SWE-bench Verified](https://benchlm.ai/md/benchmarks/swe-bench-verified.md) 112 of 117, [SWE-bench Pro](https://benchlm.ai/md/benchmarks/swe-bench-pro.md) 82 of 84, [BrowseComp](https://benchlm.ai/md/benchmarks/browsecomp.md) 63 of 63, [SciCode](https://benchlm.ai/md/benchmarks/scicode.md) 35 of 35, [MCP Atlas](https://benchlm.ai/md/benchmarks/mcpatlas.md) 51 of 53.
- τ² is mislabelled as "published" for most purposes: BenchLM says [most rows come from Artificial Analysis's telecom implementation](https://benchlm.ai/md/benchmarks/tau2-bench.md); 120 of 139 are carried from upstream.
- Hugging Face: model repositories store scores in `.eval_results/*.yaml`, [aggregated into benchmark leaderboards](https://huggingface.co/docs/hub/eval-results). The endpoint is `GET https://huggingface.co/api/datasets/{dataset_id}/leaderboard`, with rank, model, score, source and a `verified` flag ([guide](https://huggingface.co/docs/hub/leaderboard-data-guide)). Gated datasets need a token. All SEARCH.
- Size, from third-party posts that say they read that API: [71 benchmarks and 1,758 entries on 24 December 2026](https://dev.to/quantid/final-bench-holds-the-most-1-spots-on-hugging-face-official-benchmarks-14-of-71-daily-update-40ch). On [1 December](https://dev.to/quantid/hugging-face-official-benchmarks-daily-update-2026-12-01-22j0): MMLU-Pro 167, GPQA 131, HLE 109, Terminal-Bench 2.1 51 and 2.0 44.
- Any Hub user [can submit results by pull request](https://huggingface.co/docs/hub/eval-results), shown as community-provided.
- Every Eval Ever, a crowdsourced database with a common schema: [MIT licence](https://raw.githubusercontent.com/evaleval/every_eval_ever/HEAD/LICENSE) on the code; the [Hugging Face datastore](https://huggingface.co/datasets/evaleval/EEE_datastore) is tagged MIT in commit pages (SEARCH). Collections [listed in its README](https://raw.githubusercontent.com/evaleval/every_eval_ever/HEAD/README.md) are mostly HELM, Open LLM Leaderboard v2, RewardBench and LiveCodeBench Pro, with little overlap with the top 60 here.
- Comparability: BenchLM warns that [HLE rows mix tool-assisted and closed-book runs](https://benchlm.ai/md/benchmarks/hle.md), and that τ² rows mix [telecom, airline, retail and aggregate setups](https://benchlm.ai/md/benchmarks/tau2-bench.md).

### Inferences
- Closed models (GPT, Claude, Gemini) generally have no Hugging Face model repository, so their scores should be largely absent from that API. I found no source that states this; test it first, because it decides how useful the adapter is.
- Scores for closed models live in launch posts and system cards. Extracting those daily needs page parsing or an LLM step plus review, which does not meet "no manual steps" at acceptable accuracy.
- Store provider-reported rows with a distinct `reported_by` label, the tool/effort setting and a source link. Do not mix them with owner-run rows in calibration.

### Gaps
- Hugging Face rate limits, reuse terms for the aggregated scores, and the exact share of the site's models present.

## Which publishers license openly, which are silent, which restrict reuse?

### Takeaway
Few publishers license the *results* explicitly; most license only code or the website. Two of the most wanted sources carry non-commercial terms.

### Cited Findings
- **Open:** Epoch ([CC BY](https://epoch.ai/benchmarks/use-this-data), own data only, SEARCH); JevBench ([MIT](https://raw.githubusercontent.com/fstandhartinger/jevbench/HEAD/LICENSE)); ParseBench ([Apache-2.0](https://raw.githubusercontent.com/run-llama/ParseBench/HEAD/LICENSE)).
- **Open with share-alike:** [MMMU](https://raw.githubusercontent.com/MMMU-Benchmark/mmmu-benchmark.github.io/main/README.md), [OSWorld](https://raw.githubusercontent.com/os-world/os-world.github.io/main/README.md), [LiveCodeBench](https://raw.githubusercontent.com/LiveCodeBench/livecodebench.github.io/HEAD/README.md) websites (CC BY-SA 4.0).
- **Non-commercial:** [SWE-bench site](https://raw.githubusercontent.com/SWE-bench/swe-bench.github.io/HEAD/LICENSE) (CC BY-NC 4.0); [MathArena AIME 2026 outputs](https://huggingface.co/datasets/MathArena/aime_2026_outputs/blob/main/README.md) (CC BY-NC-SA 4.0, SEARCH).
- **Silent or not found:** NYT Connections, CharXiv results, Decision Index, Gert Labs, DeepSWE leaderboard, Scale Labs, Terminal-Bench 4.x results, Kaggle Open Benchmarks.
- **Restrictive site terms:** ARC Prize ([limited, revocable licence](https://arcprize.org/terms), SEARCH).
- **New lead, outside owner data:** OpenRouter publishes [daily CSV/JSON benchmark exports under CC BY 4.0](https://openrouter.ai/api/v1/datasets/exports/README.md) with `latest` aliases and an `index.json` (SEARCH). Which benchmarks and models it covers is unverified.

### Inferences
- I found no publisher that explicitly forbids reusing its scores, but I could not open several terms pages, so this is weak evidence.
- Non-commercial data should be kept out of a public API that others may use commercially, or flagged per record. Individual facts may not be protected by copyright, but database rights can apply in Europe. This needs the site owner's judgement, not an assumption.

### Gaps
- Full terms for Scale, Kaggle, Gert Labs, tbench.ai and the Decision Index.

## How much engineering is needed, and what coverage is realistic?

### Takeaway
Owner sources cannot reach 50%. Three adapters give about 10% with clean licences; everything identified, including unlicensed boards and a best-case Hugging Face feed, tops out near 43%.

### Cited Findings
- Concentration, from `current_benchmarks.txt`: the 40 largest "published" benchmarks hold 50% of scores, 81 hold 70%, 112 hold 80%, out of 235.

### Inferences

**Recommended order (free, scripted, daily)**

| Step | Adapter | Scores | Cumulative | Share |
|---|---|---:|---:|---:|
| 1 | Epoch CSV | 492 | 492 | 7.8% |
| 2 | JevBench JSON | 89 | 581 | 9.2% |
| 3 | ParseBench CSV | 67 | 648 | 10.3% |
| 4 | τ-bench JSON | 20 | 668 | 10.6% |
| 5 | MMMU-Pro JSON | 17 | 685 | 10.9% |
| 6 | OSWorld xlsx | 8 | 693 | 11.0% |
| | *Licence confirmation needed from here* | | | |
| 7 | Decision Index | 654 | 1,347 | 21.4% |
| 8 | ARC Prize | 134 | 1,481 | 23.5% |
| 9 | Gert Labs | 123 | 1,604 | 25.4% |
| 10 | Terminal-Bench 3/4 | 104 | 1,708 | 27.1% |
| 11 | NYT Connections | 81 | 1,789 | 28.4% |
| 12 | DeepSWE | 69 | 1,858 | 29.5% |
| 13 | Hugging Face leaderboard API (GPQA, HLE, MMLU-Pro, SWE-bench, Terminal-Bench 2.x and others) | up to 851 | up to 2,709 | up to 43.0% |

- Steps 1-3 and 7-12 assume the source covers every score currently held for that benchmark, except NYT (81 matched), so they are ceilings. Steps 4-6 use matched models. Step 13 is a theoretical ceiling of 870 scores minus 19 SWE-bench rows that overlap SWE-bench's own file; availability on that API was confirmed only for GPQA, HLE, MMLU-Pro, SWE-bench Verified and Terminal-Bench 2.x. Real coverage is likely far lower because of missing closed models.
- **Smallest sensible set: Epoch, then the Hugging Face API, then JevBench and ParseBench.** The Decision Index would be the best second adapter (654 scores) if its licence is clear, but it ranks specialist decision models, so check that those matter to the site.
- Reaching 50%, 70% or 80% needs provider-reported data, in practice from an aggregator. By benchmark count it would otherwise mean roughly 40, 81 and 112 benchmarks, most with no owner file.
- Adding Epoch's external-runs data may raise coverage without new adapters, but each record then carries its original licence.

**Maintenance risks**
- Names: sources use different forms, such as `gpt-5-6-sol_sierra_2026-08-04`, `GPT-5.6 Sol w/o tools` and `Claude-Opus-4-5-20251101 (FC)`. Keep one alias table, parse effort and tool settings into separate fields, and quarantine unknown names instead of guessing.
- Breakage: versioned paths (JevBench), README tables (NYT), spreadsheets (OSWorld), and benchmark versions replaced in place (Gert Labs 2.0, Decision Index 0.4.1). Include the version in the benchmark key.
- raw.githubusercontent.com returned HTTP 429 twice during a burst of about 100 requests. A daily job making a few spaced requests with caching should be fine.
- Each adapter should validate schema, row count and score range, and keep the last good copy on failure.
- τ-bench files include submitters' names and email addresses in `contact_info`; drop that field and never republish it.

### Gaps
- No build-time estimate is given; I did not inspect the site's import code.
- The Epoch and Hugging Face adapters, which carry most of the value, could not be tested from this session.
