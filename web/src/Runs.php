<?php

declare(strict_types=1);

namespace Benchgap;

/**
 * Benchmarks that are on the site more than once, each time run by someone else.
 *
 * The leaderboard shows such a benchmark as one button, and a "Run by" switch on its page goes from
 * run to run. Only the navigation is merged: every run keeps its own page, scores and calibrations,
 * because the same model can score differently in another harness (the harness tax).
 *
 * A group holds runs of the same test only. Left out on purpose, although the names are alike:
 * the published ProgramBench (makers report the share of tests passed, the runs count programs),
 * Artificial Analysis's Decision Index (an index of its own), LiveCodeBench v6 and Pro (other
 * questions), HLE with and without tools (other rules), and HealthBench Professional as published
 * (its scoring is not stated; Artificial Analysis's is length-adjusted).
 */
final class Runs
{
    private const PUBLISHED = 'Published';
    private const VALS = 'Vals AI';
    private const AA = 'Artificial Analysis';

    /** The benchmark's label => its runs: benchmark name => who ran it */
    public const GROUPS = [
        'Terminal-Bench 4.1' => ['terminal-bench41' => self::PUBLISHED, 'vals-terminal-bench-4-1' => self::VALS],
        'Terminal-Bench 4.0' => ['terminal-bench' => self::PUBLISHED, 'aa-terminal-bench4' => self::AA],
        'Terminal-Bench 2.1' => ['terminal-bench#terminal-bench-2-1' => self::PUBLISHED, 'vals-terminal-bench21' => self::VALS, 'aa-terminal-bench21' => self::AA],
        'Terminal-Bench-Science' => ['terminal-bench-science' => self::PUBLISHED, 'vals-terminal-bench-science' => self::VALS],
        'SWE-bench Verified' => ['swe-bench-verified' => self::PUBLISHED, 'vals-swe-bench' => self::VALS],
        'ProgramBench (fully resolved)' => ['programbench-resolved' => 'Meta', 'vals-programbench' => self::VALS],
        'SWE-bench Multimodal' => ['swe-bench-multimodal' => self::PUBLISHED, 'vals-swebench-multimodal' => self::VALS],
        'SciCode' => ['scicode' => self::PUBLISHED, 'aa-sci-code' => self::AA],
        'LiveCodeBench' => ['livecodebench' => self::PUBLISHED, 'vals-livecodebench' => self::VALS, 'aa-live-code-bench' => self::AA],
        'FrontierCode 2.0' => ['frontiercode-2' => self::PUBLISHED, 'aa-frontier-code2' => self::AA],
        'GPQA Diamond' => ['gpqa-diamond' => self::PUBLISHED, 'epoch-gpqa-diamond' => 'Epoch AI', 'openrouter-gpqa-diamond' => 'OpenRouter', 'vals-gpqa-diamond' => self::VALS, 'aa-gpqa-diamond' => self::AA],
        'MMLU-Pro' => ['mmlu-pro' => self::PUBLISHED, 'vals-mmlu-pro' => self::VALS, 'aa-mmlu-pro' => self::AA, 'mmlu-pro-arcee' => 'Arcee'],
        'HLE' => ['hle' => self::PUBLISHED, 'aa-hle' => self::AA],
        'MMMU-Pro' => ['mmmu-pro' => self::PUBLISHED, 'aa-mmmu-pro' => self::AA],
        'IFBench' => ['ifbench' => self::PUBLISHED, 'aa-if-bench' => self::AA],
        'MATH-500' => ['math-500' => self::PUBLISHED, 'aa-math500' => self::AA],
        'AIME 2025' => ['aime2025' => self::PUBLISHED, 'aa-aime2025' => self::AA],
        'HMMT February 2026' => ['hmmtfeb2026' => self::PUBLISHED, 'matharena-hmmt-feb-2026' => 'MathArena'],
        'Apex' => ['apex' => self::PUBLISHED, 'matharena-apex' => 'MathArena'],
        'Apex Shortlist' => ['apex-shortlist' => self::PUBLISHED, 'matharena-apex-shortlist' => 'MathArena'],
        'AutomationBench' => ['automationbench' => self::PUBLISHED, 'aa-automation-bench' => self::AA],
        'τ-Banking' => ['tau-banking-knowledge' => 'Sierra', 'aa-tau3-banking' => self::AA],
        'EnterpriseOps-Gym' => ['enterpriseops-gym' => self::PUBLISHED, 'aa-enterprise-ops-gym' => self::AA],
        'SkillsBench' => ['skills-bench' => self::PUBLISHED, 'skillsbench' => 'BenchFlow', 'vals-skillsbench' => self::VALS],
        'SRE-Bench' => ['srebench' => self::PUBLISHED, 'vals-srebench' => self::VALS],
        'BioMysteryBench' => ['biomysterybench' => self::PUBLISHED, 'vals-biomysterybench' => self::VALS],
        'HealthBench (raw)' => ['healthbench' => self::PUBLISHED, 'aa-health-bench' => self::AA],
        'HealthBench (length-adjusted)' => ['healthbench-length-adjusted' => self::PUBLISHED, 'aa-health-bench-length-adjusted' => self::AA],
        'HealthBench Professional (raw)' => ['healthbench-professional-raw' => self::PUBLISHED, 'aa-health-bench-professional-raw' => self::AA],
    ];

    /** Of a group's runs the button opens the one whose data is the most alive, then the one with the most models. */
    private const ALIVE = ['live' => 2, 'reported' => 1, 'archived' => 0];

    /**
     * The groups with at least two listed benchmarks, as ['lead' => the id the button opens,
     * 'label' => ..., 'runs' => [['id' => ..., 'by' => ...], ...]].
     */
    public static function of(array $benchmarks): array
    {
        $listed = array_column(array_filter($benchmarks, fn ($b) => $b['listed']), null, 'key');
        $out = [];
        foreach (self::GROUPS as $label => $names) {
            $runs = [];
            $lead = null;
            foreach ($names as $name => $by) {
                $b = $listed["$name/current"] ?? null;
                if ($b === null) {
                    continue;
                }
                $runs[] = ['id' => $b['id'], 'by' => $by];
                $rank = [self::ALIVE[$b['status']], $b['n_measured']];
                if ($lead === null || $rank > $lead[0]) {
                    $lead = [$rank, $b['id']];
                }
            }
            if (count($runs) > 1) {
                $out[] = ['lead' => $lead[1], 'label' => $label, 'runs' => $runs];
            }
        }
        return $out;
    }

    /** The other runs of the benchmark with this key: key => who ran it. */
    public static function others(string $key): array
    {
        foreach (self::GROUPS as $names) {
            $keys = array_combine(array_map(fn ($name) => "$name/current", array_keys($names)), $names);
            if (isset($keys[$key])) {
                unset($keys[$key]);
                return $keys;
            }
        }
        return [];
    }
}
