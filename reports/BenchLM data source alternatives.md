# Keep benchgap.net current without BenchLM

**Freeze the 31 December 2026 BenchLM copy as a dated baseline, add new scores every day from free licensed sources, and ask BenchLM and Artificial Analysis for free permission to republish.** This keeps the site updating automatically at no cost, but it is not a full replacement, and I found no free source that is. The two cleanest sources, Epoch AI's own test runs and models.dev, currently hold **935 of the site's 8,935 measured scores (about 10%)**. All the sources tested together hold **1,211 (about 14%)**. Older scores can stay online with their date, but new models will have fewer measured scores, and so fewer estimates, than before. The main legal questions are whether the frozen copy may keep showing scores that BenchLM took from others, especially Artificial Analysis (about a quarter of the data), and whether the MIT label on models.dev covers the scores in it. This is information, not legal advice. Position as of 1 January 2027.

## The daily job fails because BenchLM closed the export

BenchLM's download address now answers "410 Gone" with the message that the public export has been retired ([BenchLM](https://benchlm.ai/data/models.json)). Retrying will not help. The job stops at its download step, before it loads anything on the server, so the site should keep showing its last data, which BenchLM generated at 05:27 UTC on 31 December.

BenchLM's own alternatives do not fit a free public site with an API:

- **Free plan:** it bars redistributing the feed, and displaying BenchLM-owned data in a customer-facing product ([terms](https://benchlm.ai/terms#data-access)).
- **Commercial plan, $149 a month:** it allows display, but redistribution through an API still needs a separate written agreement ([terms](https://benchlm.ai/terms#data-access)).
- **Free embeds:** these are allowed on any site with the credit visible ([embed page](https://benchlm.ai/embed)). They show BenchLM's own rankings and supply no data for calibration.

## The old copy can stay, within limits

BenchLM says copies downloaded before the change "retain their irrevocable grant" under CC BY-NC 4.0 ([terms](https://benchlm.ai/terms)). The licence itself says that ending distribution does not end the licence. It allows sharing and adapting the data for non-commercial purposes, with credit and a note of any changes ([licence text](https://raw.githubusercontent.com/creativecommons/cc-legal-tools-data/main/docs/licenses/by-nc/4.0/legalcode.en.html)). In practice, the baseline can stay on the site and in the API if both remain non-commercial and attributed.

Two limits matter:

- **Timing.** The change is dated 31 December with no hour given. Keep proof of when the last copy was downloaded. If that cannot be shown, a 30 December copy, if one exists, is the safer baseline.
- **Other people's rights.** BenchLM could only license rights it held. The baseline includes **2,215 Artificial Analysis scores (25%)** and 415 from Vals AI. Whether the Artificial Analysis rows may stay is a question for a lawyer or for Artificial Analysis.

New scores should come from the original publishers, not from BenchLM's pages. BenchLM prohibits scraping and mirroring ([terms](https://benchlm.ai/terms)), and EU database law may add a separate risk. I saw the EU case law only in search summaries.

## Free sources cover 10–14% of today's scores

"Overlap" below means the same model and the same benchmark appear in both places. Names were matched simply, so better matching would raise the figures. An overlap does not guarantee an equal score: 438 of 448 Epoch pairs agreed within 0.6 points, and 441 of 504 models.dev pairs had the same value.

| Source | Licence | Free automatic access | Overlap with the site | Use |
|---|---|---|---|---|
| [Epoch AI, own runs](https://epoch.ai/data/benchmark_data.zip) | CC BY: reuse with credit ([terms](https://epoch.ai/benchmarks/use-this-data)) | Yes: one ZIP, no key, updated 1 January | **448** | **Start here** |
| [models.dev](https://github.com/sst/models.dev) | MIT for the repository; nothing separate about the scores | Yes: public repository, updated 1 January | 504 found; **487** counted in the total | **Start here**, without the 77 entries sourced from Artificial Analysis |
| Epoch AI, external files | Each original publisher's licence applies | Yes: same ZIP | 165 in seven files | Add file by file once each licence is checked |
| [Hugging Face leaderboards](https://github.com/huggingface/hub-docs/blob/main/docs/hub/leaderboard-data-guide.md) | None found | Yes: no key for the four boards tested | 154 | Hold: self-reported, and one unverified entry claims 100 on GPQA |
| [Vals AI](https://www.vals.ai/benchmarks/terminal-bench-4) | CC BY 4.0 confirmed on three boards: LiveCodeBench, Terminal-Bench 4.0 and 4.1 | Public pages only; no data feed confirmed, so fragile | Not measured | Good second step, mainly Terminal-Bench 4.1 |
| [JevBench](https://github.com/fstandhartinger/jevbench) | MIT | Yes: JSON, but the path changes by version | Not measured; at most 89 | Optional addition |
| [ParseBench](https://raw.githubusercontent.com/run-llama/ParseBench/main/leaderboard.csv) | Apache 2.0 for the repository | Yes: CSV | Not measured; at most 67 | Optional addition |
| [LiveBench](https://github.com/LiveBench/LiveBench) | CC BY 4.0, explicitly including APIs | File address for the current version not found | 0: would add new benchmarks | Later |
| [Every Eval Ever](https://huggingface.co/datasets/evaleval/EEE_datastore) | MIT for the collection; original terms still apply to each record | Yes: updated 1 January | Not measured | Later, approved collections only |

Duplicates are removed from the totals: Epoch's own runs plus models.dev give **935**, adding Epoch's external files gives **1,088**, and adding Hugging Face gives **1,211**. The full set touches 167 models and 75 benchmarks. Vals AI, JevBench and ParseBench are not included, nor are new models or benchmarks that these sources would add.

**What visitors will notice.** The estimates are calculated from each model's own measured scores. With fewer of those, a new model will show more gaps and may not appear on some leaderboards. Coverage will also be uneven: models.dev already has GPT-6.3 Astra, Gemini 4 Carbon and Claude Fable 5.2, but no scores yet for Claude Opus 5.6 or Sonnet 5.6. The Artificial Analysis columns will stop growing. So will the five Vals AI columns, which search summaries of Vals's pages describe as no longer run on new models.

## What the owner should do, in order

1. **Secure the 31 December data now.** The repository does not store the downloaded files, so the server's database may be the only copy. Back it up, along with the job log, download time and any saved licence page. Also rescue the harness-tax history, which the daily job keeps only in GitHub's cache. As I recall, GitHub deletes caches unused for about a week; I could not check this.
2. **Label the baseline.** Show "BenchLM data, frozen 31 December 2026" on the site and in the API. Keep the credit, the non-commercial notice and a note of changes. Keep the site free of adverts and paid access, and replace any "refreshed daily from BenchLM" wording.
3. **Record the origin of every score.** Store source, link, licence, retrieval date and who ran the test. This allows one publisher's rows to be removed if they object. Treat estimates that use the baseline as non-commercial too.
4. **Replace the BenchLM download with Epoch's own runs, then models.dev.** Stop calling BenchLM. Use one table of model names, set unknown names aside for review, and remove duplicates.
5. **Keep different tests separate.** Only 14 of 29 shared models agree between Epoch's GPQA Diamond and the site's, so Epoch's needs its own column. Do not add new runs to old Artificial Analysis columns.
6. **Make failures harmless.** If one source is down or looks wrong, keep its last good data, update the others, and show each source's last update date.
7. **Send two permission requests.** Only the owner can do this.
   - **BenchLM** (hello@benchlm.ai): ask for free, attributed, non-commercial display and API redistribution.
   - **Artificial Analysis**: ask whether existing scores may stay, whether new ones may be added, and whether estimates may be derived from them. Every Eval Ever reports that it [received permission](https://github.com/evaleval/every_eval_ever/blob/main/every_eval_ever/adapters/README.md) to collect from the Artificial Analysis website, so asking is realistic. That permission does not extend to benchgap.
8. **Expand carefully.** Next, ask Vals AI for an export or permission for daily collection, then test JevBench and ParseBench. Add Epoch's external files only after checking each licence.

Steps 1–6 do not depend on anyone's reply. If BenchLM agrees, its feed can return as one more source.

## Do not use these without permission

- **BenchLM pages, text mirrors or the Free-plan feed** for republication.
- **BenchLM mirrors on GitHub** as a source of updates. A mirror cannot license data published after the change.
- **Artificial Analysis website or API.** Its site terms limit use to "personal, noncommercial use" and bar redistribution, scraping and building a similar product ([terms](https://artificialanalysis.ai/docs/legal/Terms-of-Use.pdf)). Search summaries say the free API offers only summary indices, for internal use ([API page](https://artificialanalysis.ai/data-api)).
- **Artificial Analysis data arriving through others.** This includes Epoch's `critpt`, `scicode` and `aa_omniscience` external files, the tagged models.dev entries, and the `artificial-analysis-llms` collection in Every Eval Ever.
- **[ai-bench](https://github.com/dgrieser/ai-bench).** It has no licence file, and much of its data comes from Artificial Analysis.
- **[llm-stats.com](https://llm-stats.com/developer).** Search summaries say redistribution needs a commercial contract.
- **Boards with no confirmed data licence,** such as Decision Index, Gert Labs, NYT Connections and Scale's leaderboards. ARC Prize's site terms also appear restrictive, based on a search summary.

## How sure each point is

| Status | Points |
|---|---|
| **Checked directly** | BenchLM's shutdown and terms; the CC BY-NC text; Epoch's file and licence; models.dev's contents and licence; the overlap counts; the Hugging Face access test; licence tags on three Vals AI boards; Artificial Analysis's site terms |
| **Search summaries only** | Artificial Analysis's API limits and data-platform terms; the status of Vals AI's older boards; llm-stats and ARC Prize terms; EU case law |
| **Not established** | Overlap with Every Eval Ever, Vals AI, JevBench and ParseBench; whether Vals AI has a usable data feed (one project's documentation mentions one); how quickly each source adds new models |
| **Legal questions to confirm** | Whether the 31 December download was in time; whether Artificial Analysis rows in the baseline, and estimates made from them, may stay; whether models.dev's MIT licence covers scores gathered from others; whether EU database rights apply |

## Conclusion

The practical change is from one broad supplier to several narrow ones. That means less coverage, but each score will have a known origin and no single shutdown can stop every update. Permission matters more than finding further datasets: Artificial Analysis alone supplied about a quarter of the scores, more than all the tested free sources combined.
