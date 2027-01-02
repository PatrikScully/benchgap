<h1 align="center">bench<i>gap</i></h1>

<p align="center"><b>Mind the gap.</b><br>
The missing half of every LLM leaderboard.</p>

<p align="center">
  <a href="https://github.com/hollorol/benchgap/actions/workflows/deploy.yml"><img alt="Deploy" src="https://github.com/hollorol/benchgap/actions/workflows/deploy.yml/badge.svg"></a>
  <a href="https://github.com/hollorol/benchgap/actions/workflows/update-data.yml"><img alt="Update the data" src="https://github.com/hollorol/benchgap/actions/workflows/update-data.yml/badge.svg"></a>
  <a href="https://benchgap.net"><img alt="Live: benchgap.net" src="https://img.shields.io/badge/live-benchgap.net-c2410c"></a>
  <a href="https://benchgap.net/api"><img alt="API: OpenAPI 3.1" src="https://img.shields.io/badge/API-OpenAPI%203.1-0f7b55"></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-3776ab">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue"></a>
</p>

Most language models are only ever run on a handful of benchmarks, so every
leaderboard is mostly empty cells. benchgap fills them, carefully. It
calibrates benchmarks against each other on the models measured on both,
predicts each missing score from that model's own measured results, and
attaches the cross-validated error and a confidence level to every estimate.
Estimates are never used to make other estimates, calibrations never cross
capabilities, and a gap that can't be filled honestly stays a gap.

**See it live at [benchgap.net](https://benchgap.net)**: leaderboards, the
full score matrix, every calibration curve, each benchmark predicted from
several others, and a public JSON API ([docs](https://benchgap.net/api)).

Bootstrapped from a prior analysis session that calibrated Terminal-Bench v4.0
scores onto the v2.1 scale and found that a Michaelis-Menten curve with offset

```
y = y0 + Vmax * x / (K + x)
```

fits far better (LOO-CV RMSE ~4 pp on the paired models) than linear or
quadratic alternatives. benchgap generalizes that to a multi-benchmark
database (fetched every day from the benchmarks' owners, independent testers and
model makers, see [Sources](#sources)), with mapping candidates fitted per version pair, model
selection by leave-one-out cross-validation, and gapfilled scores stored with
full provenance.

Deterministic least-squares today; probabilistic fitters later - see
"Probabilistic roadmap".

## Layout

```
benchgap/
├── data/
│   ├── baseline/                # the scores frozen on 2026-12-31, where the sources start from
│   ├── sources/                 # each source's last good rows (not committed here: the branch 'data')
│   ├── carried/                 # the baseline's boards that may not be in git, read back from the site
│   ├── seed/scores.csv          # long-format seed (benchgap sources merge; not committed)
│   └── benchgap.db              # the database the pipeline builds (init … gapfill)
├── scripts/
│   ├── build_seed.py            # how the baseline was made from BenchLM's files (not run any more)
│   ├── data_branch.sh           # data/sources to and from the branch 'data' (update-data.yml)
│   └── load_database.sh         # publishes a build on the server (update-data.yml)
├── src/benchgap/
│   ├── db.py                    # schema + data access (capability, unit, multi-mappings)
│   ├── sources/ + sources.json  # the sources of measured scores: fetch, check, match names, merge
│   ├── ingest.py                # seed CSV -> database
│   ├── fitting.py               # monotone univariate candidates, fit, LOO-CV, selection
│   ├── fit.py                   # mapping fits (within and across capabilities) + quality gate
│   ├── multivariate.py          # multivariate mappings and the multivariate view's fits
│   ├── families.py + families.json  # the harness-tax benchmark family registry (+ auto-detection)
│   ├── harness_tax.py           # how much harnesses disagree about the same models
│   ├── parallel.py              # independent fits on every core
│   ├── cache.py                 # fit results reused between runs (--cache)
│   ├── gapfill.py               # predict + store missing scores (source='gapfilled')
│   ├── report.py                # mapping summaries, score matrix
│   ├── html_report.py           # self-contained HTML report (matplotlib, base64 PNGs)
│   └── cli.py                   # command-line interface
├── web/                         # benchgap.net (see "Website")
│   ├── index.html, assets/      # front-end: app.js (router), js/ (a module per page, lit-html), style.css, fonts
│   ├── serve.php                # Slim 4 backend: pages (and their .md), site data, public API, llms.txt
│   ├── .htaccess                # Apache: routing to serve.php, cache headers
│   ├── src/
│   │   ├── Snapshot.php         # the site data, built once per data update; confidence levels
│   │   ├── Site.php             # each page's data (/data/*.json)
│   │   ├── Api.php              # the public API (/api/v1)
│   │   ├── Pages.php            # each page's title, description and plain-HTML summary
│   │   └── Curves.php           # the fitted curves' equations and samples, for display
│   └── api/v1/openapi.json      # OpenAPI 3.1 description of the API
├── compose.yaml                 # the local dev stack (docker compose up)
├── docker/dev/Dockerfile        # its web server: Apache with PHP, as benchgap.net runs it
├── .github/workflows/           # deploy web/ on every push to main; refresh the data daily
└── tests/                       # pytest; tests/data/seed.csv is a fixed subset of the baseline
```

## Usage

```bash
uv venv && uv pip install -e ".[dev]"  # or: pip install -e ".[dev]"
benchgap sources fetch                 # every source's newest scores -> data/sources/
benchgap sources merge                 # ... merged onto the baseline -> data/seed/scores.csv
benchgap init                          # create data/benchgap.db
benchgap ingest                        # load data/seed/scores.csv
benchgap fit -v                        # fit univariate mappings per version pair (every core; -j N)
benchgap multifit                      # fit multivariate mappings per target
benchgap crossfit                      # fit pairs across capabilities (cross-domain view only)
benchgap crossmultifit                 # fit each benchmark from several of any capability (multivariate view only)
benchgap harness-tax                   # measure how much harnesses disagree (data/harness_tax.json + history)
uv run python scripts/export_paper.py  # regenerate exports/paper/ from data/harness_tax.json
benchgap fit --cache .fit-cache        # reuse the fits whose data did not change since the last run (any fit command)
benchgap gapfill                       # fill missing scores (prefers multi where it wins)
uv run python scripts/model_removal_test.py --models glm-5  # remove a model, refit, compare its estimates with its real scores
benchgap report                        # dense-core score matrix (terminal)
benchgap html                          # self-contained HTML report -> data/report.html
benchgap predict terminal-bench-4/current aa-terminal-bench4/current 59.6
benchgap report --min-models 12 --min-benchmarks 5   # denser view (0 disables filtering)
pytest                                 # run the tests (~20 s; tests/data/seed.csv)
docker compose up                      # the website locally on http://localhost:8080 (see "Website")
```

The matrices show a **dense-core view** by default: benchmark versions with
fewer than `--min-models` (default 8) measured models and models measured on
fewer than `--min-benchmarks` (default 3) benchmarks are peeled iteratively
until both thresholds hold, which minimizes empty cells. This is display-only - the database, mappings,
gapfill, and all other report sections keep the full dataset; pass 0 for
either threshold to see everything.

The HTML report (`benchgap html`, needs the `report` extra: `pip install
".[report]"`) is a single self-contained file: database stats, mapping
summary, a color-coded **predictability matrix** (rows = source benchmark,
columns = target, cell color = LOO CV RMSE of the best mapping from green
to red across the 0-15 pp quality-gate range; gray = no usable mapping,
dark = diagonal, blank = cross-capability by design), multivariate
mappings, per-mapping fit figures (paired scores, all candidate curves,
residuals, gapfilled points marked), and the full score matrix with
gapfilled cells highlighted. Charts are embedded as base64 PNGs, so the
file works offline and can be shared as-is.

The tests run on `tests/data/seed.csv`, a fixed 20-benchmark subset of the
baseline, so they stay fast and do not change with the daily data; the
web tests need PHP and `web/vendor` (`composer install --working-dir web`).
The deploy workflow runs them before every upload.

Run `benchgap` from the repository root (paths are relative to the working
directory); pass `--db` to use a different database file.

## Website (benchgap.net)

[benchgap.net](https://benchgap.net) lives in `web/`: a plain JavaScript front-end
(ES modules, with [lit-html](https://lit.dev/docs/libraries/standalone-templates/)
as its only library) and a small [Slim 4](https://www.slimframework.com/) backend (`serve.php`)
that computes the site's data and the public API from the benchgap database.
Every push to `main` deploys `web/`
(`.github/workflows/deploy.yml`), and every day `.github/workflows/update-data.yml`
fetches the [sources](#sources), recomputes every calibration and estimate, tests them
and publishes them ([the daily job](#the-daily-job)); pages, the API and llms.txt show the new data and its
dates right away. Run it by hand with `gh workflow run update-data.yml`.

To run the site locally, with Docker:

```bash
docker compose up        # http://localhost:8080
```

It serves `web/` as benchgap.net does (Apache with PHP, `web/.htaccess`) from the
database at `data/benchgap.db`: build it with the pipeline (Usage), or put a
copy of a built one there; nothing is recomputed. `BENCHGAP_DB=other.db` serves another file and
`BENCHGAP_PORT=9000` another port. Edits in `web/` show on reload.

The front-end needs no build step and no npm: the browser loads `web/assets/app.js`
and its modules (`web/assets/js/`, lit-html vendored as one file in `js/vendor/`)
as they are. `app.js` is the router; each page is a module of `js/pages/`, loaded
when the page is first opened, that draws the page as a lit-html template, so a
redraw (a filter, a sort, another benchmark) updates only what changed. The
deploy bundles them with esbuild: `app.js` with the code every page shares, and
a chunk per page under `assets/chunks/`, which `serve.php` preloads with the page.

The front-end never loads the whole data set: every page loads the shared
benchmark and model lists (`/data/site.json`) and only its own slice of the
scores (a leaderboard, a model, the matrix cells, one calibration; see
`web/src/Site.php`), and an estimate's details in the matrix load when its
tooltip opens. Each slice comes in the order the page shows it, with its
summaries already computed (the leaderboard highest first, the calibrations
lowest error first, the matrix's default row order and column ranges, the
cross-domain medians by capability pair); the browser only re-sorts what the
visitor picks, such as a matrix column. The server builds the site data once
per data update and keeps it until the next one.

Pages: per-benchmark leaderboards, the full score matrix, a page per
model, the calibration (predictability) matrix with a scatter + fitted
curve per mapping and the cross-domain predictability between capabilities,
the multivariate view (`/multivariate`: each benchmark from the others its
elastic net keeps, with its error, the error of the best of them alone, and
a measured vs. leave-one-out predicted scatter), the compare page
(`/compare`: two models side by side on every benchmark, or one and the
frontier model to hold it against: the closest of the frontier models it
shares the most measured benchmarks with; a model measured only on benchmarks
apart from the main field, such as the Decision Index family, gets no
standing), the harness-tax page
(`/harness-tax`: how much harnesses disagree about the same models, measured
scores only), the methodology, and the
publications page (`/publications`: benchgap's own paper, the papers on
predicting benchmark scores, and how benchgap relates to them). Each
page has its own URL
(`/matrix`, `/model/<slug>`, `/b/<name>/<version>`, ...) and is listed in the
generated `sitemap.xml`. The backend serves each page with its own title,
description and a plain-HTML summary of its content (`web/src/Pages.php`) for
readers without JavaScript, such as search and AI crawlers. For AI readers every
page is also Markdown at its URL with `.md` appended (`/index.md` for the home
page; `/compare/<a>/<b>.md` for a pair of models), linked from each page's
`<link rel="alternate">` and from `llms.txt`, which also spells out the compare
URLs; `llms-full.txt` gives every leaderboard in one document.

Every estimate carries a **confidence level** computed in `web/src/Snapshot.php`:
high (LOO RMSE <= 5 pp), medium (<= 10 pp) or low (above), demoted
one level each for an extrapolated input, a mapping fitted on fewer than
8 models, or R2 < 0.5. Measured bars are solid; estimates are hatched and
italic with a +/- error whisker; low-confidence estimates get a dashed red
outline, a "low conf." flag on leaderboards and a red corner in the matrix.
Hovering any estimate shows its source score, curve and the reasons for its
level, and the "Show" toggle can hide low-confidence estimates or all of
them.

### Public API

The same data is published as a read-only JSON API (`web/src/Api.php`,
documented on the site at `/api` and in `api/v1/openapi.json`, OpenAPI 3.1),
with ETags and open CORS:

| Path | Returns |
| --- | --- |
| `index.json` | build metadata, endpoint templates, confidence thresholds |
| `benchmarks.json`, `benchmarks/{name}/{version}.json` | benchmark versions; one with all its scores |
| `models.json`, `models/{slug}.json` | models; one with all its scores |
| `scores.json`, `scores.csv` | every score, measured and estimated |
| `mappings.json`, `mappings/{id}.json` | calibrations; one with points and sampled curve |
| `openapi.json` | the OpenAPI 3.1 description of all of the above |

Benchmarks are addressed by `name/version` and models by slug (stable across
rebuilds). Scores are fractions; estimated scores carry `estimate` with
`confidence`, `error_pp`, `reasons` and the measured `inputs` they came from,
measured ones `provenance`: source, page, license, date and quality tier.
`index.json` lists the sources with their last fetch, last change and newest model.

## Data model

- All fraction-scale scores are stored as fractions in `[0, 1]`; reports
  render percent. (Versions can declare other units; Elo-based benchmarks
  are stored but excluded from fitting.)
- Every benchmark declares a **capability** (agentic-terminal, agentic-tool,
  coding, math, knowledge, instruction-following, vision, ...). Mappings are
  only fitted between versions of the same capability - a model that was
  never run on a vision benchmark keeps that gap rather than inheriting a
  score from text benchmarks. `crossfit` fits the pairs across capabilities
  too, into `cross_mappings`, for the website's cross-domain predictability
  view only; no estimate comes from them. Neither do the multivariate
  view's fits in `cross_multi_mappings` (`crossmultifit`, after `crossfit`;
  see "Fitting and selection").
- `scores.source` is `measured` or `gapfilled`; gapfilled rows carry the
  `mapping_id` that produced them and a `prediction_json` with the input
  score, input version, method, and an extrapolation flag.
- `mappings` stores every fit per (from_version, to_version) pair: method,
  params, metrics (R2, adj R2, RMSE, LOO RMSE), training points, and the
  training x-range. `fit --keep all` stores all candidates, `fit` stores the
  best; gapfill always uses the mapping with the lowest LOO RMSE.
- `mapping_points` keeps the paired scores a mapping was fitted on, so fits
  are reproducible and auditable.

## Fitting and selection

Univariate candidates (see `fitting.py`): linear, Michaelis-Menten,
Michaelis-Menten with offset, the **inverse Michaelis-Menten form** (the
analytic inverse of the MM+offset curve, fitted by least squares in the
target space, for convex directions), **Hill** (generalizes MM+offset with
a cooperativity exponent; nests it at n=1), and an **offset logistic**. All
candidates are monotone; the quadratic is deliberately absent (a
non-monotone fit eventually predicts that a better model scores worse).

Multivariate gapfill (see `multivariate.py`, `benchgap multifit`): for each
target benchmark two searches run and the fit with the lower LOO CV error is
stored. One search fits one **elastic net** (`enet_mv`) over a pool of
same-capability source benchmarks and lets its lasso part decide the
features: the pool grows by data availability (candidates ranked by their
best single-source fit, then the models they share with the target; a
source joins only if the models measured on it and the pool so far still
clear the minimum training size, so a sparse candidate is skipped rather
than hiding the candidates ranked below it), and the penalty drives useless
sources' coefficients to
exactly zero. The other is the earlier greedy forward search: each step
tries every remaining candidate on its own training set. On whatever
features each lands on, two families compete by LOO CV: the linear elastic
net fit and a **multivariate
Michaelis-Menten** (`mm_mv`) that combines the sources into a weighted
aggregate capability index mapped through y = y0 + Vmax*s/(K + s),
monotone in every source. A multi-mapping is
stored only if the fit passes the quality gate and beats the target's best
univariate mapping - a fit the lasso leaves with a single source may be
stored too (its shrinkage can beat every univariate curve), while a
one-feature nonlinear fit is the univariate pipeline's job. Gapfill
prefers a multi-mapping when the model is measured on all its feature
benchmarks and its LOO RMSE is lower; otherwise the univariate path applies
- so a model missing one source benchmark simply falls back, and a
capability gap stays a gap.

The multivariate view (`benchgap crossmultifit`) runs the same search
for analysis only, with sources of any capability: from each target's 8 best
single predictors and the 8 benchmarks sharing the most models with it, the
lasso part must always keep two or more, and it stores every training
model's leave-one-out prediction for the page's scatter.

Selection is by leave-one-out CV RMSE (capped at 40 folds for large pairs),
which penalizes overfitting. A pair keeps a mapping only if the best fit
passes a quality gate (R2 >= 0.3 and LOO RMSE <= 15 pp) - weak pairs keep
no mapping, so their gaps stay gaps instead of being filled with noise.

Warnings the pipeline tracks: predictions outside the training x-range are
flagged `extrapolated` in `prediction_json` and in the `predict` CLI
output. Mapping coefficients are harness-specific: each benchmark version
records whose run it is (`artificial-analysis`, `epoch-ai`, `vals-ai` or `published`).

## Harness tax

The same warning, measured: **how much do harnesses disagree about the same
models on the same benchmark?** `benchgap harness-tax` (`harness_tax.py`,
never used for estimates) pairs the benchmark versions that measure the same
benchmark under different harnesses or run protocols - the **families** of
`families.json` (seeded by hand, with a tier per family: `agentic` for
tool/scaffold-dependent benchmarks, `knowledge_tool_free` for tool-free ones,
`protocol_layer` for within-harness variants such as HLE tools on/off). Names
not covered by the seed are auto-detected by normalized base name
(`families.detect_families`) and enter as `candidate` families, shown but kept
out of aggregates until reviewed into the seed.

For each pair, the **models measured on both** versions give a per-model
delta in percentage points (score_a - score_b, in the registry's order), and
the metrics that separate a systematic harness tax from noise: mean/median/max
|delta|, the shares beyond 5 and 10 pp, Kendall tau-b of the two harnesses'
rankings, the number of rank flips, a two-sided exact sign test against
p = 0.5, and the directionality (the fraction agreeing with the dominant
sign; >= 0.9 is systematic bias). Pairs with fewer than 5 shared models are
stored but flagged `low_overlap` and not shown on the site; aggregates pool the
mean |delta| by tier over reportable pairs only (active families, enough
overlap, a known item set), with a verified-only headline set whose agentic
vs tool-free ratio is the analysis's headline number.

Everything is **measured scores only** - no estimate ever enters a delta. A
registered benchmark that the data no longer has costs its own family that one
version and nothing else: a rename is followed when exactly one unregistered
benchmark has the same harness and normalized name, anything else is left out,
and `benchgap harness-tax` then stores the rest and exits with an error. Every
per-model delta keeps both scores' retrieval dates and source URLs
(`/api/v1/harness-tax/{family_id}.json`); a |delta| beyond 20 pp lands in the
audit queue, as does any score outside [0, 1] (the pair is skipped). Each run
rewrites `data/harness_tax.json` and the `harness_tax_*` tables (which flow to
the site with `benchgap sql`) and **appends** one dated record per pair to
`data/harness_tax_history.jsonl` - history is never rewritten. The page is
`/harness-tax`; `uv run python scripts/export_paper.py` regenerates the
paper-ready exports (`exports/paper/`: Table 1's pairs CSV, Figure 1's
by-pair chart data, Figure 2's HLE tools effect, and the tier aggregates).

Limitations: pair counts are lower bounds (a model measured on only one side
cannot contribute), the item-set audit status is per family and partly manual
(`verified` / `needs_audit` / `weak_alignment`), and a family whose versions
changed items across harnesses (LiveCodeBench's v6, say) conflates version
and harness effects - which is why it is a candidate, out of the aggregates.

## Adding benchmarks

New benchmarks of Epoch AI and Vals AI arrive with the daily update: one that is a
fraction or percentage where more is better is taken in once 5 of the site's models are
on it, with the capability that the rules of `sources/boards.py` give its name. Those
the rules do not cover are listed in the run's report.

The site lists a benchmark (`Snapshot::LISTED`, `publish.LISTED`) if it has at least one estimate and
10 models, and at least 8 of them and 10% of its scores are measured. The others have no page and no API
entry, but their measured scores still help to make estimates.

Another source is an adapter in
`src/benchgap/sources/` (see its `__init__.py`; `epoch.py` is the one to read first) and an
entry in `sources.json`.

Any CSV with the seed's columns can be ingested too: `model_slug, model_name, release,
benchmark, version, label, featured, capability, unit, harness, score, data_source` (an id of
`sources.json`), `source_url, retrieved_at`, and optionally `description` (what the
benchmark is about, shown under its leaderboard's heading) and `tier`. Then
rerun `fit`, `multifit` and `gapfill` (and `crossfit`, `crossmultifit` for the
website's views): mappings are fitted automatically for every same-capability
version pair with at least 5 paired models.

## Probabilistic roadmap

The schema and code paths are laid out so probabilistic fitting can replace
the deterministic one without migration:

- `fitting.py` is a registry: a probabilistic method (e.g. Bayesian
  Michaelis-Menten via posterior sampling) registers a `fit` that returns
  params plus uncertainty, and a `predict` that returns draws.
- `mappings.params_json` can hold posterior summaries alongside point params.
- `scores.ci95_lo` / `scores.ci95_hi` are already in the schema; a
  probabilistic gapfill fills them and can store per-score posterior draws
  in `prediction_json`.
- Model selection can move from LOO-CV RMSE to out-of-sample log score once
  predictions are distributions.
- The multivariate mappings are the deterministic precursor of a joint
  model: a Bayesian network over benchmark scores would replace the
  per-target lasso feature selection and the per-direction calibrations with
  one coherent posterior, imputing every missing score with uncertainty.

## Sources

Every measured score names its source, its page there, the license, the day it was
retrieved and a quality tier, on the site and in the API. The first of these that has a score of a
model on a benchmark gives it, but a score of the frozen copy is replaced only on a board that a
source continues:

| Tier | Source | What is taken | License |
| --- | --- | --- | --- |
| independent | [Epoch AI](https://epoch.ai/benchmarks) | its own runs | CC BY 4.0 |
| | [Terminal-Bench](https://github.com/harbor-framework/terminal-bench) 4.1 | the owner's board | Apache-2.0 |
| | [Decision Index](https://huggingface.co/datasets/multimodalart/decision-index-leaderboard) | the owner's board | CC BY 4.0 |
| | [Bug Hunt Bench](https://github.com/phuryn/bug-hunt-bench) | the owner's board | MIT |
| | [SkillsBench](https://github.com/benchflow-ai/skillsbench) 1.1 | the owner's board | Apache-2.0 |
| | [ParseBench](https://github.com/run-llama/ParseBench) | the owner's verified rows | Apache-2.0 |
| | [NYT Connections benchmark](https://github.com/lechmazur/nyt-connections) | the owner's board | none stated |
| | [DeepSWE](https://deepswe.datacurve.ai/) | the owner's board | none stated |
| | [ExtractBench](https://github.com/run-llama/ExtractBench) | the owner's board | Apache-2.0 |
| | [Flutter Bench](https://flutter.dev/flutterbench) | the owner's board | CC BY 4.0 |
| | [ResearchClawBench](https://internscience.github.io/ResearchClawBench-Home/) | the owner's board | MIT |
| | [AutoRLBench](https://thinking-space.github.io/AutoRLBench/) | the owner's board | Apache-2.0 |
| | [LiveBench](https://livebench.ai/) | the owner's board | CC BY 4.0 |
| | [JevBench](https://benchmarkheaven.com/jev-models) | the owner's board | MIT |
| | [JobBench](https://job-bench.github.io/) | the owner's board | Apache-2.0 |
| | [ProgramBench](https://github.com/ProgramBench/submissions) | the owner's board | MIT |
| | [MathArena](https://matharena.ai) | the owner's board | CC BY-NC-SA 4.0 and CC BY-SA 4.0 |
| | [τ-bench](https://github.com/sierra-research/tau2-bench) | the owner's board | MIT |
| | [Vals AI](https://www.vals.ai/benchmarks) | its own runs | CC BY 4.0 |
| | [OpenRouter](https://openrouter.ai/benchmarks/gpqa-diamond) | its own runs of GPQA Diamond | CC BY 4.0 |
| vendor-reported | [MMMU](https://mmmu-benchmark.github.io/#leaderboard) | the owner's board, mostly makers' results | CC BY-SA 4.0 |
| | [SEC-bench Pro](https://sec-bench.github.io/) | the owner's board | Apache-2.0 |
| | makers' repositories on [Hugging Face](https://huggingface.co) | structured results of their own models | as each states |
| | [models.dev](https://models.dev) | what makers report of their own models | MIT |
| archived | [BenchLM.ai](https://benchlm.ai/data) | the site's scores of 31 December 2026 | CC BY-NC 4.0 |

Until the end of 2026 all scores came from BenchLM.ai. That copy is frozen: its scores stay on the
site, marked as no longer updated. Where a source continues the same board, its scores replace them;
elsewhere the sources only add the scores that are missing. A frozen score that was found to be another model's, or to
measure something else, is left out: `sources/withheld.json` lists them with the reason. Nothing new is taken from BenchLM.ai or
Artificial Analysis. The boards that Artificial Analysis ran are not in `data/baseline/` or the
branch `data`: the daily job reads them back from the site, and uses them only if they are exactly
what they were (`sources/baseline.py`). The tests'
sample of an older BenchLM.ai copy (`tests/data/seed.csv`) still has some of them.

What keeps the values good (`src/benchgap/sources/`):

- **Names** are matched exactly or through reviewed tables (`aliases/`), never by likeness. A new
  model is created on the day a source has it, if its name is clear and an independent source has it on
  two benchmarks, or on one and a second source knows it. All other names wait in the report.
- **Measurements** are not mixed: another version, harness, subset or unit is another benchmark. A source
  adds scores to a board it does not run only if those both have agree.
- **Changes** are checked against the source's last good rows: lost boards, moved scores, another unit,
  a changed license. What fails keeps its last good rows, the other sources go on, and the run
  is marked failed after the load. A score withdrawn by its source leaves the site.
- **Freshness**: the run fails if a source had no good fetch for 14 days or nothing changed for 7.

The branch [`data`](https://github.com/hollorol/benchgap/tree/data) has the sources' rows, what each
load changed (`sources/changes/`) and the last run's report, with the names and boards that wait for
a person. Measured scores can be wrong at their source, and a maker's own numbers are often
higher than an independent run's: the tiers are there to tell them apart.

### The daily job

`.github/workflows/update-data.yml` runs every day at 05:23 UTC, in nine stages that show as a graph
on GitHub:

| Job | What it does |
| --- | --- |
| prepare | restores each source's last good rows, and gets the boards that are not in the repository |
| fetch | one machine per source. One that fails or hangs costs only its own news: its last good rows are used |
| merge | puts the rows together into the seed CSV, and plans the fits that are not in the cache |
| fit | up to 16 machines share those fits. One whose time is over hands over what it has |
| accuracy | removes whole models, estimates their scores from the rest and compares. Bad estimates are not published |
| build | makes the database, and recomputes every estimate in it with separate code (`benchgap validate`) |
| rehearse | loads it into a MySQL, runs the site on it with the server's memory limit, compares every score in the API with the build, and opens every kind of page |
| publish | loads it into the site's database. The only job with the server's secrets; only in the main repository |
| report | the whole run on one page, also if it failed. The run is red if a source failed or went stale |

A step that fails before `publish` leaves the site as it was. Each job has a time limit, and the fits
of a run that was cut off are in the cache for the next one. To run it by hand:

```bash
gh workflow run update-data.yml                                # all of it
gh workflow run update-data.yml -f dry_run=true                # everything but publish
gh workflow run update-data.yml -f accept_source=livebench     # a change of a source that is too big for the checks
```

The scores pass from job to job in the Actions cache. They are never in an artifact, which anyone could
download, because some boards may not be handed on as files.

## Citation

Süli, P. P., Eigner, G., & Hollós, R. (2026). *Mind the Gap: Explicit
Cross-Benchmark Calibrations for Estimating Missing LLM Evaluation Scores*.
Research Square preprint. https://doi.org/10.21203/rs.3.rs-11552635/v1

```bibtex
@misc{suli2026mindthegap,
  title        = {Mind the Gap: Explicit Cross-Benchmark Calibrations for Estimating Missing {LLM} Evaluation Scores},
  author       = {S{\"u}li, Patrik P. and Eigner, Gy{\"o}rgy and Holl{\'o}s, Roland},
  year         = {2026},
  howpublished = {Research Square preprint},
  doi          = {10.21203/rs.3.rs-11552635/v1},
  url          = {https://doi.org/10.21203/rs.3.rs-11552635/v1}
}
```

## License

The code is licensed under the [MIT License](LICENSE), which does not cover the
benchmark data: each source's scores remain under its own license, most of them BenchLM.ai's under
CC BY-NC 4.0 (no commercial use). See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
