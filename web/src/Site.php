<?php

declare(strict_types=1);

namespace Benchgap;

/**
 * The front-end's documents (data/...): each page (assets/js/pages/) loads only its own
 * slice of the site data (Snapshot) instead of every score at once.
 *
 * - site.json: what every page needs (build metadata, capabilities, every
 *   benchmark and model with its counts, the home page's benchmark, the
 *   leaderboard picker's order, the benchmarks with several runs)
 * - home.json, b/{name}/{version}.json: a leaderboard's scores, highest first
 * - model/{slug}.json: a model's scores on the listed benchmarks
 * - matrix.json: every listed benchmark's cells, as [model, benchmark, value, kind]
 *   (kind: CELL_KINDS), each column's measured range and the default row order;
 *   an estimate's details come from score/{m}/{b}.json
 * - calibration.json: the calibrations between listed benchmarks, without
 *   their points and curves, lowest error first
 * - calibration/{from key}/to/{to key}.json: one calibration with its points, curve and estimates (highest first)
 * - cross.json: the cross-domain fits (Snapshot's compact rows) between listed benchmarks
 *   of different capabilities, and their summary by capability pair; never used for estimates
 * - multivariate.json: the multivariate view's fits of listed benchmarks from listed ones;
 *   never used for estimates
 * - api.json: the API page's "Try it" lists (the calibrations, the harness-tax families)
 * - compare.json: the model-compare view's numbers: every model's general performance
 *   (Compare::compute()) and the frontier; never used for estimates
 *
 * Scores, benchmarks, models and mappings keep the Snapshot's shapes, ids and orders: the
 * orders and summaries that do not depend on the visitor are made there, once per build.
 */
final class Site
{
    // a matrix cell's kind: measured, or the confidence of an estimate
    public const CELL_KINDS = ['m' => 0, 'high' => 1, 'medium' => 2, 'low' => 3];

    private const MATRIX_DECIMALS = 4;   // the matrix shows whole percents

    private array $listed;        // listed benchmark ids => true
    private array $benchByKey;
    private array $modelBySlug;
    private array $mapping;       // by id
    private array $byBench = [];  // score indexes by benchmark id, model id and "m:b"
    private array $byModel = [];
    private array $score = [];

    public function __construct(private readonly array $data)
    {
        $this->listed = array_fill_keys(array_column(array_filter($data['benchmarks'], fn ($b) => $b['listed']), 'id'), true);
        $this->benchByKey = array_column($data['benchmarks'], null, 'key');
        $this->modelBySlug = array_column($data['models'], null, 'slug');
        $this->mapping = array_column($data['mappings'], null, 'id');
        foreach ($data['scores'] as $s) {
            $this->byBench[$s['b']][] = $s;
            $this->byModel[$s['m']][] = $s;
            $this->score["{$s['m']}:{$s['b']}"] = $s;
        }
    }

    public function site(): array
    {
        return [
            'meta' => $this->data['meta'],
            'capabilities' => $this->data['capabilities'],
            'benchmarks' => $this->data['benchmarks'],
            'models' => $this->data['models'],
            'picker' => $this->data['picker'],
            'runs' => $this->data['runs'],
            'holdout' => $this->data['holdout']['headline'],   // the method page's numbers (null until it has been run)
        ];
    }

    /** A leaderboard: the benchmark's id and all its scores, highest first; null if there is no such benchmark, or it is not listed. */
    public function board(string $key): ?array
    {
        $b = $this->benchByKey[$key] ?? null;
        return $b === null || !$b['listed'] ? null : ['benchmark' => $b['id'], 'scores' => array_map(Snapshot::explained(...), $this->byBench[$b['id']] ?? [])];
    }

    public function home(): array
    {
        return $this->board($this->data['meta']['home']);
    }

    /** A model's id and its scores on the listed benchmarks; null if there is no such model, or it has none (not listed). */
    public function model(string $slug): ?array
    {
        $m = $this->modelBySlug[$slug] ?? null;
        return $m === null || !$m['listed'] ? null : [
            'model' => $m['id'],
            'scores' => array_map(Snapshot::explained(...),
                array_values(array_filter($this->byModel[$m['id']] ?? [], fn ($s) => isset($this->listed[$s['b']])))),
        ];
    }

    /**
     * The matrix: its cells, each benchmark's measured [min, max] (the column tint), and the
     * models in the default row order (most measured first; a clicked column re-sorts them).
     */
    public function matrix(): array
    {
        $cells = [];
        $range = [];
        foreach ($this->data['scores'] as $s) {
            if (!isset($this->listed[$s['b']])) {
                continue;
            }
            $v = round($s['v'], self::MATRIX_DECIMALS);
            $cells[] = [$s['m'], $s['b'], $v, self::CELL_KINDS[$s['s'] === 'm' ? 'm' : $s['tier']]];
            // a benchmark's scores come highest first (Snapshot): its first measured one is the max
            if ($s['s'] === 'm') {
                $range[$s['b']] ??= [$v, $v];
                $range[$s['b']][0] = $v;
            }
        }
        // the models come by name (Snapshot) and usort is stable: ties stay in name order
        $models = array_values(array_filter($this->data['models'], fn ($m) => $m['listed']));
        usort($models, fn ($p, $q) => $q['n_measured'] <=> $p['n_measured']);
        return ['cells' => $cells, 'range' => (object) $range, 'models' => array_column($models, 'id')];
    }

    /** One score in full (an estimate with where it came from); null if there is none. */
    public function score(int $model, int $benchmark): ?array
    {
        $s = $this->score["$model:$benchmark"] ?? null;
        return $s === null ? null : Snapshot::explained($s);
    }

    public function calibration(): array
    {
        $maps = [];
        foreach ($this->data['mappings'] as $m) {
            if (isset($this->listed[$m['from']], $this->listed[$m['to']])) {
                $maps[] = array_intersect_key($m, array_flip(['id', 'from', 'to', 'method', 'n', 'r2', 'loo', 'n_used']));
            }
        }
        return ['mappings' => $maps];   // the best first (Snapshot)
    }

    /** The cross-domain fits, and their summary by capability pair (Snapshot::crossSummary). */
    public function cross(): array
    {
        return [
            'cross' => array_values(array_filter(
                json_decode($this->data['cross_mappings'], true),
                fn ($m) => isset($this->listed[$m[0]], $this->listed[$m[1]])
            )),
            'summary' => (object) $this->data['cross_summary'],
        ];
    }

    public function multivariate(): array
    {
        return ['multivariate' => array_values(array_filter(
            $this->data['cross_multi_mappings'],
            fn ($m) => isset($this->listed[$m['to']]) && !array_diff_key(array_flip($m['from']), $this->listed)
        ))];
    }

    /**
     * The model-compare view's numbers: every model's general performance (Compare::compute())
     * as [model, general, n, the benchmarks it stands on measured], strongest first, and the
     * frontier (its top tenth among dense models). Never used for estimates.
     */
    public function compare(): array
    {
        return ['compare' => $this->data['compare']];
    }

    /** The harness-tax analysis (pairs, per-model deltas with both scores, aggregates), without slice filtering:
     *  the analysis is over the registered families, not the site's listed benchmarks. */
    public function harnessTax(): array
    {
        $ht = $this->data['harness_tax'];
        $deltas = array_map(fn ($ds) => array_map(fn ($d) => array_intersect_key($d, array_flip(['name', 'score_a', 'score_b', 'delta_pp'])), $ds), $ht['deltas']);
        return ['harness_tax' => ['pairs' => $ht['pairs'], 'deltas' => (object) $deltas, 'aggregates' => $ht['aggregates']]];
    }

    /** The API page's "Try it" lists: the calibrations (best first) and the harness-tax families. */
    public function api(): array
    {
        return [
            'mappings' => array_map(fn ($m) => array_intersect_key($m, array_flip(['id', 'from', 'to', 'loo'])), $this->calibration()['mappings']),
            'families' => array_map(fn ($f) => array_intersect_key($f, array_flip(['family_id', 'label', 'capability'])), $this->data['harness_tax']['families']),
        ];
    }

    /** One calibration with its points and curve, the estimates it made and its reverse; null if there is none. */
    public function mapping(int $id): ?array
    {
        $m = $this->mapping[$id] ?? null;
        if ($m === null) {
            return null;
        }
        $reverse = null;
        foreach ($this->data['mappings'] as $r) {
            if ($r['from'] === $m['to'] && $r['to'] === $m['from']) {
                $reverse = ['id' => $r['id'], 'loo' => $r['loo']];
            }
        }
        return ['mapping' => Snapshot::plotted($m), 'estimates' => array_map(Snapshot::explained(...), Snapshot::through($id, $this->byBench[$m['to']] ?? [])), 'reverse' => $reverse];
    }
}
