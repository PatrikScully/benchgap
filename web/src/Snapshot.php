<?php

declare(strict_types=1);

namespace Benchgap;

use PDO;
use PDOException;

/**
 * The site's data document (data/benchgap.json), computed from the
 * benchgap database.
 *
 * It carries everything the browser would otherwise have to re-derive: the
 * rendered equation and a sampled curve per mapping, the dense-core display
 * flags, the display labels, and a confidence level for every estimate, so
 * the front-end only renders.
 *
 * Confidence of a gapfilled score:
 * - base level from the mapping's leave-one-out RMSE: <= HIGH_MAX_PP is high,
 *   <= MEDIUM_MAX_PP is medium, above is low;
 * - each of these demotes it one level (low is the floor): extrapolated
 *   (input outside the training range), fitted on fewer than MIN_RELIABLE_N
 *   paired models, R² below MIN_INFORMATIVE_R2.
 * The reasons are exported too, so the site can say why an estimate has low
 * confidence instead of only that it does.
 */
final class Snapshot
{
    // The method's own settings, shown on the site; tests/test_web.py checks they
    // match src/benchgap (fit.py quality gate, report.py display filter and the
    // capability order, which is the order of CAPABILITY_LABELS).
    public const QUALITY_GATE = ['min_pairs' => 5, 'min_r2' => 0.3, 'max_loo_pp' => 15.0];
    // how far a calibration extrapolates, in widths of its training range beyond either end (gapfill.py REACH)
    public const REACH = 1.0;
    public const DENSE = ['min_models' => 8, 'min_benchmarks' => 3];
    // the benchmarks the site lists: at least one estimate, this many models, measured or estimated, and enough of
    // them measured. Else the leaderboard is hardly more than estimates (13 measured models and 128 estimated ones).
    // The counts, the dense core and the models listed are all of listed benchmarks; an unlisted one
    // has no page and no API entry, but its measured scores still make estimates.
    public const LISTED = ['min_estimated' => 1, 'min_models' => 10, 'min_measured' => 8, 'min_measured_pct' => 10];
    // the leaderboard on the home page; see home()
    public const DEFAULT_BENCH = 'terminal-bench41/current';

    private const RELIABILITY = [
        'high_max_pp' => 5.0, 'medium_max_pp' => 10.0, 'min_reliable_n' => 8, 'min_informative_r2' => 0.5,
    ];
    private const TIERS = ['high', 'medium', 'low'];

    public const CAPABILITY_LABELS = [
        'agentic-terminal' => 'Agentic · terminal',
        'agentic-tool' => 'Agentic · tools',
        'coding' => 'Coding',
        'math' => 'Math',
        'knowledge' => 'Knowledge & reasoning',
        'instruction-following' => 'Instruction following',
        'multilingual' => 'Multilingual',
        'vision' => 'Vision & documents',
        'long-context' => 'Long context',
        'general' => 'General',
    ];

    /** Model name prefix => [provider id, label]; first match wins, the rest is "other". */
    private const PROVIDERS = [
        '/^Claude/' => ['anthropic', 'Anthropic'],
        '/^(GPT|o\d)/' => ['openai', 'OpenAI'],
        '/^Gemini/' => ['google', 'Google'],
        '/^Grok/' => ['xai', 'xAI'],
        '/^DeepSeek/' => ['deepseek', 'DeepSeek'],
        '/^GLM/' => ['zhipu', 'Zhipu (GLM)'],
        '/^Qwen/' => ['alibaba', 'Alibaba (Qwen)'],
        '/^Kimi/' => ['moonshot', 'Moonshot'],
        '/^MiniMax/' => ['minimax', 'MiniMax'],
        '/^Mistral/' => ['mistral', 'Mistral'],
        '/^Nemotron/' => ['nvidia', 'NVIDIA'],
        '/^Muse/' => ['meta', 'Meta'],
        '/^MiMo/' => ['xiaomi', 'Xiaomi'],
        '/^Step/' => ['stepfun', 'StepFun'],
    ];
    private const OTHER_PROVIDER = ['other', 'Other'];

    private const METHOD_LABELS = [
        'linear' => 'linear',
        'mm' => 'Michaelis–Menten',
        'mm_offset' => 'Michaelis–Menten + offset',
        'mm_offset_inv' => 'inverse Michaelis–Menten',
        'hill' => 'Hill',
        'logistic' => 'offset logistic',
        'linear_mv' => 'ridge regression (multivariate)',
        'mm_mv' => 'multivariate Michaelis–Menten',
        'enet_mv' => 'elastic net (multivariate)',
    ];

    /** The one source of the data loaded before the database named sources (src/benchgap/sources.json) */
    private const FIRST_SOURCE = [
        'id' => 'benchlm', 'name' => 'BenchLM.ai', 'url' => 'https://benchlm.ai/data',
        'license' => 'CC BY-NC 4.0', 'license_url' => 'https://creativecommons.org/licenses/by-nc/4.0/',
        'attribution' => 'Data from BenchLM.ai',
        'changes' => 'Percentages converted to fractions; metrics that are not percentages left out; benchmark names and groups adapted.',
        'tier' => 'archived', 'frozen' => null, 'fetched' => null, 'changed' => null, 'newest_model' => null, 'newest_release' => null,
    ];

    /** The data document for the database behind $db. */
    public static function build(PDO $db): array
    {
        // a database loaded before benchmarks had descriptions has no such column
        $description = self::hasColumn($db, 'benchmarks', 'description') ? 'b.description' : 'NULL AS description';
        $versions = $db->query(
            'SELECT v.id, v.version, v.harness, v.source_url, b.name AS benchmark, b.capability, b.label, b.featured, '
            . $description . ' FROM benchmark_versions v JOIN benchmarks b ON b.id = v.benchmark_id'
        )->fetchAll();
        $rank = array_flip(array_keys(self::CAPABILITY_LABELS));
        usort($versions, fn ($a, $b) => [$rank[$a['capability']] ?? 99, $a['benchmark'], $a['version']]
            <=> [$rank[$b['capability']] ?? 99, $b['benchmark'], $b['version']]);

        $benchmarks = [];
        foreach ($versions as $r) {
            $key = "{$r['benchmark']}/{$r['version']}";
            $benchmarks[] = [
                'id' => (int) $r['id'],
                'key' => $key,
                'label' => $r['label'] ?? "{$r['benchmark']} {$r['version']}",
                'capability' => $r['capability'],
                'harness' => $r['harness'],
                'source_url' => $r['source_url'],
                // what the benchmark is about (BenchLM's description, or its source's: src/benchgap/sources/)
                'description' => $r['description'],
                // the original benchmarks, which the leaderboard picker shows first
                'featured' => (bool) $r['featured'],
            ];
        }
        $capabilities = [];
        foreach (array_unique(array_column($benchmarks, 'capability')) as $c) {
            $capabilities[] = ['id' => $c, 'label' => self::CAPABILITY_LABELS[$c] ?? $c];
        }

        // only the selected (best) mapping per benchmark pair is shown and used by gapfill
        $mappings = [];
        foreach ($db->query('SELECT * FROM mappings ORDER BY id') as $m) {
            $m['metrics'] = json_decode($m['metrics_json'], true);
            $pair = "{$m['from_version_id']}:{$m['to_version_id']}";
            if (!isset($mappings[$pair]) || self::fitError($m) < self::fitError($mappings[$pair])) {
                $mappings[$pair] = $m;
            }
        }
        $mappings = array_column($mappings, null, 'id');
        ksort($mappings);
        $multi = [];
        foreach ($db->query('SELECT * FROM multi_mappings ORDER BY id') as $m) {
            $m['metrics'] = json_decode($m['metrics_json'], true);
            $multi[$m['id']] = $m;
        }
        $points = [];
        foreach ($db->query('SELECT mapping_id, model_id, x, y FROM mapping_points ORDER BY mapping_id, model_id') as $p) {
            $points[$p['mapping_id']][] = [(int) $p['model_id'], self::num($p['x']), self::num($p['y'])];
        }

        $scores = [];
        $used = [];
        $usesMulti = [];
        $sourceUrl = array_column($benchmarks, 'source_url', 'id');
        $sources = self::dataSources($db);
        $retrieved = ['b' => [], 'm' => []];    // when each benchmark's and each model's newest score was retrieved
        $quality = [];      // each benchmark's scores by tier
        // each benchmark's scores highest first, as the leaderboards and the API list them
        foreach ($db->query('SELECT * FROM scores ORDER BY version_id, value DESC, model_id, source') as $s) {
            $row = ['m' => (int) $s['model_id'], 'b' => (int) $s['version_id'], 'v' => self::num($s['value'])];
            if ($s['source'] === 'measured') {
                // where it is from (d: a source's id), when it was retrieved (t), its own page if not the
                // benchmark's (u) and its quality tier if not its source's (q). A score without a source is
                // from before scores had one, when all were BenchLM's: its credit must not lapse
                $from = $s['data_source'] ?? self::FIRST_SOURCE['id'];
                $url = isset($s['data_source']) ? ($s['source_url'] ?: $sources[$from]['url']) : $sourceUrl[$s['version_id']];
                $tier = $s['tier'] ?? $sources[$from]['tier'];
                $quality[$s['version_id']][$tier] = ($quality[$s['version_id']][$tier] ?? 0) + 1;
                $scores[] = $row + ['s' => 'm', 'd' => $from] + array_filter([
                    't' => $s['retrieved_at'],
                    'u' => $url === $sourceUrl[$s['version_id']] ? null : $url,
                    'q' => $tier === $sources[$from]['tier'] ? null : $tier,
                ], fn ($x) => $x !== null);
                foreach (['b' => $s['version_id'], 'm' => $s['model_id']] as $of => $id) {
                    $retrieved[$of][$id] = max($retrieved[$of][$id] ?? '', $s['retrieved_at'] ?? '');
                }
                $sources[$from]['n_measured']++;
                $sources[$from]['retrieved_at'] = max($sources[$from]['retrieved_at'], $s['retrieved_at']);
                continue;
            }
            $pred = $s['prediction_json'] ? json_decode($s['prediction_json'], true) : [];
            if (isset($s['multi_mapping_id'], $multi[$s['multi_mapping_id']])) {
                $mp = $multi[$s['multi_mapping_id']];
                $usesMulti[$row['b']] = true;
                $from = [];
                foreach ($pred['input_scores'] ?? [] as $b => $x) {
                    $from[] = ['b' => (int) $b, 'v' => self::num($x)];
                }
                $via = ['kind' => 'multi', 'mapping' => (int) $mp['id'], 'n' => (int) $mp['n_points'], 'from' => $from];
            } elseif (isset($s['mapping_id'], $mappings[$s['mapping_id']])) {
                $mp = $mappings[$s['mapping_id']];
                $used[$mp['id']] = ($used[$mp['id']] ?? 0) + 1;
                $via = ['kind' => 'uni', 'mapping' => (int) $mp['id'], 'n' => (int) $mp['n_points'],
                    'from' => [['b' => (int) $mp['from_version_id'], 'v' => self::num($pred['input_score'] ?? null)]]];
            } else {
                continue;  // orphaned estimate (its mapping was refitted away)
            }
            $extrapolated = (bool) ($pred['extrapolated'] ?? false);
            $loo = $mp['metrics']['LOO_RMSE'] ?? null;
            [$tier, $why] = self::reliability($loo, $mp['metrics']['R2'] ?? null, (int) $mp['n_points'], $extrapolated);
            $scores[] = $row + [
                's' => 'e',
                'sd' => self::num($loo),
                'tier' => $tier,
                'why' => $why,
                'x' => $extrapolated,
                'method' => $mp['method'],
                // the mapping it came from and the scores it was given, as JSON text (explained() reads it):
                // as arrays those of every estimate take tens of MB, and a request needs a few
                'via' => json_encode($via, JSON_THROW_ON_ERROR),
            ];
        }

        // counts from the exported scores, so they always match what the site shows: a benchmark's
        // over all of its scores (they decide whether it is listed), everything else over listed ones
        $count = [];
        foreach ($scores as $sc) {
            $count['b'][$sc['b']][$sc['s']] = ($count['b'][$sc['b']][$sc['s']] ?? 0) + 1;
        }
        $listed = [];
        foreach ($benchmarks as &$b) {
            $b['n_measured'] = $count['b'][$b['id']]['m'] ?? 0;
            $b['n_estimated'] = $count['b'][$b['id']]['e'] ?? 0;
            $b['retrieved_at'] = ($retrieved['b'][$b['id']] ?? '') ?: null;
            // live: an independent source updates it; reported: only model makers still add scores
            $b['status'] = match (true) {
                isset($quality[$b['id']]['independent']) => 'live',
                isset($quality[$b['id']]['vendor-reported']) => 'reported',
                default => 'archived',
            };
            $b['n_archived'] = $quality[$b['id']]['archived'] ?? 0;   // of its measured scores
            $b['listed'] = $b['n_estimated'] >= self::LISTED['min_estimated']
                && $b['n_measured'] + $b['n_estimated'] >= self::LISTED['min_models']
                && $b['n_measured'] >= self::LISTED['min_measured']
                && 100 * $b['n_measured'] >= self::LISTED['min_measured_pct'] * ($b['n_measured'] + $b['n_estimated']);
            if ($b['listed']) {
                $listed[$b['id']] = true;
            }
        }
        unset($b);
        $tiers = array_fill_keys(self::TIERS, 0);
        $measured = [];
        foreach ($scores as $sc) {
            if (!isset($listed[$sc['b']])) {
                continue;
            }
            $count['m'][$sc['m']][$sc['s']] = ($count['m'][$sc['m']][$sc['s']] ?? 0) + 1;
            if ($sc['s'] === 'e') {
                $tiers[$sc['tier']]++;
            } else {
                $measured[] = ['model_id' => $sc['m'], 'version_id' => $sc['b']];
            }
        }
        [$denseVersions, $denseModels] = self::denseCore($measured);
        foreach ($benchmarks as &$b) {
            $b['dense'] = isset($denseVersions[$b['id']]);
        }
        unset($b);

        $models = [];
        // by name, ignoring case (LOWER: SQLite's case-insensitive collation is an error on MySQL)
        foreach ($db->query('SELECT id, slug, name FROM models ORDER BY LOWER(name), name') as $m) {
            $name = $m['name'] ?? $m['slug'];
            $models[] = [
                'id' => (int) $m['id'],
                'slug' => $m['slug'],
                'name' => $name,
                'provider' => self::provider($name),
                'dense' => isset($denseModels[$m['id']]),
                'listed' => isset($count['m'][$m['id']]),
                'n_measured' => $count['m'][$m['id']]['m'] ?? 0,
                'n_estimated' => $count['m'][$m['id']]['e'] ?? 0,
                'retrieved_at' => ($retrieved['m'][$m['id']] ?? '') ?: null,
            ];
        }

        $mappingDocs = [];
        foreach ($mappings as $m) {
            $params = json_decode($m['params_json'], true);
            $range = $m['train_range_json'] ? json_decode($m['train_range_json'], true) : null;
            $xRange = $range ? [self::num($range['x_min']), self::num($range['x_max'])] : null;
            // the inputs the estimates may come from, within [0, 1]; sampled like the curve's x
            $reach = $range ? [
                round(max(0.0, $range['x_min'] - self::REACH * ($range['x_max'] - $range['x_min'])), 4),
                round(min(1.0, $range['x_max'] + self::REACH * ($range['x_max'] - $range['x_min'])), 4),
            ] : null;
            $mappingDocs[] = [
                'id' => (int) $m['id'],
                'from' => (int) $m['from_version_id'],
                'to' => (int) $m['to_version_id'],
                'method' => $m['method'],
                'equation' => Curves::equation($m['method'], $params),
                // the curve and the points as JSON text (plotted() reads them): as arrays those of every
                // mapping take 80 MB, and a request needs one mapping's
                'curve' => json_encode(Curves::sample($m['method'], $params, [...$xRange ?? [], ...$reach ?? []]), JSON_THROW_ON_ERROR),
                'n' => (int) $m['n_points'],
                'r2' => self::num($m['metrics']['R2'] ?? null),
                'rmse' => self::num($m['metrics']['RMSE'] ?? null),
                'loo' => self::num($m['metrics']['LOO_RMSE'] ?? null),
                'range' => $xRange,
                'reach' => $reach,
                'points' => json_encode($points[$m['id']] ?? [], JSON_THROW_ON_ERROR),
                'n_used' => $used[$m['id']] ?? 0,
            ];
        }
        usort($mappingDocs, fn ($p, $q) => ($p['loo'] ?? INF) <=> ($q['loo'] ?? INF));   // the best first

        // the cross-domain view's fits (never used for estimates), compact: [from, to, method,
        // n, r2, loo, passes]; there are none before the first build that has the table
        $cross = [];
        foreach (self::hasTable($db, 'cross_mappings') ? $db->query('SELECT * FROM cross_mappings ORDER BY id') : [] as $m) {
            $metrics = json_decode($m['metrics_json'], true);
            $cross[] = [(int) $m['from_version_id'], (int) $m['to_version_id'], $m['method'], (int) $m['n_points'],
                self::num($metrics['R2'] ?? null, 3), self::num($metrics['LOO_RMSE'] ?? null, 4), (bool) $m['passes']];
        }

        // the multivariate view's fits (never used for estimates): alone is the LOO error of the
        // best of its features alone, used whether any of the target's estimates comes from a
        // multivariate mapping, points [model, measured, leave-one-out prediction]
        $multiView = [];
        foreach (self::hasTable($db, 'cross_multi_mappings') ? $db->query('SELECT * FROM cross_multi_mappings ORDER BY id') : [] as $m) {
            $metrics = json_decode($m['metrics_json'], true);
            $multiView[] = [
                'to' => (int) $m['to_version_id'],
                'from' => json_decode($m['feature_version_ids_json'], true),
                'method' => $m['method'],
                'n' => (int) $m['n_points'],
                'r2' => self::num($metrics['R2'] ?? null, 3),
                'loo' => self::num($metrics['LOO_RMSE'] ?? null, 4),
                'alone' => self::num($m['alone_loo'], 4),
                'passes' => (bool) $m['passes'],
                'used' => isset($usesMulti[$m['to_version_id']]),
                'points' => array_map(fn ($p) => [(int) $p[0], self::num($p[1], 4), self::num($p[2], 4)], json_decode($m['points_json'], true)),
            ];
        }

        // the harness-tax analysis (never used for estimates; benchgap harness-tax): the
        // benchmark families, every pair's metrics and per-model deltas with provenance;
        // there are none before the first run that has the tables
        $versionById = array_column($benchmarks, null, 'id');
        $harnessTax = self::harnessTax($db, $versionById);

        // those with a measured score, most scores first
        $sources = array_filter($sources, fn ($s) => $s['n_measured'] > 0);
        usort($sources, fn ($p, $q) => $q['n_measured'] <=> $p['n_measured']);

        $harnesses = array_values(array_unique(array_column($benchmarks, 'harness')));
        sort($harnesses);
        $estimated = array_sum($tiers);
        $runs = Runs::of($benchmarks);
        $site = [
            'meta' => [
                'generated_at' => self::generatedAt($db),
                'retrieved_at' => $db->query("SELECT MAX(retrieved_at) FROM scores WHERE source = 'measured'")->fetchColumn(),
                'harnesses' => $harnesses,
                'sources' => $sources,
                'counts' => [
                    'models' => count(array_filter($models, fn ($m) => $m['listed'])),
                    'benchmarks' => count($listed),
                    'measured' => count($measured),
                    'archived' => array_sum(array_column(array_filter($benchmarks, fn ($b) => $b['listed']), 'n_archived')),
                    'estimated' => $estimated,
                    'mappings' => count($mappingDocs),
                    'cross_mappings' => count($cross),
                    'cross_multi_mappings' => count($multiView),
                    'confidence' => $tiers,
                ],
                'quality_gate' => self::QUALITY_GATE + ['n_candidates' => count(Curves::EQUATIONS)],
                'confidence_levels' => self::RELIABILITY,
                'dense' => self::DENSE,
                'listed' => self::LISTED,
                'methods' => self::METHOD_LABELS,
                'providers' => array_column([...array_values(self::PROVIDERS), self::OTHER_PROVIDER], 1, 0),
                // the home page's benchmark
                'home' => self::home($benchmarks),
            ],
            'capabilities' => $capabilities,
            'benchmarks' => $benchmarks,
            'models' => $models,
            'scores' => $scores,
            'mappings' => $mappingDocs,
            // as text: 35,000 small arrays take 17 MB of every request, and two documents show them
            'cross_mappings' => json_encode($cross, JSON_THROW_ON_ERROR),
            'cross_summary' => self::crossSummary($cross, $listed, $versionById),
            'cross_multi_mappings' => $multiView,
            'harness_tax' => $harnessTax,
            'picker' => self::picker($benchmarks, $runs),
            'runs' => $runs,
            'holdout' => self::holdout($db),
        ];
        // the model-compare view's numbers depend only on the build: made once, here
        $site['compare'] = Compare::compute($site);
        return $site;
    }

    /**
     * The leaderboard picker's order of each capability's listed benchmarks (ids, by
     * capability): the original (featured) benchmarks first, in the site's order, then the
     * others, the most measured first.
     * Of the runs of one benchmark ($runs: Runs::of()) only the lead is in it.
     */
    private static function picker(array $benchmarks, array $runs): array
    {
        $merged = array_diff(array_column(array_merge(...array_column($runs, 'runs')), 'id'), array_column($runs, 'lead'));
        $out = [];
        foreach ($benchmarks as $b) {
            if ($b['listed'] && !in_array($b['id'], $merged, true)) {
                $out[$b['capability']][$b['featured'] ? 'featured' : 'rest'][] = $b;
            }
        }
        foreach ($out as &$c) {
            $rest = $c['rest'] ?? [];
            usort($rest, fn ($p, $q) => [$q['n_measured'], strtolower($p['label'])] <=> [$p['n_measured'], strtolower($q['label'])]);
            $c = array_column([...$c['featured'] ?? [], ...$rest], 'id');
        }
        return $out;
    }

    /**
     * The cross-domain fits between listed benchmarks by "from:to" capability pair: how many
     * benchmark pairs were fitted (n) and passed the gate (n_pass), the median LOO error of those
     * that pass and the best one as [from, to, loo] (both null when none pass).
     */
    private static function crossSummary(array $cross, array $listed, array $versionById): array
    {
        $byCaps = [];
        foreach ($cross as [$from, $to, , , , $loo, $passes]) {
            if (!isset($listed[$from], $listed[$to])) {
                continue;
            }
            $caps = $versionById[$from]['capability'] . ':' . $versionById[$to]['capability'];
            $byCaps[$caps]['n'] = ($byCaps[$caps]['n'] ?? 0) + 1;
            if ($passes && $loo !== null) {
                $byCaps[$caps]['ok'][] = [$from, $to, $loo];
            }
        }
        $summary = [];
        foreach ($byCaps as $caps => $c) {
            $ok = $c['ok'] ?? [];
            usort($ok, fn ($p, $q) => $p[2] <=> $q[2]);
            $summary[$caps] = [
                'n' => $c['n'],
                'n_pass' => count($ok),
                'median' => $ok ? $ok[intdiv(count($ok), 2)][2] : null,
                'best' => $ok[0] ?? null,
            ];
        }
        return $summary;
    }

    /**
     * The harness-tax analysis (harness_tax.py) of this database, or empty lists if it
     * has never been run. Families carry their registered versions; each pair carries
     * its metrics and every per-model delta with both scores' retrieval dates (the
     * source URLs stay on the pair's versions); aggregates are served as computed.
     */
    private static function harnessTax(PDO $db, array $versionById): array
    {
        if (!self::hasTable($db, 'harness_tax_pairs')) {
            return ['families' => [], 'pairs' => [], 'deltas' => [], 'aggregates' => []];
        }
        $measured = [];
        foreach ($db->query("SELECT version_id, COUNT(*) AS n FROM scores WHERE source = 'measured' GROUP BY version_id") as $r) {
            $measured[$r['version_id']] = (int) $r['n'];
        }
        $families = [];
        $familyVersions = [];       // family_id => its versions, gathered from the pairs
        foreach ($db->query('SELECT * FROM harness_tax_families ORDER BY family_id') as $f) {
            $families[$f['family_id']] = [
                'family_id' => $f['family_id'],
                'label' => $f['label'],
                'capability' => $f['capability'],
                'tier' => $f['tier'],
                'same_item_set' => $f['same_item_set'],
                'status' => $f['status'],
                'pair_type' => $f['pair_type'],
                'audit_note' => $f['audit_note'],
                'origin' => $f['origin'],
                'versions' => [],
            ];
        }
        $pairs = [];
        // a pair with fewer than 5 models on both (harness_tax.MIN_OVERLAP) says nothing of its harnesses: not shown
        foreach ($db->query('SELECT * FROM harness_tax_pairs WHERE low_overlap = 0 ORDER BY family_id, id') as $p) {
            $f = $families[$p['family_id']];
            $sides = [];
            foreach (['a' => $p['version_a_id'], 'b' => $p['version_b_id']] as $side => $vid) {
                $v = $versionById[$vid] ?? null;
                $familyVersions[$p['family_id']][$vid] = [
                    'key' => $v['key'] ?? null,
                    'name' => $v === null ? null : explode('/', $v['key'])[0],
                    'harness' => $v['harness'] ?? null,
                    'n' => $measured[$vid] ?? 0,
                ];
                $sides[$side] = ['key' => $v['key'] ?? null, 'harness' => $v['harness'] ?? null, 'source_url' => $v['source_url'] ?? null];
            }
            $pairs[$p['id']] = [
                'id' => (int) $p['id'],
                'family_id' => $p['family_id'],
                'tier' => $f['tier'],
                'capability' => $f['capability'],
                'pair_type' => $p['pair_type'],
                'same_item_set' => $f['same_item_set'],
                'status' => $f['status'],
                'low_overlap' => (bool) $p['low_overlap'],
                'a' => $sides['a'],
                'b' => $sides['b'],
                'n' => (int) $p['n_models'],
                'mean_abs_pp' => self::num($p['mean_abs_pp'], 2),
                'median_abs_pp' => self::num($p['median_abs_pp'], 2),
                'max_abs_pp' => self::num($p['max_abs_pp'], 2),
                'share_gt_5' => self::num($p['share_gt_5'], 3),
                'share_gt_10' => self::num($p['share_gt_10'], 3),
                'kendall_tau' => self::num($p['kendall_tau'], 3),
                'n_rank_flips' => (int) $p['n_rank_flips'],
                'n_positive' => (int) $p['n_positive'],
                'n_negative' => (int) $p['n_negative'],
                'sign_p' => self::num($p['sign_p'], 4),
                'directionality' => self::num($p['directionality'], 3),
            ];
        }
        $families = array_intersect_key($families, $familyVersions);      // (one without such a pair is not shown either)
        foreach ($families as $familyId => &$f) {
            // insertion order: each version enters at its first pair, a before b
            $f['versions'] = array_values($familyVersions[$familyId]);
        }
        unset($f);
        $deltas = [];
        foreach ($db->query(
            'SELECT d.pair_id, d.model_id, m.slug, m.name, d.score_a, d.score_b, d.delta_pp,'
            . ' sa.retrieved_at AS retrieved_a, sb.retrieved_at AS retrieved_b'
            . ' FROM harness_tax_deltas d'
            . ' JOIN harness_tax_pairs p ON p.id = d.pair_id AND p.low_overlap = 0'
            . ' JOIN models m ON m.id = d.model_id'
            . " LEFT JOIN scores sa ON sa.model_id = d.model_id AND sa.version_id = p.version_a_id AND sa.source = 'measured'"
            . " LEFT JOIN scores sb ON sb.model_id = d.model_id AND sb.version_id = p.version_b_id AND sb.source = 'measured'"
            . ' ORDER BY d.pair_id, m.name'
        ) as $d) {
            $deltas[$d['pair_id']][] = [
                'model_id' => (int) $d['model_id'],
                'slug' => $d['slug'],
                'name' => $d['name'],
                'score_a' => self::num($d['score_a'], 4),
                'score_b' => self::num($d['score_b'], 4),
                'delta_pp' => self::num($d['delta_pp'], 2),
                'retrieved_a' => $d['retrieved_a'],
                'retrieved_b' => $d['retrieved_b'],
            ];
        }
        $aggregates = $db->query('SELECT aggregates_json FROM harness_tax_aggregates WHERE id = 1')->fetchColumn();
        // the biggest disagreement first, as every page lists them
        $pairs = array_values($pairs);
        usort($pairs, fn ($x, $y) => $y['mean_abs_pp'] <=> $x['mean_abs_pp']);
        return [
            'families' => array_values($families),
            'pairs' => $pairs,
            'deltas' => $deltas,          // by pair id (the site's data document only)
            'aggregates' => $aggregates ? json_decode($aggregates, true) : [],
        ];
    }

    /** A mapping of the snapshot with its curve and points as arrays. */
    public static function plotted(array $mapping): array
    {
        foreach (['curve', 'points'] as $k) {
            $mapping[$k] = json_decode($mapping[$k], true, flags: JSON_THROW_ON_ERROR);
        }
        return $mapping;
    }

    /**
     * The home page's benchmark key: DEFAULT_BENCH, or if the data has no such listed benchmark,
     * the listed one with the most measured scores. One that is no longer updated only if all are.
     * $benchmarks: arrays with key, listed, n_measured, status.
     */
    public static function home(array $benchmarks): string
    {
        $listed = array_filter($benchmarks, fn ($b) => $b['listed']);
        $live = array_filter($listed, fn ($b) => ($b['status'] ?? null) === 'live');
        $measured = array_column($live ?: $listed, 'n_measured', 'key');
        if (!$measured || isset($measured[self::DEFAULT_BENCH])) {
            return self::DEFAULT_BENCH;
        }
        return (string) array_search(max($measured), $measured, true);
    }

    /** A score of build() with where an estimate came from (via) as arrays. */
    public static function explained(array $score): array
    {
        if (isset($score['via'])) {
            $score['via'] = json_decode($score['via'], true, flags: JSON_THROW_ON_ERROR);
        }
        return $score;
    }

    /** Of a benchmark's scores, the estimates that a univariate mapping made. */
    public static function through(int $mapping, array $scores): array
    {
        return array_values(array_filter($scores, fn ($s) => isset($s['via']) && str_starts_with($s['via'], "{\"kind\":\"uni\",\"mapping\":$mapping,")));
    }

    /** Identifies the database's current build cheaply, without building the document. */
    public static function version(PDO $db): string
    {
        return self::generatedAt($db) . ' ' . $db->query('SELECT COUNT(*) FROM scores')->fetchColumn();
    }

    /** Confidence level of a gapfilled score and the reasons for it. */
    public static function reliability(?float $looRmse, ?float $r2, int $n, bool $extrapolated): array
    {
        $why = [];
        if ($looRmse === null) {
            $level = 2;
            $why[] = 'no cross-validated error available';
        } else {
            $pp = $looRmse * 100;
            $level = $pp <= self::RELIABILITY['high_max_pp'] ? 0 : ($pp <= self::RELIABILITY['medium_max_pp'] ? 1 : 2);
            if ($level === 1) {
                $why[] = sprintf('cross-validated error ±%.1f pp', $pp);
            } elseif ($level === 2) {
                $why[] = sprintf('large cross-validated error ±%.1f pp', $pp);
            }
        }
        if ($extrapolated) {
            $level++;
            $why[] = 'extrapolated beyond the scores the mapping was fitted on';
        }
        if ($n < self::RELIABILITY['min_reliable_n']) {
            $level++;
            $why[] = "fitted on only $n paired models";
        }
        if ($r2 !== null && $r2 < self::RELIABILITY['min_informative_r2']) {
            $level++;
            $why[] = sprintf('mapping explains only %.0f%% of the variance (R²=%.2f)', $r2 * 100, $r2);
        }
        return [self::TIERS[min($level, 2)], $why];
    }

    /** Provider id of a model, from its name. */
    public static function provider(string $name): string
    {
        foreach (self::PROVIDERS as $pattern => [$id]) {
            if (preg_match($pattern, $name)) {
                return $id;
            }
        }
        return self::OTHER_PROVIDER[0];
    }

    /**
     * Benchmark version ids and model ids of the dense core shown by default:
     * repeatedly drop versions with fewer than DENSE['min_models'] measured
     * models and models with fewer than DENSE['min_benchmarks'] measured
     * versions until both hold. Display only; the data keeps everything.
     */
    private static function denseCore(array $measured): array
    {
        $versions = array_fill_keys(array_column($measured, 'version_id'), true);
        $models = array_fill_keys(array_column($measured, 'model_id'), true);
        do {
            $perVersion = $perModel = [];
            foreach ($measured as ['model_id' => $m, 'version_id' => $v]) {
                if (isset($versions[$v], $models[$m])) {
                    $perVersion[$v] = ($perVersion[$v] ?? 0) + 1;
                    $perModel[$m] = ($perModel[$m] ?? 0) + 1;
                }
            }
            $dropV = array_filter(array_keys($versions), fn ($v) => ($perVersion[$v] ?? 0) < self::DENSE['min_models']);
            $dropM = array_filter(array_keys($models), fn ($m) => ($perModel[$m] ?? 0) < self::DENSE['min_benchmarks']);
            $versions = array_diff_key($versions, array_flip($dropV));
            $models = array_diff_key($models, array_flip($dropM));
        } while ($dropV || $dropM);
        return [$versions, $models];
    }

    /**
     * The masked-holdout evaluation of the whole pipeline (holdout.py, benchgap holdout):
     * the shipped results file's runs and headline summary, or nothing if it has
     * never been stored. Analysis only: a validation of the estimates, never an input.
     */
    private static function holdout(PDO $db): array
    {
        if (!self::hasTable($db, 'holdout_eval')) {
            return ['headline' => null, 'runs' => []];
        }
        $headline = null;
        $runs = [];
        foreach ($db->query('SELECT run_id, summary_json FROM holdout_eval ORDER BY id') as $r) {
            $parsed = json_decode($r['summary_json'], true);
            if ($r['run_id'] === 'headline') {
                $headline = $parsed;
            } else {
                $runs[] = $parsed;
            }
        }
        return ['headline' => $headline, 'runs' => $runs];
    }

    private static function hasTable(PDO $db, string $table): bool
    {
        try {
            $db->query("SELECT 1 FROM $table LIMIT 1");
            return true;
        } catch (PDOException) {
            return false;
        }
    }

    private static function hasColumn(PDO $db, string $table, string $column): bool
    {
        try {
            $db->query("SELECT $column FROM $table LIMIT 1");
            return true;
        } catch (PDOException) {
            return false;
        }
    }

    /** The data sources by id, with no scores counted yet. */
    private static function dataSources(PDO $db): array
    {
        $rows = self::hasTable($db, 'data_sources') ? $db->query('SELECT * FROM data_sources')->fetchAll() : [];
        return array_map(fn ($s) => $s + ['retrieved_at' => null, 'n_measured' => 0],
            array_column($rows, null, 'id') + [self::FIRST_SOURCE['id'] => self::FIRST_SOURCE]);
    }

    /** Sort key of a candidate mapping: lowest LOO error, then lowest RMSE. */
    private static function fitError(array $m): array
    {
        return [$m['metrics']['LOO_RMSE'] ?? 1e9, $m['metrics']['RMSE'] ?? 1e9];
    }

    /** When the data was built: the newest row in the database, as UTC ISO 8601. */
    private static function generatedAt(PDO $db): ?string
    {
        $latest = max(array_map(
            fn ($table) => $db->query("SELECT MAX(created_at) FROM $table")->fetchColumn(),
            ['scores', 'mappings', 'multi_mappings']
        ));
        return $latest ? str_replace(' ', 'T', $latest) . 'Z' : null;
    }

    /** A float rounded for a compact payload (null stays null). */
    private static function num(mixed $x, int $digits = 6): ?float
    {
        return $x === null ? null : round((float) $x, $digits);
    }
}
