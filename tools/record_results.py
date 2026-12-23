#!/usr/bin/env python3
"""Record the results answers the data verifiers replay (LOTTO-0132).

Most of the push gate's time was spent waiting on the results website. The
verifiers below now read its answers from a recording made by this tool,
through results.py's replay mode (LOTTO-0019 INV-136). The checks that
compare the two results sources, or the code with today's feed, still ask
the site: tools/verify_sources.py, and verify_pools.py's division-label
reach, which opens results.live().

    python3 tools/record_results.py             record now (asks the site)
    python3 tools/record_results.py --if-stale  record only when stale
    python3 tools/record_results.py --check     exit 0 fresh, 1 stale or missing
    python3 tools/record_results.py --where     print the recording's folder

A recording is made by running each verifier against the live site with the
gate's fetch cache pointed at a new folder, so it holds exactly what they
asked. It is stale once the dump or the archive differs from the copy it was
recorded against: those decide which draws are asked for. A replayed request
the recording lacks raises results.ReplayError, so it is reported, never
scored. It lives in the user's cache folder, never in the repository: which
draws were asked for says which draws were played.

Exit 0 when a recording is in place, 1 when the dump or archive changed while
recording (nothing replaced; run again), 2 on a usage error. A verifier that
fails while recording does not fail this: the replayed run reports it.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import clock  # noqa: E402
import paths  # noqa: E402
import results  # noqa: E402

# Run in this order by ./local-CI.sh as well.
REPLAYED = ("verify_coverage.py", "verify_pools.py", "verify_periods.py",
            "verify_payouts.py", "verify_expiry.py")


def recording_dir():
    """$XDG_CACHE_HOME when absolute, else ~/.cache, as local-CI.sh's fetch
    cache: on disk, never the RAM-backed /tmp (LOTTO-0115)."""
    base = os.environ.get("XDG_CACHE_HOME", "")
    if not os.path.isabs(base):
        base = os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "LottoTracker-verify", "recording")


def inputs():
    """The files whose contents decide what the verifiers ask for."""
    return [os.path.abspath(p) for p in (paths.DUMP, paths.ARCHIVE)]


def digests():
    return {p: results.file_digest(p) for p in inputs()}


def stale(where):
    """Why the recording cannot be replayed now, or None.

    results.recording_stale() compares the files the manifest names; this
    also refuses one recorded against another data folder ($LOTTO_DATA_DIR).
    """
    why = results.recording_stale(where)
    if why:
        return why
    with open(os.path.join(where, results.MANIFEST), encoding="utf-8") as fh:
        recorded = set(json.load(fh)["inputs"])
    if recorded != set(inputs()):
        return "it was recorded against another data folder"
    return None


def record(where):
    parent = os.path.dirname(where)
    os.makedirs(parent, mode=0o700, exist_ok=True)
    os.chmod(parent, 0o700)
    tmp = tempfile.mkdtemp(dir=parent, prefix="recording.new.")
    try:
        before = digests()
        env = dict(os.environ)
        env.pop(results.REPLAY_ENV, None)
        env.pop("LOTTO_BREAK", None)
        env[results.GATE_CACHE_ENV] = tmp
        failed = []
        for name in REPLAYED:
            rc = subprocess.run([sys.executable, os.path.join(HERE, name)], cwd=ROOT,
                                env=env, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, check=False).returncode
            print(f"  recorded {name:20} (exit {rc})")
            if rc:
                failed.append(name)
        if digests() != before:
            print("the dump or the archive changed while recording; nothing "
                  "replaced - run again")
            return 1
        with open(os.path.join(tmp, results.MANIFEST), "w", encoding="utf-8") as fh:
            json.dump({"recorded": clock.now().isoformat(timespec="seconds"),
                       "inputs": before}, fh, indent=1)
        old = where + ".old"
        shutil.rmtree(old, ignore_errors=True)
        if os.path.exists(where):
            os.rename(where, old)
        os.rename(tmp, where)
        shutil.rmtree(old, ignore_errors=True)
        answers = len(os.listdir(where)) - 1
        print(f"recorded {answers} answers in {where}")
        if failed:
            print(f"{len(failed)} verifier(s) failed while recording: "
                  f"{', '.join(failed)}; the replayed run reports why")
        return 0
    finally:
        # Already renamed into place unless the recording was cut short. What
        # was asked for says which draws were played, so nothing is left behind.
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv):
    where = recording_dir()
    if argv == ["--where"]:
        print(where)
        return 0
    if argv and argv not in (["--check"], ["--if-stale"]):
        print(__doc__)
        return 2
    if argv:
        why = stale(where)
        if why is None:
            print(f"recording fresh: {where}")
            return 0
        print(f"recording stale: {why}")
        if argv == ["--check"]:
            return 1
    return record(where)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
