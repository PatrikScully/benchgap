# Handoff: continue on a local machine

Temporary notes for the branch `free-data-sources`. Delete this file before merging.

## Where it stands (1 January 2027)

- Done: ten free sources merged onto the frozen BenchLM copy, the credit of every score on the site and in the
  API, the new daily workflow, reviews and cleanup. All 389 tests pass; `test_reference_run` is skipped without a
  local `data/benchgap.db`.
- Not run yet: the workflow on GitHub itself, and a load into the real MySQL server (a local MariaDB worked).
- Done: the model-removal test, 60 models on the old and on the new data. The new data does not make the estimates
  worse. The stated errors were too small on both and are now corrected, see below.
- Checked: the new site code serves its main pages from a database loaded before this branch, so the site works
  between the merge and the first data run.

## Set up

```bash
git fetch origin && git switch free-data-sources
tar xzf benchgap-local-files.tar.gz        # sent separately, in the repository's folder; all of it is ignored by git
uv venv --python 3.12 && uv pip install -e ".[dev]" -c constraints.txt
composer install --working-dir web         # for the web tests and the site; they also need PHP 8.4 or newer
uv run pytest
```

Without the archive everything still works: `benchgap sources fetch` and `benchgap sources merge` make
`data/seed/scores.csv` again, and the first fit takes longer. The archive must not be committed: it has boards of
Artificial Analysis, which may not be in a public repository.

## The model-removal test

It removes whole models, fits everything again and compares the estimates with the real scores. 60 models in three
groups of 20, half of them released since 1 October 2026.

The same 1,253 pairs of model and benchmark, estimated from both (real scores within 1 pp of each other; 99% of all
shared ones are identical, the rest is `bug-hunt-bench`, about 5% lower in the new data):

| | mean error | median error | guessing the benchmark's average | real score within the stated error |
| --- | --- | --- | --- | --- |
| all, old data | 5.71 pp | 3.15 pp | 13.69 pp | 57% |
| all, new data | 5.51 pp | 3.00 pp | 13.78 pp | 58% |
| recent, old data | 6.27 pp | 3.83 pp | 16.06 pp | 58% |
| recent, new data | 6.03 pp | 3.49 pp | 16.17 pp | 58% |
| older, old data | 5.18 pp | 2.75 pp | 11.43 pp | 57% |
| older, new data | 5.01 pp | 2.62 pp | 11.49 pp | 58% |

The new data is better by 0.20 pp on average (95% interval over models: 0.07 to 0.33). Of the pairs, 231 got better,
202 worse, 820 stayed the same. All 1,749 estimates on the new data: mean 5.39 pp, median 3.09 pp, 58% within the
stated error. No source stands out as the cause of errors.

The worst misses are mostly calibrations on 5 to 9 shared models, often used outside the scores they were fitted on
(misses on Artificial Analysis's boards are left out of this table):

| model | benchmark | real | estimate | stated error | shared models |
| --- | --- | --- | --- | --- | --- |
| gemini-4-neon | scale-ai4sci | 14.3% | 100% | 2.2 pp | 6 |
| gpt-6-3-astra | vals-srebench | 82.1% | 4.2% | 6.9 pp | 6 |
| muse-spark-1-3 | osworld2 | 66.9% | 19.4% | 3.1 pp | 6 |
| qwen3-5-122b-a10b | nyt-connections | 51.7% | 4.4% | 6.6 pp | 9 |
| grok-4-1-fast-reasoning | nyt-connections | 87.4% | 41.7% | 9.6 pp | 7 |

To run it again (`${!g}` needs bash; 2 to 4 minutes a group on 32 cores):

```bash
A=claude-mythos-5-2,gemini-4-carbon,gpt-6-2-sol,inkling-2-small,pplx-decider-flash-v1-2,mistral-5-flash,drex-max,gpt-6-2-astra,claude-sonnet-5-6,muse-spark-open,qwen3-235b-a22b,nemotron-3-5-bolt-e4b-bf16,mistral-medium-3-5-128b,muse-glimmer-1-5-30b,qwen3-5-122b-a10b,glm-5,qwen3-6-plus,grok-4-3,muse-spark-1-3,lfm2-5-vl-3b
B=ripple-65b-preview,hy4-flash,longcat-2-5,lfm3-1-7b,minimax-m4,step-5,minimax-m3-1-flash,ernie-5-5-flash-preview,deepseek-v4-1-flash-1214,gpt-6-3-astra,interfaze-beta,nemotron-3-nano-omni-30b-a3b,kimi-k2-5,deepseek-v3-1,ternary-bonsai-2-27b,claude-opus-4-7,mimo-v2-5,grok-4-1-fast-reasoning,gpt-5-2-codex,inkling
C=gemini-4-neon,gemini-4-argon,hy4,elephant-1,qwen4-35b-a3b,gemini-4-hydrogen,claude-haiku-5-5,claude-opus-5-6,nemotron-3-5-super-vl-120b-a12b,lfm2-5-24b-a2b,deepseek-v3,gemini-1-5-flash,claude-mythos-5-1,spark-x2-6-4b,claude-haiku-4-5,ling-3-1-flash,nemotron-ultra-253b,fastino-glide-v1-2,claude-opus-4-6-thinking,claude-3-7-sonnet-thinking
for g in A B C; do
  uv run python scripts/model_removal_test.py --models ${!g} --cache .fit-cache --output data/seed/new-$g.json
done
```

### The stated errors (done)

The ± of an estimate is now made by `web/src/StatedError.php`, which explains the formula. `s` is the leave-one-out
error of the calibration in pp, `n` the models it was fitted on:

    ± = 0.87 * sqrt(s^2 + 1.7^2) * (1 + 4.2 / n)

Fitted on two groups and tested on the third, in turn:

| real score within the stated error | all | recent | older | below 8 models | extrapolated | median stated error |
| --- | --- | --- | --- | --- | --- | --- |
| before (`s` itself) | 58% | 57% | 59% | 44% | 50% | 4.0 pp |
| a fixed factor (1.18) | 65% | 64% | 65% | 52% | 54% | 4.7 pp |
| the formula | 68% | 66% | 71% | 66% | 62% | 5.2 pp |

- No estimate changed, and the confidence levels still go by `s`.
- Within twice the ± are 89%, not the 95% of a normal distribution: the worst misses above stay unforeseen.
- `scripts/model_removal_test.py` measures the ± shown, so `within_stated_error` should now be near 0.68.
- The daily report flags a new score that is 15 pp and twice the ± from the estimate (it was three times `s`).

## Decide and do

1. **Before 7 January 2027, 05:28 UTC:** merge upstream and run "Update the data" by hand. The full harness-tax
   history is only in the Actions cache there, and GitHub deletes a cache that was not used for 7 days. It was last
   read on 31 December at 05:28 UTC; the failed run of 1 January did not read it. Watch that first run.
2. Artificial Analysis's boards stay on the site, read back from it; the switch to leave them out is gone. The
   draft letter to them is in `data/seed/permission-emails.md` (local only).
3. Vals AI's data is tagged CC BY 4.0, but its pages say "All rights reserved": ask them to confirm.
4. 21 models wait under `proposed_models` in `src/benchgap/sources/aliases/shared.json`; move the good ones to `approved_models`.
5. `tests/data/seed.csv` has had some Artificial Analysis rows since before this branch: keep or replace them.
