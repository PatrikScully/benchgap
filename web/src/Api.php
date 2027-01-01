<?php

declare(strict_types=1);

namespace Benchgap;

/**
 * The public API (api/v1/...): the site's data document (Snapshot) as
 * read-only resources with stable, human-readable keys. It holds what the site shows:
 * the listed benchmarks, their scores and the models with one, and the calibrations and
 * fits between listed benchmarks (as Site's documents); the harness tax, as its page, every
 * registered family. Benchmarks are
 * addressed by name/version and models by slug, never by database ids, which
 * change between builds; mappings keep their id, the only handle they have.
 * The endpoints are described in web/api/v1/openapi.json.
 */
final class Api
{
    private const VERSION = 'v1';
    public const SITE_URL = 'https://benchgap.net';
    private const URL = self::SITE_URL . '/api/' . self::VERSION;
    private const REPO_URL = 'https://github.com/hollorol/benchgap';
    // the endpoints, relative to the base URL, by name
    public const ENDPOINTS = [
        'search' => 'search',
        'benchmarks' => 'benchmarks.json',
        'benchmark' => 'benchmarks/{name}/{version}.json',
        'models' => 'models.json',
        'model' => 'models/{slug}.json',
        'scores' => 'scores.json',
        'scores_csv' => 'scores.csv',
        'mappings' => 'mappings.json',
        'mapping' => 'mappings/{id}.json',
        'harness_tax' => 'harness-tax.json',
        'harness_tax_family' => 'harness-tax/{family_id}.json',
        'openapi' => 'openapi.json',
    ];
    private const CSV_COLUMNS = [
        'model', 'model_name', 'provider', 'benchmark', 'benchmark_label', 'capability',
        'score', 'source', 'confidence', 'error_pp', 'extrapolated', 'method', 'inputs',
        'data_source', 'license', 'source_url', 'retrieved_at', 'tier',   // new columns go last
    ];

    private readonly array $data;   // the snapshot, narrowed to what the site shows
    // snapshot rows by database id (all of them: an estimate on a listed benchmark may come from a
    // score measured on an unlisted one), and the listed ones by their public keys
    private array $bench;
    private array $model;
    private array $mapping;
    private array $benchByKey;
    private array $modelBySlug;
    // the snapshot's scores by benchmark, model and univariate mapping id; made into API objects only
    // as they are sent (score()): all of them at once take more memory than the server gives a request
    private array $scoresBy = ['benchmark' => [], 'model' => [], 'mapping' => []];
    private array $sources;         // the data sources (Snapshot::sources), by id
    private string $dataNotice;
    private array $about;           // fields every JSON document carries

    public function __construct(array $data)
    {
        $this->bench = array_column($data['benchmarks'], null, 'id');
        $this->model = array_column($data['models'], null, 'id');
        $listed = array_filter(array_column($data['benchmarks'], 'listed', 'id'));
        $data['benchmarks'] = array_values(array_filter($data['benchmarks'], fn ($b) => $b['listed']));
        $data['models'] = array_values(array_filter($data['models'], fn ($m) => $m['listed']));
        $data['mappings'] = array_values(array_filter($data['mappings'], fn ($m) => isset($listed[$m['from']], $listed[$m['to']])));
        $data['cross_multi_mappings'] = array_values(array_filter($data['cross_multi_mappings'],
            fn ($m) => isset($listed[$m['to']]) && !array_diff_key(array_flip($m['from']), $listed)));
        $this->mapping = array_column($data['mappings'], null, 'id');
        $this->benchByKey = array_column($data['benchmarks'], null, 'key');
        $this->modelBySlug = array_column($data['models'], null, 'slug');
        // the scores on listed benchmarks (whose models are the listed ones), indexed in the same pass
        $scores = [];
        foreach ($data['scores'] as $s) {
            if (!isset($listed[$s['b']])) {
                continue;
            }
            $scores[] = $s;
            $this->scoresBy['benchmark'][$s['b']][] = $s;
            $this->scoresBy['model'][$s['m']][] = $s;
            if ($s['s'] === 'e' && $s['via']['kind'] === 'uni') {
                $this->scoresBy['mapping'][$s['via']['mapping']][] = $s;
            }
        }
        $data['scores'] = $scores;
        $this->data = $data;
        $meta = $data['meta'];
        $this->sources = array_column($meta['sources'] ?? [], null, 'id');
        $this->dataNotice = 'Measured scores: ' . implode('; ', array_map(fn ($s) => "data from {$s['name']} ({$s['url']}), {$s['license']} ({$s['license_url']})"
            . ($s['frozen'] ? ", as of {$s['frozen']}" : ", retrieved {$s['retrieved_at']}") . ', modified',
            // BenchLM, whose terms are the strictest, first
            array_intersect_key($this->sources, ['benchlm' => 1]) + $this->sources))
            . '. Each score names its own source and license. Estimates are benchgap\'s additions. The benchgap code is MIT-licensed.';
        $this->about = [
            'api_version' => self::VERSION,
            'generated_at' => $meta['generated_at'],
            'data_retrieved_at' => $meta['retrieved_at'],
            'harnesses' => $meta['harnesses'],
            'counts' => $meta['counts'],
        ];
    }

    // -- documents ---------------------------------------------------------------

    public function index(): array
    {
        return $this->about + [
            'documentation' => self::SITE_URL . '/api',
            'search' => $this->searchUsage(),
            'openapi' => self::URL . '/openapi.json',
            'source_code' => self::REPO_URL,
            'data_notice' => $this->dataNotice,
            'data_sources' => array_values($this->sources),
            'endpoints' => self::ENDPOINTS,
            'confidence_levels' => $this->data['meta']['confidence_levels'],
            'quality_gate' => $this->data['meta']['quality_gate'],
            'capabilities' => $this->data['capabilities'],
            'holdout' => $this->data['holdout']['headline'],
        ];
    }

    /** The home page's benchmark key (Snapshot::home; for the site's pages, not part of the API). */
    public function home(): string
    {
        return $this->data['meta']['home'];
    }

    public function benchmarks(): array
    {
        return $this->about + ['benchmarks' => array_map($this->benchmarkObject(...), $this->data['benchmarks'])];
    }

    /** One benchmark with its scores, highest first; null if there is no such benchmark. */
    public function benchmark(string $key): ?array
    {
        $b = $this->benchByKey[$key] ?? null;
        if ($b === null) {
            return null;
        }
        // highest first (Snapshot)
        return $this->about + ['benchmark' => $this->benchmarkObject($b), 'scores' => $this->scoresOf('benchmark', $b['id'])];
    }

    public function models(): array
    {
        return $this->about + ['models' => array_map($this->modelObject(...), $this->data['models'])];
    }

    public function model(string $slug): ?array
    {
        $m = $this->modelBySlug[$slug] ?? null;
        if ($m === null) {
            return null;
        }
        return $this->about + [
            'model' => $this->modelObject($m),
            'scores' => $this->scoresOf('model', $m['id']),
        ];
    }

    /** Every score; a generator, for serve.php json() to write them one by one. */
    public function scores(): array
    {
        return $this->about + ['scores' => $this->eachScore()];
    }

    private function eachScore(): \Generator
    {
        foreach ($this->data['scores'] as $s) {
            yield $this->score($s);
        }
    }

    /** The scores of one benchmark, model or mapping ($by), by its id. */
    private function scoresOf(string $by, int $id): array
    {
        return array_map($this->score(...), $this->scoresBy[$by][$id] ?? []);
    }

    public function mappings(): array
    {
        // the snapshot lists mappings by id
        return $this->about + ['mappings' => array_map(fn ($m) => $this->mappingObject($m), $this->data['mappings'])];
    }

    /** The multivariate view's fits, by benchmark key (for its page; not part of the API). */
    public function multivariate(): array
    {
        return array_map(fn ($m) => [
            'target' => $this->bench[$m['to']]['key'],
            'features' => array_map(fn ($f) => $this->bench[$f]['key'], $m['from']),
            'method_name' => $this->methodName($m['method']),
            'n_models' => $m['n'],
            'loo_rmse_pp' => self::pp($m['loo']),
            'alone_loo_rmse_pp' => self::pp($m['alone']),
        ], $this->data['cross_multi_mappings']);
    }

    /**
     * The model-compare view's numbers (for its page; not part of the API): every model's
     * general performance (Compare::compute()) and the frontier, its top tenth among dense
     * models, strongest first.
     */
    public function compare(): array
    {
        $doc = $this->data['compare'];
        $shape = fn (array $rows): array => array_map(fn ($r): array => [
            'slug' => $this->model[$r[0]]['slug'],
            'name' => $this->model[$r[0]]['name'],
            'provider' => $this->model[$r[0]]['provider'],
            'dense' => $this->model[$r[0]]['dense'],
            'general' => $r[1],
            'n' => $r[2],
            'measured' => $r[3],
        ], $rows);
        return ['general' => $shape($doc['general']), 'frontier' => $shape($doc['frontier'])];
    }

    /**
     * The harness-tax analysis: the families, every pair with its metrics, the tier
     * aggregates and the audit queue. Measured scores only; never used for estimates.
     */
    public function harnessTax(): array
    {
        return $this->about + [
            'measured_only' => true,
            'families' => array_map($this->harnessFamilyObject(...), $this->data['harness_tax']['families']),
            'pairs' => array_map($this->harnessPairObject(...), $this->data['harness_tax']['pairs']),
            'aggregates' => $this->data['harness_tax']['aggregates'],
            'audit' => ['outliers' => $this->outliers()],
            'url' => self::URL . '/harness-tax.json',
        ];
    }

    /** One family's pairs with every per-model delta and its provenance; null if there is none. */
    public function harnessTaxFamily(string $familyId): ?array
    {
        $families = array_values(array_filter($this->data['harness_tax']['families'], fn ($f) => $f['family_id'] === $familyId));
        if (!$families) {
            return null;
        }
        $deltas = $this->data['harness_tax']['deltas'];
        $pairs = array_values(array_filter($this->data['harness_tax']['pairs'], fn ($p) => $p['family_id'] === $familyId));
        return $this->about + [
            'measured_only' => true,
            'family' => $this->harnessFamilyObject($families[0]),
            'pairs' => array_map(fn ($p) => $this->harnessPairObject($p)
                + ['deltas' => array_map($this->harnessDeltaObject(...), $deltas[$p['id']] ?? [])], $pairs),
        ];
    }

    // a per-model |delta| beyond this lands in the audit queue (harness_tax.OUTLIER_PP)
    private const OUTLIER_PP = 20.0;

    /** The audit queue: per-model deltas beyond OUTLIER_PP, with both scores' provenance. */
    private function outliers(): array
    {
        $byId = [];
        foreach ($this->data['harness_tax']['pairs'] as $p) {
            $byId[$p['id']] = $p;
        }
        $out = [];
        foreach ($this->data['harness_tax']['deltas'] as $pairId => $deltas) {
            foreach ($deltas as $d) {
                if (abs($d['delta_pp']) > self::OUTLIER_PP) {
                    $p = $byId[$pairId];
                    $out[] = $this->harnessDeltaObject($d)
                        + ['family_id' => $p['family_id'], 'a' => $p['a'], 'b' => $p['b']];
                }
            }
        }
        return $out;
    }

    private function harnessFamilyObject(array $f): array
    {
        return [
            'family_id' => $f['family_id'],
            'label' => $f['label'],
            'capability' => $f['capability'],
            'tier' => $f['tier'],
            'same_item_set' => $f['same_item_set'],
            'status' => $f['status'],
            'pair_type' => $f['pair_type'],
            'audit_note' => $f['audit_note'],
            'origin' => $f['origin'],
            'versions' => $f['versions'],
            'url' => self::URL . '/harness-tax/' . rawurlencode($f['family_id']) . '.json',
        ];
    }

    private function harnessPairObject(array $p): array
    {
        return [
            'family_id' => $p['family_id'],
            'tier' => $p['tier'],
            'capability' => $p['capability'],
            'pair_type' => $p['pair_type'],
            'same_item_set' => $p['same_item_set'],
            'status' => $p['status'],
            'low_overlap' => $p['low_overlap'],
            'a' => $p['a'],
            'b' => $p['b'],
            'n_models' => $p['n'],
            'mean_abs_pp' => $p['mean_abs_pp'],
            'median_abs_pp' => $p['median_abs_pp'],
            'max_abs_pp' => $p['max_abs_pp'],
            'share_gt_5pp' => $p['share_gt_5'],
            'share_gt_10pp' => $p['share_gt_10'],
            'kendall_tau' => $p['kendall_tau'],
            'n_rank_flips' => $p['n_rank_flips'],
            'n_positive' => $p['n_positive'],
            'n_negative' => $p['n_negative'],
            'sign_test_p' => $p['sign_p'],
            'directionality' => $p['directionality'],
        ];
    }

    private function harnessDeltaObject(array $d): array
    {
        return [
            'model' => $d['slug'],
            'name' => $d['name'],
            'score_a' => $d['score_a'],
            'score_b' => $d['score_b'],
            'delta_pp' => $d['delta_pp'],
            'retrieved_a' => $d['retrieved_a'],
            'retrieved_b' => $d['retrieved_b'],
        ];
    }

    /**
     * The id of the calibration from one benchmark (key) to another; null if there is none.
     * Ids are renumbered whenever the data is rebuilt, so the pages are addressed by the pair
     */
    public function mappingId(string $from, string $to): ?int
    {
        $f = $this->benchByKey[$from]['id'] ?? null;
        $t = $this->benchByKey[$to]['id'] ?? null;
        foreach ($this->mapping as $id => $m) {
            if ($m['from'] === $f && $m['to'] === $t) {
                return $id;
            }
        }
        return null;
    }

    /** One mapping with its points, curve and the estimates it produced. */
    public function mapping(int $id): ?array
    {
        $m = $this->mapping[$id] ?? null;
        if ($m === null) {
            return null;
        }
        return $this->about + [
            'mapping' => $this->mappingObject($m, true),
            'estimates' => $this->scoresOf('mapping', $id),
        ];
    }

    /** Every score as CSV rows (CSV_COLUMNS), for spreadsheets. */
    public function scoresCsv(): string
    {
        $out = fopen('php://temp', 'r+');
        fputcsv($out, self::CSV_COLUMNS, escape: '');
        foreach ($this->eachScore() as $s) {
            $e = $s['estimate'] ?? [];
            $m = $this->modelBySlug[$s['model']];
            $b = $this->benchByKey[$s['benchmark']];
            fputcsv($out, [
                $s['model'], $m['name'], $m['provider'], $s['benchmark'], $b['label'], $b['capability'],
                $s['score'], $s['source'], $e['confidence'] ?? '', $e['error_pp'] ?? '',
                // v1 has always written the flag as True/False
                isset($e['extrapolated']) ? ($e['extrapolated'] ? 'True' : 'False') : '',
                $e['method'] ?? '',
                implode(';', array_map(fn ($i) => "{$i['benchmark']}={$i['score']}", $e['inputs'] ?? [])),
                $s['provenance']['source'] ?? '', $s['provenance']['license'] ?? '', $s['provenance']['url'] ?? '', $s['provenance']['retrieved_at'] ?? '', $s['provenance']['tier'] ?? '',
            ], escape: '');
        }
        rewind($out);
        return stream_get_contents($out);
    }

    // -- search --------------------------------------------------------------------
    //
    // GET search?model=…&benchmark=…&limit=…: a model and a benchmark found by a loose name,
    // for clients (AI agents above all) that have neither the slug nor the key. It answers only
    // what the site shows: listed models and benchmarks, and of a score what its hover card
    // shows. Its documents are small (a few to a few tens of KB), where the lists are megabytes.

    public const SEARCH = self::URL . '/search?model={model}&benchmark={benchmark}';   // the search's URL template
    public const SEARCH_UNITS = 'score: a fraction from 0 to 1 (0.614 is 61.4%); error_pp: percentage points (the ± on the site)';
    public const SEARCH_LIMIT = 50;
    public const SEARCH_MAX = 500;
    private const SEARCH_SHOWN = 20;      // matches listed with an ambiguous query
    private const SEARCH_SUGGESTED = 5;   // closest names suggested for a query matching nothing
    // characters of the labels that have a plain spelling (τ²-bench is tau2-bench)
    private const SEARCH_SPELLING = ['τ' => 'tau', '¹' => '1', '²' => '2', '³' => '3', 'α' => 'alpha', 'β' => 'beta', 'μ' => 'mu'];

    // the listed models and benchmarks as search candidates, by kind (searchCandidates())
    private array $candidates = [];
    private ?array $examples = null;

    /**
     * A search (its query parameters): the status to answer with and the document.
     * model alone: the model and its scores; benchmark alone: its leaderboard (the top limit);
     * both: the one score. 300 for a name that fits several, 404 for one that fits none.
     */
    public function search(array $query): array
    {
        $param = fn (string $p): string => is_string($query[$p] ?? null) ? trim($query[$p]) : '';
        [$model, $bench] = [$param('model'), $param('benchmark')];
        if ($model === '' && $bench === '') {
            return [400, $this->searchHelp('missing_query', 'Give a model, a benchmark or both.')];
        }
        $limit = $param('limit') === '' ? self::SEARCH_LIMIT
            : filter_var($param('limit'), FILTER_VALIDATE_INT, ['options' => ['min_range' => 1, 'max_range' => self::SEARCH_MAX]]);
        if ($limit === false) {
            return [400, $this->searchHelp('bad_limit', 'limit is a whole number from 1 to ' . self::SEARCH_MAX . '.')];
        }
        $found = ['model' => null, 'benchmark' => null];
        $notes = [];
        foreach (['model' => $model, 'benchmark' => $bench] as $kind => $q) {
            if ($q === '') {
                continue;
            }
            [$how, $hits] = $this->match($kind, $q);
            if ($how === 'close') {
                $notes[] = "No listed $kind is named \"$q\"; read as the closest name, "
                    . ($kind === 'model' ? $hits[0]['name'] : $hits[0]['label']) . '.';
            } elseif ($how !== 'one') {
                return $this->searchMiss($kind, $q, $how, $hits, $query);
            }
            $found[$kind] = $hits[0];
        }
        [$status, $doc] = $this->searchFound($found['model'], $found['benchmark'], $limit);
        return [$status, $notes ? ['note' => implode(' ', $notes)] + $doc : $doc];
    }

    /** a search's answer for the model, the benchmark or both it found */
    private function searchFound(?array $m, ?array $b, int $limit): array
    {
        $about = ['units' => self::SEARCH_UNITS, 'data_retrieved_at' => $this->about['data_retrieved_at'], 'data_notice' => $this->dataNotice];
        $hint = fn (string $p) => "Add &$p= (a row's $p) for one score, with an estimate's reasons and the measured scores it came from.";
        if ($m !== null && $b !== null) {
            $s = $this->scoreOf($m['id'], $b['id']);
            if ($s === null) {
                return [404, [
                    'error' => 'no_score',
                    'model' => $this->modelRef($m),
                    'benchmark' => $this->benchRef($b),
                    'hint' => "{$m['name']} has no score on {$b['label']}, measured or estimated. "
                        . 'Search the model alone for the benchmarks it has one on.',
                    'model_scores' => $this->searchUrl(['model' => $m['slug']]),
                ]];
            }
            return [200, ['model' => $this->modelRef($m), 'benchmark' => $this->benchRef($b)] + $this->searchScore($s, true) + $about];
        }
        if ($m !== null) {
            $rows = array_map(fn ($s) => ['benchmark' => $this->searchName($this->bench[$s['b']]), 'label' => $this->bench[$s['b']]['label']]
                + $this->searchScore($s), $this->scoresBy['model'][$m['id']] ?? []);
            usort($rows, fn ($x, $y) => strcasecmp($x['label'], $y['label']));
            return [200, ['model' => $this->modelRef($m), 'n_scores' => count($rows), 'scores' => $rows, 'hint' => $hint('benchmark')] + $about];
        }
        // highest first (Snapshot)
        $scores = $this->scoresBy['benchmark'][$b['id']] ?? [];
        $rows = [];
        foreach (array_slice($scores, 0, $limit) as $i => $s) {
            $rows[] = ['rank' => $i + 1, 'model' => $this->model[$s['m']]['slug'], 'name' => $this->model[$s['m']]['name']] + $this->searchScore($s);
        }
        return [200, ['benchmark' => $this->benchRef($b), 'n_scores' => count($scores), 'limit' => $limit, 'scores' => $rows,
            'hint' => $hint('model')] + $about];
    }

    /**
     * The models or benchmarks ($kind) a query names, as [how, the snapshot rows]: 'one' and that
     * one or 'many' and those; else 'close' and the one listed name a letter away (a typo: claud opus is Claude Opus, but never
     * another version: its digits must agree); else 'none' and the closest names.
     */
    public function match(string $kind, string $query): array
    {
        $candidates = $this->searchCandidates($kind);
        if ($hits = $this->matchIn($kind, $candidates, $query)) {
            return [count($hits) === 1 ? 'one' : 'many', $hits];
        }
        // the closest by edit distance, of the query to any of a candidate's names
        $q = self::searchKey($query);
        $distance = $nearest = [];
        foreach ($candidates as $i => $c) {
            foreach ($c['keys'] as $k) {
                $d = levenshtein($q, $k);
                if ($d < ($distance[$i] ?? PHP_INT_MAX)) {
                    [$distance[$i], $nearest[$i]] = [$d, $k];
                }
            }
        }
        asort($distance);
        $order = array_keys($distance);
        $digits = fn (string $k) => preg_replace('/\D+/', '', $k);
        if ($order && $distance[$order[0]] === 1 && (count($order) < 2 || $distance[$order[1]] > 1)
            && $digits($nearest[$order[0]]) === $digits($q)) {
            return ['close', [$candidates[$order[0]]['row']]];
        }
        return ['none', array_map(fn ($i) => $candidates[$i]['row'], array_slice($order, 0, self::SEARCH_SUGGESTED))];
    }

    /**
     * The candidates a query names: a slug, key or benchmark name given exactly wins; then a name equal
     * to the query once both are reduced to lowercase letters and digits (gpt5 is GPT-5), then the
     * names that contain it. Of several versions of one benchmark, the current one.
     */
    private function matchIn(string $kind, array $candidates, string $query): array
    {
        $raw = strtolower(trim($query));
        $q = self::searchKey($query);
        $tiers = [
            fn ($c) => in_array($raw, $c['raw'], true),
            fn ($c) => $q !== '' && in_array($q, $c['keys'], true),
            fn ($c) => $q !== '' && array_filter($c['keys'], fn ($k) => str_contains($k, $q)),
        ];
        foreach ($tiers as $fits) {
            $hits = array_column(array_filter($candidates, $fits), 'row');
            if ($kind === 'benchmark') {
                // (a query without a version means the current one)
                $keys = array_flip(array_column($hits, 'key'));
                $hits = array_values(array_filter($hits, fn ($b) => str_ends_with($b['key'], '/current')
                    || !isset($keys[self::benchName($b) . '/current'])));
            }
            if ($hits) {
                return $hits;
            }
        }
        return [];
    }

    /** A search's 300 or 404: the query, and the matches or the closest names, each with its search URL. */
    private function searchMiss(string $kind, string $q, string $how, array $hits, array $query): array
    {
        $entry = fn (array $row): array => ($kind === 'model'
            ? ['slug' => $row['slug'], 'name' => $row['name']]
            : ['name' => $this->searchName($row), 'label' => $row['label']])
            + ['search' => $this->searchUrl([$kind => $kind === 'model' ? $row['slug'] : $this->searchName($row)] + $query)];
        $doc = ['param' => $kind, 'query' => $q];
        if ($how === 'many') {
            return [300, ['error' => 'ambiguous'] + $doc + [
                'n_matches' => count($hits),
                'matches' => array_map($entry, array_slice($hits, 0, self::SEARCH_SHOWN)),
                'hint' => 'Repeat the request with one of the matches (its search URL)'
                    . (count($hits) > self::SEARCH_SHOWN ? ', or a longer name: these are the first ' . self::SEARCH_SHOWN : '') . '.',
            ]];
        }
        return [404, ['error' => 'not_found'] + $doc + [
            'did_you_mean' => array_map($entry, $hits),
            'hint' => "No {$kind} on the site has that name. Repeat the request with one of these, or see "
                . self::URL . ($kind === 'model' ? '/models.json' : '/benchmarks.json') . '.',
        ]];
    }

    /** A 400's document: what went wrong, and how a search is made. */
    private function searchHelp(string $error, string $hint): array
    {
        return ['error' => $error, 'hint' => $hint, 'usage' => $this->searchUsage()];
    }

    /** How a search is made, with examples (for the index, the 400s and the API's 404s). */
    public function searchUsage(): array
    {
        return self::searchHow() + ['examples' => $this->searchExamples()];
    }

    /** How a search is made: what of searchUsage() needs no site data. */
    public static function searchHow(): array
    {
        return [
            'search' => self::SEARCH . '&limit={limit}',
            'params' => [
                'model' => 'a model\'s name or slug, loosely matched (gpt 5, GPT-5 and gpt5 are the same)',
                'benchmark' => 'a benchmark\'s name or label, loosely matched (swe bench verified, GPQA Diamond)',
                'limit' => 'how many rows a leaderboard returns: ' . self::SEARCH_LIMIT . ' unless given, at most ' . self::SEARCH_MAX,
            ],
            'docs' => self::SITE_URL . '/api.md',
        ];
    }

    /**
     * Up to three searches that find something in this build: one score (the home leaderboard's best
     * listed one, measured if it has one), a model's scores, a leaderboard. As [what it does, URL];
     * fewer when the build has no listed benchmark, model or score for them.
     */
    public function searchExamples(): array
    {
        if ($this->examples !== null) {
            return $this->examples;
        }
        $b = $this->benchByKey[$this->home()] ?? $this->data['benchmarks'][0] ?? null;
        $scores = $this->scoresBy['benchmark'][$b['id'] ?? 0] ?? [];
        $top = $scores[0] ?? null;
        foreach ($scores as $s) {
            if ($s['s'] === 'm') {
                $top = $s;
                break;
            }
        }
        $m = $top !== null ? $this->model[$top['m']] : ($this->data['models'][0] ?? null);
        // as a person would type it: τ²-bench as tau2 bench
        $loose = fn (string $label) => trim(preg_replace('/[^a-z0-9.]+/', ' ', self::spell($label)));
        $examples = [];
        if ($top !== null) {
            $examples[] = ["{$m['name']}'s score on {$b['label']}", $this->searchUrl(['model' => $loose($m['name']), 'benchmark' => $loose($b['label'])])];
        }
        if ($m !== null) {
            $examples[] = ["{$m['name']}'s scores on every benchmark", $this->searchUrl(['model' => $loose($m['name'])])];
        }
        if ($b !== null) {
            $examples[] = ["the top 10 on {$b['label']}", $this->searchUrl(['benchmark' => $loose($b['label']), 'limit' => 10])];
        }
        return $this->examples = $examples;
    }

    /** a search's URL; its parameters in a fixed order, only model, benchmark and limit */
    private function searchUrl(array $p): string
    {
        $params = array_filter(['model' => $p['model'] ?? null, 'benchmark' => $p['benchmark'] ?? null, 'limit' => $p['limit'] ?? null],
            fn ($v) => is_scalar($v) && $v !== '');
        return self::URL . '/search?' . http_build_query($params, '', '&', PHP_QUERY_RFC3986);
    }

    /** the name a search finds a benchmark by exactly: its name, with the version if it is not the current one */
    private function searchName(array $b): string
    {
        return str_ends_with($b['key'], '/current') ? self::benchName($b) : $b['key'];
    }

    /** a benchmark's name: its key without the version */
    private static function benchName(array $b): string
    {
        return explode('/', $b['key'], 2)[0];
    }

    /** a score as a search shows it: as on the site, an estimate with its confidence and error (null for a measured one); $full: its hover card's reasons and inputs too */
    private function searchScore(array $s, bool $full = false): array
    {
        $score = $this->score($s);
        $e = $score['estimate'];
        $out = ['score' => $score['score'], 'source' => $score['source'], 'confidence' => $e['confidence'] ?? null, 'error_pp' => $e['error_pp'] ?? null];
        if ($full) {
            $out += [
                'provenance' => $score['provenance'],
                'reasons' => $e['reasons'] ?? null,
                'from' => $e === null ? null
                    : array_map(fn ($f) => ['benchmark' => $this->bench[$f['b']]['label'], 'score' => $f['v']], $s['via']['from']),
            ];
        }
        return $out;
    }

    private function scoreOf(int $model, int $bench): ?array
    {
        foreach ($this->scoresBy['model'][$model] ?? [] as $s) {
            if ($s['b'] === $bench) {
                return $s;
            }
        }
        return null;
    }

    /** a model as a search names it: a part of its API object */
    public function modelRef(array $m): array
    {
        return array_intersect_key($this->modelObject($m), array_flip(['slug', 'name', 'provider_name', 'url', 'page']));
    }

    /** a benchmark as a search names it: a part of its API object */
    public function benchRef(array $b): array
    {
        return array_intersect_key($this->benchmarkObject($b), array_flip(['key', 'label', 'capability', 'url', 'page']));
    }

    /**
     * The models or benchmarks, each as its row, the names a search may give exactly (raw:
     * lowercased) and its names reduced to search keys (keys).
     */
    private function searchCandidates(string $kind): array
    {
        return $this->candidates[$kind] ??= array_map(
            fn ($row) => $kind === 'model'
                ? ['row' => $row, 'raw' => [strtolower($row['slug'])], 'keys' => self::searchKeys([$row['slug'], $row['name']])]
                : ['row' => $row, 'raw' => array_map('strtolower', [$row['key'], self::benchName($row)]),
                    'keys' => self::searchKeys([self::benchName($row), $row['key'], $row['label']])],
            $kind === 'model' ? $this->data['models'] : $this->data['benchmarks']
        );
    }

    private static function searchKeys(array $names): array
    {
        return array_values(array_unique(array_filter(array_map(self::searchKey(...), $names))));
    }

    /** a name as a search compares it: lowercase letters and digits only */
    public static function searchKey(string $name): string
    {
        return preg_replace('/[^a-z0-9]+/', '', self::spell($name));
    }

    /** a name lowercase, with its characters that have a plain spelling spelled so */
    private static function spell(string $name): string
    {
        return strtr(strtolower($name), self::SEARCH_SPELLING);
    }

    // -- objects -------------------------------------------------------------------

    private function benchmarkObject(array $b): array
    {
        [$name, $version] = explode('/', $b['key'], 2);
        return [
            'key' => $b['key'],
            'name' => $name,
            'version' => $version,
            'label' => $b['label'],
            'capability' => $b['capability'],
            'harness' => $b['harness'],
            'source_url' => $b['source_url'],
            'description' => $b['description'],
            'n_measured' => $b['n_measured'],
            'n_archived' => $b['n_archived'] ?? 0,
            'n_estimated' => $b['n_estimated'],
            'retrieved_at' => $b['retrieved_at'] ?? null,
            'status' => $b['status'] ?? null,
            'listed' => $b['listed'],
            'url' => self::URL . '/benchmarks/' . self::keyPath($b['key']) . '.json',
            'page' => self::SITE_URL . '/b/' . self::keyPath($b['key']),
        ];
    }

    private function modelObject(array $m): array
    {
        return [
            'slug' => $m['slug'],
            'name' => $m['name'],
            'provider' => $m['provider'],
            'provider_name' => $this->data['meta']['providers'][$m['provider']] ?? $m['provider'],
            'n_measured' => $m['n_measured'],
            'n_estimated' => $m['n_estimated'],
            'retrieved_at' => $m['retrieved_at'] ?? null,
            'listed' => $m['listed'],
            'url' => self::URL . "/models/{$m['slug']}.json",
            'page' => self::SITE_URL . '/model/' . rawurlencode($m['slug']),
        ];
    }

    private function score(array $s): array
    {
        $out = [
            'model' => $this->model[$s['m']]['slug'],
            'benchmark' => $this->bench[$s['b']]['key'],
            'score' => $s['v'],
            'source' => $s['s'] === 'm' ? 'measured' : 'estimated',
            'estimate' => null,
            'provenance' => $this->provenance($s),
        ];
        if ($s['s'] === 'e') {
            $uni = $s['via']['kind'] === 'uni';
            $out['estimate'] = [
                'confidence' => $s['tier'],
                'error_pp' => self::pp($s['sd']),
                'reasons' => $s['why'],
                'extrapolated' => $s['x'],
                'method' => $s['method'],
                'method_name' => $this->methodName($s['method']),
                'kind' => $uni ? 'univariate' : 'multivariate',
                // (none for the few whose mapping starts at an unlisted benchmark: not shown either)
                'mapping_id' => $uni && isset($this->mapping[$s['via']['mapping']]) ? $s['via']['mapping'] : null,
                'inputs' => array_map(
                    fn ($f) => ['benchmark' => $this->bench[$f['b']]['key'], 'score' => $f['v']],
                    $s['via']['from']
                ),
            ];
        }
        return $out;
    }

    /** Where a measured score is from, under which license and how good it is; null for an estimate (benchgap's own). */
    private function provenance(array $s): ?array
    {
        $d = $this->sources[$s['d'] ?? ''] ?? null;
        return $d === null ? null : [
            'source' => $d['id'],
            'name' => $d['name'],
            'url' => $s['u'] ?? $this->bench[$s['b']]['source_url'] ?? $d['url'],
            'license' => $d['license'],
            'license_url' => $d['license_url'],
            'retrieved_at' => $s['t'] ?? null,
            'tier' => $s['q'] ?? $d['tier'],
        ];
    }

    private function mappingObject(array $m, bool $withPoints = false): array
    {
        $out = [
            'id' => $m['id'],
            'from' => $this->bench[$m['from']]['key'],
            'to' => $this->bench[$m['to']]['key'],
            'method' => $m['method'],
            'method_name' => $this->methodName($m['method']),
            'equation' => $m['equation'],
            'n_models' => $m['n'],
            'r2' => $m['r2'],
            'rmse_pp' => self::pp($m['rmse']),
            'loo_rmse_pp' => self::pp($m['loo']),
            'train_range' => $m['range'],
            'n_estimates' => $m['n_used'],
            'url' => self::URL . "/mappings/{$m['id']}.json",
            'page' => self::SITE_URL . '/calibration/' . self::pairPath($this->bench[$m['from']]['key'], $this->bench[$m['to']]['key']),
        ];
        if ($withPoints) {
            $m = Snapshot::plotted($m);
            $out['points'] = array_map(
                fn ($p) => ['model' => $this->model[$p[0]]['slug'], 'x' => $p[1], 'y' => $p[2]],
                $m['points']
            );
            $out['curve'] = $m['curve'];
        }
        return $out;
    }

    private function methodName(string $method): string
    {
        return $this->data['meta']['methods'][$method] ?? $method;
    }

    /** A fraction as percentage points, 2 decimals. */
    /** a benchmark key in a URL path: each segment escaped (a key may hold a '#') */
    public static function keyPath(string $key): string
    {
        return implode('/', array_map('rawurlencode', explode('/', $key)));
    }

    /** a calibration's address under /calibration (and data/calibration): {from key}/to/{to key} */
    public static function pairPath(string $from, string $to): string
    {
        return self::keyPath($from) . '/to/' . self::keyPath($to);
    }

    private static function pp(?float $x): ?float
    {
        return $x === null ? null : round($x * 100, 2);
    }
}
