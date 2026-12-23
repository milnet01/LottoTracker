"""Where the tracker's files are: one answer for every module (LOTTO-0015 §4.1).

Three forms. A source checkout keeps its data in the repository folder, as it
always has. A frozen build (PyInstaller, inside the AppImage) runs from a
read-only folder, so its data goes to $XDG_DATA_HOME/LottoTracker, or
~/.local/share/LottoTracker when that is unset, and its bundled icons and
fonts are read from the bundle (sys._MEIPASS). On Android (LOTTO-0106 §4.3)
the data goes to $XDG_DATA_HOME/LottoTracker too, which the app points into
its private storage before Python starts; the icons and fonts stay beside
the code, where Chaquopy installs them. In every form an absolute
$LOTTO_DATA_DIR replaces the data folder (LOTTO-0114), and a relative
$XDG_DATA_HOME is ignored.

Stdlib only and Qt-free. Importing this touches no file: the data folder is
created by ensure_data(), which tray.main() and each child's main() call, so
LOTTO-0013 INV-19 (importing serve or supervise starts nothing) still holds.
Every path is fixed at import, so a test of the frozen form sets sys.frozen
before importing anything of the project's (INV-105).
"""

import os
import sys
import tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))

FROZEN = bool(getattr(sys, "frozen", False))
RESOURCES = getattr(sys, "_MEIPASS", _HERE) if FROZEN else _HERE
# "android" is what CPython 3.13 and later report there (PEP 738).
ANDROID = sys.platform == "android"


def _absolute_env(name):
    """$name when it is an absolute path, else None.

    Unset and empty mean "no preference"; a relative value is ignored too, as
    the XDG Base Directory spec asks, since it would move with the working
    folder.
    """
    value = os.environ.get(name) or ""
    return value if os.path.isabs(value) else None


def _data_home():
    base = _absolute_env("XDG_DATA_HOME") or os.path.join(
        os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "LottoTracker")


# $LOTTO_DATA_DIR moves the data folder in every form (LOTTO-0114), so a
# verifier that starts a real module points it at a folder of its own rather
# than at the real dump beside the code.
DATA = (_absolute_env("LOTTO_DATA_DIR")
        or (_data_home() if FROZEN or ANDROID else _HERE))
DUMP = os.path.join(DATA, "lotto_sms_raw.txt")
THREADS = os.path.join(DATA, "sms_threads.json")
ARCHIVE = os.path.join(DATA, "archive_results.json")
CACHE = os.path.join(DATA, "archive_cache")
# The wins the user accepted as not worth chasing (LOTTO-0104). serve.py is its
# one reader and one writer.
ACCEPTED = os.path.join(DATA, "accepted.json")
# The last good model, shown after a restart until a new build lands (LOTTO-0002
# INV-137). serve.State is its one reader and one writer.
MODEL = os.path.join(DATA, "last_model.json")


def resource(*parts):
    """A file shipped with the program: an icon or the typeface. Never data."""
    return os.path.join(RESOURCES, *parts)


# The dump holds real messages, so no other account on the machine reads it or
# lists what lies beside it.
PRIVATE_FILE = 0o600
PRIVATE_FOLDER = 0o700


def open_private(path, flags):
    """open()'s `opener` for a file that holds messages: created owner-only."""
    return os.open(path, flags, PRIVATE_FILE)


def ensure_data():
    """Create the data folder if it is missing, and keep it private.

    Never called at import. An existing dump, cache folder or data folder that
    other accounts can read is closed to them: a mode given at creation does
    nothing for one already there. The data folder itself only where this
    program names it. In a source checkout it is the user's repository, and
    under $LOTTO_DATA_DIR a folder the user chose.
    """
    os.makedirs(DATA, mode=PRIVATE_FOLDER, exist_ok=True)
    if DATA == _data_home():
        _tighten(DATA, PRIVATE_FOLDER)
    _tighten(CACHE, PRIVATE_FOLDER)
    _tighten(DUMP, PRIVATE_FILE)


def _tighten(path, mode):
    """Take `path` away from every other account, if any can use it."""
    try:
        if os.stat(path).st_mode & 0o077:
            os.chmod(path, mode)
    except OSError:
        # Missing, or a disk or an owner that will not have it. Never a
        # reason not to start.
        pass


def write_atomic(path, text):
    """Replace `path` with `text` whole: every state file's one writer (LOTTO-0113).

    open(path, "w") empties the file BEFORE the write, so a failure part-way
    leaves a short file every reader here takes as complete. So: a temp file
    beside it, created owner-only and never through a planted link (mkstemp
    opens with O_EXCL and mode 0600, so no reader sees the bytes while they
    are written), fsynced, then renamed over the old one. A power cut leaves
    the old file or the new, never half of either; a failure removes the temp
    file and leaves the old file as it was. Several of these files carry VAS
    references, which CLAUDE.md's privacy rule treats as identifying on their
    own, hence owner-only for all of them.
    """
    directory = os.path.dirname(os.path.abspath(path))
    # 0700, as XDG asks of a directory this code creates; an existing one is
    # left as it is.
    os.makedirs(directory, mode=0o700, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=os.path.basename(path) + ".",
                               suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except FileNotFoundError:
            pass
        raise
    # The rename itself is durable only once the folder is on disk too.
    try:
        dfd = os.open(directory, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(dfd)
    except OSError:
        pass
    finally:
        os.close(dfd)
