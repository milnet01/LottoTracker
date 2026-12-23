#!/usr/bin/env bash
#
# local-CI.sh - the pre-push gate. Run this before every `git push`.
#
#   ./local-CI.sh            full gate: the CI lane plus the checks a runner
#                            cannot do (see below). This is the one to run
#                            before pushing.
#   ./local-CI.sh --ci       the CI lane ONLY. This is what
#                            .github/workflows/ci.yml invokes, so the runner
#                            and this machine execute the same lines rather
#                            than two lists that agree today and drift later.
#   ./local-CI.sh --force    run even when the push is documentation only.
#   ./local-CI.sh --scope    print what would be gated, and run nothing.
#
# WHY THERE ARE TWO LANES, AND WHY THEY CANNOT BE ONE
#
# Most verifiers read data that is deliberately not in the repo:
# lotto_sms_raw.txt is real SMS content and archive_results.json/archive_cache/
# are a scraped archive that is large and not ours to redistribute (.gitignore
# says both). A fresh clone - which is exactly what a runner gets - therefore
# fails verify_sources, verify_coverage, verify_pools, verify_payouts,
# verify_expiry and verify_periods on missing input, and no amount of YAML fixes
# without publishing the private data. The rest - verify_page,
# verify_watch, verify_hooks, verify_senders, verify_boards, verify_paths and
# verify_privacy - are the CI lane.
#
# The privacy check is the one that matters most. tools/verify_privacy.py compares tracked
# files against the dump's actual text; with no dump it falls back to pattern
# checks alone and says so ("pattern only (no dump present)"). That mode still
# exits 0. So a green runner does NOT mean "no leak" - it means the strong half
# of the check never ran. This script asserts the strong half locally, because
# here the dump IS present and a degraded run means something is wrong.
#
# Hence: the runner gets the checks it can honestly perform, this machine gets
# all of them, and the overlap is one shared implementation rather than a copy:
# two identical lists are indistinguishable from one until somebody edits one.

set -uo pipefail
cd "$(dirname "$0")" || exit 2

CI_ONLY=0
FORCE=0
SCOPE_ONLY=0
for a in "$@"; do
    case "$a" in
        --ci)    CI_ONLY=1 ;;
        --force) FORCE=1 ;;
        --scope) SCOPE_ONLY=1 ;;
        -h|--help)
            # The header down to "WHY THERE ARE TWO LANES" is the help text.
            sed -n '2,/^# WHY THERE ARE TWO LANES/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'
            exit 0 ;;
        *) echo "local-CI.sh: unknown option: $a" >&2; exit 2 ;;
    esac
done

# --- what is being pushed --------------------------------------------------
# The unit is the commits that are about to be pushed, not the working tree.
# $GATE_RANGES is set by .githooks/pre-push from git's own stdin protocol and
# names exactly the refs being pushed; without it (a hand run) we fall back to
# the current branch's upstream, which answers a DIFFERENT question and is why
# the hook passes the ranges in. No upstream and no ranges means we cannot
# tell, so we run everything.
#
# Files are listed from the COMMITS (git log), never by `git diff <sha>`, which
# compares a commit with the working tree: a dirty .md then made a code push
# read as documentation only (LOTTO-0110). A bare sha is a new ref, and what
# it carries is what no remote has yet. A range git cannot list (a remote sha
# this clone never fetched) means we cannot tell, so everything runs, and the
# privacy check reads what no remote has instead.
#
# Each listed range also goes to verify_privacy.py as --commits, which reads
# every pushed commit's files and message: a leak one commit adds and a later
# one removes is in no tree, only in what is pushed (LOTTO-0109).
#
# The verifiers test the CHECKED-OUT tree, so a push whose tip ($GATE_TIPS) is
# not HEAD is refused rather than passed on the strength of other code. A
# documentation-only push is exempt: its one check reads the commits. For the
# same reason a code push from a tree that is not what HEAD holds is refused
# (LOTTO-0174): a tracked file with an uncommitted change, or an untracked .py
# or .sh the pushed code may need. A hand run and --force gate such a tree.
PRIVACY_LABEL="verify_privacy.py"   # run() withholds this check's output on CI
SPECS=()
SCOPE=full
TIP_OK=1
UNCOMMITTED=""
if [ "$CI_ONLY" -eq 0 ]; then
    ranges="${GATE_RANGES:-}"
    if [ -z "$ranges" ] && upstream=$(git rev-parse --abbrev-ref '@{upstream}' 2>/dev/null); then
        ranges="$upstream..HEAD"
    fi
    changed=""
    unknown=0
    # --no-renames: a rename lists its new name only, so a .py renamed to .md
    # would read as documentation only (LOTTO-0174).
    for range in $ranges; do
        case "$range" in
            *..*) spec="$range" ;;
            *)    spec="$range --not --remotes" ;;
        esac
        # shellcheck disable=SC2086  # spec is several rev-list words
        if files=$(git log --name-only --no-renames --format= --diff-merges=first-parent $spec 2>/dev/null); then
            SPECS+=("$spec")
            changed="$changed"$'\n'"$files"
        else
            unknown=1
            SPECS+=("${range##*..} --not --remotes")
        fi
    done
    changed=$(printf '%s\n' "$changed" | grep -v '^$' | sort -u)
    # No `printf | grep -q` in this script: grep stops at its first hit, printf then
    # fails on the closed pipe, and pipefail reads the hit as a miss.
    if [ "$unknown" -eq 0 ] && [ -n "$changed" ] \
            && ! grep -qv '\.md$' <<< "$changed"; then
        SCOPE=docs
    fi
    head=$(git rev-parse HEAD 2>/dev/null)
    for tip in ${GATE_TIPS:-}; do
        # An annotated tag has a sha of its own: compare the commit it names.
        [ "$(git rev-parse -q --verify "$tip^{commit}")" = "$head" ] || TIP_OK=0
    done
    if [ -n "${GATE_TIPS:-}" ] && [ "$SCOPE" != docs ] && [ "$FORCE" -eq 0 ]; then
        UNCOMMITTED=$(git --no-optional-locks status --porcelain --untracked-files=no \
                      && git ls-files --others --exclude-standard -- '*.py' '*.sh') \
            || UNCOMMITTED="git could not list the working tree"
    fi
fi
PRIVACY_ARGS=()
for spec in "${SPECS[@]}"; do
    PRIVACY_ARGS+=(--commits "$spec")
done

# --scope: say what the gate would do, and stop. tools/verify_hooks.py reads it.
if [ "$SCOPE_ONLY" -eq 1 ]; then
    echo "scope: $SCOPE"
    for spec in "${SPECS[@]}"; do echo "commits: $spec"; done
    [ "$TIP_OK" -eq 1 ] && echo "tip: ok" || echo "tip: refuse (not HEAD)"
    [ -z "$UNCOMMITTED" ] && echo "tree: ok" || echo "tree: refuse (uncommitted)"
    exit 0
fi

# --- documentation-only pushes run the privacy check and skip the rest -----
# A documentation-only push is NOT unchecked. verify_privacy.py's subject is
# prose - CLAUDE.md says never paste real message content into code, DOCS or
# commit messages, and records two leaks that got past weaker checks, one per
# review loop. Skipping it here would leave INV-4 unenforced on the one push
# class it was written for. It needs only the dump and git, and is the cheapest
# check in this script.
if [ "$FORCE" -eq 0 ] && [ "$SCOPE" = docs ]; then
    echo "local-CI: documentation only ($(printf '%s\n' "$changed" | wc -l) file(s), all .md)."
    echo "          Running the privacy check anyway - prose is its subject."
    out=$(python3 tools/verify_privacy.py --require-content "${PRIVACY_ARGS[@]}" 2>&1); rc=$?
    printf '  %-32s %s\n' "$PRIVACY_LABEL" \
        "$([ "$rc" -eq 0 ] && echo PASS || echo "FAIL (rc=$rc)")"
    if [ "$rc" -ne 0 ]; then
        printf '%s\n' "$out" | tail -20 | sed 's/^/       | /'
        echo "local-CI: FAIL"
        exit 1
    fi
    if ! grep -q 'content+pattern' <<< "$out"; then
        printf '  %-32s FAIL\n' "privacy ran at full strength"
        printf '       | %s\n' "verify_privacy.py degraded to pattern-only - lotto_sms_raw.txt is missing, so the content comparison never ran."
        echo "local-CI: FAIL"
        exit 1
    fi
    printf '  %-32s PASS\n' "privacy ran at full strength"
    echo "local-CI: documentation only - rest of the gate skipped."
    echo "          Run with --force to gate anyway."
    exit 0
fi

if [ "$TIP_OK" -eq 0 ]; then
    echo "local-CI: REFUSED - a ref being pushed is not HEAD ($GATE_TIPS vs $head)."
    echo "          The verifiers test the checked-out tree, so they would pass"
    echo "          or fail other code. Check out the branch and push from it."
    exit 1
fi

if [ -n "$UNCOMMITTED" ]; then
    echo "local-CI: REFUSED - this folder holds changes the push does not carry:"
    head -20 <<< "$UNCOMMITTED" | sed 's/^/       | /'
    echo "          The verifiers test the checked-out tree, so they would pass"
    echo "          or fail other code. Commit these files or move them away."
    exit 1
fi

# Report progress to `quiet-machine queue` (the user, 2026-12-23). Does nothing
# where that tool is absent, such as a CI runner, and never fails the script.
tasks() {  # tasks <total> once, then tasks +1 after each step
    if command -v quiet-machine >/dev/null; then
        quiet-machine tasks "$1" >/dev/null 2>&1 || true
    fi
}
# One task per run() call below. Adding or removing one: change its lane's total.
if [ "$CI_ONLY" -eq 1 ]; then tasks 9; else tasks 20; fi

FAILED=()
LAST_OUT=""
LAST_LABEL=""

run() {  # run <label> <command...>
    local label="$1"; shift
    printf '  %-32s ' "$label"
    local out rc
    out=$("$@" 2>&1); rc=$?
    LAST_OUT="$out"
    LAST_LABEL="$label"
    if [ "$rc" -eq 0 ]; then
        echo "PASS"
    else
        echo "FAIL (rc=$rc)"
        if [ "$CI_ONLY" -eq 1 ] && [ "$label" = "$PRIVACY_LABEL" ]; then
            # NEVER on a public runner. This check reports WHAT it matched,
            # and what it matches is real SMS content - so printing its output
            # into a public Actions log publishes the leak it has just caught.
            printf '       | output withheld on the CI lane: it quotes what it matched.\n'
            printf '       | Run ./local-CI.sh locally to read it.\n'
        else
            printf '%s\n' "$out" | tail -20 | sed 's/^/       | /'
        fi
        FAILED+=("$label")
    fi
    tasks +1
    return 0
}

fail() {  # fail <label> <reason>
    printf '  %-32s FAIL\n' "$1"
    printf '       | %s\n' "$2"
    FAILED+=("$1")
}

# --- the CI lane -----------------------------------------------------------
# Everything here runs identically on a runner and on this machine.
#
# The versions are printed because a ruff release can change the verdict.
# ruff.toml pins the RULES so it no longer does, and this line keeps the
# remaining difference visible rather than latent.
echo "local-CI: CI lane   [$(ruff --version 2>/dev/null || echo 'ruff MISSING'), $(python3 -V 2>&1)]"
run "ruff check"        ruff check .
run "syntax (compileall)" python3 -m compileall -q .
run "verify_page.py"    python3 tools/verify_page.py
# In the CI lane on purpose: LOTTO-0003's checks need no phone, no KDE Connect
# and no dump. Its one dump-dependent case says so and carries on when there is
# none, which is why it is honest to run it where there never is one.
run "verify_watch.py"   python3 tools/verify_watch.py
# In the CI lane on purpose: LOTTO-0004's cases build a throwaway repository
# and need no dump, no archive and none of this clone's history.
run "verify_hooks.py"   python3 tools/verify_hooks.py
# In the CI lane on purpose: LOTTO-0062's cases build a throwaway dump holding
# the sentinel reference only, and read no archive.
run "verify_senders.py" python3 tools/verify_senders.py
# In the CI lane on purpose: LOTTO-0007 (d)'s fixtures are synthetic and its
# draw record a seeded memo, so it needs neither the dump nor the archive.
run "verify_boards.py"  python3 tools/verify_boards.py
# In the CI lane on purpose: LOTTO-0015's path and spawn cases build a stand-in
# bundle and data folder, and read neither the dump nor the archive.
run "verify_paths.py"   python3 tools/verify_paths.py
# --require-content ONLY on the local lane. It makes verify_privacy.py exit
# non-zero when the dump is absent, which is the strong mode this machine can
# always run; a public runner never has the dump, so asking there would fail
# every CI run. This is the verifier's OWN guard - the grep below is the
# second, independent one, and lane 2 of the 2026-09-02 test audit showed a
# single failure could defeat the grep alone.
if [ "$CI_ONLY" -eq 0 ]; then
    run "$PRIVACY_LABEL" python3 tools/verify_privacy.py --require-content "${PRIVACY_ARGS[@]}"
else
    run "$PRIVACY_LABEL" python3 tools/verify_privacy.py
fi
PRIVACY_OUT="$LAST_OUT"
# LAST_OUT belongs to whichever run() ran last, so this capture depended on
# textual adjacency alone: insert a check between the two lines and the
# full-strength assertion below silently grades the wrong command. The
# adjacency is still what makes it right - this is what SAYS SO when it stops
# being true.
if [ "$LAST_LABEL" != "$PRIVACY_LABEL" ]; then
    fail "privacy output captured" \
         "PRIVACY_OUT holds the output of '$LAST_LABEL', not verify_privacy.py - a check was inserted between the run and the capture."
fi

# --- the local-only lane ---------------------------------------------------
if [ "$CI_ONLY" -eq 0 ]; then
    echo "local-CI: local-only lane (needs the SMS dump and the scraped archive)"

    # The gate is only a gate if it is ON the push, and git does not track
    # hooks - core.hooksPath is local config, set once per clone. Nothing
    # asserted it, so a clone that skipped that one command had an entirely
    # inert push gate with no signal at all: every push went straight out, and
    # a green verdict here said nothing about it.
    # git also skips a hook file that is not executable, with only a hint.
    unrunnable=""
    for hook in pre-commit commit-msg pre-push; do
        [ -x ".githooks/$hook" ] || unrunnable="$unrunnable $hook"
    done
    if [ "$(git config --get core.hooksPath 2>/dev/null)" != ".githooks" ]; then
        fail "push hook wired" \
             "core.hooksPath is not .githooks, so .githooks/pre-push never runs and this gate is not on the push. Fix, once per clone: git config core.hooksPath .githooks"
    elif [ -n "$unrunnable" ]; then
        fail "push hook wired" \
             "git skips a hook that is not executable. Fix: chmod +x in .githooks for$unrunnable"
    else
        printf '  %-32s PASS\n' "push hook wired"
    fi

    # The privacy check above is only worth its exit code in content+pattern
    # mode. Locally the dump is present, so "pattern only" is a broken gate
    # reporting success - precisely the "no data reads as no finding" shape
    # this project forbids everywhere else.
    if grep -q 'content+pattern' <<< "$PRIVACY_OUT"; then
        printf '  %-32s PASS\n' "privacy ran at full strength"
    else
        fail "privacy ran at full strength" \
             "verify_privacy.py degraded to pattern-only - lotto_sms_raw.txt is missing, so the content comparison never ran."
    fi

    # LOTTO-0059, the user's decision of 2026-09-28: the four linters LOTTO-0007
    # (u) brought to zero join the gate, so they stay there. Local lane only:
    # the runner installs ruff alone (ci.yml). A linter that is not installed
    # exits 127 here and FAILS - never a silent pass. Each reads its own
    # config: .yamllint, _typos.toml, pyrightconfig.json, mypy.ini.
    run "yamllint"           yamllint .
    run "typos"              typos
    run "pyright"            pyright
    run "mypy"               mypy .

    # LOTTO-0096: the six verifiers below fetch the same draws from the
    # lottery API. One cache, live for this run only, lets them ask once
    # between them: measured 2026-11-06, about 135 s down to about 25 s, with
    # every verifier's output byte-identical to an uncached run. Fewer
    # requests is also fewer chances for the network to fail the gate.
    # Passed to these six alone and never exported: verify_page.py stubs the
    # network and counts requests, and must never be answered from disk.
    # Run in sequence on purpose: in parallel they would all miss the cold
    # cache together, and the timing-sensitive cases would share the CPU.
    # On disk, never the system temporary folder, which is often RAM:
    # $XDG_CACHE_HOME when it is absolute, else ~/.cache (LOTTO-0115).
    case "${XDG_CACHE_HOME:-}" in
        /*) FETCH_PARENT="$XDG_CACHE_HOME/LottoTracker-verify" ;;
        *)  FETCH_PARENT="$HOME/.cache/LottoTracker-verify" ;;
    esac
    mkdir -p "$FETCH_PARENT" && chmod 700 "$FETCH_PARENT" || exit 2
    FETCH_CACHE=$(mktemp -d "$FETCH_PARENT/lotto-gate-fetch.XXXXXX") || exit 2
    trap 'rm -rf "$FETCH_CACHE"' EXIT
    cached() { LOTTO_GATE_FETCH_CACHE="$FETCH_CACHE" "$@"; }
    # LOTTO-0132, the user's ruling of 2026-11-28: the five verifiers after
    # verify_sources read the results site's answers from a recording, so the
    # gate no longer waits on the site for them. verify_sources compares the
    # two results sources and stays live, as does verify_pools' label-reach
    # check (results.live()). The recording is remade first when the dump or
    # archive has changed; a verifier that asks for an answer it lacks fails
    # naming record_results.py, and is run once more after one re-record.
    RECORDING=$(python3 tools/record_results.py --where) || exit 2
    run "results recording"  cached python3 tools/record_results.py --if-stale
    replayed() {  # replayed <verifier>
        local out rc
        out=$(LOTTO_RESULTS_REPLAY="$RECORDING" LOTTO_GATE_FETCH_CACHE="$FETCH_CACHE" \
              python3 "$1" 2>&1); rc=$?
        if [ "$rc" -ne 0 ] && [ ! -e "$FETCH_CACHE/rerecorded" ] \
           && grep -q 'record_results.py' <<< "$out"; then
            : > "$FETCH_CACHE/rerecorded"   # once per gate run: run() is a subshell
            python3 tools/record_results.py > /dev/null 2>&1
            out=$(LOTTO_RESULTS_REPLAY="$RECORDING" LOTTO_GATE_FETCH_CACHE="$FETCH_CACHE" \
                  python3 "$1" 2>&1); rc=$?
        fi
        printf '%s\n' "$out"
        return "$rc"
    }
    run "verify_sources.py"  cached python3 tools/verify_sources.py
    run "verify_coverage.py" replayed tools/verify_coverage.py
    run "verify_pools.py"    replayed tools/verify_pools.py
    # Needs the dump AND the archive: periods_reconcile recomputes every
    # bucket from TIER_PRICES and history.covered() over the real tickets
    # (LOTTO-0036 INV-57). Its other three cases are synthetic, but the file
    # fails as a whole without its inputs rather than reporting a weaker pass.
    run "verify_periods.py"  replayed tools/verify_periods.py
    # Needs the dump AND the archive: it reconciles the bank's own payout
    # SMSes against every computed win (LOTTO-0029). A public runner has
    # neither, and the payouts are the one thing that must never reach one.
    run "verify_payouts.py"  replayed tools/verify_payouts.py
    # Three of its eight cases need real data and not the same data: the merged
    # draw record for the calendar, and the dump of 561 mostly-finished tickets
    # for the case that proves an expired ticket is never warned about. It has
    # no weak mode on purpose (LOTTO-0034 §7).
    run "verify_expiry.py"   replayed tools/verify_expiry.py
else
    echo "local-CI: --ci, so the six data-dependent verifiers and the"
    echo "          full-strength privacy assertion are NOT run. A green"
    echo "          result here is weaker than a green ./local-CI.sh."
fi

# --- verdict ---------------------------------------------------------------
echo
if [ "${#FAILED[@]}" -eq 0 ]; then
    echo "local-CI: PASS"
    exit 0
fi
echo "local-CI: FAIL - ${#FAILED[@]} check(s): ${FAILED[*]}"
exit 1
