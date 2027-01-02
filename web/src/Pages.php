<?php

declare(strict_types=1);

namespace Benchgap;

/**
 * The site's pages for readers that do not run JavaScript (search and AI
 * crawlers): each page is index.html with its own title, description and
 * canonical URL, and a plain-HTML summary in <main> that app.js replaces with
 * the interactive page. Each page is also Markdown, at its URL with .md appended
 * (markdown()), for AI readers; llms.txt points to them, and llms-full.txt gives
 * every leaderboard in one document. Everything is read from the public API documents.
 *
 * The titles, descriptions and ledes follow the front-end's pages (assets/js/pages/:
 * setMeta and the page headers); keep the two in step.
 */
final class Pages
{
    // SOURCES_NOTE, assets/js/pages/method.js
    private const SOURCES_NOTE = 'Independent: measured by a third party or by the benchmark\'s owner. Vendor-reported: published by the model\'s maker. '
        . 'Archived: no longer updated; many of these were also published by the model\'s maker. Where there are several scores of one model on one benchmark, the best of these in this order is shown, '
        . 'except that an archived score is replaced only on a benchmark that its source still updates.';
    private const ABOUT = 'benchgap is an LLM benchmark leaderboard that fills in the missing scores. Most models are only '
        . 'ever run on a handful of benchmarks, so benchgap calibrates benchmarks against each other on the models '
        . 'measured on both, then estimates each missing score with its cross-validated error and a confidence level. '
        . 'Measured and estimated scores are always marked apart.';
    private const HOME_TITLE = 'LLM Benchmark Leaderboard with Estimated Scores';
    private const HOME_DESCRIPTION = "LLM benchmark scores: measured where available, estimated where missing, with every estimate's error and confidence.";
    // what general performance means (the compare page; the same definition as Compare.php)
    private const COMPARE_LEDE = 'General performance is the share of benchmark duels a model is expected to win against every '
        . 'other ranked model: a Bradley-Terry fit over every head-to-head result on the listed benchmarks, measured and estimated, '
        . 'each pair held against each other on the benchmarks both have a score on. A model measured only on benchmarks apart from '
        . 'the main field has no standing. The frontier is the strongest tenth.';
    // the compare page's lede (js/pages/compare.js LEDE); the definition above rides along on the pair pages
    private const COMPARE_INTRO = 'Measured scores decide who leads; estimates fill in the rest, hatched, with their confidence. '
        . 'Pick two models, or one and a model to hold it against: the frontier model closest to it '
        . 'of those it shares the most benchmarks with, or the model just below it - of one provider, or of any. '
        . 'Step either model up or down through its provider\'s models.';
    // the pages besides those of each benchmark, model and calibration: title and summary for llms.txt
    private const PAGES = [
        '/' => ['Leaderboard', 'one benchmark at a time, measured and estimated scores ranked together'],
        '/matrix' => ['Score matrix', 'every model on every benchmark'],
        '/compare' => ['Compare', 'two models side by side on every benchmark, or one against a frontier model picked for it'],
        '/calibration' => ['Calibration', 'which benchmarks predict which, and how well'],
        '/multivariate' => ['Multivariate', 'each benchmark predicted from several others together, with every model\'s cross-validated prediction'],
        '/harness-tax' => ['Harness tax', 'how much harnesses disagree about the same models on the same benchmark, measured scores only'],
        '/method' => ['Method', 'how the missing scores are estimated, and when not to trust them'],
        '/publications' => ['Publications', 'the papers on predicting benchmark scores without running every eval, and how benchgap relates to them'],
        '/api' => ['API', 'free JSON and CSV API, no key'],
    ];

    private array $index;
    private array $benchmarks;      // by key: the listed ones (Snapshot::LISTED), all the API holds
    private array $models;          // by slug: those with a score on a listed benchmark
    private string $home;           // the home page's benchmark key (Snapshot::home)
    private array $capabilities;    // label by id
    private string $date;           // when the measured scores were retrieved

    public function __construct(private readonly Api $api)
    {
        $this->index = $api->index();
        $this->benchmarks = array_column($api->benchmarks()['benchmarks'], null, 'key');
        $this->home = $api->home();
        $this->models = array_column($api->models()['models'], null, 'slug');
        $this->capabilities = array_column($this->index['capabilities'], 'label', 'id');
        $this->date = $this->index['data_retrieved_at'] ?? '';
    }

    /** index.html filled in with a page (one of the page methods below) served at $path; $markdown: it has a Markdown one too */
    public function html(string $template, array $page, string $path, bool $markdown = false): string
    {
        $doc = \Dom\HTMLDocument::createFromString($template, LIBXML_NOERROR);
        $title = $page['title'] . ' · benchgap';
        $url = Api::SITE_URL . ($page['canonical'] ?? $path);
        $doc->title = $title;
        $set = fn (string $selector, string $attribute, string $value) => $doc->querySelector($selector)?->setAttribute($attribute, $value);
        $markdown ? $set('link[rel="alternate"]', 'href', self::markdownUrl(Api::SITE_URL . $path)) : $doc->querySelector('link[rel="alternate"]')?->remove();
        $set('meta[name="description"]', 'content', $page['description']);
        $set('meta[name="robots"]', 'content', $page['canonical'] === null ? 'noindex' : 'index, follow');
        $set('link[rel="canonical"]', 'href', $url);
        $set('meta[property="og:title"]', 'content', $title);
        $set('meta[property="og:description"]', 'content', $page['description']);
        $set('meta[property="og:url"]', 'content', $url);
        $dataset = $doc->getElementById('ld-dataset');
        $dataset->textContent = json_encode(
            json_decode($dataset->textContent, true) + ['dateModified' => $this->index['generated_at'], 'isBasedOn' => array_column($this->index['data_sources'], 'url')],
            JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_PRETTY_PRINT
        );
        $doc->getElementById('data-date')->textContent = $this->date;
        $doc->getElementById('main')->innerHTML = $page['main'];
        return $doc->saveHtml();
    }

    /** llms.txt: what the site is and where everything is (https://llmstxt.org), linking each page's Markdown. */
    public function llms(): string
    {
        $site = Api::SITE_URL;
        $md = self::markdownUrl(...);
        $lines = [
            '# benchgap', '', '> ' . self::ABOUT, '', $this->facts(), '',
            '## Query the API', '',
            "Look up a score by name, with no slug or key: " . Api::SEARCH . '. '
                . 'Names are matched loosely (gpt 5, GPT-5 and gpt5 are the same); a model alone gives its scores, a benchmark alone its leaderboard. '
                . 'The answers are small JSON documents; a name that fits several, or none, answers with the names to try. '
                . 'Scores are fractions from 0 to 1 (0.614 is 61.4%), and error_pp is in percentage points. ' . "Examples ([more]($site/api.md)):",
            '',
            ...array_map(fn ($e) => "- [{$e[0]}]({$e[1]})", $this->api->searchExamples()),
            '',
            'Every page of the site is also Markdown, at its URL with .md appended (' . $md("$site/") . ' for the home page), '
                . 'as linked below; a model\'s page is ' . $md("$site/model/{slug}") . ", its slug from the [model list]($site/api/v1/models.json).",
            '', '## Pages', '',
            ...array_map(fn ($path, $page) => '- [' . $page[0] . '](' . $md($site . $path) . "): {$page[1]}", array_keys(self::PAGES), self::PAGES),
            '', '## Paper', '',
            '- [' . self::PREPRINT['title'] . '](https://doi.org/' . self::PREPRINT['doi'] . '): the method and its holdout evaluation ('
                . self::PREPRINT['venue'] . ', ' . self::PREPRINT['year'] . ')',
            '', '## Compare models', '',
            'Any two models side by side: their scores on every benchmark both have one on (measured or estimated), '
                . 'each one\'s general performance and rank, and on how many benchmarks each leads where both are measured.',
            '',
            '- ' . $md("$site/compare/{a}/{b}") . ': model a against model b',
            '- ' . $md("$site/compare/{a}/from") . ': model a against the frontier model closest to it in general performance',
            '- ' . $md("$site/compare/{a}/below") . ': model a against the model just below it in general performance',
            '- ' . $md("$site/compare/{a}/from/{provider}") . ' and ' . $md("$site/compare/{a}/below/{provider}") . ': the same, among one provider\'s models (as in the model list)',
            '', '## Leaderboards', '',
        ];
        foreach ($this->benchmarks as $b) {
            $lines[] = "- [{$b['label']}](" . $md($b['page']) . "): {$b['n_measured']} measured and {$b['n_estimated']} estimated scores";
        }
        array_push(
            $lines, '', '## Data', '',
            "- [Every leaderboard as Markdown]($site/llms-full.txt)",
            "- [All scores as CSV]($site/api/v1/scores.csv)",
            "- [API index]($site/api/v1/): endpoints, counts and the confidence rules",
            "- [OpenAPI description]({$this->index['openapi']})",
            '', '## Optional', '',
            "- [Source code]({$this->index['source_code']}): the estimation pipeline, MIT-licensed",
        );
        return implode("\n", $lines) . "\n";
    }

    /** llms-full.txt: the method in brief and every leaderboard as a Markdown table. */
    public function llmsFull(): string
    {
        $lines = ['# benchgap: every leaderboard', '', '> ' . self::ABOUT, '', $this->facts(), '', '## Method', ''];
        foreach ($this->rules() as $item) {
            $lines[] = '- ' . strip_tags($item);
        }
        foreach ($this->benchmarks as $key => $b) {
            $scores = $this->api->benchmark($key)['scores'];
            array_push($lines, '', "## {$b['label']}", '');
            if ($b['description']) {
                array_push($lines, $b['description'], '');
            }
            array_push($lines, $this->benchmarkLead($b, $scores), '', "Page: {$b['page']}", '',
                '| # | Model | Score | Source |', '|---:|---|---:|---|');
            foreach ($scores as $i => $s) {
                $name = self::cell($this->models[$s['model']]['name']);
                $lines[] = '| ' . ($i + 1) . " | $name | " . self::pct($s['score']) . '% | ' . self::source($s) . ' |';
            }
        }
        return implode("\n", $lines) . "\n";
    }

    /** sitemap.xml: every page of the site, all last changed when the data was rebuilt. */
    public function sitemap(): string
    {
        $pages = [
            ...array_map(fn ($path) => Api::SITE_URL . $path, array_keys(self::PAGES)),
            // the home benchmark's page is the home page's (its canonical URL is /)
            ...array_column(array_diff_key($this->benchmarks, [$this->home => true]), 'page'),
            ...array_column($this->models, 'page'),
            // only the calibrations that make estimates: the others are noindex (mapping())
            ...array_column(array_filter($this->api->mappings()['mappings'], fn ($m) => $m['n_estimates'] > 0), 'page'),
        ];
        $lastmod = substr($this->index['generated_at'] ?? '', 0, 10);
        $xml = new \XMLWriter();
        $xml->openMemory();
        $xml->startDocument('1.0', 'UTF-8');
        $xml->startElementNs(null, 'urlset', 'http://www.sitemaps.org/schemas/sitemap/0.9');
        foreach ($pages as $page) {
            $xml->startElement('url');
            $xml->writeElement('loc', $page);
            if ($lastmod) {
                $xml->writeElement('lastmod', $lastmod);
            }
            $xml->endElement();
        }
        $xml->endElement();
        return $xml->outputMemory();
    }

    public function home(): string
    {
        return $this->home;
    }

    // -- pages: title, description, canonical path (null: not to index) and <main>;
    //    null for an unknown benchmark, model or mapping -------------------------------

    public function board(string $key): ?array
    {
        $b = $this->benchmarks[$key] ?? null;
        if ($b === null) {
            return null;
        }
        $home = $key === $this->home;
        $scores = $this->api->benchmark($key)['scores'];
        $rows = [];
        foreach ($scores as $i => $s) {
            $rows[] = [$i + 1, $this->link($this->models[$s['model']]), self::pct($s['score']) . '%', self::source($s)];
        }
        $table = $this->table(['#', 'Model', 'Score', 'Source'], $rows);
        $about = $b['description'] ? '<p class="board-about">' . self::esc($b['description']) . '</p>' : '';
        $lead = $about . '<p class="lede">' . self::esc($this->benchmarkLead($b, $scores)) . '</p>';
        $source = $this->boardSources($b, $scores) . $this->otherRuns($key);
        $all = '<section class="section"><h2 class="h2">All leaderboards</h2>' . $this->benchmarkList() . '</section>';
        if ($home) {
            return $this->result(self::HOME_TITLE, self::HOME_DESCRIPTION, '/',
                $this->header('LLM benchmark leaderboard · gaps filled', 'LLM benchmark scores, with the gaps filled',
                    '<p class="lede">' . self::esc(self::ABOUT) . '</p><p>' . self::esc($this->facts()) . '</p>')
                . '<section class="section"><h2 class="h2">' . self::esc($b['label']) . " leaderboard</h2>$lead$source$table</section>$all");
        }
        return $this->result("{$b['label']} leaderboard",
            "{$b['label']} leaderboard: {$b['n_measured']} measured and {$b['n_estimated']} estimated LLM scores, each estimate with its error and confidence.",
            '/b/' . Api::keyPath($key),
            $this->header($this->capabilities[$b['capability']] ?? $b['capability'], "{$b['label']} leaderboard", $lead . $source) . $table . $all);
    }

    /** the sources of a leaderboard's measured scores (sources, assets/js/pages/board.js), and whether it is still updated */
    private function boardSources(array $b, array $scores): string
    {
        $sources = array_column($this->index['data_sources'], null, 'id');
        $urls = [];     // by source: its page of the board, or the source itself where each score has its own
        foreach (array_filter(array_column($scores, 'provenance')) as ['source' => $id, 'url' => $url]) {
            $urls[$id] = ($urls[$id] ?? $url) === $url ? $url : $sources[$id]['url'];
        }
        $links = array_map(fn ($id, $url) => '<a href="' . self::esc($url) . '">' . self::esc($sources[$id]['name']) . '</a> ('
            . self::esc($sources[$id]['license']) . ($sources[$id]['frozen'] ? ", frozen {$sources[$id]['frozen']}" : '') . ')', array_keys($urls), $urls);
        return $links ? '<p>Measured scores: ' . implode(', ', $links) . '.'
            . ($b['status'] === 'archived' ? " No longer updated: as of {$b['retrieved_at']}."
                : ($b['n_archived'] ? " {$b['n_archived']} of these {$b['n_measured']} scores are no longer updated." : '')) . '</p>' : '';
    }

    /** links to the other runs of the same benchmark (the "Run by" switch, assets/js/pages/board.js) */
    private function otherRuns(string $key): string
    {
        $links = [];
        foreach (Runs::others($key) as $other => $by) {
            if (isset($this->benchmarks[$other])) {
                $links[] = $this->link($this->benchmarks[$other]) . ($by === 'Published' ? ' (published results)' : " (run by $by)");
            }
        }
        return $links ? '<p>Other runs of this benchmark, whose scores can differ: ' . implode(', ', $links) . '.</p>' : '';
    }

    public function model(string $slug): ?array
    {
        $m = $this->models[$slug] ?? null;
        if ($m === null) {
            return null;
        }
        $rows = array_map(fn ($s) => [
            $this->link($this->benchmarks[$s['benchmark']]), self::pct($s['score']) . '%', self::source($s),
        ], $this->api->model($slug)['scores']);
        $plural = $m['n_measured'] === 1 ? '' : 's';
        return $this->result("{$m['name']} benchmark scores",
            "{$m['name']} benchmark scores: measured on {$m['n_measured']} benchmark$plural"
                . ($m['n_estimated'] ? ", estimated on {$m['n_estimated']} more, with the error and confidence of each estimate." : '.'),
            '/model/' . rawurlencode($slug),
            $this->header("{$m['provider_name']} · model", "{$m['name']} benchmark scores",
                '<p class="lede">' . self::esc($this->modelLead($m)) . '</p>')
            . $this->table(['Benchmark', 'Score', 'Source'], $rows));
    }

    /**
     * The compare page's pair summary (app.js renders the interactive page): the two
     * models' scores on the benchmarks both have one, and their standings. One model
     * (or none) picks the model to hold it against: the closest frontier model
     * (Compare::pick; $how 'from'), or the model just below it (Compare::below; 'below') -
     * of one provider, or of any; a named pair stays a pair.
     */
    public function compare(?string $a = null, ?string $b = null, ?string $from = null, string $how = 'from'): ?array
    {
        if (($a !== null && !isset($this->models[$a])) || ($b !== null && !isset($this->models[$b]))) {
            return null;
        }
        $doc = $this->api->compare();
        $general = array_column($doc['general'], null, 'slug');   // strongest first
        $frontier = array_column($doc['frontier'], null, 'slug');
        $rank = array_flip(array_keys($general));
        $nStanding = count($general);
        $standing = fn (string $slug): string => isset($general[$slug])
            ? self::pct($general[$slug]['general']) . ' on ' . $general[$slug]['n'] . ' benchmarks, '
                . $this->models[$slug]['n_measured'] . ' measured (rank #' . ($rank[$slug] + 1) . ' of ' . $nStanding . ')'
            : '— (no standing)';
        if ($a === null) {
            $rows = array_map(fn ($f) => [
                $this->link($this->models[$f['slug']]),
                self::pct($f['general']),
                $f['n'],
            ], $doc['frontier']);
            return $this->result('Compare two LLM models',
                'Compare two LLM models benchmark by benchmark: measured scores and estimates side by side, or one against a frontier model picked for it.',
                '/compare',
                $this->header('Model compare', 'Two models, head to head', '<p class="lede">' . self::esc(self::COMPARE_INTRO) . '</p>')
                . $this->table(['Frontier model', 'General performance', 'Benchmarks'], $rows)
                . '<p class="muted">Pick two models on the <a href="/compare">interactive page</a>, or one and '
                    . 'a frontier model is picked for it - of one provider, or of any.</p>'
                . '<p class="muted">Each pick has its own address, by the models\' slugs (as on their pages, <code>/model/{slug}</code>): '
                    . '<code>/compare/{a}/{b}</code>, <code>/compare/{a}/from</code> (the closest frontier model) or '
                    . '<code>/compare/{a}/below</code> (the model just below it), the last two optionally followed by '
                    . '<code>/{provider}</code>; with <code>.md</code> appended, as Markdown.</p>');
        }
        $ma = $this->models[$a];
        $auto = $b === null;
        $below = $how === 'below';
        if ($from === 'any') {
            $from = null;
        }
        if ($auto && $from !== null && !in_array($from, array_column($this->models, 'provider'), true)) {
            return null;
        }
        if ($auto) {
            $b = ($below ? Compare::below($doc['general'], $a, $from) : Compare::pick($doc['frontier'], $a, $general[$a] ?? null, $from))['slug'] ?? null;
        }
        if ($b === null || $b === $a) {
            return null;
        }
        $mb = $this->models[$b];
        $sa = array_column($this->api->model($a)['scores'], null, 'benchmark');
        $sb = array_column($this->api->model($b)['scores'], null, 'benchmark');
        $shared = array_intersect_key($sa, $sb);
        $wins = [0, 0, 0];   // a ahead, b ahead, even (both measured)
        foreach ($shared as $k => $s) {
            if ($s['source'] === 'measured' && $sb[$k]['source'] === 'measured') {
                $d = $s['score'] <=> $sb[$k]['score'];
                $wins[$d === 0 ? 2 : ($d > 0 ? 0 : 1)]++;
            }
        }
        $lead = sprintf(
            '%s stands at %s, %s at %s%s. Of the %d benchmark%s both have a score on, %s leads on %d and %s on %d where both are measured.',
            $ma['name'], $standing($a), $mb['name'], $standing($b),
            isset($frontier[$b]) ? ' - a frontier model' : '',
            count($shared), count($shared) === 1 ? '' : 's',
            $ma['name'], $wins[0], $mb['name'], $wins[1]
        );
        $rows = array_map(fn ($k) => [
            $this->link($this->benchmarks[$k]),
            self::pct($sa[$k]['score']) . '%',
            self::pct($sb[$k]['score']) . '%',
            sprintf('%+.1f', ($sa[$k]['score'] - $sb[$k]['score']) * 100),
        ], array_keys($shared));
        $pick = '';
        if ($auto) {
            $of = $from !== null && $mb['provider'] === $from ? 'of ' . self::esc($mb['provider_name']) . ' ' : '';
            $nameA = '<b>' . self::esc($ma['name']) . '</b>';
            $shared = isset($general[$a]) ? count(array_intersect($general[$a]['measured'], $general[$b]['measured'])) : 0;
            $pick = ' <b>' . self::esc($mb['name']) . '</b> is ' . match (true) {
                $below && !isset($general[$a]) => "the strongest model $of($nameA has no standing)",
                $below && $rank[$b] > $rank[$a] => "the model {$of}just below $nameA in general performance",
                $below => "the model {$of}closest above $nameA in general performance - none ranks below it",
                !isset($general[$a]) => "the strongest frontier model $of($nameA has no standing)",
                $shared > 0 => "the frontier model {$of}closest to $nameA in general performance of those measured on the most benchmarks with it ($shared shared)",
                default => "the frontier model {$of}closest to $nameA in general performance",
            };
            if (isset($general[$a], $general[$b])) {
                $gap = ($general[$b]['general'] - $general[$a]['general']) * 100;
                $pick .= $gap === 0.0 ? ' (even with it)' : sprintf(' (%.1f points %s)', abs($gap), $gap > 0 ? 'ahead of it' : 'behind it');
            }
            if (!$below && isset($general[$a]) && $shared === 0) {
                $pick .= ' - no frontier model shares a measured benchmark with it';
            }
            $pick .= '; the interactive page follows it as the field moves.';
        }
        return $this->result("{$ma['name']} vs {$mb['name']} benchmark scores",
            "{$ma['name']} vs {$mb['name']} on the benchmarks both have a score on: measured scores and estimates side by side.",
            null,
            $this->header('Model compare', "{$ma['name']} vs {$mb['name']}",
                '<p class="lede">' . self::esc($lead) . '</p>')
            . $this->table(['Benchmark', $ma['name'], $mb['name'], 'Δ (pp)'], $rows)
            . '<p class="muted">' . self::esc(self::COMPARE_LEDE) . $pick
                . ' Every estimate carries its error and confidence on the model pages.</p>');
    }

    public function matrix(): array
    {
        $models = array_map(fn ($m) => '<li>' . $this->link($m) . " ({$m['n_measured']} measured, {$m['n_estimated']} estimated)</li>",
            $this->models);
        return $this->result('LLM benchmark score matrix',
            'Every model on every benchmark: measured LLM scores and calibrated estimates for the missing ones, side by side.', '/matrix',
            $this->header('Score matrix', 'Every model × every benchmark',
                '<p class="lede">Every model on every benchmark: measured LLM scores and calibrated estimates for the missing ones, side by side.</p>')
            . '<section class="section"><h2 class="h2">Models</h2><ul>' . implode('', $models) . '</ul></section>'
            . '<section class="section"><h2 class="h2">Benchmarks</h2>' . $this->benchmarkList() . '</section>');
    }

    public function calibration(): array
    {
        $g = $this->index['quality_gate'];
        $rows = array_map(fn ($m) => [
            '<a href="' . self::path($m['page']) . '">' . self::esc($this->benchmarks[$m['from']]['label'] . ' → ' . $this->benchmarks[$m['to']]['label']) . '</a>',
            self::esc($m['method_name']), $m['n_models'], self::error($m['loo_rmse_pp']), $m['n_estimates'],
        ], $this->api->mappings()['mappings']);
        return $this->result('LLM benchmark calibrations',
            'Which LLM benchmarks predict which: the fitted cross-benchmark calibrations behind every estimate, with their errors.', '/calibration',
            $this->header('Calibration', 'Which benchmarks predict which',
                "<p class=\"lede\">For each ordered pair of same-capability benchmarks with at least {$g['min_pairs']} shared models, several monotone curves "
                . "are fitted and the one with the lowest leave-one-out error is kept, if it passes the quality gate (R² ≥ {$g['min_r2']}, error ≤ {$g['max_loo_pp']} pp).</p>")
            . $this->table(['Calibration', 'Curve', 'Models', 'Error', 'Estimates'], $rows));
    }

    public function mapping(int $id): ?array
    {
        $doc = $this->api->mapping($id);
        if ($doc === null) {
            return null;
        }
        $m = $doc['mapping'];
        $f = $this->benchmarks[$m['from']]['label'];
        $t = $this->benchmarks[$m['to']]['label'];
        $lead = "$t is estimated from $f with a {$m['method_name']} curve fitted on {$m['n_models']} models measured on both: "
            . "{$m['equation']}, R² = " . ($m['r2'] === null ? '—' : number_format($m['r2'], 2)) . ', cross-validated error ' . self::error($m['loo_rmse_pp'])
            . ". It is used for {$m['n_estimates']} estimate" . ($m['n_estimates'] === 1 ? '' : 's') . '.';
        $rows = array_map(fn ($s) => [
            $this->link($this->models[$s['model']]), self::pct($s['estimate']['inputs'][0]['score']) . '%', self::pct($s['score']) . '%', self::source($s),
        ], $doc['estimates']);
        // the models it was fitted on, so that no two calibration pages read alike (one without estimates included)
        $points = array_map(fn ($p) => [$this->link($this->models[$p['model']]), self::pct($p['x']) . '%', self::pct($p['y']) . '%'], $m['points']);
        return $this->result("$f → $t calibration",
            "How $f scores predict $t: the fitted {$m['method_name']} curve, the models it was fitted on and its cross-validated error.",
            // indexed only if it makes estimates: the other calibrations are many and alike
            $m['n_estimates'] > 0 ? self::path($m['page']) : null,
            $this->header('Calibration', "$f → $t", '<p class="lede">' . self::esc($lead) . '</p>')
            . ($rows ? $this->table(['Estimated model', $f, $t, 'Source'], $rows) : '')
            . '<section class="section"><h2 class="h2">Fitted on</h2>' . $this->table(['Model', $f, $t], $points) . '</section>');
    }

    public function multivariate(): array
    {
        $fits = $this->api->multivariate();   // of listed benchmarks from listed ones
        $rows = array_map(fn ($m) => [
            $this->link($this->benchmarks[$m['target']]) . ' ~ ' . implode(' + ', array_map(fn ($f) => $this->link($this->benchmarks[$f]), $m['features'])),
            self::esc($m['method_name']), $m['n_models'], self::error($m['loo_rmse_pp']),
            self::error($m['alone_loo_rmse_pp']),
        ], $fits);
        return $this->result('Multivariate LLM benchmark predictions',
            'Each LLM benchmark predicted from several others together, of any capability: the fitted model, its cross-validated error and every prediction.', '/multivariate',
            $this->header('Multivariate', 'Each benchmark from several others',
                '<p class="lede">For each benchmark, candidates of any capability feed two searches combined - '
                . 'one elastic net fit whose lasso part zeroes the useless ones, and greedy forward selection trying '
                . 'every candidate - always ending with at least two; on what they find, the linear fit and a '
                . 'multivariate Michaelis–Menten curve compete by cross-validated error. '
                . 'Shown for analysis: the estimates come from the calibrations.</p>')
            . $this->table(['Model', 'Fit', 'Models', 'Error', 'Best one alone'], $rows));
    }

    public function harnessTax(): array
    {
        $doc = $this->api->harnessTax();
        $tiers = $doc['aggregates']['by_tier'] ?? [];
        $headline = $doc['aggregates']['headline'] ?? [];
        $ratio = $headline['ratio'] ?? null;
        $lede = 'The same benchmark, run under different harnesses or protocols, disagrees about the same models - '
            . 'on the agentic benchmarks by far more than on the tool-free ones. Measured scores only: no estimate enters this page.';
        $tiersText = implode(' · ', array_map(
            fn ($tier, $t) => "{$tier}: " . ($t['pooled_mean_abs_pp'] === null ? 'n/a' : number_format($t['pooled_mean_abs_pp'], 1) . ' pp'),
            array_keys($tiers), $tiers
        ));
        $rows = array_map(fn ($p) => [
            self::esc(self::pairName($p['a']['key'])) . ' (' . self::esc($p['a']['harness'] ?? '?') . ') vs '
                . self::esc(self::pairName($p['b']['key'])) . ' (' . self::esc($p['b']['harness'] ?? '?') . ')'
                . '<br><span class="muted">' . self::esc(implode(' · ', array_filter([
                    $p['tier'] ?? 'untiered', $p['pair_type'], $p['same_item_set'],
                    $p['status'] === 'candidate' ? 'candidate family' : null,
                    $p['family_id'],
                ]))) . '</span>',
            $p['n_models'],
            number_format($p['mean_abs_pp'], 1) . ' pp',
            $p['kendall_tau'] === null ? '—' : number_format($p['kendall_tau'], 2),
            ($p['n_positive'] + $p['n_negative']) === 0
                ? '—'
                : "{$p['n_positive']} up / {$p['n_negative']} down",
        ], $doc['pairs']);   // the biggest disagreement first (Snapshot)
        $outliers = count($doc['audit']['outliers']);
        return $this->result('The harness tax: how much harnesses disagree',
            'How much the same benchmark\'s measured scores disagree across harnesses and run protocols, benchmark family by family. Measured scores only.',
            '/harness-tax',
            $this->header('Harness tax', 'The same benchmark, measured differently',
                '<p class="lede">' . self::esc($lede) . '</p>'
                . "<p>Pooled mean |delta| by tier - $tiersText; verified families only, the agentic vs tool-free ratio is "
                . ($ratio === null ? 'n/a' : number_format($ratio, 1) . 'x') . '.</p>')
            . $this->table(['Pair', 'Models', 'Mean |Δ|', 'Kendall τ', 'Direction'], $rows)
            . '<p class="muted">Measured scores only, never estimates; every per-model delta keeps both scores\' retrieval '
                . 'dates and source URLs in the <a href="/api/v1/harness-tax.json">API</a>. Families whose item sets are not '
                . 'verified are flagged and stay out of the headline aggregates; pairs with fewer than 5 models measured on both '
                . 'are left out; ' . $outliers . ' per-model delta' . ($outliers === 1 ? '' : 's')
                . ' beyond 20 pp sit in the audit queue.</p>');
    }

    /** a pair side's key without the trailing /current (the site shows the bare name) */
    private static function pairName(string $key): string
    {
        [$name, $version] = array_pad(explode('/', $key, 2), 2, null);
        return $version === null || $version === 'current' ? $name : $key;
    }

    public function methodPage(): array
    {
        return $this->result('How missing benchmark scores are estimated',
            'How benchgap estimates missing LLM benchmark scores: calibration curves, multivariate mappings, leave-one-out validation and confidence levels.', '/method',
            $this->header('Method', 'How the gaps are filled, and when not to trust it', '<p class="lede">' . self::esc(self::ABOUT) . '</p>')
            . '<ul>' . implode('', array_map(fn ($item) => "<li>$item</li>", $this->rules())) . '</ul>' . $this->sourcesSection());
    }

    /** The data sources: licenses, credits, what was changed, and how fresh each is (sourcesTable, assets/js/pages/method.js) */
    private function sourcesSection(): string
    {
        $a = fn (string $url, string $text) => '<a href="' . self::esc($url) . '" rel="noopener" target="_blank">' . self::esc($text) . '</a>';
        return '<section class="section"><h2 class="h2" id="sources">Data sources and licenses</h2><p>' . self::esc(self::SOURCES_NOTE) . '</p>'
            . $this->table(['Source', 'Quality', 'Scores', 'Retrieved', 'Last change', 'Newest model', 'License', 'Credit and changes'], array_map(fn ($s) => [
                $a($s['url'], $s['name']), self::esc($s['tier']), $s['n_measured'],
                $s['frozen'] ? "frozen {$s['frozen']}" : ($s['fetched'] ?? $s['retrieved_at'] ?? '—'),
                $s['changed'] ?? '—',
                isset($s['newest_model']) ? self::esc($this->models[$s['newest_model']]['name'] ?? $s['newest_model']) . ($s['newest_release'] ? ", {$s['newest_release']}" : '') : '—',
                $a($s['license_url'], $s['license']),
                self::esc(rtrim($s['attribution'], '.') . ". Modified: {$s['changes']}"),
            ], $this->index['data_sources'])) . '</section>';
    }

    public function publications(): array
    {
        $paper = self::PREPRINT;
        $doi = 'https://doi.org/' . $paper['doi'];
        $rows = array_map(fn ($p) => [
            '<a href="https://arxiv.org/abs/' . self::esc($p['id']) . '" rel="noopener" target="_blank">' . self::esc($p['title']) . '</a>'
                . '<br><span class="muted">' . self::esc("{$p['authors']}, {$p['year']}") . '</span>',
            $p['from'] === null ? '—' : self::esc($p['from']),
            self::esc($p['approach']),
            self::esc($p['relation']),
        ], self::PAPERS);
        $lede = 'benchgap and its method are described in the paper below. It is one entry in an active research line: '
            . 'predicting a model\'s benchmark scores without running every evaluation. The table lists the papers closest to it, '
            . 'and how they relate.';
        return $this->result('Publications: the research behind benchgap',
            'Papers on predicting LLM benchmark scores from other benchmarks - matrix completion, scaling laws, latent factors - and how benchgap relates to each.',
            '/publications',
            $this->header('Publications', 'The research behind the gapfilling', '<p class="lede">' . self::esc($lede) . '</p>')
            . '<section class="section"><h2 class="h2">The benchgap paper</h2>'
            . '<p class="paper-ref"><a href="' . self::esc($doi) . '" rel="noopener" target="_blank">' . self::esc($paper['title']) . '</a><br>'
            . '<span class="muted">' . self::esc("{$paper['authors']} · {$paper['venue']}, {$paper['year']}") . ' · '
            . '<a href="' . self::esc($paper['pdf']) . '" rel="noopener" target="_blank">PDF</a></span></p>'
            . '<pre class="code">' . self::esc($paper['bibtex']) . '</pre></section>'
            . $this->table(['Paper', 'Predicts from', 'Approach', 'How benchgap relates'], $rows)
            . '<section class="section"><h2 class="h2">The multivariate predictions</h2><article class="prose">'
            . implode('', array_map(fn ($p) => "<p>$p</p>", self::MULTIVARIATE_WORK))
            . '</article></section>'
            . '<section class="section"><h2 class="h2">Where benchgap differs</h2><ul>'
            . implode('', array_map(fn ($item) => "<li>$item</li>", self::RELATED_WORK))
            . '</ul></section>');
    }

    /** benchgap's own paper (publications page and llms.txt) */
    public const PREPRINT = [
        'title' => 'Mind the Gap: Explicit Cross-Benchmark Calibrations for Estimating Missing LLM Evaluation Scores',
        'authors' => 'Patrik P. Süli, György Eigner, Roland Hollós', 'venue' => 'Research Square preprint', 'year' => 2026,
        'doi' => '10.21203/rs.3.rs-11552635/v1', 'pdf' => 'https://www.researchsquare.com/article/rs-11552635/latest.pdf',
        'bibtex' => <<<'BIB'
            @misc{suli2026mindthegap,
              title        = {Mind the Gap: Explicit Cross-Benchmark Calibrations for Estimating Missing {LLM} Evaluation Scores},
              author       = {S{\"u}li, Patrik P. and Eigner, Gy{\"o}rgy and Holl{\'o}s, Roland},
              year         = {2026},
              howpublished = {Research Square preprint},
              doi          = {10.21203/rs.3.rs-11552635/v1},
              url          = {https://doi.org/10.21203/rs.3.rs-11552635/v1}
            }
            BIB,
    ];

    /** the papers closest to what benchgap does (publications): what a score is predicted from and how they relate */
    private const PAPERS = [
        ['title' => 'You Don\'t Need to Run Every Eval', 'authors' => 'Zeng & Papailiopoulos', 'year' => 2026, 'id' => '2606.24020',
            'from' => 'a model\'s other benchmark scores',
            'approach' => 'the model × benchmark score matrix is nearly rank-2; matrix completion in logit space (BenchPress)',
            'relation' => 'the closest relative: the same gapfilling problem with one global factor model. benchgap keeps local, explicit calibrations per benchmark pair, each with its own cross-validated error, and refuses to transfer across capabilities.'],
        ['title' => 'Sloth: scaling laws for LLM skills to predict multi-benchmark performance across families', 'authors' => 'Polo et al.', 'year' => 2024, 'id' => '2412.06540',
            'from' => 'training compute and latent skills',
            'approach' => 'scaling laws over low-dimensional skill factors, within and across model families',
            'relation' => 'predicts hypothetical models and needs training metadata. benchgap maps an existing model from its measured scores alone, which is all closed API models publish.'],
        ['title' => 'Observational Scaling Laws and the Predictability of Language Model Performance', 'authors' => 'Ruan et al.', 'year' => 2024, 'id' => '2405.10938',
            'from' => 'simple benchmarks and compute',
            'approach' => 'a latent capability variable regressed onto downstream benchmarks',
            'relation' => 'the same score-from-scores idea, anchored to compute. benchgap is compute-agnostic, so it also works for models whose training details are unknown.'],
        ['title' => 'From Benchmarks to Skills: Low-Rank Factors for LLM Evaluation', 'authors' => 'Maimon et al.', 'year' => 2025, 'id' => '2507.20208',
            'from' => 'a subset of a model\'s scores',
            'approach' => 'psychometric low-rank factorization; profiling a model from a few tasks',
            'relation' => 'closest in the fill-the-profile goal, but in latent space. benchgap stays in observable benchmark space and shows the fitted curve for every pair.'],
        ['title' => 'Efficient Benchmarking Is Just Feature Selection and Multiple Regression', 'authors' => 'Bowyer et al.', 'year' => 2026, 'id' => '2605.25773',
            'from' => 'a small coreset of benchmark items',
            'approach' => 'feature selection plus regression to predict full-benchmark scores',
            'relation' => 'the item-level analogue of the multivariate view\'s elastic net, whose lasso part selects the useful benchmarks.'],
        ['title' => 'metabench: A Sparse Benchmark of Reasoning and Knowledge in Large Language Models', 'authors' => 'Kipnis et al.', 'year' => 2024, 'id' => '2407.12844',
            'from' => 'a sparse (~3%) subset of items',
            'approach' => 'item-level distillation that preserves scores and rankings',
            'relation' => 'item-level. benchgap works from published aggregate scores, so it needs no access to benchmark items at all.'],
        ['title' => 'Look Before you Leap: Estimating LLM Benchmark Scores from Descriptions', 'authors' => 'Park et al.', 'year' => 2025, 'id' => '2509.20645',
            'from' => 'a redacted text description of the task',
            'approach' => 'an LLM as the regressor (the PRECOG corpus); no evaluation runs at all',
            'relation' => 'predicts before any evaluation exists; benchgap predicts after a model has some measured scores. Complementary ends of the pipeline.'],
        ['title' => 'How predictable is language model benchmark performance?', 'authors' => 'Owen', 'year' => 2024, 'id' => '2401.04757',
            'from' => 'training compute',
            'approach' => 'empirical analysis of benchmark performance across five orders of magnitude of compute',
            'relation' => 'a different input: predictability against compute, not scores from scores.'],
        ['title' => 'How Benchmark Prediction from Fewer Data Misses the Mark', 'authors' => 'Zhang et al.', 'year' => 2025, 'id' => '2506.07673',
            'from' => null,
            'approach' => 'a systematic evaluation of 11 score-prediction methods across 19 benchmarks',
            'relation' => 'the caution this site\'s guardrails are built around: predictors fail on models unlike their calibration set.'],
        ['title' => 'PredictaBoard: Benchmarking LLM Score Predictability', 'authors' => 'Pacchiardi et al.', 'year' => 2025, 'id' => '2502.14445',
            'from' => null,
            'approach' => 'benchmarks score predictability itself, via assessors that anticipate a model\'s errors',
            'relation' => 'instance-level predictability rather than score-level estimation; a complementary lens on the same uncertainty.'],
    ];

    /** the multivariate view against the papers above (publications page, HTML paragraphs) */
    private const MULTIVARIATE_WORK = [
        'Predicting one benchmark from several others jointly is where benchgap meets the papers above head-on: '
        . 'BenchPress, Sloth and From Benchmarks to Skills do the same thing through latent factors over the whole score matrix. '
        . 'The <a href="/multivariate">multivariate view</a> does it with explicit features - the measured benchmarks themselves, '
        . 'named in every fit - selected per target benchmark.',
        'The selection echoes Efficient Benchmarking Is Just Feature Selection and Multiple Regression, one level up: '
        . 'they select items, benchgap selects benchmarks. An elastic net whose lasso part zeroes the useless candidates '
        . 'runs alongside a greedy forward search trying every one; on the features they find, a linear fit and a '
        . 'multivariate Michaelis–Menten curve compete by cross-validated error.',
        'What a joint model has and a per-target fit does not is strength borrowed across all benchmarks at once - '
        . 'BenchPress finds most of the score matrix is two numbers per model. benchgap trades that for fits a reader can check: '
        . 'every feature is a real benchmark, and every fit carries its own cross-validated error and a measured-vs-predicted scatter. '
        . 'These mappings are the deterministic precursor of that joint model: a Bayesian network over benchmark scores, '
        . 'imputing every gap with one coherent posterior, is where the roadmap points.',
    ];

    /** what sets benchgap apart from the papers above (publications page, HTML list items) */
    private const RELATED_WORK = [
        '<b>Capability gating.</b> A factor model imputes between any two benchmarks. benchgap calibrates only within a capability group, so a model never evaluated on vision keeps that gap instead of inheriting an estimate from text benchmarks.',
        '<b>No estimate recursion.</b> Every input to an estimate is a measured score; an estimate never feeds another estimate. A factor model completes a matrix that already contains its own outputs.',
        '<b>Per-cell error.</b> Each estimate carries its own leave-one-out error and confidence level, and a pair whose best curve still fits poorly keeps no mapping at all. The papers above report one aggregate error over held-out cells.',
        '<b>The shared limit.</b> As How Benchmark Prediction from Fewer Data Misses the Mark shows, every method in this line misestimates models unlike its calibration set. Confidence levels flag the known risk factors - extrapolation, small fits, weak R² - but nothing here detects a genuinely novel model.',
    ];


    public function apiPage(): array
    {
        $base = Api::SITE_URL . '/api/v1/';
        $endpoints = array_map(
            fn ($e) => str_contains($e, '{') ? '<li><code>' . self::esc($e) . '</code></li>' : '<li><a href="/api/v1/' . self::esc($e) . '">' . self::esc($e) . '</a></li>',
            $this->index['endpoints']
        );
        return $this->result('Public API',
            'Free JSON and CSV API for LLM benchmark scores, measured and estimated, with an OpenAPI 3.1 description.', '/api',
            $this->header('API · v1', 'Public API',
                '<p class="lede">Every benchmark, model, score and calibration, and the harness-tax analysis, as plain JSON (and CSV), '
                . "with each estimate's confidence level and error. Free, no key, readable from any origin. The site's views made from "
                . 'these scores (model compare, the multivariate and cross-domain fits) are not part of v1.</p>'
                . "<p>Base URL: <code>$base</code></p>")
            . '<ul>' . implode('', $endpoints) . '</ul>'
            . $this->searchSection());
    }

    /** the API page's search section: what it takes, examples, and the first example's response */
    private function searchSection(): string
    {
        $examples = $this->api->searchExamples();
        $sample = '';
        if ($examples) {
            parse_str((string) parse_url($examples[0][1], PHP_URL_QUERY), $query);
            $sample = '<h3 class="h3">The first example\'s response</h3><pre>' . self::esc(json_encode($this->api->search($query)[1],
                JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_PRETTY_PRINT | JSON_INVALID_UTF8_SUBSTITUTE)) . '</pre>';
        }
        return '<section class="section"><h2 class="h2">Search</h2>'
            . '<p>Find a model or a benchmark by name, with no slug or key: <code>' . self::esc(Api::SEARCH . '&limit={limit}') . '</code>. '
            . 'Names are matched loosely: case, spaces and punctuation do not count (<code>gpt 5</code>, <code>GPT-5</code> and <code>gpt5</code> are the same), '
            . 'an exact name wins over longer ones that contain it, and a benchmark without a version is its current one. '
            . 'Only what the site shows is searched: listed models and benchmarks, and of a score, its source, confidence, error and, for an estimate, why its confidence is not high and the measured scores it came from.</p>'
            . '<p>Scores are fractions from 0 to 1 (0.614 is 61.4%), and <code>error_pp</code> is in percentage points (the ± on the site).</p>'
            . '<ul><li><b>model and benchmark</b>: the one score</li><li><b>model</b>: the model and its score on every benchmark it has one on</li>'
            . '<li><b>benchmark</b>: its leaderboard, the top <code>limit</code> (' . Api::SEARCH_LIMIT . ' unless given, at most ' . Api::SEARCH_MAX . ')</li></ul>'
            . '<p>A name that fits several answers HTTP 300 with the matches, one that fits none 404 with the closest names, each with the URL to repeat the search with. '
            . 'A name one letter from a single listed one with the same digits (a typo: <code>claud opus</code>) is read as that one, with a <code>note</code> saying so.</p>'
            . '<h3 class="h3">Examples</h3><ul>'
            . implode('', array_map(fn ($e) => '<li>' . self::esc(ucfirst($e[0])) . ': <a href="' . self::esc($e[1]) . '">' . self::esc($e[1]) . '</a></li>', $examples))
            . "</ul>$sample</section>";
    }

    /** the 404 page (as renderNotFound, assets/js/ui.js) */
    public function notFound(): array
    {
        return $this->result('Not found', '', null, <<<'HTML'
            <section class="nf">
            <svg class="nf-mark" viewBox="0 0 120 64" aria-hidden="true"><defs><pattern id="nf-hatch" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="1.6" height="5"/></pattern></defs><rect x="4" y="20" width="26" height="44" rx="2"/><rect class="nf-gap" x="47" y="4" width="26" height="60" rx="2" fill="url(#nf-hatch)"/><rect x="90" y="30" width="26" height="34" rx="2"/></svg>
            <div class="eyebrow">Not found · 404</div>
            <h1 class="display">This one is a gap we <em>can’t</em> fill.</h1>
            <p class="lede">Page not found. It may have been renamed, or the link has a typo.</p>
            <a class="btn nf-home" href="/">Back to the leaderboard</a>
            <nav class="nf-links" aria-label="Elsewhere on benchgap"><div class="ctl-label">Or try</div><a href="/matrix">Every model × every benchmark</a><a href="/calibration">Which benchmarks predict which</a><a href="/api">Every score in the public API</a></nav>
            </section>
            HTML);
    }

    // -- text ----------------------------------------------------------------------

    /** the numbers behind the site, as one sentence */
    private function facts(): string
    {
        $c = $this->index['counts'];
        $t = $c['confidence'];
        $frozen = array_filter(array_column($this->index['data_sources'], 'frozen'));
        return "As of {$this->date}: {$c['models']} models, {$c['benchmarks']} benchmark versions, {$c['measured']} measured and "
            . "{$c['estimated']} estimated scores ({$t['high']} high, {$t['medium']} medium and {$t['low']} low confidence). "
            . 'Measured scores come from public leaderboards (harnesses: ' . implode(', ', $this->index['harnesses']) . '), '
            . 'as collected by ' . implode(', ', array_map(fn ($s) => "{$s['name']} ({$s['url']}, {$s['license']}" . ($s['frozen'] ? ", frozen at {$s['frozen']}" : '') . ')', $this->index['data_sources']))
            . '; the estimates are benchgap\'s.' . ($frozen ? " {$c['archived']} of the {$c['measured']} measured scores are no longer updated: they are from a copy frozen on "
                . implode(' and ', $frozen) . ', or from benchmarks closed since.' : '');
    }

    /** the leaderboard's lede (benchLead, assets/js/pages/board.js), from its scores (highest first) */
    private function benchmarkLead(array $b, array $scores): string
    {
        $top = array_values(array_filter($scores, fn ($s) => $s['source'] === 'measured'))[0] ?? null;
        // the day of that score, not of the newest one: it may be from the copy that is no longer updated
        $lead = $top ? 'As of ' . ($top['provenance']['retrieved_at'] ?? $b['retrieved_at'] ?? $this->date) . ", the highest measured score on {$b['label']} is " . self::pct($top['score']) . '% by '
            . $this->models[$top['model']]['name'] . '.' : '';
        $n = $b['n_estimated'];
        if ($n) {
            $lead .= ' ' . ($n === 1 ? '1 more model has an estimated score' : "$n more models have estimated scores")
                . ', calibrated from the benchmarks they were measured on.';
        }
        return trim($lead);
    }

    /** the model page's lede (modelLead, assets/js/pages/model.js) */
    private function modelLead(array $m): string
    {
        return 'As of ' . ($m['retrieved_at'] ?? $this->date) . ", {$m['name']} ({$m['provider_name']}) has measured scores on {$m['n_measured']} benchmark"
            . ($m['n_measured'] === 1 ? '' : 's') . ($m['n_estimated'] ? " and estimated scores on {$m['n_estimated']} more" : '') . '.';
    }

    /** the method in brief (HTML list items) */
    private function rules(): array
    {
        $g = $this->index['quality_gate'];
        $r = $this->index['confidence_levels'];
        $rules = [
            'Measured scores come from public evaluation leaderboards and are never altered; each benchmark is calibrated only against benchmarks of the same capability.',
            'A benchmark is shown only if at least ' . Snapshot::LISTED['min_measured'] . ' models were measured on it and at least ' . Snapshot::LISTED['min_measured_pct'] . '% of its scores are measured. The scores of the others still help to make estimates.',
            "For every ordered pair of benchmarks with at least {$g['min_pairs']} models measured on both, {$g['n_candidates']} monotone curves are fitted "
                . 'and the rising one with the lowest leave-one-out cross-validated error is kept (a falling fit is an overfit to too few models, never a calibration). That error, in percentage points, is the ± shown with every estimate.',
            "A pair keeps no calibration unless its best curve reaches R² ≥ {$g['min_r2']} and an error of at most {$g['max_loo_pp']} pp; such gaps stay empty.",
            'A missing score is estimated from the best calibration out of a benchmark the model was measured on, if its score there lies within one training-range width of the scores the calibration was fitted on; further out the gap stays empty. Estimates are never used to make further estimates.',
            'Several same-capability benchmarks may be combined into a multivariate mapping: an elastic net with non-negative coefficients whose lasso zeroes the useless sources or a greedy forward search finds the features, '
                . 'and then a linear fit and a multivariate Michaelis–Menten curve compete. It is stored only if it passes the gate and beats the target\'s best single calibration, '
                . 'and preferred for a model measured on all of its sources - a model missing one source falls back to the univariate path.',
            'Cross-domain predictability and the multivariate view are analyses only: no estimate crosses a capability.',
            "Confidence: <b>high</b> for an error up to {$r['high_max_pp']} pp, <b>medium</b> up to {$r['medium_max_pp']} pp, <b>low</b> above; "
                . "extrapolation, a fit on fewer than {$r['min_reliable_n']} models or R² below {$r['min_informative_r2']} each lower it by one level.",
            'The harness tax (see <a href="/harness-tax">/harness-tax</a>) measures how much harnesses disagree about the same models on the same benchmark, from measured scores only; '
                . 'it never feeds the estimates, and it is why each of them holds for its source harness\'s evaluation setup only.',
            'Estimates are predictions, not measurements, and hold for the source leaderboard\'s evaluation setup only.',
        ];
        // the end-to-end validation (method.js validated() reads the same numbers)
        $h = $this->index['holdout'] ?? null;
        if ($h !== null) {
            $lv = $h['by_level_mae_pp'];
            $rules[] = sprintf(
                'The whole pipeline is validated end to end: masking measured scores and refitting everything, estimates fill about %d%% of masked cells at about %.1f pp mean absolute error '
                    . '(%d%% lower than a matrix-completion baseline on the same cells); the confidence levels are correctly ordered (%.1f / %.1f / %.1f pp realized MAE for high/medium/low), '
                    . 'though the ± labels understate the realized RMSE by roughly %.0f–%.0f%%; reweighted to the published mix, a published estimate should be expected to carry about %.1f pp MAE (%.1f pp RMSE).',
                round(100 * $h['random_coverage'][0]),
                $h['random_mae_pp'][0],
                (int) round($h['pipeline_vs_svd2_pct']),
                $lv['high'], $lv['medium'], $lv['low'],
                100 * (min($h['label_inflation_rmse']) - 1), 100 * (max($h['label_inflation_rmse']) - 1),
                $h['reweighted']['mae_pp'], $h['reweighted']['rmse_pp'],
            );
        }
        return $rules;
    }

    // -- markdown ----------------------------------------------------------------------

    /** where a page's Markdown is: its URL with .md appended, index.md for the home page */
    public static function markdownUrl(string $url): string
    {
        return (str_ends_with($url, '/') ? "{$url}index" : $url) . '.md';
    }

    /** whether a path is one of the site's pages (each has its Markdown), not the data, the API or a file */
    public static function isPage(string $path): bool
    {
        return !preg_match('#^/(api|data|assets)/|^/[^/]+\.\w+$#', $path);
    }

    /** a page (one of the page methods above) served at $path, as Markdown: its <main> with a title line */
    public function markdown(array $page, string $path): string
    {
        $doc = \Dom\HTMLDocument::createFromString("<!DOCTYPE html><body>{$page['main']}", LIBXML_NOERROR);
        $h1 = $doc->querySelector('h1');
        $eyebrow = $doc->querySelector('.eyebrow');
        $h1->remove();
        $eyebrow->remove();
        return '# ' . trim($h1->textContent) . "\n\n" . implode(' · ', [$eyebrow->textContent, Api::SITE_URL . $path, "data retrieved {$this->date}"])
            . "\n\n" . self::blocks($doc->body) . "\n";
    }

    // the elements the pages put in a line of text
    private const INLINE = ['a', 'b', 'code', 'span', 'br'];

    /** an element's children as Markdown blocks: headings, paragraphs, lists and tables */
    private static function blocks(\Dom\Node $parent): string
    {
        $blocks = [];
        $run = '';   // text and inline elements, up to the next block
        foreach ($parent->childNodes as $node) {
            if (!$node instanceof \Dom\Element || in_array($node->localName, self::INLINE, true)) {
                $run .= self::inline($node);
                continue;
            }
            $blocks[] = self::squash($run);
            $run = '';
            $blocks[] = match ($tag = $node->localName) {
                'h1', 'h2', 'h3', 'h4', 'h5', 'h6' => str_repeat('#', (int) $tag[1]) . ' ' . self::squash(self::inline($node)),
                'p' => self::squash(self::inline($node)),
                'ul' => implode("\n", array_map(fn ($li) => '- ' . self::squash(self::inline($li)), [...$node->querySelectorAll('li')])),
                'table' => self::markdownTable($node),
                'pre' => "```\n" . rtrim($node->textContent) . "\n```",
                default => self::blocks($node),
            };
        }
        $blocks[] = self::squash($run);
        return implode("\n\n", array_filter($blocks, fn ($b) => $b !== ''));
    }

    private static function inline(\Dom\Node $node): string
    {
        if (!$node instanceof \Dom\Element) {
            return $node instanceof \Dom\Text ? preg_replace('/\s+/', ' ', $node->textContent) : '';
        }
        if ($node->localName === 'br' || $node->localName === 'code') {
            return $node->localName === 'br' ? "\n" : '`' . $node->textContent . '`';
        }
        $text = implode('', array_map(self::inline(...), [...$node->childNodes]));
        return match ($node->localName) {
            'a' => '[' . trim($text) . '](' . self::markdownHref($node->getAttribute('href') ?? '') . ')',
            'b' => '**' . trim($text) . '**',
            default => $text,
        };
    }

    /** a <table> as a Markdown table, its first row the head */
    private static function markdownTable(\Dom\Element $table): string
    {
        $lines = [];
        foreach ($table->querySelectorAll('tr') as $i => $tr) {
            $cells = array_map(fn ($c) => self::cell(self::squash(self::inline($c))), [...$tr->querySelectorAll('th, td')]);
            $lines[] = '| ' . implode(' | ', $cells) . ' |';
            if ($i === 0) {
                $lines[] = '|' . str_repeat('---|', count($cells));
            }
        }
        return implode("\n", $lines);
    }

    /** text for a Markdown table cell: on one line, its pipes escaped */
    private static function cell(string $text): string
    {
        return str_replace(['|', "\n"], ['\|', ' '], $text);
    }

    /** a link in the Markdown pages: absolute, and to the Markdown of the site's own pages */
    private static function markdownHref(string $href): string
    {
        if (!str_starts_with($href, '/') || str_starts_with($href, '//')) {
            return $href;
        }
        return self::isPage($href) ? self::markdownUrl(Api::SITE_URL . $href) : Api::SITE_URL . $href;
    }

    /** inline text (its white space already collapsed, a <br> a line break) trimmed, line by line */
    private static function squash(string $text): string
    {
        return trim(preg_replace(['/ *\n */', '/  +/'], ["\n", ' '], $text));
    }

    // -- html ------------------------------------------------------------------------

    private function result(string $title, string $description, ?string $canonical, string $body): array
    {
        return ['title' => $title, 'description' => $description, 'canonical' => $canonical, 'main' => "<div class=\"page\">$body" . self::agentHint() . '</div>'];
    }

    // for AI agents reading a page as text: app.js replaces <main> with the page it renders, so people
    // see it only when that fails (.booting in style.css)
    private static function agentHint(): string
    {
        return '<p class="agent-hint">AI agents: query scores by name at <code>' . self::esc(Api::SEARCH)
            . '</code> (examples: <a href="/api.md">' . Api::SITE_URL . '/api.md</a>).</p>';
    }

    private function header(string $eyebrow, string $h1, string $html): string
    {
        return '<header class="page-head"><div class="eyebrow">' . self::esc($eyebrow) . '</div><h1 class="h2">' . self::esc($h1) . "</h1>$html</header>";
    }

    /** a table of cells already in HTML */
    private function table(array $head, array $rows): string
    {
        $tr = fn ($cells, $tag) => '<tr>' . implode('', array_map(fn ($c) => "<$tag>$c</$tag>", $cells)) . '</tr>';
        return '<div class="list-wrap"><table class="list"><thead>' . $tr(array_map(self::esc(...), $head), 'th') . '</thead><tbody>'
            . implode('', array_map(fn ($r) => $tr($r, 'td'), $rows)) . '</tbody></table></div>';
    }

    private function benchmarkList(): string
    {
        $groups = [];
        foreach ($this->benchmarks as $b) {
            $groups[$b['capability']][] = '<li>' . $this->link($b) . '</li>';
        }
        return implode('', array_map(
            fn ($cap, $items) => '<h3 class="h3">' . self::esc($this->capabilities[$cap] ?? $cap) . '</h3><ul>' . implode('', $items) . '</ul>',
            array_keys($groups), $groups
        ));
    }

    /** a link to a benchmark's or a model's page */
    private function link(array $object): string
    {
        return '<a href="' . self::esc(self::path($object['page'])) . '">' . self::esc($object['label'] ?? $object['name']) . '</a>';
    }

    /** where a score comes from: measured, or an estimate with its error and confidence */
    private static function source(array $s): string
    {
        $e = $s['estimate'];
        return $e === null ? 'measured' : 'estimated' . ($e['error_pp'] === null ? '' : ' ± ' . self::error($e['error_pp'])) . ", {$e['confidence']} confidence";
    }

    /** an error in percentage points; a dash when there is none (a fit with no cross-validated error) */
    private static function error(?float $pp): string
    {
        return $pp === null ? '—' : number_format($pp, 1) . ' pp';
    }

    private static function pct(float $v): string
    {
        return number_format($v * 100, 1);
    }

    private static function path(string $url): string
    {
        return parse_url($url, PHP_URL_PATH);
    }

    private static function esc(string|int|float $s): string
    {
        return htmlspecialchars((string) $s, ENT_QUOTES);
    }
}
