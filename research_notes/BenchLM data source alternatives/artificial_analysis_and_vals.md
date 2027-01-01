# Artificial Analysis (AA) and Vals AI as direct benchmark-score sources

**Evidence status (read first). Checked 2027-01-01.** No page below was opened. This session's network settings block artificialanalysis.ai and www.vals.ai (shell: 403 from the proxy; WebFetch: host not resolvable), and no further hosts were tried after that. Everything comes from WebSearch result summaries of those pages. Text in quotation marks is wording the search tool gave as page text; it was **not checked against the page**, and some extracts were cut off. Open the pages marked [OPEN] before acting. No sign-up, contact, mirror or proxy was used. Not legal advice.

**Constraint applied: free of charge, updating automatically.**

| Source | Free and technically automatable? | Free republication through a public API? | Supplies scores for new models? |
|---|---|---|---|
| AA free API | Yes, but 3 composite indices only | No: "Internal use only; no redistribution" | Yes (indices only) |
| Vals AI | No API found; page collection not cleared | Probably yes (CC BY 4.0 tag), confirm per page | No for the 5 benchmarks we use (archived); yes for newer ones |
| Epoch AI | Yes, CSV and Python client | Yes for its own runs (CC BY) | Yes, periodic |
| LiveBench | Files published; stable URL not confirmed | Yes, APIs named explicitly (CC BY 4.0) | Yes, schedule not found |

## Artificial Analysis: what does the free tier provide, and does a daily job fit?

### Takeaway
A daily job fits the limit easily, but the free API no longer returns individual benchmark scores. It would technically cover 3 of our 30 AA benchmarks. The fuller endpoint was switched off on 4 November 2026.

### Cited Findings
- Base `https://artificialanalysis.ai/api/v2`; key needed, in the `x-api-key` header. — [Data API docs](https://artificialanalysis.ai/data-api/docs)
- Free model endpoint: `/api/v2/language/models/free`, paged with `page`; the sample shows `page_size` 200 and `total_pages` 2. — [API reference](https://artificialanalysis.ai/data-api/docs/reference)
- Free limit: 100 requests per fixed 24 h window (Pro 500, Commercial custom). — [Data API docs](https://artificialanalysis.ai/data-api/docs)
- Free returns: Intelligence, Coding and Agentic headline indices, six Capability Indexes, Performance v3 headline means, input/output prices. It excludes the full evaluation set. Pro endpoints return 403 to free keys. — [API reference](https://artificialanalysis.ai/data-api/docs/reference)
- Legacy `/api/v2/data/...` retired 4 Nov 2026, now HTTP 410. `/api/v2/data/llms/models` maps to the free endpoint above or to `/api/v2/language/models` (Pro). "Free endpoints return fewer fields". Existing keys still work. — [Migration guide](https://artificialanalysis.ai/data-api/migrate-v2-data)
- "Individual evaluation scores are a Pro feature." — [API reference](https://artificialanalysis.ai/data-api/docs/reference)
- Keys seen in the **Pro** example: `hle`, `hle_diamond`, `gpqa_diamond`, `critpt`, `critpt_v2`, `critpt_v2_hard`, `aa_omniscience_index`, `gdpval_aa_elo`, `mmmu_pro`, `terminalbench_v4_1`, `itbench_aa`, `ifbench`, `scicode`, `aa_lcr`, `gdp_pdf`, `automationbench_aa`, `harvey_lab_aa_v1_1`, `enterprise_ops_gym_aa`. Some values are null (e.g. `mmmu_pro`). — [API reference](https://artificialanalysis.ai/data-api/docs/reference)

Our 30 AA benchmarks against those excerpts:

| Status | Count | Benchmarks |
|---|---|---|
| In Free | 3 | Intelligence Index, Coding Index, Agentic Index |
| Key seen in Pro | 13 | HLE, LCR, CritPt, Omniscience, GPQA Diamond, IFBench, GDPval-AA, MMMU-Pro, SciCode, GDP.pdf, AutomationBench, EnterpriseOps-Gym, ITBench |
| Pro key seen, different version | 4 | Harvey LAB (key v1.1, we hold v1.0); Terminal-Bench 4.0, 2.1 and Hard (key 4.1) |
| No key seen (unknown, not proven absent) | 10 | Tau3 Banking, AnalystAgent, CalendarBench, MMLU-Pro, LiveCodeBench, Decision Index (two entries), HLE-MultiChoice, When2Call, WildGuardTest |

### Inferences
- If the sample paging is typical, a full daily refresh takes about 2 requests out of 100.
- Those 3 indices are 349 of the scores we hold (190 + 93 + 66).
- "Omniscience Accuracy" (ours) and `aa_omniscience_index` (theirs) may be different metrics.

### Gaps
- OpenAPI spec not read (`https://artificialanalysis.ai/api/v2/openapi`) [OPEN], so field lists are incomplete. Live model count and caching rules not found.

## Artificial Analysis: what may a free user display or redistribute?

### Takeaway
Republishing AA scores through a public JSON API looks forbidden on the free tier. Public charts and brief citations with credit appear allowed. No non-commercial or academic exception was found, so a free, automatic AA feed depends on written consent.

### Cited Findings
API use is subject to the Terms of Use and the Data Platform Terms. — [API docs](https://artificialanalysis.ai/documentation). The Data Platform Terms (Version 1.1) also cover the free tier. — [Terms PDF](https://artificialanalysiscdn.com/legal/ProDataPlatformTerms.pdf) [OPEN]

**Explicitly allowed on free (with attribution)**
- s. 2.3: "Customers at all tiers may: (a) use Data for Internal Use; (b) share charts and visualizations publicly, subject to the attribution requirements in Section 5; and (c) make brief citations of individual..." (excerpt cut off; summarised as individual data points). — [Terms PDF](https://artificialanalysiscdn.com/legal/ProDataPlatformTerms.pdf)
- Credit line: "Source: Artificial Analysis (artificialanalysis.ai)", hyperlinked where feasible; "There are no exceptions to this requirement" (s. 5.1). No implied endorsement. — [Terms PDF](https://artificialanalysiscdn.com/legal/ProDataPlatformTerms.pdf)

**Explicitly forbidden**
- Free tier: "Internal use only; no redistribution". — [Data API page](https://artificialanalysis.ai/data-api) [OPEN]
- Combining (section number probably 2.4): may not "Combine Data with data from third-party sources to create a product, dataset, or service that is made available to any third party." — [Terms PDF](https://artificialanalysiscdn.com/legal/ProDataPlatformTerms.pdf)
- s. 2.5: "Customer shall not use the Data to develop, operate, or improve any product or service made available to third parties whose primary purpose is benchmarking, ranking, comparison, competitive intelligence, or model/provider selection guidance, without Company's prior written consent." — [Terms PDF](https://artificialanalysiscdn.com/legal/ProDataPlatformTerms.pdf)
- Raw points republished in any format, tabular reproductions, and datasets that could substitute for the API are excluded from permitted "Derived Data". — [Terms PDF](https://artificialanalysiscdn.com/legal/ProDataPlatformTerms.pdf)
- Training AI models on Data needs prior written consent (s. 2.6(d)). — [Terms PDF](https://artificialanalysiscdn.com/legal/ProDataPlatformTerms.pdf)
- Scraping the website instead: the terms bar automated agents or scripts used to "strip, scrape, or mine data from" the Site, except public search engines. Version 1.0, last revised 28 April 2024. — [Terms of Use PDF](https://artificialanalysis.ai/docs/legal/Terms-of-Use.pdf). The site licence is "solely for your own personal, noncommercial use". — [Terms of Use](https://artificialanalysis.ai/terms-of-use)

**Unclear, ask AA**
- Whether they would give free written consent to a non-commercial university project.
- Whether calibrated estimates computed from AA scores are permitted Derived Data, a competing product (s. 2.5) or model training (s. 2.6(d)).
- How much "brief citations" covers, e.g. a few credited scores per page without the API.
- Whether AA scores already on the site may stay.

### Inferences
- A site that mixes sources, compares models and serves JSON meets several restrictions at once.
- The Data Platform Terms bind API customers. How far they reach someone who got the numbers from a third party is a legal question these sources do not answer.

### Gaps
- The product page ("internal use only") is narrower than s. 2.3 (public charts, brief citations). Which prevails was not resolved.

## Artificial Analysis: paid tiers (brief), updates, naming, history

### Takeaway
Paying for Pro would not solve redistribution; only a quoted Commercial licence is described as allowing it.

### Cited Findings
- Free is limited to organisations under 150 employees; Pro allows "Restricted external use"; Commercial, by quote, allows redistribution with attribution. — [Data API page](https://artificialanalysis.ai/data-api)
- Pro: USD 417/month ([Features](https://artificialanalysis.ai/features)) or USD 416/month per seat ([Pricing](https://artificialanalysis.ai/pricing)); billing basis unclear.
- "Pro and Commercial Customers may not redistribute raw Data files". — [Terms PDF](https://artificialanalysiscdn.com/legal/ProDataPlatformTerms.pdf)
- Models are identified by slug; non-reasoning variants can have separate pages, e.g. `deepseek-v4-pro-non-reasoning`. — [Example](https://artificialanalysis.ai/models/deepseek-v4-pro-non-reasoning). Coding-agent entries carry an `effort` value. — [API reference](https://artificialanalysis.ai/data-api/docs/reference)
- Current index: Intelligence Index v5.1.1, nine evaluations; composition changes over time. — [Index page](https://artificialanalysis.ai/evaluations/artificial-analysis-intelligence-index)
- OECD.AI carries AA data, refreshed monthly, and says AA updates continually. — [OECD.AI](https://oecd.ai/en/artificial-analysis-data)

### Inferences
- OECD's use suggests AA does make arrangements with public-interest bodies. Its terms were not found.
- Different Intelligence Index versions should not be mixed in one series.

### Gaps
- The university's headcount probably exceeds 150; whether the limit applies to the project or the university needs asking.
- No academic programme or discount found (not proof of absence). No score-history endpoint found. Score scale not confirmed; GDPval is an Elo.

## Vals AI: is there a free feed, and may scores be reused?

### Takeaway
No results API or results download was found. Leaderboard pages reportedly carry a CC BY 4.0 tag, which would allow free republication with credit, including through an API. Rights look good; automatic delivery is unproven.

### Cited Findings
**Explicitly allowed (page metadata, confirm on the page)**
- `{"name":"Finance Agent v2 leaderboard","license":"https://creativecommons.org/licenses/by/4.0/"}` — [Finance Agent v2](https://www.vals.ai/benchmarks/fabv2) [OPEN]
- Same tag reported on [Terminal-Bench 2.1](https://www.vals.ai/benchmarks/terminal-bench-2-1) (one of our five), [Terminal-Bench 2.0](https://www.vals.ai/benchmarks/terminal-bench-2), [Terminal-Bench 4.0](https://www.vals.ai/benchmarks/terminal-bench-4), [Terminal-Bench-Science](https://www.vals.ai/benchmarks/terminal-bench-science) and [LegalBench](https://www.vals.ai/benchmarks/legal_bench).

**Explicitly forbidden**
- Nothing found against reusing public scores. The one terms document found restricts use of Vals' names and trademarks without written consent; its path suggests it covers the Vals Smith product. — [Terms v1 PDF](https://www.vals.ai/vals-smith/terms-v1.pdf) [OPEN]

**Unclear, ask Vals**
- Whether LiveCodeBench, MMLU-Pro, GPQA and SWE-bench pages carry the CC BY tag (two targeted searches did not show it).
- Whether a daily script may read the pages (site terms and robots.txt not read), or whether they would supply an export.

**Data access**
- Hugging Face: 0 models, 34 datasets; full results are described as being on vals.ai. — [Hugging Face](https://huggingface.co/vals-ai). GitHub holds tools such as finance-agent, valkyrie and model-library. — [GitHub](https://github.com/vals-ai)

### Inferences
- A licence to reuse data is separate from permission to collect it automatically; both need checking.

### Gaps
- An undocumented or unlisted API cannot be ruled out.

## Vals AI: which benchmarks, how fresh, what format?

### Takeaway
All five Vals benchmarks we use are archived. Vals can restore past scores once, but cannot keep those columns up to date. Automation only makes sense for its active benchmarks.

### Cited Findings
- LiveCodeBench, MMLU-Pro, GPQA Diamond: "Since performance on this benchmark has saturated, we no longer run this benchmark on new model releases. Previous results are preserved here for posterity." — [LCB](https://www.vals.ai/benchmarks/lcb), [MMLU-Pro](https://www.vals.ai/benchmarks/mmlu_pro), [GPQA](https://www.vals.ai/benchmarks/gpqa)
- SWE-bench Verified: archived, last update 1 September 2026. — [Vals article](https://www.vals.ai/content/swe-bench-verified-vs-pro)
- Terminal-Bench 2.1: superseded by 4.0, no longer run; page dated "10/1/2026", 73 models. — [Terminal-Bench 2.1](https://www.vals.ai/benchmarks/terminal-bench-2-1)
- Models ranked: LiveCodeBench 143, MMLU-Pro 138, SWE-bench 88. — [Model page](https://www.vals.ai/models/anthropic_claude-fable-5)
- Format: percent accuracy, plus cost, tokens and latency. — [GPQA](https://www.vals.ai/benchmarks/gpqa)
- IDs are provider-prefixed, often dated, sometimes with a thinking suffix: `openai_gpt-5-2025-08-07`, `alibaba_qwen3.5-plus-thinking`. — [GPT 5](https://www.vals.ai/models/openai_gpt-5-2025-08-07), [Qwen](https://www.vals.ai/models/alibaba_qwen3.5-plus-thinking)
- Benchmark pages are time-stamped with changelogs. — [Home](https://www.vals.ai/home). A dated older snapshot exists. — [MMLU-Pro snapshot](https://vals.ai/benchmarks/mmlu_pro-04-11-2025)
- Other pages not marked archived in the excerpts: Terminal-Bench 4.0, Terminal-Bench-Science, Finance Agent v2.1, Legal Research Bench, Tax Agent Bench. — [TB 4.0](https://www.vals.ai/benchmarks/terminal-bench-4), [Legal Research](https://www.vals.ai/benchmarks/legal_research), [Tax Agent](https://www.vals.ai/benchmarks/tax_agent_bench)

### Inferences
- Vals lists more models than we hold (143 vs 93; 138 vs 91; 88 vs 73; 73 vs 68), so a one-off import could match or exceed current coverage if names map.

### Gaps
- No fixed update schedule found. GPQA model count not found.

## Other free evaluators with a clear licence

### Takeaway
LiveBench and Epoch AI are the two sources found with clear wording that permits free republication. They add different benchmarks; they do not refill AA's columns.

### Cited Findings
- **LiveBench**: results and release files are CC BY 4.0: you can "display, copy, redistribute and build on them, including in derived indexes and APIs, as long as you credit LiveBench and link to livebench.ai". The current board is LiveBench 2.0 (models measured as agents); v1 is frozen. — [Repository](https://github.com/LiveBench/LiveBench). A maintainer restates the licence in [Issue 596](https://github.com/LiveBench/LiveBench/issues/596).
- **Epoch AI**: "Epoch AI's data is free to use, distribute, and reproduce provided the source and authors are credited under the Creative Commons Attribution license." Exception: "data sourced from external projects, which retains its original licensing." ZIP/CSV download, shown as updated 21 November 2026; Python client `epochai` reads via the Airtable API. — [Use this data](https://epoch.ai/benchmarks/use-this-data)
- Epoch keeps its own runs and external runs in separate tables. — [About](https://epoch.ai/benchmarks/about). Own runs include GPQA Diamond. — [GPQA page](https://epoch.ai/benchmarks/gpqa-diamond)
- **HELM (Stanford)**: public raw-results bucket, no login needed ([Docs](https://crfm-helm.readthedocs.io/en/latest/downloading_raw_results/)); maintenance mode since 1 June 2026 ([Repository](https://github.com/stanford-crfm/helm/)). No results licence found.
- **Open LLM Leaderboard**: 4,576 open models, no submissions since March 2025, so it cannot update; a mirror claims Apache 2.0. — [Kaggle mirror](https://www.kaggle.com/datasets/elvisbui/open-llm-leaderboard-evaluations-2026)

### Inferences
- Import only Epoch's own runs by default. Its external table may hold AA or other restricted data.

### Gaps
- Not found: current model counts for Epoch and LiveBench, a stable file URL for either, a fixed refresh schedule, whether the Epoch client needs a key.
