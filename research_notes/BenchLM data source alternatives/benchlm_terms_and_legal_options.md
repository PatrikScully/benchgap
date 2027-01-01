# BenchLM after the licence change: terms and lawful options

*Information, not legal advice. Position as of 1 January 2027. Priority applied: free of charge and automatically updating.*

*Verification labels used below:*
- **[read]**: the primary page or text was read directly for this note.
- **[search summary]**: taken from a search-engine summary of the linked page. The page was not opened, so check wording before quoting.
- **[recall]**: the researcher's background knowledge, not confirmed from any source here. It appears only under Inferences or Gaps.

## Bottom line: which options are free, lawful and self-updating?

### Takeaway
No BenchLM route is free, self-updating, and allows the scores to be shown on the site and served from its API. The workable free design is to freeze the last CC BY-NC copy as a labelled baseline and take all new scores from original publishers under their own terms. A free written permission from BenchLM is worth asking for, but it cannot be assumed.

### Cited Findings

| Route | Cost | Self-updating? | Public site? | Public JSON API? | Basis |
|---|---|---|---|---|---|
| Keep the last CC BY-NC copy | Free | No (frozen) | Yes, NonCommercial and attributed | Yes, NonCommercial and attributed | [BenchLM terms](https://benchlm.ai/terms#data-access); [CC BY-NC 4.0 legal code](https://raw.githubusercontent.com/creativecommons/cc-legal-tools-data/main/docs/licenses/by-nc/4.0/legalcode.en.html) [read] |
| Collect new scores from original publishers | Free where the publisher's terms allow | Yes | Per publisher | Per publisher | [BenchLM terms](https://benchlm.ai/terms#data-access) do not limit rights held under an independent licence [read] |
| BenchLM iframe embeds | Free, commercial or not | Yes | Yes, as an iframe with the credit kept | No, gives no data | [Embed page](https://benchlm.ai/embed) [read] |
| Quote individual findings with a link | Free | Manual | Yes | Not a bulk route | [BenchLM terms](https://benchlm.ai/terms) [read] |
| BenchLM Data Free plan (1,000 reads a month) | Free | Yes | No for BenchLM-owned data | No | [Access page](https://benchlm.ai/md/data/access.md) [read] |
| Written permission from BenchLM | Unknown, could be asked for free | Yes, if granted | By agreement | By agreement | Redistribution needs a [separate written agreement](https://benchlm.ai/terms#data-access) [read] |
| Scrape BenchLM pages or Markdown mirrors | n/a | n/a | Prohibited by the terms | Prohibited by the terms | [BenchLM terms](https://benchlm.ai/terms) [read] |
| Data Pro, $29/mo | Paid | Yes | No | No | [BenchLM terms](https://benchlm.ai/terms#data-access) [read] |
| Commercial, $149/mo | Paid | Yes | Yes, "Data by BenchLM" | No | [BenchLM terms](https://benchlm.ai/terms#data-access) [read] |

### Inferences
- Suggested order:
  1. Freeze and label the 31 December baseline.
  2. Build direct collectors for openly licensed publishers.
  3. In parallel, the user could ask BenchLM for a free non-commercial or academic redistribution grant. Only the user can send that request.
  4. Optionally add a BenchLM embed for a live overall ranking.
- The embed shows BenchLM's own composite scores, not the per-benchmark scores the site is built on. It supplements the site and does not replace the data feed.

### Gaps
- Which publishers permit free reuse, board by board, was outside this note's scope.

## What do BenchLM's terms, access page and API reference say?

### Takeaway
A per-model, per-benchmark results endpoint exists and is on every plan, including Free. Free and Data Pro output may only be used for internal analysis. No academic, open-source or non-commercial programme appears on the pages read.

### Cited Findings

**Licence change and grandfathering** (terms "Last updated: December 31, 2026")
- "BenchLM ended blanket CC BY-NC 4.0 licensing for the website catalog prospectively on December 31, 2026. Copies already downloaded under the prior CC BY-NC 4.0 grant before this change took effect retain their irrevocable grant under that license." — [Terms](https://benchlm.ai/terms) [read]
- The data page repeats this and adds "underlying publisher licenses and notices continue to apply". — [Data page](https://benchlm.ai/data) [read]
- `/data/models.json` returns HTTP 410 with error code `public_export_retired` and a pointer to the authenticated service. — [models.json](https://benchlm.ai/data/models.json) [read]

**What is prohibited and permitted**
- "You may not scrape the website, mirror the compiled dataset, disrupt the service, evade technical limits…" — [Terms](https://benchlm.ai/terms) [read]
- "By using the site, you agree to these terms." — [Terms](https://benchlm.ai/terms) [read]
- Free and Data Pro "do not grant permission to scrape the website, mirror the dataset, redistribute the feed, or display BenchLM-owned data in a customer-facing product." — [Terms](https://benchlm.ai/terms#data-access) [read]
- Commercial "includes attributed display of covered BenchLM scores, rankings, and prices in your website, application, or client reports". "Resale, redistribution through an API, and distribution of raw downloadable feeds require a separate written agreement". — [Terms](https://benchlm.ai/terms#data-access) [read]
- Reading, linking and quoting individual findings with attribution and a link stay free. Official embeds are free on any site while the credit stays visible. — [Terms](https://benchlm.ai/terms) [read]
- Markdown mirrors under `/md/*` "remain publicly accessible". The page states this as availability and gives no licence to harvest them. — [Data page, Markdown](https://benchlm.ai/md/data.md) [read]

**Independently licensed publisher measurements**
- "Independently licensed publisher material retains its original permissions and obligations." Only two are named: Epoch AI measurements (CC BY 4.0) and "the available BullshitBench v2 CSV measurements" (MIT). — [Terms](https://benchlm.ai/terms#data-access) [read]
- "These terms do not limit rights you hold under an independent license or applicable law." — [Terms](https://benchlm.ai/terms#data-access) [read]
- "Access does not grant rights to every upstream benchmark dataset." — [Terms](https://benchlm.ai/terms#data-access) [read]
- The query reference names GPQA Diamond, SWE-bench Verified and FrontierMath as evaluated by Epoch AI. BullshitBench v2 is one pinned snapshot with 0–2 judge ratings and refusal rates. — [Query reference](https://benchlm.ai/data/access#query-reference) [read]

**Endpoints relevant to raw scores** (all from the [access page, Markdown](https://benchlm.ai/md/data/access.md)) [read]

| Endpoint | Plan | Content |
|---|---|---|
| `GET /v1/benchmarks/results/current` | Free | "All admitted current source results, with native units and exact profiles". Filter by category, model name, or who ran the test |
| `GET /v1/benchmarks/results/coverage` | Free, uses no read | Boards, row counts, metrics, units and source terms |
| `GET /v1/benchmarks`, `GET /v1/models` | Free | Catalogues. A catalogue label does "not establish result coverage" |
| `GET /v1/history/benchmark_history` | Data Pro | Cleared measurements. "this is not every score on the website" |
| `GET /v1/export/snapshot.ndjson` | Commercial | Daily bulk **router** snapshot |

- Sources listed for current results: 141 Arena leaderboards, Epoch AI, BullshitBench v2, provider model-card tables, and lab-reported results on separate unranked boards. — [Access page](https://benchlm.ai/md/data/access.md) [read]
- Some benchmarks the site uses are absent from the service. The 21 December 2026 changelog says CritPt and FrontierCode, "for example", have no Data result board and their scores are "on its BenchLM page only". — [Access page](https://benchlm.ai/md/data/access.md) [read]
- The router snapshot is described as ranked models with BenchAlign scores, prices, speed and readiness checks. It is not described as containing per-benchmark raw scores. — [Access page](https://benchlm.ai/md/data/access.md) [read]

**Limits**
- Free: 1,000 reads a month, 30 requests a minute. Data Pro: 25,000 and 60. Commercial: 100,000 and 60. — [Access page](https://benchlm.ai/md/data/access.md) [read]
- One successful data page is one read. Coverage checks, usage checks and failed queries are free. — [Access page](https://benchlm.ai/md/data/access.md) [read]
- Model pages show 7,643 results for 638 models. Developers published 47% of them, benchmark leaderboards 44%, and others 9%. — [Score sources](https://benchlm.ai/md/score-sources.md) [read]
- BenchLM does not run benchmarks: "Each number was published by someone else". — [Score sources](https://benchlm.ai/md/score-sources.md) [read]

**Special programmes**
- No academic, student, open-source or non-commercial tier was found in the terms, data, access, embed or contact pages. — [Terms](https://benchlm.ai/terms), [Data](https://benchlm.ai/data), [Access](https://benchlm.ai/data/access), [Embed](https://benchlm.ai/embed), [Contact](https://benchlm.ai/contact) [read]
- Custom redistribution requests go to the contact page or hello@benchlm.ai. — [Access page](https://benchlm.ai/md/data/access.md) [read]

### Inferences
- **Reads for a daily sync:** the page size of the current-results endpoint is not known. If the service returned only the 7,643 rows shown on model pages, one sync would take about 77 reads at 100 rows a page, 31 at 250, or 16 at 500.
- A 1,000-read month allows about 32 reads a day. Free would therefore need roughly 240 or more rows a page, and the real row count is probably higher because of the 141 Arena boards.
- Read volume is not the deciding limit in any case. The Free plan's licence bars public display and redistribution of BenchLM-owned data.
- **Free plan, narrow lawful use:** internal checks, such as spotting new benchmarks or comparing values against directly collected ones. The no-read coverage endpoint shows each board's source terms, which would help plan collectors.
- **Openly licensed rows:** the terms suggest Epoch and BullshitBench rows obtained through BenchLM keep their open licences. Collecting them from the publisher is cleaner, because it avoids argument over BenchLM's selection, matching and added text.
- "Customer-facing product" is undefined. A free academic site might argue it has no customers, but the ban on redistributing the feed has no such qualifier and would still catch a public JSON API.
- Even Commercial would not cover the present site, because its API redistributes scores.

### Gaps
- The network policy refused `data.benchlm.ai`, so the OpenAPI file was not read. Unknown: page size, full board list, and whether Artificial Analysis or Vals AI rows are served. The file is at https://data.benchlm.ai/openapi.json.
- No account was created, so live coverage was not checked.
- "Covered" BenchLM scores in the Commercial grant is not defined on the pages read.

## Does CC BY-NC 4.0 permit continued use of the 31 December copy?

### Takeaway
Yes, for NonCommercial use with attribution. Sharing it on the site and through the API, and publishing adaptations, all fall within the grant, and the licensor stopping distribution does not end it. The remaining points to manage are same-day timing evidence, upstream publishers' rights, and staying NonCommercial.

### Cited Findings
All quotations are from the [CC BY-NC 4.0 legal code, Creative Commons' own GitHub copy](https://raw.githubusercontent.com/creativecommons/cc-legal-tools-data/main/docs/licenses/by-nc/4.0/legalcode.en.html) [read].

- **Section 2(a)(1), the grant:** a "worldwide, royalty-free, non-sublicensable, non-exclusive, irrevocable license" to "reproduce and Share the Licensed Material, in whole or in part, for NonCommercial purposes only" and to "produce, reproduce, and Share Adapted Material for NonCommercial purposes only".
- **"Share"** means providing material to the public "by any means or process", including so that people may access it "from a place and at a time individually chosen by them".
- **Section 2(a)(4):** rights may be exercised "in all media and formats whether now known or hereafter created". Technical modifications are allowed and never by themselves produce Adapted Material.
- **Section 2(a)(5), downstream recipients:** every recipient "automatically receives an offer from the Licensor". You may not impose additional terms or technological measures that restrict recipients' licensed rights.
- **Section 3(a), attribution:** keep supplied creator, copyright, licence and disclaimer notices and a link. Indicate modifications, and state and link the licence.
- **Section 4, database rights:** 2(a)(1) "grants You the right to extract, reuse, reproduce, and Share all or a substantial portion of the contents of the database for NonCommercial purposes only". If you include a substantial portion in your own database, that database "(but not its individual contents) is Adapted Material". Section 3(a) attribution applies.
- **Section 6(a)–(b):** breach terminates the licence automatically. It is reinstated if cured within 30 days of discovering the violation.
- **Section 6(c):** the licensor may "stop distributing the Licensed Material at any time; however, doing so will not terminate this Public License."
- **Section 8(a):** the licence does not restrict any use "that could lawfully be made without permission".
- **NonCommercial** means "not primarily intended for or directed towards commercial advantage or monetary compensation".
- **Limit of the grant:** Licensed Rights cover only rights "that the Licensor has authority to license".

On NonCommercial in practice:
- The test turns on the character of the use and not on the identity of the user. — [Mississippi State University guide](https://guides.library.msstate.edu/c.php?g=774342&p=11177568) [search summary]
- Someone already relying on a CC licence can keep doing so after the licensor changes their mind. — [University of Minnesota Libraries](https://www.lib.umn.edu/services/copyright/creative-commons) [search summary]

### Inferences
- **University link:** this helps show non-commercial purpose but does not settle it. Advertising, paid API tiers, sponsorship tied to the data, or use in a commercial service would raise risk. An ad-free, free-to-use site and API looks comfortably NonCommercial.
- **API users are bound too.** Responses should carry the licence, attribution, retrieval date and a "modified" flag. The MIT licence should be stated to cover code only.
- **Estimates:** individual numbers computed by the project may not be Adapted Material in the strict sense. The safer course is to release estimates derived from the BenchLM baseline as NonCommercial with attribution.
- **Descriptions:** BenchLM's benchmark descriptions are prose and more likely to attract copyright than scores. Old ones are covered by the baseline licence. New ones should be written independently.
- **Upstream rights:** the licence could not pass on rights BenchLM did not hold. Rows originating with other evaluators may carry separate restrictions, even inside the old copy.
- **Same-day wrinkle:** the grandfather clause protects copies downloaded "before this change took effect", and the change is dated only "December 31, 2026", without a time or time zone.
  - A copy successfully fetched from the official URL while the licence notice was still shown has a strong claim to the grant.
  - The weak case is a fetch made after the new terms went live but before the 410 began.
- **Evidence to keep:** job logs with UTC times, HTTP status and headers, file hashes, any licence text inside the files, and a saved copy of the licence page if one exists.
- **Fallback:** use the 30 December copy as the official baseline if the 31 December timing cannot be shown. It would avoid the date question at the cost of about one day of data.
- **No new grant for later data:** anything obtained from BenchLM after the change is outside the CC licence. Keep the frozen baseline separate from new rows, with provenance on each row.

### Gaps
- The exact hour the terms changed and the 410 began was not established.
- Creative Commons' FAQ and NonCommercial interpretation page could not be opened (network policy).
- Whether the local 31 December files contain a licence notice was not checked.

## How do EU database rights treat scraping BenchLM versus collecting from original publishers?

### Takeaway
Scraping BenchLM carries contract risk and possible database-right risk. Collecting the same facts from the original publishers avoids BenchLM's rights altogether, but each publisher's own database right and terms must then be checked.

### Cited Findings
- **Article 7(1), threshold:** the sui generis right is reserved for databases needing a qualitatively or quantitatively substantial investment. — [C-762/19 CV-Online, ipcuria](https://ipcuria.eu/case?reference=C-762%2F19) [search summary]
- **Article 7(5):** "repeated and systematic extraction and/or re-utilization of insubstantial parts" is not permitted where it conflicts with normal exploitation or unreasonably prejudices the maker's legitimate interests. — [Directive 96/9/EC, EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=celex:31996L0009) [search summary]
- **Article 9:** allows extraction for illustration for teaching or scientific research, with the source indicated and to the extent justified by the non-commercial purpose. — [Directive 96/9/EC, EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=celex:31996L0009) [search summary; the article number is from recall]
- **Article 11, who is protected:** makers or rightholders who are nationals of a Member State or have their habitual residence in the Community. — [Directive 96/9/EC, EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=celex:31996L0009) [search summary]
- **British Horseracing, C-203/02 (2004):**
  - The right protects investment in seeking out and collecting existing independent materials. — [5RB](https://www.5rb.com/case/british-horseracing-board-v-william-hill/) [search summary]
  - Resources used to create the data do not count. A quantitatively small part can still be substantial if it represents significant investment. — [ipcuria](https://ipcuria.eu/case?reference=C-203%2F02) [search summary]
- **Innoweb, C-202/12 (2013):** a dedicated meta search engine that relayed user queries to a site re-utilised all or a substantial part of its database. Users may still consult a public database for information. — [ipcuria](https://ipcuria.eu/case?reference=C-202%2F12) [search summary]
- **CV-Online, C-762/19 (2021):** copying and indexing a freely accessible database is extraction and re-utilisation. The maker can prohibit it where it adversely affects the maker's investment. — [Society for Computers & Law](https://www.scl.org/12290-cjeu-search-engine-copying-of-databases-infringes-sui-generis-right-where-it-adversely-affects-database-maker-investment/) [search summary]
- **Ryanair, C-30/14 (2015):**
  - Where a database has neither copyright nor sui generis protection, the Directive "does not prevent the adoption of contractual clauses concerning the conditions of use", subject to national law. — [Pinsent Masons](https://www.pinsentmasons.com/out-law/news/website-operators-can-prohibit-screen-scraping-of-unprotected-data-via-terms-and-conditions-says-eu-court-in-ryanair-case) [search summary]
  - Commentary adds that such terms may bind only those who knew of and accepted them. — [Elvinger Hoss](https://elvingerhoss.lu/publications/ryanair-judgment-court-justice-european-union-useful-clarification-use-unprotected) [search summary; attribution among the returned commentaries is uncertain]
- **Football Dataco, C-604/10 (2012):** skill and labour in compiling data is not enough for database copyright. — [Kluwer Copyright Blog](https://legalblogs.wolterskluwer.com/copyright-blog/football-dataco-skill-and-labour-is-dead/) [search summary]
- **Hungary:** section 84/A of the Copyright Act requires the maker's consent to copy or reuse all or a substantial part. Section 84/A(3) also covers repeated, systematic use of insubstantial parts. — [WIPO Lex](https://www.wipo.int/wipolex/en/text/484493), [SZTNH expert opinion](https://sztnh.gov.hu/sites/default/files/SZJSZT_szakvelemenyek_pdf/szjszt_35_21_kivonatolt.pdf) [search summary]
- **Research text and data mining:** Directive 2019/790 Article 3 gives research organisations a mandatory exception. — [EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32019L0790) [search summary]
- Article 7(1) of the same directive makes contract terms contrary to Article 3 unenforceable. — [legislation.gov.uk](https://www.legislation.gov.uk/eudr/2019/790/article/7/data.html) [search summary]
- **Operator:** BenchLM says it is "built and maintained by Glevd". No legal entity, country or governing law was found on the pages read. — [About](https://benchlm.ai/md/about.md), [Terms](https://benchlm.ai/terms) [read]

### Inferences

**(a) Scraping BenchLM**
- BenchLM plausibly has a qualifying investment: it gathers, matches and verifies results that others created. That is "obtaining and verifying" and not creating.
- Daily extraction of most scores, republished in a competing public API, resembles the harm CV-Online describes, especially now that BenchLM sells access.
- Whether BenchLM can claim the right at all depends on the operator's nationality or residence, which is unknown. A maker outside the EU may have none.
- Lack of a database right would not make scraping safe. Ryanair leaves contract terms available, and an operator that has used the service and read the terms can hardly claim ignorance of them.

**(b) Collecting from original publishers**
- The right attaches to taking contents from a particular database. Gathering the same facts independently from their sources does not extract from BenchLM.
- BenchLM states that every number was published by someone else, which supports this route factually.
- Each publisher then needs its own check. Large leaderboards may be protected databases, though a publisher that generated its own scores can argue only about investment beyond creating them (the British Horseracing point).
- Use BenchLM's source links sparingly, as ordinary reading. Systematically harvesting its source list would itself copy BenchLM's compilation.

**Individual scores**
- A single score ("model X: 62.3% on benchmark Y") is best treated as a fact outside copyright. Prose, charts and an original selection or arrangement may be protected.
- Small, attributed, occasional quotations are low risk and BenchLM's terms allow them. Systematic accumulation is what Article 7(5) targets.

**Research exception**
- A university may be able to mine lawfully accessible material for research, and contract terms cannot override that exception.
- It covers copying and extraction for analysis. It does not appear to authorise republishing the scores on a website or API, so it does not solve the publication problem. Whether the project itself counts as a research organisation is also uncertain.

### Gaps
- EUR-Lex, legislation.gov.uk and ICLR were blocked, so no judgment or directive text was read in full. Paragraph numbers are deliberately omitted.
- [recall] CV-Online's operative test is whether the acts put at risk the maker's ability to redeem its investment through the database's normal operation. Recitals 45–46 say the right does not extend copyright to mere facts. Article 3(2) says database copyright does not cover contents. None of these wordings was confirmed.
- Hungarian rules on accepting website terms by browsing, and the current text of the Hungarian research exceptions, were not verified.

## Are pre-cutoff copies openly and lawfully available?

### Takeaway
At least one public GitHub mirror appears to hold daily BenchLM files up to 31 December 2026. It adds little to the project's own copy except possible history and timing evidence, and it cannot supply new data.

### Cited Findings
- `BenchLMirror/benchlmirror.github.io` describes itself as a daily mirror, was last pushed 2026-12-31 05:29 UTC, and is labelled MIT. — [Repository](https://github.com/BenchLMirror/benchlmirror.github.io) [GitHub search metadata]
- Its README lists six JSON files, including `models.json` and `benchmarks.json`, and says Git preserves earlier versions. Its file links point to a second repository, `seregannj/benchlmirror`. — [README](https://raw.githubusercontent.com/BenchLMirror/benchlmirror.github.io/HEAD/README.md) [read]
- That second repository was last pushed 2026-08-17. — [Repository](https://github.com/seregannj/benchlmirror) [GitHub search metadata]
- `leoncuhk/awesome-llm-bench` describes daily-synced top-10 tables from BenchLM, last pushed 2026-11-05. — [Repository](https://github.com/leoncuhk/awesome-llm-bench) [GitHub search metadata]
- Another project includes representative BenchLM JSON samples and labels them CC BY-NC 4.0. — [Third-party notices](https://raw.githubusercontent.com/aliamirchoudhary/Frontier-AI-Observability/HEAD/THIRD_PARTY_NOTICES.md) [read]
- A web search found no Kaggle or Hugging Face mirror. This is weak evidence of absence. — [BenchLM data page](https://benchlm.ai/data) was the main result returned [search summary]

### Inferences
- **Licence of mirrored copies:** under section 2(a)(5) each recipient gets the CC BY-NC offer directly from BenchLM. Mirrors made before the cutoff should carry that licence. The repository's MIT label cannot relicense BenchLM's data.
- **BenchLM's wording:** its notice speaks of copies "already downloaded", which could be read as not covering someone who downloads from a mirror after the cutoff. The licence text (sections 2(a)(5) and 6(c)) points the other way. The project's own copy avoids the question.
- **Usefulness:**
  - History: earlier versions could support change-over-time analysis or backfill missed days.
  - Evidence: a commit of 31 December could help show when the export was still live.
  - Updates: none. Any mirror that continued after the cutoff would be republishing data with no CC licence.

### Gaps
- The mirrors' data files, commit histories and completeness were not inspected. Repository API access was refused in this session.
- The Internet Archive could not be checked (network policy).
- Whether the project's own earlier daily downloads were retained is unknown. If they were, they are the best history source.
