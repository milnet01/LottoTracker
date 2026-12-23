#!/usr/bin/env python3
"""Tray icon for the local lottery page (LOTTO-0013).

The menu and the icon and nothing else. Everything about the server's lifetime
lives in supervise.py, which is Qt-free so INV-20 can drive it from a headless
exit-code script.

    python3 tray.py
    LWSM_MANAGED=1 python3 tray.py   # no icon; the server, logged to stdout

Details copied from the user's existing stats tray
(Ants_Projects_Hub_Website/tray/ants-stats-tray.py) are listed in LOTTO-0013
§4.3. Each is load-bearing rather than stylistic.
"""

import os
import signal
import socket
import sys
import threading
import time

from PySide6.QtCore import (QObject, QRunnable, QSocketNotifier, QThreadPool,
                            QTimer, Signal)
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

import clock
import paths
import supervise

# From the bundle in the AppImage, the repository otherwise (LOTTO-0015 INV-106).
ICON_RUNNING = paths.resource("icons", "tray-running.svg")
ICON_STOPPED = paths.resource("icons", "tray-stopped.svg")
# The menu's wording, named once. A busy item shows its "…ing" label until
# _end() puts back the text it had. supervise.new_ticket_notice() names some
# of these; verify_watch::notice_names_a_live_action reads them from here.
OPEN_LABEL = "Open page"
REFRESH_LABEL = "Refresh results now"
REFRESHING_LABEL = "Refreshing…"
FETCH_LABEL = "Fetch older results"
FETCHING_LABEL = "Fetching older results…"
STOP_LABEL = "Stop server"
START_LABEL = "Start server"
QUIT_LABEL = "Quit (stops the server)"
POLL_MS = 5000  # bounds how long the icon can claim a dead server is running


def managed():
    """True when a process manager started us and owns the presentation.

    A hint about whether an ICON is wanted. It is unauthenticated, trivially
    forged, inherited by every child process and readable out of
    /proc/<pid>/environ, so **no authorisation may hang off it** - not the
    token, not the Host allowlist, not a POST check, not the port.

    It does decide process lifetime, and that is not an exception: with no menu
    there is no Quit and no aboutToQuit, so the managed path REMOVES the ability
    to stop the server rather than granting anything (LOTTO-0013 §4.7). A branch
    that takes a capability away needs only to be correct; a branch that lets
    something through on the strength of a forgeable string is the one this
    docstring forbids.

    Only "1" counts: absent, empty or anything else is the unchanged path.
    """
    return os.environ.get("LWSM_MANAGED") == "1"


def run_headless(sup=None):
    """Start the server, log to stdout, and wait - no icon, and no stop path.

    Everything the tray does *to* the server hangs off the menu, and the one
    menu item this file is warned about is "Quit (stops the server)". Under a
    manager that stop is the wrong answer twice over: the manager owns the
    process tree it started, and a reap it did not ask for looks to it like the
    service dying. So this path never calls sup.stop() - not on a failed
    readiness poll, not on the way out. wait() only collects the child's exit
    status; it does not end it.

    open_on_start is not honoured here either: a run with no icon has no desktop
    session to open a browser into.
    """
    sup = supervise.Supervisor() if sup is None else sup
    if sup.port_fallback:
        print(sup.port_fallback, flush=True)
    sup.start()
    print(f"managed: no tray icon. serving on {sup.url}", flush=True)
    # Reported, not acted on. A server that is slow to answer is still the
    # manager's to restart, and the only alternative here would be to stop it.
    if not sup.is_ready():
        print("the server has not answered yet; still waiting", flush=True)
    assert sup.child is not None  # start() spawned it or raised
    return sup.child.wait()


def quit_on_signals(app):
    """Turn an outside request to stop into an ordinary quit (LOTTO-0089, INV-99).

    By default these signals end the process on the spot, so aboutToQuit never
    fires and the children outlive the tray. The quit is queued rather than
    called because a quit made before app.exec() does nothing, and a signal can
    arrive that early.

    Python runs a signal's handler only when it next runs Python code, and
    inside app.exec() it runs none unless something calls back into it. So the
    signal also writes a byte to a socket (set_wakeup_fd) that Qt watches: the
    event loop wakes only when a signal arrives, where a polling timer woke it
    four times a second all session (LOTTO-0134). run_headless() must not call
    this: the managed path never stops the server (INV-25).
    """
    def on_signal(_signum, _frame):
        QTimer.singleShot(0, app.quit)

    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(sig, on_signal)
    reader, writer = socket.socketpair()
    for end in (reader, writer):
        end.setblocking(False)
    signal.set_wakeup_fd(writer.fileno())
    notifier = QSocketNotifier(reader.fileno(), QSocketNotifier.Type.Read, app)

    def drain():
        # Running this Python is what lets the queued handler run.
        try:
            reader.recv(64)
        except OSError:
            pass

    notifier.activated.connect(drain)
    # Held for the process's life: a collected socket closes the fd Python
    # writes to, and a collected notifier stops watching it.
    _signal_wake[:] = [reader, writer, notifier]


_signal_wake: list = []


# ------------------------------------------------------------ background jobs
#
# A refresh drives a rebuild that takes tens of seconds, and is_ready() blocks
# for up to ten. Either on the GUI thread freezes the menu mid-click and makes
# Plasma offer to kill us.


class _JobSignals(QObject):
    done = Signal(bool, str)


class _Job(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.signals = _JobSignals()

    def run(self):
        try:
            self.signals.done.emit(True, self.fn() or "")
        except Exception as err:  # noqa: BLE001 - any failure becomes a notification
            self.signals.done.emit(False, str(err))


_jobs = set()  # QThreadPool owns the C++ side; this keeps the Python wrapper alive


def run_async(fn, on_done, outlives_quit=False):
    """Run `fn` off the GUI thread, then `on_done(ok, msg)` on it.

    Qt waits for its thread pool before the process can exit. `outlives_quit`
    is for a job nothing can cut short: it gets a daemon thread, which ends
    with the process (LOTTO-0013 INV-153).
    """
    job = _Job(fn)
    _jobs.add(job)
    # No connection type is passed, and that is checked rather than assumed.
    # _JobSignals is constructed HERE, on the GUI thread, so it has GUI-thread
    # affinity and AutoConnection queues the emit that _Job.run() makes from a
    # QThreadPool worker. Measured 2026-09-02 with a QCoreApplication and a
    # real QRunnable: the handler runs on the main thread, and passing
    # Qt.QueuedConnection explicitly changes nothing. What this DOES rest on is
    # _Job being built on the GUI thread - build one from a worker and the
    # affinity flips silently, with every handler below touching GUI state.
    job.signals.done.connect(lambda ok, msg: (_jobs.discard(job), on_done(ok, msg)))
    if outlives_quit:
        threading.Thread(target=job.run, daemon=True).start()
    else:
        QThreadPool.globalInstance().start(job)


def opened_in_browser(url):
    """open_browser(), with an exception read as its False: no browser opened."""
    try:
        return supervise.open_browser(url)
    except Exception as err:  # noqa: BLE001 - whatever it was, the user needs the URL
        print(f"Opening a browser failed: {err!r}", file=sys.stderr, flush=True)
        return False


# -------------------------------------------------------------------- the tray


def dump_size():
    """Bytes in the SMS dump, or 0. LOTTO-0003's growth signal."""
    try:
        return os.path.getsize(paths.DUMP)
    except OSError:
        return 0


class LottoTray(QSystemTrayIcon):
    def __init__(self, sup, watch=None):
        super().__init__()
        self.sup = sup
        self.watch = watch
        self.running_icon = QIcon(ICON_RUNNING)
        self.stopped_icon = QIcon(ICON_STOPPED)
        self.busy = False  # one long action at a time
        self.rest_label = ""  # the busy item's text before _begin()
        # The baseline for "has a new ticket arrived?". Taken before the
        # watcher is started, so the first thing it appends is noticed.
        self.arrivals = supervise.Arrivals(dump_size())
        # The day the re-buy check last ran (LOTTO-0034 §4.6). None so the
        # first sync() after startup, or after a ticket arrives, checks.
        self.expiry_checked_on = None
        # The same for the stale-data check, which also waits out the grace
        # period from this moment (LOTTO-0034 INV-83).
        self.quiet_checked_on = None
        self.started = time.monotonic()
        self.evening = supervise.EveningCheck(clock.now())  # LOTTO-0028

        menu = QMenu()
        self.act_open = menu.addAction(OPEN_LABEL, self.open_page)
        self.act_refresh = menu.addAction(REFRESH_LABEL, self.refresh)
        self.act_fetch = menu.addAction(FETCH_LABEL, self.fetch_older)
        menu.addSeparator()
        self.act_toggle = menu.addAction(STOP_LABEL, self.toggle)
        menu.addSeparator()
        menu.addAction(QUIT_LABEL, self.quit)
        self.setContextMenu(menu)

        self.activated.connect(
            lambda reason: self.open_page()
            if reason == QSystemTrayIcon.ActivationReason.Trigger
            else None
        )

        # An icon before main() calls show(): sync() sets the first one only on
        # the timer's first tick, and Qt shows nothing (and warns) until then.
        # Stopped is the truth here, because the server is started after show().
        self.setIcon(self.stopped_icon)

        # What sync() last showed. Each setIcon() or setToolTip() is a message
        # to the panel, which redraws, so they are sent only on a change
        # (LOTTO-0134). None so the first sync() always sets both.
        self.shown_on = None

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.sync)
        self.timer.start(POLL_MS)

    # Icon, tooltip and menu wording all say the same thing, so state is never
    # read off a 22-pixel icon alone.
    def sync(self):
        if self.busy:
            return
        on = self.sup.is_running()
        if on != self.shown_on:
            self.shown_on = on
            self.setIcon(self.running_icon if on else self.stopped_icon)
            self.setToolTip(
                f"Lotto Tracker — running on {self.sup.url}"
                if on
                else "Lotto Tracker — server stopped"
            )
        self.act_toggle.setText(STOP_LABEL if on else START_LABEL)
        # _begin() disabled it for a Start; nothing else turns it back on, and
        # the new-ticket notice names it while the server is stopped (LOTTO-0118).
        self.act_toggle.setEnabled(True)
        # Disabled while stopped rather than implicitly starting the server:
        # asking to see a page is not asking to start something.
        self.act_refresh.setEnabled(on)
        self.act_open.setEnabled(on)
        # Needs no server: it writes the archive file, and the refresh after it
        # is skipped while the server is stopped.
        self.act_fetch.setEnabled(True)
        self.check_watcher()
        self.check_new_tickets()
        self.check_expiring_tickets()
        self.check_quiet_sms()
        self.check_results_this_evening()

    def check_watcher(self):
        """Say once that the SMS watcher has ended (LOTTO-0003 INV-152)."""
        body = self.watch.stopped_notice() if self.watch is not None else None
        if body:
            self.note(body, bad=True)

    def check_results_this_evening(self):
        """Refresh once a night without being asked (LOTTO-0028, INV-102/103).

        Off this tick for check_expiring_tickets()' reason: a date comparison
        handles suspend and a slept-through evening where a 24-hour timer would
        not. A stopped server is left stopped - the check waits for it rather
        than starting it - and a busy tray waits for the next tick.
        """
        now = clock.now()
        if self.busy or not self.sup.is_running() or not self.evening.due(now):
            return
        self.evening.started(now)

        def report(ok, msg):
            outcome = msg if ok else supervise.REFRESH_FAILED
            for body in self.evening.finished(outcome, self.sup.found):
                self.note(body, bad=body in supervise.FAULT_NOTICES)

        self._refresh(report)

    def check_new_tickets(self):
        """Notice what the watcher appended, say so, and score it (LOTTO-0003).

        Size rather than a parse: `watch_sms.py` only ever appends, so a file
        that grew holds records that were not there before, and comparing two
        integers every five seconds costs nothing. A SHRUNK file is an adb
        re-pull rewriting the dump, which is not new arrivals - it re-baselines
        silently rather than announcing a win that may not exist.

        The refresh is what makes the cable unnecessary in the way the user
        actually meant it: a ticket that reaches the file but not the page has
        not arrived as far as anyone can see. INV-37.
        """
        running = self.sup.is_running()
        if self.arrivals.grew(dump_size()):
            # The new ticket may already be nearly finished, and today's re-buy
            # check ran without it (LOTTO-0034 INV-151).
            self.expiry_checked_on = None
            # Never "refreshing" when nothing is, and never naming a menu item
            # this state has disabled: supervise.new_ticket_notice() owns both,
            # so the wording is checkable without a Qt object (LOTTO-0007 (k)).
            self.note(supervise.new_ticket_notice(running, self.busy))

        def report(ok, msg):
            if not (ok and self.arrivals.finished(msg)):
                self._say_refreshed(ok, msg)

        if self.arrivals.take_refresh(running, self.busy):
            self._refresh(report, wait_turn=True)

    def check_expiring_tickets(self):
        """Say once a day, and when a ticket arrives, which tickets are nearly
        finished (LOTTO-0034 §4.6).

        No new timer: sync() already runs at POLL_MS, and comparing one date is
        free where recomputing 561 tickets every five seconds would not be. The
        date guard also handles the two cases a 24-hour timer gets wrong -
        midnight rollover while the tray is running, and resume from suspend -
        because it keys on the date changing rather than on elapsed time.

        Every decision belongs to supervise.expiry_notices() - which tickets
        qualify, what the notice says, and the state file that makes it once.
        This supplies today and displays strings, and holds nothing else. That
        split is what makes INV-52 to INV-56 reachable from a headless script.
        """
        today = clock.today()
        if today == self.expiry_checked_on:
            return
        self.expiry_checked_on = today
        for body in supervise.expiry_notices(today):
            # Which strings report a fault is supervise's decision, not this
            # file's (LOTTO-0034 s4.6): a paused or defect notice shows the
            # failure icon, a re-buy notice the ordinary one.
            self.note(body, bad=body in supervise.FAULT_NOTICES)

    def check_quiet_sms(self):
        """Say once a day that no SMS has arrived for a while (LOTTO-0083).

        The grace period comes first, so the day is not used up before the
        watcher has had its chance to catch up. Same date guard as above, and
        supervise.sms_quiet_notices() holds the decision and the wording.
        """
        if time.monotonic() - self.started < supervise.SMS_QUIET_GRACE_S:
            return
        today = clock.today()
        if today == self.quiet_checked_on:
            return
        self.quiet_checked_on = today
        for body in supervise.sms_quiet_notices(today):
            self.note(body, bad=body in supervise.FAULT_NOTICES)

    def note(self, body, bad=False):
        """A desktop notification. `bad=True` for anything that FAILED.

        Every notice used to carry the green tick, including "Refresh
        failed", "The server is not answering" and the watcher-stopped
        notice - a failure wearing the success glyph. The icon is what a
        screen reader and a high-contrast theme key off, and this is the
        tray's only unprompted surface.
        """
        icon = (QSystemTrayIcon.MessageIcon.Critical if bad
                else QSystemTrayIcon.MessageIcon.Information)
        self.showMessage("Lotto Tracker", body, icon, 5000)

    def _begin(self, action, doing, busy_label=None):
        self.busy = True
        self.setToolTip(f"Lotto Tracker — {doing}…")
        self.shown_on = None  # so _end()'s sync() puts the resting tooltip back
        action.setEnabled(False)
        # What _end() puts back: the text the item had, never a copy of it.
        self.rest_label = action.text()
        if busy_label:
            action.setText(busy_label)

    def _end(self, action):
        self.busy = False
        action.setText(self.rest_label)
        self.sync()

    def open_page(self):
        if self.busy or not self.sup.is_running():
            return
        self._begin(self.act_open, "starting")

        def finished(ok, msg):
            self._end(self.act_open)
            if not ok:
                self.note(f"The server is not answering: {msg}", bad=True)
            elif msg == "no browser":
                self.note(
                    f"Could not open a browser. The page is at {self.sup.url}",
                    bad=True,
                )

        def go():
            if not self.sup.is_ready():
                raise RuntimeError("timed out waiting for the server")
            # Off the GUI thread: open_browser() may wait on its opener.
            return "" if opened_in_browser(self.sup.url) else "no browser"

        run_async(go, finished)

    def refresh(self):
        self._refresh(self._say_refreshed)

    def _say_refreshed(self, ok, msg):
        """Notify how a refresh ended.

        `msg` is one of supervise's four outcomes when ok, and an exception's
        text when not. The tray composes only the failure line - the one path
        that has no outcome because nothing was determined about the build
        (LOTTO-0013 §4.6, INV-23).
        """
        if ok:
            self.note(supervise.refresh_message(msg, self.sup.found),
                      bad=msg == supervise.REFRESH_FAILED)
        else:
            self.note(f"Refresh failed: {msg}", bad=True)

    def _refresh(self, report, wait_turn=False):
        """One refresh, from the menu, an arrival or the evening check;
        `report` says the result."""
        if self.busy:
            return
        self._begin(self.act_refresh, "refreshing", REFRESHING_LABEL)

        def finished(ok, msg):
            self._end(self.act_refresh)
            report(ok, msg)

        run_async(lambda: self.sup.refresh(wait_turn=wait_turn), finished)

    def fetch_older(self):
        """Download results before the official feed began (LOTTO-0015 §4.6).

        Only when asked: it is slow and network-heavy. Disabled while it runs;
        on success the page re-scores if the server is up. The sentence comes
        from supervise.FETCH_MESSAGE and carries no figure, date or game.
        """
        if self.busy:
            return
        self._begin(self.act_fetch, "fetching older results", FETCHING_LABEL)

        def finished(ok, msg):
            self._end(self.act_fetch)
            outcome = msg if ok else supervise.FETCH_FAILED
            self.note(supervise.FETCH_MESSAGE[outcome],
                      bad=outcome != supervise.FETCH_DONE)
            if outcome == supervise.FETCH_DONE and self.sup.is_running():
                self.refresh()

        # Minutes of downloads, and nothing to interrupt them with.
        run_async(supervise.fetch_older, finished, outlives_quit=True)

    def toggle(self):
        if self.busy:
            return
        if self.sup.is_running():
            # Synchronous, like quit(): see quit() for why.
            self.sup.stop()
            self.sync()
            self.note("Server stopped.")
            return
        self._begin(self.act_toggle, "starting")

        def finished(ok, msg):
            self._end(self.act_toggle)
            if ok:
                self.note("Server started.")
            else:
                self.note(f"Could not start it: {msg}", bad=True)

        def go():
            self.sup.start()
            if not self.sup.is_ready():
                raise RuntimeError("started but never answered")

        run_async(go, finished)

    def quit(self):
        # SYNCHRONOUS, and this is the one place the off-the-GUI-thread rule is
        # deliberately broken. Dispatched to the thread pool, this returns
        # immediately, the event loop ends and the process exits before wait()
        # completes - orphaning the child that holds the port, which is exactly
        # what INV-20 forbids. A freeze of up to the stop() timeout is the cost.
        # final=True because a Start may be running on a worker: the stop waits
        # for a spawn in progress and refuses one that has not begun (LOTTO-0118).
        self.sup.stop(final=True)
        if self.watch is not None:
            self.watch.stop()
        app = QApplication.instance()
        if app is not None:
            app.quit()


def main():
    # First, before the managed return: both children write into it, and in the
    # AppImage it may not exist yet (LOTTO-0015 §4.1, INV-114).
    paths.ensure_data()
    # Before any Qt object exists: a managed run must not need a display, and
    # must not reach the menu that can stop the server (INV-25).
    if managed():
        return run_headless()

    app = QApplication([])
    app.setApplicationName("Lotto Tracker")
    app.setQuitOnLastWindowClosed(False)  # dismissing a notification must not quit
    quit_on_signals(app)  # before anything is spawned, so no signal can orphan it

    # Before anything is spawned: starting the server and then exiting non-zero
    # would orphan a live child holding the port.
    if not QSystemTrayIcon.isSystemTrayAvailable():
        # Shown inside app.exec(), not with QMessageBox.critical(): that runs
        # the dialog's own event loop, which the queued quit from
        # quit_on_signals() never ends, so SIGTERM left it up for good
        # (LOTTO-0007 (y)).
        box = QMessageBox(QMessageBox.Icon.Critical, "Lotto Tracker",
                          "This desktop has no system tray.")
        box.finished.connect(app.quit)
        box.show()
        app.exec()
        return 1

    sup = supervise.Supervisor()
    watch = supervise.SmsWatch()
    tray = LottoTray(sup, watch)
    tray.show()
    # A NOTIFICATION, never a print. supervise.py falls back on an unusable
    # $PORT or $LOTTO_PORT rather than exiting (its docstring says why), and a
    # fallback nobody sees is the silent substitution that policy exists to
    # avoid - an autostarted tray has no terminal for a print to land in. After
    # show(), because showMessage() needs a visible icon to hang off.
    if sup.port_fallback:
        tray.note(sup.port_fallback)

    # A session logout never clicks Quit, and that is the commonest way an
    # orphan would be created: aboutToQuit runs the same reap.
    app.aboutToQuit.connect(lambda: sup.stop(final=True))
    app.aboutToQuit.connect(watch.stop)
    # aboutToQuit fires only from a running event loop, so it cannot cover an
    # exception between the first spawn and app.exec(). This does: the
    # children go with the tray, and the error still ends it (LOTTO-0118).
    try:
        return _run(app, sup, watch, tray)
    except BaseException:
        sup.stop(final=True)
        watch.stop()
        raise


def _run(app, sup, watch, tray):
    """main() from the first spawn to the event loop's end."""
    sup.start()
    # Started after the tray exists so a failure can be NOTIFIED rather than
    # printed (LOTTO-0003). Without this child no new ticket ever reaches the
    # dump, and the page would go on rendering an increasingly old set of
    # tickets with nothing anywhere saying collection had stopped. A program
    # that will not spawn is not an exception: tray.check_watcher() says so.
    watch.start()

    tray.sync()

    # died_early() waits up to three seconds for the child to fall over on its
    # own imports (dbus-python absent, KDE Connect not running), and three
    # seconds on the GUI thread is a frozen menu. A later death is the state
    # poll's to notice.
    run_async(lambda: str(watch.died_early()), lambda _ok, _msg: tray.check_watcher())


    # open_on_start is read here because tray.py is the file that acts on it.
    # A missing, unreadable or malformed settings.json falls back to the default
    # rather than raising: a corrupt settings file must never be the reason no
    # icon appears (supervise.read_settings does that; LOTTO-0002 §4.7 owns the
    # format). The open waits on is_ready(), off the GUI thread, so the browser
    # never lands on a port that is not answering yet.
    if supervise.read_settings()["open_on_start"]:
        tray.open_page()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
