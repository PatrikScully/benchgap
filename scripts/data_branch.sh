# The branch 'data': what one daily run (update-data.yml) leaves for the next, and everyone to read.
#
#   sources/                   the sources' last good rows, the manifest and the change log (sources/store.py)
#   harness_tax_history.jsonl  a record per run and pair (benchgap harness-tax), without those below
#   report.md                  the last run's report, as in its summary
#   README.md, sources.json, THIRD_PARTY_NOTICES.md   what it is, the licenses and the credits
#
# It shares no history with main, and holds nothing of Artificial Analysis's: their boards, and what is
# computed from them, stay out of git (sources/baseline.py). The whole history is in the Actions cache.
#
#   bash scripts/data_branch.sh restore         before the fetch: the branch into data/
#   bash scripts/data_branch.sh save [REPORT]   after the load: data/ into the branch
#   bash scripts/data_branch.sh tip             its last commit; 'none' before the first run
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
history=harness_tax_history.jsonl

case "${1:-}" in
tip)
    tip=$(git ls-remote origin refs/heads/data)     # (fails if there is no answer)
    echo "${tip:-none}" | cut -f 1
    ;;
restore)
    found=0
    git ls-remote --exit-code origin refs/heads/data || found=$?
    if [ "$found" = 2 ]; then
        echo "no data branch yet: the first run"
        exit 0
    fi
    [ "$found" = 0 ]    # no answer: a run that went on without the branch would forget what is in it
    git fetch --quiet --depth 1 origin +refs/heads/data:refs/data-branch
    git archive refs/data-branch | tar x -C "$work"
    mkdir -p data
    rm -rf data/sources
    cp -R "$work/sources" data/sources
    # of the two copies of the history the longer one, the cache's unless that was lost: it only ever grows
    if [ -f "$work/$history" ] && { [ ! -f "data/$history" ] || [ "$(wc -l < "$work/$history")" -ge "$(wc -l < "data/$history")" ]; }; then
        cp "$work/$history" "data/$history"
    fi
    ;;
save)
    mkdir "$work/tree"
    cp -R data/sources "$work/tree/sources"
    rm -f "$work"/tree/sources/next*.csv    # of a load still to come
    cp THIRD_PARTY_NOTICES.md src/benchgap/sources.json "$work/tree/"
    if [ -f "data/$history" ]; then
        python3 scripts/public_history.py "data/$history" > "$work/tree/$history"
    fi
    if [ -n "${2:-}" ]; then cp "$2" "$work/tree/report.md"; fi
    cat > "$work/tree/README.md" <<'EOF'
# benchgap's data

Written by the daily run of `.github/workflows/update-data.yml`, never by hand: each source's last good
rows (`sources/<id>.csv`), what is known of them (`sources/manifest.json`), what each load changed on
[benchgap.net](https://benchgap.net) (`sources/changes/`), the last run's report (`report.md`) and the
history of the harness tax, without the boards that are kept out of git.

The data is not under benchgap's MIT license. Each source's rows are under that source's own: see
`sources.json` for the license, the credit it asks for and what was changed, and `THIRD_PARTY_NOTICES.md`.
EOF
    GIT_DIR=$(git rev-parse --absolute-git-dir)
    export GIT_DIR GIT_WORK_TREE="$work/tree" GIT_INDEX_FILE="$work/index"     # nothing is checked out here
    # on a machine that did not restore it, the branch this commit goes on top of
    if ! git rev-parse --quiet --verify refs/data-branch > /dev/null; then
        found=0
        git ls-remote --exit-code origin refs/heads/data > /dev/null || found=$?
        if [ "$found" = 0 ]; then git fetch --quiet --depth 1 origin +refs/heads/data:refs/data-branch; else [ "$found" = 2 ]; fi
    fi
    cd "$work/tree"
    git add --all --force .
    parent=$(git rev-parse --quiet --verify refs/data-branch || true)
    commit=$(git commit-tree "$(git write-tree)" ${parent:+-p "$parent"} -m "Data of $(date -u +%F)" ${GITHUB_RUN_ID:+-m "Run $GITHUB_RUN_ID"})
    git push --quiet origin "$commit:refs/heads/data"
    git update-ref refs/data-branch "$commit"
    echo "saved as $commit"
    ;;
*)
    echo "usage: $0 restore | save [REPORT] | tip" >&2
    exit 2
    ;;
esac
