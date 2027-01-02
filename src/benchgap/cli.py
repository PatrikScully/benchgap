"""benchgap command-line interface."""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from . import __version__
from .db import connect, init_db, parse_version_spec
from .fit import fit_mappings
from .gapfill import extrapolation, gapfill
from .families import load_families
from .harness_tax import MIN_OVERLAP
from .ingest import ingest_csv
from .report import (
    DEFAULT_MIN_BENCHMARKS,
    DEFAULT_MIN_MODELS,
    mapping_summary,
    multi_mapping_summary,
    render_matrix,
)
from .fitting import predict as predict_with
from .sources.rows import SourceError

DEFAULT_DB = Path("data") / "benchgap.db"
DEFAULT_SEED = Path("data") / "seed" / "scores.csv"


def _conn(args: argparse.Namespace) -> sqlite3.Connection:
    path = Path(args.db)
    if not path.exists() and args.command != "init":
        sys.exit(f"error: database {path} does not exist; run 'benchgap init' first")
    return connect(path)


JOBS_HELP = "processes to fit on (default 0: every core; 1: no parallelism)"
CACHE_HELP = "directory to keep fit results in between runs; unchanged fits are reused"


def _print_kept(done: str, what: str, summary: list[dict], cache) -> None:
    kept = sum(1 for s in summary if not s.get("rejected"))
    print(f"{done}, kept {kept} {what}{cache.stats()}")


def cmd_init(args: argparse.Namespace) -> None:
    conn = connect(args.db)
    init_db(conn)
    print(f"initialized {args.db}")


def cmd_ingest(args: argparse.Namespace) -> None:
    conn = _conn(args)
    n = ingest_csv(conn, args.csv)
    print(f"ingested {n} measured scores from {args.csv}")


def cmd_fit(args: argparse.Namespace) -> None:
    from .cache import FitCache

    conn = _conn(args)
    cache = FitCache(args.cache, "fit")
    summary = fit_mappings(conn, keep=args.keep, jobs=args.jobs, cache=cache)
    cache.save()
    if not summary:
        print("no version pairs with enough paired models to fit")
        return
    for s in summary:
        if s.get("rejected"):
            print(
                f"{s['from']} -> {s['to']}: n={s['n_pairs']}"
                f" rejected (quality gate: {s['rejected']})"
            )
            continue
        print(
            f"{s['from']} -> {s['to']} [{s['capability']}]: n={s['n_pairs']}"
            f" best={s['best_method']} (LOO RMSE {s['best_LOO_RMSE'] * 100:.2f} pp)"
        )
        if args.verbose:
            for method, m in sorted(s["candidates"].items(), key=lambda kv: -kv[1]["R2"]):
                print(
                    f"    {method:<10} R2={m['R2']:.3f}"
                    f" LOO RMSE={m['LOO_RMSE'] * 100:.2f} pp"
                )
    _print_kept(f"fitted {len(summary)} version pairs", "mappings", summary, cache)


def cmd_gapfill(args: argparse.Namespace) -> None:
    conn = _conn(args)
    filled = gapfill(conn)
    for f in filled:
        mark = " (extrapolated)" if f["extrapolated"] else ""
        print(
            f"{f['slug']}: {f['target']} = {f['value'] * 100:.1f}%"
            f" via {f['method']}{mark}"
        )
    print(f"gapfilled {len(filled)} missing scores")


def cmd_harness_tax(args: argparse.Namespace) -> None:
    from . import harness_tax

    conn = _conn(args)
    try:
        analysis = harness_tax.run(
            conn,
            families=load_families(Path(args.families)) if args.families else None,
            min_overlap=args.min_overlap,
            output=Path(args.output) if args.output else None,
            history=Path(args.history) if args.history else None,
        )
    except harness_tax.HarnessTaxError as e:
        sys.exit(f"error: {e}")
    candidates = [f for f in analysis["families"] if f.get("origin") == "auto"]
    for f in candidates:
        print(f"candidate family (auto-detected, review before promoting): {f['family_id']}"
              f" [{f['versions'][0]['name']} + {len(f['versions']) - 1} more]")
    for o in analysis["audit"]["outliers"] if args.verbose else []:     # (a public log may not have Artificial Analysis's)
        print(f"audit: |{o['delta_pp']:.1f} pp| on {o['family_id']} (model {o['model_id']})")
    ratio = analysis["aggregates"]["headline"]["ratio"]
    print(
        f"{len(analysis['pairs'])} pairs over {len(analysis['families'])} families"
        f" ({sum(1 for p in analysis['pairs'] if p['low_overlap'])} low-overlap,"
        f" {len(analysis['audit']['outliers'])} outliers);"
        f" harness tax: agentic vs tool-free headline ratio"
        f" {f'{ratio:.1f}x' if ratio is not None else 'n/a'}"
    )
    if args.output:
        print(f"wrote {args.output}")
    if args.history:
        print(f"appended {args.history}")
    for p in analysis["audit"]["registry"]:
        print(f"registry: {p['family_id']}: {p['detail']}")
    lost = harness_tax.unresolved(analysis)
    if lost:
        # stored all the same: the families that could be measured are not held back
        sys.exit(
            f"error: {len(lost)} registered benchmark{'s' if len(lost) != 1 else ''} left out of the harness tax"
            f" ({', '.join(p['name'] for p in lost)}); update families.json"
        )


def cmd_holdout(args: argparse.Namespace) -> None:
    from . import holdout

    conn = _conn(args)
    runs = holdout.store(conn, Path(args.file) if args.file else None)
    print(f"stored {len(runs)} holdout runs (replacing any earlier ones)")
    for run in runs:
        kind = f"sparse k={run['k']}" if run["scheme"] == "sparse" else "random mask"
        print(
            f"{run['run_id']} ({kind}): filled {run['n_filled']}/{run['n_masked']}"
            f" ({run['coverage'] * 100:.0f}%), MAE {run['pipeline']['mae_pp']:.1f} pp"
        )
    headline = holdout.summary(conn)["headline"]
    if headline:
        levels = headline["by_level_mae_pp"]
        print(
            f"headline: pipeline {headline['pipeline_vs_svd2_pct']:.0f}% lower MAE than a rank-2"
            f" completion; levels {levels['high']}/{levels['medium']}/{levels['low']} pp MAE"
            f" (high/medium/low); a published estimate carries about"
            f" {headline['reweighted']['mae_pp']:.1f} pp MAE ({headline['reweighted']['rmse_pp']:.1f} pp RMSE)"
        )


def cmd_multifit(args: argparse.Namespace) -> None:
    from .cache import FitCache
    from .fit import MAX_LOO_RMSE, MIN_PAIRS, MIN_R2
    from .multivariate import fit_multimappings

    conn = _conn(args)
    cache = FitCache(args.cache, "multifit")
    summary = fit_multimappings(conn, MIN_PAIRS, MIN_R2, MAX_LOO_RMSE, jobs=args.jobs, cache=cache)
    cache.save()
    if not summary:
        print("no targets with enough same-capability overlap for multivariate fits")
        return
    for s in summary:
        if s.get("rejected"):
            print(f"{s['target']} <- {s['features']}: rejected ({s['rejected']})")
            continue
        print(
            f"{s['target']} <- {s['features']}: {s['method']}"
            f" (n={s['n']}, R2={s['R2']:.3f}, LOO RMSE {s['LOO_RMSE'] * 100:.2f} pp)"
        )
    _print_kept(f"searched {len(summary)} targets", "multivariate mappings", summary, cache)


def cmd_crossfit(args: argparse.Namespace) -> None:
    from .cache import FitCache
    from .fit import fit_cross_mappings

    conn = _conn(args)
    left = 0
    if args.minutes:
        from . import shards

        if not args.cache:
            sys.exit("error: --minutes needs --cache, where the fits made in time are kept")
        _, left = shards.fit(conn, "crossfit", 1, 1, Path(args.cache), Path(args.cache), args.minutes * 60, args.jobs)
    cache = FitCache(args.cache, "crossfit")
    summary = fit_cross_mappings(conn, jobs=args.jobs, cache=cache, made_only=bool(args.minutes))
    cache.save()
    for s in summary if args.verbose else []:
        verdict = f"rejected (quality gate: {s['rejected']})" if s["rejected"] else f"LOO RMSE {s['best_LOO_RMSE'] * 100:.2f} pp"
        print(f"{s['from']} -> {s['to']}: n={s['n_pairs']} {verdict}")
    _print_kept(f"fitted {len(summary)} cross-capability pairs", "passing the quality gate", summary, cache)
    if left:
        sys.exit(f"error: the time is over, {left} pairs are not fitted yet: run it again to go on from here")


def cmd_crossmultifit(args: argparse.Namespace) -> None:
    from .cache import FitCache
    from .fit import MAX_LOO_RMSE, MIN_PAIRS, MIN_R2
    from .multivariate import fit_cross_multimappings

    conn = _conn(args)
    cache = FitCache(args.cache, "crossmultifit")
    summary = fit_cross_multimappings(conn, MIN_PAIRS, MIN_R2, MAX_LOO_RMSE, jobs=args.jobs, cache=cache)
    cache.save()
    for s in summary if args.verbose else []:
        verdict = f"rejected (quality gate: {s['rejected']})" if s["rejected"] else f"LOO RMSE {s['LOO_RMSE'] * 100:.2f} pp"
        print(f"{s['target']} ~ {' + '.join(s['features'])}: n={s['n']} {verdict}")
    _print_kept(f"fitted {len(summary)} targets from several benchmarks", "passing the quality gate", summary, cache)


def cmd_report(args: argparse.Namespace) -> None:
    from .report import display_filter

    conn = _conn(args)
    vids, mids = display_filter(conn, args.min_models, args.min_benchmarks)
    n_all_versions = conn.execute("SELECT COUNT(*) FROM benchmark_versions").fetchone()[0]
    n_all_models = conn.execute("SELECT COUNT(*) FROM models").fetchone()[0]
    if len(vids) < n_all_versions or len(mids) < n_all_models:
        print(
            f"display filter: showing {len(vids)}/{n_all_versions} benchmark versions"
            f" and {len(mids)}/{n_all_models} models"
            f" (min {args.min_models} models per version,"
            f" min {args.min_benchmarks} benchmarks per model)"
        )
        print()
    summary = mapping_summary(conn)
    if summary:
        print("mappings:")
        for s in summary:
            print(
                f"  {s['from']} -> {s['to']}: {s['method']}"
                f" (n={s['n_pairs']}, R2={s['R2']:.3f},"
                f" LOO RMSE={s['LOO_RMSE_pp']:.2f} pp,"
                f" {s['candidates']} candidate fits)"
            )
        print()
    multi = multi_mapping_summary(conn)
    if multi:
        print("multivariate mappings:")
        for s in multi:
            feats = ", ".join(s["features"])
            print(
                f"  {s['target']} <- [{feats}]: {s['method']}"
                f" (n={s['n_pairs']}, R2={s['R2']:.3f},"
                f" LOO RMSE={s['LOO_RMSE_pp']:.2f} pp)"
            )
        print()
    print(render_matrix(conn, vids, mids))


def cmd_html(args: argparse.Namespace) -> None:
    from .html_report import generate_html_report

    conn = _conn(args)
    out = generate_html_report(
        conn, args.output, min_models=args.min_models, min_benchmarks=args.min_benchmarks
    )
    print(f"wrote {out}")


def cmd_sql(args: argparse.Namespace) -> None:
    from .mysql import write_sql

    conn = _conn(args)
    counts = write_sql(conn, args.output)
    rows = ", ".join(f"{t} {n}" for t, n in counts.items())
    print(f"wrote {args.output}: {len(counts)} tables ({rows})")
    if not conn.execute("SELECT 1 FROM scores WHERE source = 'gapfilled' LIMIT 1").fetchone():
        print("warning: the database has no gapfilled scores; run 'benchgap gapfill' first")


def cmd_predict(args: argparse.Namespace) -> None:
    conn = _conn(args)
    src = parse_version_spec(conn, args.from_version)
    dst = parse_version_spec(conn, args.to_version)
    row = conn.execute(
        "SELECT m.method, m.params_json, m.metrics_json, m.train_range_json"
        " FROM mappings m"
        " WHERE m.from_version_id = ? AND m.to_version_id = ?"
        " ORDER BY COALESCE(json_extract(m.metrics_json, '$.LOO_RMSE'), 1e9),"
        "          COALESCE(json_extract(m.metrics_json, '$.RMSE'), 1e9)"
        " LIMIT 1",
        (src["id"], dst["id"]),
    ).fetchone()
    if row is None:
        sys.exit(f"error: no fitted mapping {args.from_version} -> {args.to_version}")
    params = json.loads(row["params_json"])
    # Accept percent (e.g. 59.6) or fraction (e.g. 0.596); scores are stored
    # as fractions.
    x = args.value / 100.0 if args.value > 1.5 else args.value
    train_range = json.loads(row["train_range_json"])
    extrapolated = extrapolation(x, train_range["x_min"], train_range["x_max"])
    if extrapolated is None:
        sys.exit(f"error: {x * 100:.1f}% is beyond the reach of the training range"
                 f" ({train_range['x_min'] * 100:.1f}-{train_range['x_max'] * 100:.1f}%)")
    y = float(predict_with(row["method"], params, [x])[0])
    note = "  [outside training range - extrapolated]" if extrapolated else ""
    print(f"{x * 100:.1f}% on {args.from_version} -> {y * 100:.1f}% on {args.to_version}"
          f" ({row['method']}){note}")


def _sources(args: argparse.Namespace):
    """The store of the sources, the baseline's rows and the site's models."""
    from .sources import baseline
    from .sources.identity import Identity
    from .sources.store import Store

    store = Store(args.store)
    rows = baseline.load(carried=Path(args.carried))
    models = dict.fromkeys((r["model_slug"], r["model_name"]) for r in rows)
    return store, rows, Identity(models, baseline.releases(), store.table("models.csv"))


def _carry(client, args: argparse.Namespace) -> None:
    from .sources import baseline, run

    try:
        baseline.carry(client, Path(args.carried))
    except Exception as e:      # the copy of an earlier run does as well, if it is there and intact
        run.warn("the carried boards were not renewed", e)


def cmd_sources_fetch(args: argparse.Namespace) -> None:
    from .sources import adapters, run
    from .sources.http import Client

    for sid in [*filter(None, [args.only]), *(args.accept or ())]:
        if sid not in adapters():
            sys.exit(f"error: no source {sid!r}: one of {', '.join(adapters())}")
    client = Client()
    if not args.only:
        _carry(client, args)
    store, rows, identity = _sources(args)
    errors = run.fetch(store, client, rows, identity, run.today(), args.only, args.accept or ())
    if not args.only and all("error" in store.about(sid) for sid in adapters()):
        sys.exit("error: every source failed; the site keeps its data")
    if args.only and errors:        # its rows, old or partly new, are kept all the same
        sys.exit(f"error: {args.only}: {errors[args.only]}")
    print(f"fetched {len(adapters()) - len(errors)} sources without an error" if not args.only else f"fetched {args.only}")


def cmd_sources_list(args: argparse.Namespace) -> None:
    from .sources import adapters

    print(json.dumps(list(adapters())))


def cmd_sources_carry(args: argparse.Namespace) -> None:
    from .sources import baseline
    from .sources.http import Client

    _carry(Client(), args)
    print(f"the baseline is complete: {len(baseline.load(carried=Path(args.carried)))} scores")


def cmd_sources_collect(args: argparse.Namespace) -> None:
    from .sources import adapters, run
    from .sources.store import Store

    store = Store(args.store)
    run.collect(store, {p.name: p for p in sorted(Path(args.parts).glob("*")) if p.is_dir()}, run.today())
    bad = [sid for sid in adapters() if "error" in store.about(sid)]
    if len(bad) == len(adapters()):
        sys.exit("error: every source failed; the site keeps its data")
    print(f"{len(adapters()) - len(bad)} of {len(adapters())} sources are good{': not ' + ', '.join(bad) if bad else ''}")


def cmd_shards(args: argparse.Namespace) -> None:
    from . import shards

    directory = Path(args.cache)
    if args.step == "merge":
        new = shards.merge(directory, [Path(p) for p in args.parts])
        print(f"{len(args.parts)} parts: " + ", ".join(f"{n} new {kind} results" for kind, n in new.items()))
    elif args.step == "plan":
        print(json.dumps(shards.plan(_conn(args), directory)))
    else:
        i, of = map(int, args.shard.split("/"))
        made, left = shards.fit(_conn(args), args.kind, i, of, directory, Path(args.part), args.minutes * 60, args.jobs)
        print(f"{made} fits made" + (f", {left} left for the build or the next run" if left else ""))


def _finish(checks: list) -> None:
    from . import validate

    print(validate.markdown(checks))
    if bad := [c for c in checks if not c.ok]:
        sys.exit("error: " + "; ".join(f"{c.what}: {c.found}" for c in bad))


def cmd_validate(args: argparse.Namespace) -> None:
    from . import validate

    _finish(validate.run(_conn(args), Path(args.seed)))


def cmd_verify_site(args: argparse.Namespace) -> None:
    from . import validate

    _finish(validate.site(_conn(args), args.url))


def cmd_sources_merge(args: argparse.Namespace) -> None:
    from .sources import baseline, merge, run
    from .sources.report import report
    from .sources.store import to_csv, write

    store, rows, identity = _sources(args)
    merged = merge.merge(store, rows, identity, run.today(), baseline.site_estimates(Path(args.carried)))
    write(Path(args.output), to_csv(merged.rows, merge.COLUMNS))
    if args.report:
        with open(args.report, "a", encoding="utf-8") as fh:
            fh.write(report(store, merged, run.today()))
    print(f"wrote {args.output}: {len(merged.rows)} scores ({', '.join(f'{n} {sid}' for sid, n in merged.used.most_common())}),"
          f" {len(merged.created)} new models, {len(merged.boards)} benchmarks the baseline does not have")


def cmd_sources_check(args: argparse.Namespace) -> None:
    from .sources import publish
    from .sources.store import Store

    store = Store(args.store)
    now = publish.check(store, _conn(args), args.accept_merged)
    print(", ".join(f"{n} {k}" for k, n in now.items()))


def cmd_sources_loaded(args: argparse.Namespace) -> None:
    from .sources import publish, run
    from .sources.store import Store

    store = Store(args.store)
    print(f"logged {publish.loaded(store, run.today())} changes")


def cmd_sources_status(args: argparse.Namespace) -> None:
    from .sources import report, run
    from .sources.store import Store

    store = Store(args.store)
    print("\n".join(report.status(store)))
    if bad := run.problems(store, run.today()):
        sys.exit("error: " + "\nerror: ".join(bad))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="benchgap",
        description="Benchmark score database with gapfilling of missing scores",
    )
    p.add_argument("--version", action="version", version=f"benchgap {__version__}")
    p.add_argument("--db", default=str(DEFAULT_DB), help="path to the SQLite database")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="create the database schema").set_defaults(func=cmd_init)

    ing = sub.add_parser("ingest", help="load measured scores from a seed CSV")
    ing.add_argument("csv", default=str(DEFAULT_SEED), nargs="?", help="seed CSV path")
    ing.set_defaults(func=cmd_ingest)

    fit = sub.add_parser("fit", help="fit cross-version mappings from paired scores")
    fit.add_argument(
        "--keep",
        choices=["best", "all"],
        default="best",
        help="store only the best mapping per pair (default) or all candidates",
    )
    fit.add_argument("-v", "--verbose", action="store_true", help="show all candidates")
    fit.add_argument("-j", "--jobs", type=int, default=0, help=JOBS_HELP)
    fit.add_argument("--cache", metavar="DIR", help=CACHE_HELP)
    fit.set_defaults(func=cmd_fit)

    sub.add_parser("gapfill", help="fill missing scores using fitted mappings").set_defaults(
        func=cmd_gapfill
    )

    htax = sub.add_parser(
        "harness-tax",
        help="measure how much harnesses disagree about the same models (never used for estimates)",
    )
    htax.add_argument(
        "--families", metavar="JSON",
        help="benchmark family registry to use instead of the packaged families.json",
    )
    htax.add_argument(
        "--min-overlap", type=int, default=MIN_OVERLAP,
        help=f"pairs with fewer shared models are stored but flagged low_overlap (default {MIN_OVERLAP})",
    )
    htax.add_argument(
        "--output", default="data/harness_tax.json", metavar="JSON",
        help="write the full analysis here",
    )
    htax.add_argument(
        "--history", default="data/harness_tax_history.jsonl", metavar="JSONL",
        help="append each run's per-pair stats here (never rewritten)",
    )
    htax.add_argument("-v", "--verbose", action="store_true", help="show every outlier")
    htax.set_defaults(func=cmd_harness_tax)

    ho = sub.add_parser(
        "holdout",
        help="store the shipped results of the end-to-end validation (scripts/holdout_eval.py)",
    )
    ho.add_argument(
        "--file", metavar="JSON",
        help="results file to use instead of the packaged holdout_results.json",
    )
    ho.set_defaults(func=cmd_holdout)

    mfit = sub.add_parser(
        "multifit",
        help="fit multivariate mappings (several benchmarks -> one)"
        " per target; gapfill prefers them when available",
    )
    mfit.add_argument("-j", "--jobs", type=int, default=0, help=JOBS_HELP)
    mfit.add_argument("--cache", metavar="DIR", help=CACHE_HELP)
    mfit.set_defaults(func=cmd_multifit)

    cfit = sub.add_parser(
        "crossfit",
        help="fit pairs across capabilities, for the cross-domain view (never used for estimates)",
    )
    cfit.add_argument("-v", "--verbose", action="store_true", help="show every pair")
    cfit.add_argument("-j", "--jobs", type=int, default=0, help=JOBS_HELP)
    cfit.add_argument("--cache", metavar="DIR", help=CACHE_HELP)
    cfit.add_argument("--minutes", type=float, default=0, help="stop fitting after this time, store the pairs fitted so far, and fail")
    cfit.set_defaults(func=cmd_crossfit)

    cmfit = sub.add_parser(
        "crossmultifit",
        help="fit each benchmark from several of any capability, for the multivariate view"
        " (never used for estimates; run after fit and crossfit)",
    )
    cmfit.add_argument("-v", "--verbose", action="store_true", help="show every target")
    cmfit.add_argument("-j", "--jobs", type=int, default=0, help=JOBS_HELP)
    cmfit.add_argument("--cache", metavar="DIR", help=CACHE_HELP)
    cmfit.set_defaults(func=cmd_crossmultifit)

    rep = sub.add_parser("report", help="show mappings and the score matrix")
    rep.add_argument("--min-models", type=int, default=DEFAULT_MIN_MODELS,
                    help="display only benchmark versions with at least this many"
                    " measured models (0 = show all)")
    rep.add_argument("--min-benchmarks", type=int, default=DEFAULT_MIN_BENCHMARKS,
                    help="display only models measured on at least this many"
                    " benchmarks (0 = show all)")
    rep.set_defaults(func=cmd_report)

    html = sub.add_parser("html", help="write a self-contained HTML report")
    html.add_argument(
        "output", default="data/report.html", nargs="?", help="output HTML path"
    )
    html.add_argument("--min-models", type=int, default=DEFAULT_MIN_MODELS,
                     help="display only benchmark versions with at least this many"
                     " measured models (0 = show all)")
    html.add_argument("--min-benchmarks", type=int, default=DEFAULT_MIN_BENCHMARKS,
                     help="display only models measured on at least this many"
                     " benchmarks (0 = show all)")
    html.set_defaults(func=cmd_html)

    sql = sub.add_parser(
        "sql", help="write the database as a MySQL load script (for benchgap.net)"
    )
    sql.add_argument("output", default="dist/benchgap.sql", nargs="?", help="output .sql path")
    sql.set_defaults(func=cmd_sql)

    sh = sub.add_parser("shards", help="split the fits of a build over several machines (shards.py)")
    sh_steps = sh.add_subparsers(dest="step", required=True)
    step = sh_steps.add_parser("plan", help="the shards worth starting, as JSON")
    step.add_argument("--cache", metavar="DIR", required=True, help=CACHE_HELP)
    step = sh_steps.add_parser("fit", help="make one shard's missing fits")
    step.add_argument("kind", choices=["fit", "crossfit"])
    step.add_argument("shard", metavar="I/N")
    step.add_argument("--cache", metavar="DIR", required=True, help=CACHE_HELP)
    step.add_argument("--part", metavar="DIR", required=True, help="where to write the new results")
    step.add_argument("--minutes", type=float, default=60, help="stop after this time; the rest is made later (60)")
    step.add_argument("-j", "--jobs", type=int, default=0, help=JOBS_HELP)
    step = sh_steps.add_parser("merge", help="add the shards' results to the cache")
    step.add_argument("--cache", metavar="DIR", required=True, help=CACHE_HELP)
    step.add_argument("parts", nargs="*", metavar="PART")
    sh.set_defaults(func=cmd_shards)

    val = sub.add_parser("validate", help="check every score against the seed and make every estimate again")
    val.add_argument("--seed", default=str(DEFAULT_SEED), help="the CSV the database was built from")
    val.set_defaults(func=cmd_validate)
    val = sub.add_parser("verify-site", help="compare every score a site's API gives with the database")
    val.add_argument("url", help="e.g. https://benchgap.net")
    val.set_defaults(func=cmd_verify_site)

    src = sub.add_parser("sources", help="fetch the sources of measured scores and merge them onto the baseline")
    src.add_argument("--store", default="data/sources", help="the sources' last good rows, kept between runs")
    src.add_argument("--carried", default="data/carried", help="the baseline's boards that are not in the repository")
    steps = src.add_subparsers(dest="step", required=True)
    step = steps.add_parser("fetch", help="fetch every source; one that fails keeps its last good rows")
    step.add_argument("--only", metavar="ID", help="only this source")
    step.add_argument("--accept", metavar="ID", action="append",
                      help="accept a change of this source that is too big to pass the checks, once")
    step.set_defaults(func=cmd_sources_fetch)
    step = steps.add_parser("list", help="the ids of the sources fetched daily, as JSON")
    step.set_defaults(func=cmd_sources_list)
    step = steps.add_parser("carry", help="get the baseline's boards that are not in the repository, and check it is complete")
    step.set_defaults(func=cmd_sources_carry)
    step = steps.add_parser("collect", help="put together what 'fetch --only' left in one directory per source")
    step.add_argument("parts", help="the directory with one directory per source, named by its id")
    step.set_defaults(func=cmd_sources_collect)
    step = steps.add_parser("merge", help="write the seed CSV from the baseline and the last good rows")
    step.add_argument("output", default=str(DEFAULT_SEED), nargs="?", help="output CSV path")
    step.add_argument("--report", help="append a report in Markdown to this file ($GITHUB_STEP_SUMMARY)")
    step.set_defaults(func=cmd_sources_merge)
    step = steps.add_parser("check", help="before a load: has the finished database lost too much since the last one?")
    step.add_argument("--accept-merged", action="store_true", help="load it all the same, once")
    step.set_defaults(func=cmd_sources_check)
    step = steps.add_parser("loaded", help="after a load: write the change log")
    step.set_defaults(func=cmd_sources_loaded)
    step = steps.add_parser("status", help="each source's state; fails if one failed, is stale, or none has changed for days")
    step.set_defaults(func=cmd_sources_status)

    pred = sub.add_parser(
        "predict", help="map a score between two versions (fractions or percent)"
    )
    pred.add_argument("from_version", help="e.g. terminal-bench-4/current")
    pred.add_argument("to_version", help="e.g. aa-terminal-bench4/current")
    pred.add_argument("value", type=float, help="score on the source version")
    pred.set_defaults(func=cmd_predict)
    return p


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except SourceError as e:
        sys.exit(f"error: {e}")


if __name__ == "__main__":
    main()
