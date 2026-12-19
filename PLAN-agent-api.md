# Plan: make benchgap easy for AI agents to query

## Why agents struggle today

Measured on the live site, 2026-12-19:

- **Agents don't find the API.** They fetch an HTML page and convert it to text,
  which drops the `<head>`. The Markdown and llms.txt pointers live only there,
  so the page body tells them nothing about the API.
- **Every list is bigger than an agent's fetch tool keeps** (typically a few
  tens of KB):

  | File | Size |
  |---|---|
  | `models.json` | 175 KB |
  | `benchmarks.json` | 309 KB |
  | `scores.json` | 13.4 MB |
  | `llms-full.txt` | 2.7 MB |
  | `llms.txt` | 32 KB |

- **There's no lookup by name.** To get one score you need the exact model slug
  and the exact benchmark key, and both are buried in those big lists.
- **Wrong guesses are dead ends.** `models/gpt5.json`, `models` (no `.json`) and
  `benchmarks/swe-bench.json` all return `{"message": "404 Not Found"}` and
  nothing more. `?q=` is ignored.
- **Some benchmark keys break when used as URLs.** For example
  `terminal-bench#terminal-bench-2-0/current`: an agent that pastes the key into
  `curl` sends everything after `#` as a URL fragment, so the request becomes
  `/benchmarks/terminal-bench` and returns 404.

## The fix in one line

Add one forgiving search endpoint, and tell agents about it everywhere they look.

## Rule: search shows only what the website shows

- **Only listed models and benchmarks** (`listed: true`) are matched and
  returned: what the site's pages show. Unlisted ones answer as not found.
- **Only fields a visitor can see on the site:** the score, measured or
  estimated, and for an estimate its confidence, error (± pp), the reasons for
  its level and the measured score it came from (the hover card). Nothing else
  from the data, such as mapping internals or curve parameters.

---

## Step 1: `GET /api/v1/search`

New route in `web/serve.php`, new public method `Api::search(array $query)` in
`web/src/Api.php`.

### Parameters (all optional, at least one required)

| Param | Meaning |
|---|---|
| `model` | model name or slug, loosely matched (`gpt 5`, `GPT-5`, `gpt5`) |
| `benchmark` | benchmark label or name, loosely matched (`swe bench verified`, `GPQA Diamond`); no version means the current one |
| `limit` | how many rows a leaderboard returns; default 50, maximum 500 |

### Matching (same rules for models and benchmarks)

0. **Only listed models and benchmarks are candidates** (see the rule above).
1. **Normalize** the query and every candidate: lowercase, keep only `a-z0-9`.
   - Model candidates: `slug` and `name`.
   - Benchmark candidates: `name`, `key` and `label`.
2. **An exact match wins.** If exactly one candidate equals the query, use it,
   even when longer names also contain it (`gpt-5` beats `gpt-5-mini`).
3. **Otherwise look for substrings.** Collect the candidates that contain the
   query.
   - One hit: use it.
   - Several hits: answer **300** with the list (see below).
   - No hits: answer **404** with the 5 closest names by Levenshtein distance.

### Responses: small and flat, a few KB at most

**`?model=gpt-5&benchmark=swe-bench-verified`**, one score:

```json
{
  "model": {"slug": "gpt-5", "name": "GPT-5", "url": ".../models/gpt-5.json"},
  "benchmark": {"key": "swe-bench-verified/current", "label": "SWE-bench Verified", "url": "..."},
  "score": 0.749, "source": "measured", "confidence": null, "error_pp": null,
  "reasons": null, "from": null
}
```

**`?model=gpt-5`**: the model plus one compact row per listed benchmark:
`{benchmark, label, score, source, confidence, error_pp}`. An estimate also
carries `reasons` and `from` (the measured score it was estimated from, as on
the site's hover card). No method details or mapping ids.

**`?benchmark=gpqa diamond`**: the benchmark plus its top `limit` rows:
`{rank, model, name, score, source, confidence, error_pp}`.

**Ambiguous (300):**

```json
{"error": "ambiguous", "param": "benchmark", "query": "swe bench",
 "matches": [{"key": "swe-bench-verified/current", "label": "SWE-bench Verified", "search": "/api/v1/search?benchmark=swe-bench-verified"}, "..."],
 "hint": "Repeat the request with one of the matches."}
```

**Not found (404):** the same shape, with `"error": "not_found"` and
`"did_you_mean"` in place of `"matches"`.

Every `search` link in a response uses the slug or name. A benchmark key that
contains `#` never needs to go into a URL.

## Step 2: helpful API 404s

In the 404 handler in `web/serve.php`, for paths under `/api/v1/`:

- Return the endpoint list, `"search": "/api/v1/search?model=…&benchmark=…"`
  and `"docs": "https://benchgap.net/api.md"`.
- On `models/{x}.json` or `benchmarks/{x}/…`, also add `did_you_mean`, using
  the matcher from step 1.

## Step 3: tell agents about it, without humans seeing it

| Where | What | Seen by humans? |
|---|---|---|
| `Pages::result()` (the plain-HTML summary in `<main>` on every page) | One `<p>`: "AI agents: query scores at `/api/v1/search?model=…&benchmark=…` (examples: `/api.md`)." | No. It is hidden while `app.js` boots and then replaced. People see it only if JavaScript fails (the 4 s fallback). |
| `Pages::llms()` | A new `## Query the API` section right under the facts line, with 3 example URLs. The API moves above Pages. | No |
| `Pages::apiPage()` (the `/api` page and `/api.md`) | A "Search" section with the 3 examples and one sample response | Yes, on purpose: it is useful to developers too |
| `Api::index()` | Add `"search"` to `endpoints` | No |

## Step 4: OpenAPI and tests

- `web/api/v1/openapi.json`: add the `/search` path with its parameters and its
  200, 300 and 404 schemas.
- `tests/test_web.py`:
  - `test_search_exact`: `model=gpt5`-style queries resolve; an exact slug beats
    a substring.
  - `test_search_ambiguous_and_missing`: 300 returns `matches`; 404 returns
    `did_you_mean`.
  - `test_search_single_score`: the result equals the matching row of
    `models/{slug}.json`.
  - `test_search_small`: each response stays under about 20 KB.
  - `test_search_shows_only_the_site`: an unlisted model or benchmark is not
    found; no response carries a field outside the allowed list.
  - `test_api_404_hints`: an unknown API path names `search` and the docs.
  - `test_agent_hint_on_pages`: the hint is in every page's `<main>`, in
    llms.txt and in `/api.md`.
  - Extend `test_api_is_described_everywhere` for the new endpoint.

## Step 5: check it with a real agent after deploy

Give a fresh agent only "benchgap.net" and three questions:

1. What is GPT-5's SWE-bench Verified score?
2. What are the top 5 models on GPQA Diamond?
3. Is Claude's Terminal-Bench 2.0 score measured or estimated?

Pass: each is answered with one or two search calls and no scraping.

---

## Not now (revisit only if step 5 still shows trouble)

- Filters on the existing endpoints (`scores.json?model=…`) and `?fields=`
- Markdown in response to `Accept: text/markdown`
- Making benchmark keys URL-safe (removing `#`). That is a breaking change to
  v1, and search makes it unnecessary for agents.
- Shrinking llms.txt by moving the leaderboard list into a linked file

## Open question

The existing v1 endpoints already return more than the site shows: 276 of the
545 benchmarks and 20 of the 658 models are unlisted (`listed: false`), and
scores carry method names and mapping ids. Search follows the rule above.
Should v1 be narrowed to the same rule? That would be a breaking change for
any current API user, so it is a separate decision.

## Size

About 150–200 lines of PHP (mostly the matcher and `Api::search`), about 40
lines of OpenAPI and about 80 lines of tests. One branch, one PR.
