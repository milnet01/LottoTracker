# Changelog

All notable changes to this project are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
this project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- **The tracker's Python half is ready for the Android app** (LOTTO-0106)
  Nothing changes on the computer. A new file, `android_entry.py`, is what the
  coming phone app will call: it imports the phone's lottery SMSes, runs the
  page, and words each warning for a phone. On the phone the page needs the
  app's secret on every request, keeps its data in the app's private folder,
  and names the ⋮ menu where the computer's names the tray.
- **The Android app builds** (LOTTO-0106)
  `tools/build_apk.sh` makes `LottoTracker-<version>.apk`: a phone app that
  reads the phone's lottery SMSes, shows the same page, and posts the re-buy
  warning each evening. No release carries it yet.
  `tools/verify_apk.py` checks the file holds no personal data, asks only for
  its listed permissions, and keeps its data out of Android's backups.
- **The phone app keeps its page when you switch away and back** (LOTTO-0106)
  Found on the first phone test: every return reset the page to "reading
  SMSes". Now the page stays as it was, and results update in the background.
  On mobile data the app never downloads results by itself; use Refresh
  results in the ⋮ menu. On Wi-Fi it updates on every return, and Settings →
  Updating results changes that to hourly, daily, weekly or never.
- **The phone's evening reminder names no ticket** (LOTTO-0106)
  Found on the phone test: a locked phone set to show notification content
  showed the game and last-draw date. The notification now only says "Lotto
  Tracker has a reminder for you"; opening the app shows which ticket.
- **The phone app installs through Obtainium** (LOTTO-0106)
  Found on the phone test: Google Play Protect blocks the app when its file is
  opened from a download, because it reads SMS. Installed through Obtainium, a
  free app installer, it installs and asks for SMS directly. The README's
  phone steps say how.

### Changed

- **The page loads with less to fetch each time** (LOTTO-0136)
  Your browser now keeps the page's typeface and colour themes instead of
  receiving them again on every load. The page itself, with your tickets on it,
  is still never stored.
- **An unreadable ticket or draw says so** (LOTTO-0172, LOTTO-0169)
  A ticket whose numbers could not be read now says "not checkable" instead of
  showing R0.00 won. No ticket is judged on the draw after one that could not
  be read. A Lotto board of more than 20 numbers is not checkable either.
- **A short board or an incomplete prize page is not a loss** (LOTTO-0191)
  A ticket whose board has too few numbers says "not checkable". The terminal
  no longer prints totals when no ticket could be read.
- **A prize is stored only once it is final** (LOTTO-0173)
  That is seven days after the draw. In the terminal, wins the bank has not
  paid have their own line and no longer count in the bank totals.
- **A push of code from a changed folder is refused** (LOTTO-0174)
  The checks test the files in the folder, so uncommitted code would be tested
  in place of what is sent.

### Fixed

- **One odd text message no longer stops the app** (LOTTO-0169)
  A message with an impossible date, amount or board could stop the tray and
  the page. It is now refused, and the page and the tray say so. A very long
  message can no longer keep the app busy either (LOTTO-0185).
- **An interrupted import is finished by the next one** (LOTTO-0170)
  Older tickets could be missed for good before.
- **A long conversation is read to its end** (LOTTO-0189)
  Over Wi-Fi, the app asked for the newest 200 messages of a conversation and
  no more.
- **Importing by cable keeps the messages you already have** (LOTTO-0170)
  It adds what the phone sends instead of replacing the saved messages. A copy
  cut short, or sent twice, is not counted twice (LOTTO-0190).
- **Other accounts on the computer cannot read your messages** (LOTTO-0171)
  Messages already saved are closed to them the next time the app starts.
- **A ticket that arrives while the page updates is no longer left out**
  (LOTTO-0166)
  It also gets its re-buy check that day.
- **The settings switches show what is saved** (LOTTO-0162)
  Start-at-login also keeps working after an update of the app.
- **Older results you hold are kept when a new page cannot be fully read**
  (LOTTO-0172)
  Fetching them also works before the year's first draw.
- **Amounts, ball numbers and the Paid stamp are readable in every theme**
  (LOTTO-0163)
- **The page and the tray say what really happened** (LOTTO-0164, LOTTO-0165,
  LOTTO-0167)
  Refresh waits for a check already running. A damaged file of older results is
  named. The tray says if it stops collecting tickets, and Quit no longer waits
  for a download.
- **The tray copes with more** (LOTTO-0168, LOTTO-0177)
  A damaged settings file or a network proxy no longer stops it, and it no
  longer takes another program on its port for its own page.
- **The app picks the device that holds your messages** (LOTTO-0175)
  With a tablet or second computer connected, it could pick the wrong one.
- **The phone app shows the right day's answer** (LOTTO-0176)
  Opening it on a new day reloads the page. A failed import no longer closes
  it, and no re-buy reminder is lost while notifications are off.
- **The desktop app's build no longer sees your messages** (LOTTO-0174)
- **The privacy check reads more** (LOTTO-0174, LOTTO-0178)
  It now reads every board line of a ticket, file names, release tags and whole
  commit messages.
- **The phone page no longer hides behind the title bar** (LOTTO-0159)
  On newer Android the top of the page, with the Refresh results button, sat
  under the title bar, and its last lines under the navigation buttons. The
  page now fits between them.
- **The privacy check also catches the bank's side of a message** (LOTTO-0154)
  A payout, an account number, a balance or a saved message's header copied
  into a file or a commit message now stops the commit, even with the ticket
  reference removed. Before, only the reference gave such a message away.
- **The Accept and Undo buttons are no longer cut off** (LOTTO-0007)
  On many window sizes the Wins tab's tables were wider than the page, so the
  button at the end of a row needed a sideways scroll. The page is now wide
  enough for them, and a window too narrow for that shows cards instead.
- **"See the banner above" shows only when there is a banner** (LOTTO-0007)
  With no win waiting and every entry checkable, the Wins tab pointed at a
  notice that was not on the page.
- **A very long list of changed files can no longer skip the pre-push checks** (LOTTO-0007)
  The check could take such a push for documentation only, even with code in
  it. It had not been seen happening on a real push.
- **Fixes in the phone app, before its first release** (LOTTO-0151)
  Answering the notification question no longer starts a download on mobile
  data. Coming back to the app restarts paused re-buy warnings, as its message
  promises. The hourly, daily and weekly choices now count the time the phone
  sleeps. Coming back also reads only the newest messages instead of
  everything since your last ticket. A ticket message that arrives while you
  are on mobile data now shows on the next Wi-Fi return.
- **The phone app's build no longer sees your real data** (LOTTO-0152)
  The app is built inside a container with internet access, which was given
  the whole project folder, real messages included. It now gets a copy of only
  the files it needs. The check on the finished app also finds a data file that
  was renamed, and one more way an app can ask for a permission.

## [1.2.0] - 2026-12-23

**Theme:** Correct Lotto and PowerBall prizes, quicker checks, and results that stay on the page after a restart.

### Added

- **The last results stay on the page after a restart** (LOTTO-0156)
  The page used to be empty until a new check finished, and on a phone with
  Battery Saver on that check often failed. Now your last figures show at once,
  with the date they were checked, and stay if the new check fails.

### Changed

- **The README opens with who the app is for and where to get it** (LOTTO-0158)
  It now shows a current picture of the page, mentions the colour themes, and
  lists a package the Wi-Fi import needs when run from source. Two pictures of
  an old design are gone.
- **Design documents, the README and the project instructions brought up to date** (LOTTO-0147, LOTTO-0148, LOTTO-0149)
  Four design documents described older behaviour: the page opening at
  tray start by default, three problem notices where there are five, and
  settings written as two on/off values where the phone adds a third choice.
  One now also says plainly that, on the desktop, other programs on this
  computer can read the page. The README now says the re-buy warning comes
  when two draws or fewer are left, and that `localhost` on the same port is
  accepted too.
- **Old review notes taken off the public repository** (LOTTO-0150)
  Review records committed before 2026-11-28 are no longer tracked by git.
  The copies on this computer stay; new ones were already kept local.
- **Notes inside the code corrected, with nothing you would notice** (LOTTO-0143, LOTTO-0144, LOTTO-0145, LOTTO-0146)
  Comments in the scoring, page, server, tray, message-reader, pre-push
  check and packaging files said things that were no longer true: wrong
  counts, old function names, and long stories of past bugs. They now say
  what the code does today. `./local-CI.sh --help` finds its text by a
  heading rather than by line numbers, so it no longer cuts off when the
  header changes. No program behaves differently.
- **The scoring, page and server code tidied, with nothing you would notice** (LOTTO-0138, LOTTO-0139, LOTTO-0142)
  Rules that were written out in two or three places now live in one: the
  price era, the set of possible matches, each game's ball colours and the
  wording when no win is waiting. `check.py` now finds the SMS file from any
  folder; before, it only worked when started from the project folder. The
  page and the terminal report are unchanged, and the page looks the same.
  `tickets.py` and `serve.py` now state what each function takes and
  returns, and the lint check keeps it that way.
- **Three helper files tidied, with nothing you would notice** (LOTTO-0137, LOTTO-0140, LOTTO-0141)
  The SMS watcher's main loop keeps its working state in one named object
  that starts every field, so no path can read a field that is not there yet.
  The tray names each menu label once and takes the SMS file's location from
  the one place that decides it. The screenshot page generator reads more
  plainly and writes its page as UTF-8 on any computer; before, it failed
  where the system's text setting was plain ASCII.
- **A refresh asks the results website less, and lets go of what it read** (LOTTO-0133)
  Each refresh now fetches each game's draw list once, not once per pool and
  again for the prize divisions: 3 list requests instead of 13, 27 requests
  in all instead of 37 (measured 2026-12-05). The SMS file is read once, not
  three times, and the results archive once, not seven times. A Daily Lotto
  prize page that is not out yet is asked for once per refresh, not once per
  winning line. Nothing is held in memory between refreshes. The page shows
  exactly what it showed before.
- **The tray and the message reader let the computer sleep when idle** (LOTTO-0134)
  The tray woke about four times a second to listen for a shutdown request;
  it now wakes only when one arrives. It no longer redraws its icon every five
  seconds when nothing changed. The message reader stops its two-second timer
  once it has caught up, and starts it again only to reconnect or retry.
  Measured 2026-12-05 on idle test copies: the tray from 4.03 to 0.23 wakeups
  a second, the reader from 0.53 to 0.03.
- **The ticket cards scroll more smoothly in a laptop-sized window** (LOTTO-0135)
  Between 576 and 1440 pixels wide, each card's two notches were cut with a
  mask, which made the browser redraw far more while scrolling. They are now
  drawn as two small discs, and the cards look the same. Measured 2026-12-05
  in headless Chrome at 1400 pixels with the CPU slowed four times: scroll
  drawing work fell from 2,869 to 659 ms, and slow frames from 18 to 7.
  The other suspects were measured and left alone: the header's blur, the
  slips' shadow and the card labels' script.

- **The pre-push checks wait less on the results website** (LOTTO-0132)
  Five checks now read the website's answers from a saved recording. Four of
  them pass even when the site is down. The two checks that compare against the
  site as it is today still ask it. Measured 2026-12-04 with a fresh
  recording: those six checks took 32 s, down from 65 s. When new SMSes or
  results arrive, the gate first makes a new recording, which takes as long
  as the old way. `python3 tools/record_results.py` makes one by hand.

### Fixed

- **A Daily Lotto results page cut off part way no longer fails the check** (LOTTO-0084)
  The prize is shown as an estimate until the page can be read, as it already
  was when the page was missing.
- **The pre-push check of prize names asks the results site again** (LOTTO-0132)
  It was reading remembered answers, so it could not have noticed the site
  changing.
- **Lotto and PowerBall prizes show what your draw paid** (LOTTO-0157)
  For draws since June 2026, a prize that varies from draw to draw was shown
  at the newest draw's amount instead of your own draw's. Which tickets won was
  always right. The amounts now match the published results.
- **A check finishes much sooner, and says plainly why it failed** (LOTTO-0156)
  Prize tables of draws more than a week old are remembered, so a check asks
  only for newer ones. When a check fails, the page says what stopped it in
  plain words, and names Battery Saver when that is on. The phone app tries
  again when you return to it on Wi-Fi.
- **The progress count no longer sticks** (LOTTO-0156)
  On the phone, the page could stop at "18 lookups" for good. It now asks again
  when a request hangs, and as soon as you return to the app.
- **A win whose claim date has passed is no longer offered** (LOTTO-0122)
  Claim deadlines were worked out when results were last fetched, so a page
  left running for days still listed a lapsed win under Not yet paid, and
  Accept took it. They are now worked out each time the page loads, and Accept
  refuses a win whose date has passed.
- **Every colour theme's faint, highlighted and warning text is readable** (LOTTO-0123)
  In seven themes some of that text fell below the 4.5:1 contrast that
  readable text needs, mostly on the shaded panels and notice boxes. Those
  colours are a shade stronger now. The Solarized themes' highlight colour is
  no longer exactly Solarized's own.
- **The local server's unusual answers carry its usual protections** (LOTTO-0124)
  A very long address, too many headers or an unknown request type got an
  answer without the server's anti-framing and no-caching headers; they now
  carry them. A body length written as `+5`, or a body sent in pieces, is
  refused or ends the connection instead of being misread. The page's
  typeface is used only when it is a real font file.
- **The page stops checking for progress after an error** (LOTTO-0125)
  A refused progress check, such as the phone's after its sign-in cookie is
  gone, was read as "still working" and repeated forever. The page now stops
  and asks you to reload. A win with no recorded date shows "not recorded"
  instead of "None", and a missing claim date is said in words instead of as
  the year 9999.
- **A busy results website no longer fails the whole refresh** (LOTTO-0126)
  When the official results site answered "too many requests" or "briefly
  unavailable", the refresh gave up at once. It now waits a moment and tries
  again, as it already did for a dropped connection.
- **A message claiming an absurd number of draws is ignored** (LOTTO-0127)
  A ticket message claiming millions of draws could freeze the tray for
  seconds and then crash its check. A message claiming more than 100 draws is
  now treated as not a ticket.
- **The re-buy warning's checks can be trusted again** (LOTTO-0128)
  Several of the deliberate-fault runs that prove these checks can fail were
  reporting themselves broken. One fault no longer failed anything at all. One
  check would also have started failing after an ordinary new purchase.
- **Two test files no longer depend on how they are started** (LOTTO-0129)
  The page's checks failed, and could leave fake results in the push gate's
  shared cache, when that cache was switched on. The commit-hook checks failed
  when started from inside a git hook. The port check now watches the server
  while it runs. The spending check now says it covers only how the figure is
  shown, not how it is worked out.
- **Several checks can now fail when what they guard breaks** (LOTTO-0130)
  The message-writer check now compares the sender, and its two-writers test
  no longer fails on a busy computer. The per-period check now catches lost
  winnings. The prize-division probes no longer need the results website.
- **Stopping KDE Connect on purpose keeps it stopped for a minute** (LOTTO-0120)
  The message reader used to start KDE Connect again five seconds after you
  stopped it; it now waits a minute, as designed. It also ignores messages
  from a second paired phone, keeps a new message whole after a write that
  was cut off, and catches up again when saving a new message fails instead
  of losing it silently.
- **A first run no longer floods KDE Connect** (LOTTO-0121)
  With no saved messages, the reader asked the phone for every old
  conversation at once, and KDE Connect crashed once doing it. It now asks
  for three at a time, about six minutes on a phone with 543 lottery
  conversations, and saves the replies in batches.
- **The tray's Stop/Start item works after a Start, and the tray never leaves its helpers running** (LOTTO-0118)
  After you started the server from the tray menu, the Stop item stayed
  greyed out; it is usable again. A tray that fails during start-up now
  stops the page server and SMS watcher with it, and a Quit clicked while
  the server is starting stops that server too. A watcher that cannot start
  no longer ends the tray; the tray says new tickets will not arrive. On a
  desktop with no tray area, the message no longer blocks a shutdown.
  A failed Fetch older results writes its cause to the log.
- **A buy-again warning is shown once, even with two trays running** (LOTTO-0119)
  Two copies of the tray started together each showed the same warning;
  now only one does. A game missing from the names table is reported as a
  game the app does not know, instead of stopping the warnings.
- **The check before publishing now reads every commit being sent** (LOTTO-0109)
  A private detail added in one commit and removed in the next used to pass,
  because only the latest files were read. Commit messages are now checked
  too, as you write them and again before publishing. Publishing a branch
  other than the one you have open is refused, since the checks test the
  open one, unless it changes only documents.
- **A new branch is no longer mistaken for a documentation-only change** (LOTTO-0110)
  An unsaved edit to a `.md` file could make a code change skip most checks.
  The check now reads what the commits hold. A push that only deletes a
  branch runs just the secret scan.
- **The privacy check finds a pasted real line with words after it** (LOTTO-0131)
  The test samples that looked like real messages now use values no real
  message can have, so they cannot block a push by chance.
- **Copying messages off the phone by cable can no longer wipe the saved ones** (LOTTO-0107)
  The import now takes the file's name instead of a `>` redirect, and replaces
  the file only when the phone sent a usable list. It waits while the wireless
  watcher is writing.
- **A message cannot pretend to be two messages** (LOTTO-0108)
  A message holding a carriage return could split into a second, made-up
  message when read back, and one with Windows-style line breaks was saved
  again on every catch-up. Both are fixed, for the wireless path and the cable
  import.
- **A moment's read failure no longer wipes the wins you accepted** (LOTTO-0111)
  If the accepted-wins file could not be read, the next Accept replaced every
  earlier acceptance with that one. Now Accept and Undo say "Could not save
  that." and leave the file as it was.
- **The app's small record files survive a power cut and are private from the
  start** (LOTTO-0113)
  Every state file, cached results page and the results archive is now written
  readable by you alone, flushed to disk before it replaces the old one, and a
  failed write leaves no half-written file behind.
- **A blank or odd results page can no longer leave a gap in the draw history**
  (LOTTO-0112)
  Fetching older results now refuses a year whose page lists no draws, and
  fetches again a year that was saved before it ended. Results from the
  official feed are checked for the right count of numbers and a real date,
  and are read past their first page, so the oldest draws are not lost as the
  list grows.
- **The one check that runs the real message reader now gives it a throwaway
  folder** (LOTTO-0114)
  It could only have reached your real messages file by accident, and now it
  cannot. A new setting, `LOTTO_DATA_DIR`, moves the data folder; a relative
  `XDG_DATA_HOME` is now ignored, as the standard asks.
- **Two checks keep their working files on disk, not in memory** (LOTTO-0115)
  `tools/verify_appimage.py`, which copies your messages file, and the push
  gate's results cache now work under `~/.cache/LottoTracker-verify` instead
  of the system temporary folder. Both still delete what they made.
- **The page tells the truth when a refresh fails or there are no tickets** (LOTTO-0116)
  After a failed refresh the page said nothing had been checked, over results
  that had been. It now says they are from an earlier fetch and names what
  failed. When the first check fails, the page now has the Refresh results
  button its notice tells you to press. A messages file holding no ticket now
  shows a notice saying so, instead of R0.00 totals.
- **A results source that answers blank no longer turns wins into losses** (LOTTO-0117)
  If the results feed listed a draw before it happened, its blank prize list
  could mark every ticket in that game as a loser; the draw before it is now
  used. A blank or incomplete prize page now stops the check with a reason
  instead of counting the line as a loss or guessing its prize. The bank's
  record no longer shows "checked, nothing won" for a ticket whose draws are
  all still to come.

## [1.1.1] - 2026-11-21

**Theme:** The Linux download runs on older systems: Ubuntu 22.04, Mint 21, Debian 12 and newer.

### Fixed

- **The AppImage runs on older Linux systems** (LOTTO-0102)
  It now needs Ubuntu 22.04, Linux Mint 21, Debian 12 or newer, where it
  needed openSUSE Tumbleweed's very new C library before. It is built inside
  an Ubuntu 22.04 container, uses the computer's own certificates to reach the
  results website, and uses the computer's own font libraries.

## [1.1.0] - 2026-11-21

**Theme:** A warning when a prize can no longer be checked, and two small fixes.

### Added

- **The page warns if a prize can no longer be checked** (LOTTO-0105)
  If the lottery stops listing a prize division, wins in it cannot be
  counted. A notice above the tabs now names the game and the prize, and
  says those wins are not losses. Today there are none, so it does not show.

### Fixed

- **The tray icon shows its picture from the start** (LOTTO-0105)
  It used to appear blank for a moment after the tray started, until its
  first status check.

- **A ticket too old to check names its earliest draw as a date** (LOTTO-0105)
  The "Why not" column now reads, for example, "earliest 26 Sep 2025"
  rather than "earliest 2025-09-26".

## [1.0.0] - 2026-11-18

**Theme:** A finished look, sections that fold away, and a way to stop chasing a win the bank will not pay.

### Added

- **You can accept a win the bank has not fully paid** (LOTTO-0104)
  Every win under *Not yet paid* has an **Accept** button. Press it for a
  prize you will not chase, and it moves to *Accepted by you* and stops
  counting as waiting on the Overview. **Undo** moves it back. The bank's
  record and every total stay as they were.

- **Every section on every tab folds away, and stays folded next time** (LOTTO-0101)
  Click a section's title, or the ball beside it, to fold it. A folded section
  still shows a short count, such as how many wins are waiting. The warnings
  at the top and the Overview's buy reminder never fold.

### Changed

- **The page has a finished look** (LOTTO-0100)
  Every win and entry is a small lottery slip in its game's colour, with a
  win's amount printed on the slip. Payment shows as a rubber stamp, and "not
  checkable" has a dashed outline so it can never pass for R0.00.

## [0.2.0] - 2026-11-18

**Theme:** A new look that says when to buy next, a nightly results check, and a Linux app file to download.

### Added

- **The tracker can be downloaded as one Linux AppImage file** (LOTTO-0015)
  It is attached to this release, and `tools/build_appimage.sh` builds it. It
  needs nothing installed but KDE Connect, and keeps its data in
  `~/.local/share/LottoTracker`. This build needs version 2.44 or newer of the
  GNU C library (`ldd --version`), so it will not start on many older systems
  yet (LOTTO-0102). A new tray item, **Fetch older results**, fetches results
  older than June 2026 without a terminal, in a source checkout too. The
  Windows build is still to come (LOTTO-0099).

- **A form for sending in another South African bank's lottery messages** (LOTTO-0079)
  The README's *Adding your bank* section asks for them, and the **Add my bank**
  issue form says what to change before posting. The app cannot read them yet.

- **A *Bank's record* tab shows where the bank's payments differ from what the app worked out** (LOTTO-0032)
  Each such ticket shows both amounts, what the difference means, and why where
  a reason is known. Tickets where the two agree are counted, not listed. If no
  payment from the bank can be read, the tab says nothing was compared.

- **The tray checks for new results by itself each evening** (LOTTO-0028)
  At 22:00 South African time, or on waking if the computer slept through it.
  It tells you only when it finds a new win. If the check fails two evenings in
  a row, it says so once; the page always shows when results were last checked.

- **The *Every entry* table can be filtered by the year bought, and by whether an entry was checked** (LOTTO-0021)
  Every filter opens on "all". While one is on, a note above the table says how
  many entries it hides and how many of those could not be checked, so a hidden
  "not checkable" entry is never mistaken for one that does not exist.

- **Daily Lotto Plus entries are now checked, from the results site's own pages** (LOTTO-0085)
  Its draws and prizes come from the scraped archive, as the official feed never
  carried the game. Every ticket with a Plus win now agrees with the bank to the
  cent. Run `python3 backfill.py` once to fetch them. Entries older than the first
  listed draw, 2025-09-26, stay not checkable.

- **The app now says when no lottery SMS has arrived for 14 days** (LOTTO-0083)
  The page shows how long it has been and the date of the newest message. The
  tray icon reminds you once a day, with no ticket details in the reminder.

- **Every remaining difference from the bank now has a named reason in `check.py`'s report** (LOTTO-0037)
  No figure changes. A difference that fits no reason is printed as `NO REASON FOUND`.

### Changed

- **The README is written for someone who is not a programmer**
  It starts with what the app does and how to download and connect it. It says
  plainly that iPhones are not supported. The technical detail moved to a *For
  developers* section at the end.

- **The page says where your messages file belongs when it is missing** (LOTTO-0015)
  It names the folder and two ways to fill it. It no longer suggests
  `find_lotto_sms.py`, which only prints messages and saves nothing. While older
  results are not fetched, a notice says so and points at **Fetch older results**.

- **The pre-push checks finish in about a third of the time** (LOTTO-0096)
  The checks that read live lottery results now ask the results site once
  between them, instead of once each. Their verdicts are unchanged. The GitHub
  runner is pinned to `ubuntu-24.04`.

- **Dates read like 9 May 2026, and the page has larger slips, stronger figures and quieter chrome** (LOTTO-0093)
  The wins table no longer cuts off its Expires column. Won amounts stand out in the theme's accent colour, and the note about unchecked entries gives up its box. No figure changes.

- **The wins show which numbers matched, spending draws bars, and themes show previews** (LOTTO-0092)
  A matched number is a filled ball and a missed one a ring. Tables have game-coloured
  dots, money headings over their figures and bold prizes. Settings shows each colour
  theme as a preview you click. Narrow windows and phones lay their cards out better.
  No figure changes.

- **Make the page look pretty: tickets drawn as lottery slips, a low-vision typeface and a richer dark theme.** (LOTTO-0091)
  Each running ticket now looks like a real lottery slip, with used draws punched out, and the page uses a typeface made for low vision.

- **The page opens on an overview that says when to buy next, with a ball for every draw a ticket paid for (LOTTO-0090)**
  Further tabs now show the wins the bank has paid, with their numbers. Games go by their names rather than keys such as `lotto/1`, and the text is larger.

- **The page has a new look: a sticky bar with tabs over a centred column, 75% of a wide screen, with the warnings above every tab** (LOTTO-0087)

- **Fit the page to the window, open its tables latest first, offer other orders, and show the app icon in the browser tab.** (LOTTO-0087)
  The page uses your whole screen, shows the newest tickets first, sorts however you choose, turns into cards on a phone, and has its icon in the browser tab.

### Fixed

- **Daily Lotto and Daily Lotto Plus tickets from February to May 2026 are checked against the right night's draw again** (LOTTO-0098)
  The official results feed began listing those months with every draw dated a
  day early, and the app took them over the correct archive. It now reads the
  feed only from 1 June 2026, when the current operator took over.

- **New tickets are collected after a reboot, even when KDE Connect is slow to get ready** (LOTTO-0097)
  At boot the SMS watcher could stop for the whole session if the phone's
  messages were not available yet. It now waits and tries again every minute.

- **Stopping Lotto Tracker no longer closes your browser** (LOTTO-0094)
  The tray now opens the page in a browser that runs on its own, so stopping
  the tray stops only the tray. You close the tab yourself.

- **Lotto Tracker no longer opens the page when it starts** (LOTTO-0095)
  It starts quietly at login. To have the page open at start again, turn on
  "Open this page when the tray starts" in the page's settings.

- **Shutting the tray down from outside its menu now stops the page and the SMS collector too** (LOTTO-0089)
  Before, they kept running, so the next start showed the old page and collected twice.

- **Price Daily Lotto from the results page, because the feed's Daily table is not what a draw paid.** (LOTTO-0084)

- **The SMS catch-up read a conversation list still empty as finished, and reported nothing to collect.** (LOTTO-0088)

- **Re-buy warnings now work when the tray icon starts by itself at login** (LOTTO-0086)
  A tray started at login looked for the SMS file in the wrong folder, found no
  tickets and warned about nothing, without saying so.

- **Lotto wins with two numbers and no bonus ball now count, for draws from 2025-09-24 to the June 2026 handover** (LOTTO-0033)
  The app scored them as losses, so its totals ran below what the bank paid. All references the app could not explain now match the bank exactly.

## [0.1.0] - 2026-10-30

**Theme:** The first release: one ledger of your lottery tickets, and a warning before one runs out.

### Added

- **The page and the README say the app is independent of the lottery and the bank** (LOTTO-0082)
  Every state of the page now says that LottoTracker is not affiliated with or endorsed by the South African National Lottery, its operator or Standard Bank, and to check results and claim prizes through the official lottery. That includes the states showing no ticket data. Checked by `tools/verify_page.py`, case `disclaimer_on_every_state` (INV-78).

- **A dark page by default, thirteen colour themes, and balls coloured by game** (LOTTO-0076)
  You reported the white page as blinding. It now opens dark — and it is dark in
  the stylesheet itself, not dark because a script got there in time, so there is
  no white flash to catch before the theme arrives.

  Thirteen themes in the Settings panel, applied the instant you pick one: Dark,
  High contrast, Warm dark, Nord, Dracula, Gruvbox, Tokyo Night, Catppuccin
  Mocha, Monokai, Solarized Dark, Light, Solarized Light and Sepia. The choice is
  remembered by the browser and is in force before the page paints. It is stored
  as a theme name and nothing else — it never reaches the address bar, and it
  does not go near the file that holds your two tray switches.

  The numbers are now coloured discs: red for Lotto, blue for PowerBall, green
  for Daily Lotto, and a distinct colour for the bonus ball and the PowerBall
  itself. That split is what the operator's own results pages distinguish — by
  game and by the ball's role, never by the number. The ball colours stay the
  same in every theme on purpose, so a number can never end up the colour of the
  disc behind it.

  Every theme is checked for readability rather than trusted: ordinary text,
  secondary text and the "not checkable" wording each have to clear the standard
  contrast floor against their own background, and so does a number against its
  disc. Two of the palettes failed that check when it was first run and were
  corrected before the check went green.

- **The push gate now checks that it is actually installed** (LOTTO-0049)
  git does not track hooks, so core.hooksPath is set once per clone and nothing asserted it — a clone that skipped that one command had an entirely inert gate with no signal at all. The CI job also carries a timeout, ruff is pinned on the runner because its version decides the verdict, and the privacy check's output is withheld on the public lane, where printing it would publish the leak it just caught.

- **The cable import now carries the record-boundary guard the wireless path has** (LOTTO-0061)
  tools/import_adb.py sits in the README's adb pipe and neutralises a line inside a message body that claims to be a record boundary, deciding by the record index adb numbers from 0. The live dump passes through byte-identical; a crafted stream loses its forged record and the tool exits non-zero.

- **MIT licence** (LOTTO-0056)
  The repository is public and had no LICENSE, so by default nobody could legally reuse it. Chosen by the user on 2026-09-02.

- **INV-61: `draws_left`'s `today` boundary is checked** (LOTTO-0007)
  A ninth case in `tools/verify_expiry.py`,
  `draws_left_today_boundary`, asserts a ticket reads 1 draw left on its
  own final draw day and 0 the day after, for every game in `GAMES`;
  `--break today_boundary_off_by_one` is the tenth deliberate defect and
  red-tests it. That boundary was pinned by nothing — the case credited
  with it never called `draws_left` — so reading `d >= today` as
  `d > today` cost every ticket its final-day warning while the suite
  still reported PASS. `expiry.py` is unchanged: the behaviour was
  already right, the check was missing. LOTTO-0034 §4.1, §5 and §10
  record it as covered.

- **What you spent against what you won, month by month and year by year** (LOTTO-0036)
  Sign of success 4, and the last of the five with nothing built at all. The
  page gains a *Spend against winnings by period* section with a dropdown: one
  row per calendar month and one per year, 22 of them today, newest first.

  Money belongs to the period of the **draw**, not of the purchase — your call,
  shown the three options. A ticket bought on 28 March for ten draws has its
  price spread across the draws it actually paid for, so a period's spend and
  its winnings describe the same draws and "did August pay for itself?" is a
  fair question. Filing the whole cost under the month you bought it would have
  made every period's two figures describe different tickets.

  Nothing is divided: the per-draw price is what the price table already states,
  and the entry cost is that times the number of draws, so every cent lands in
  exactly one bucket with no remainder. Against the live dump the months and the
  years each reconcile exactly to the compared spend, R11,063.50, with R160.00
  held aside as paid for but not yet drawn.

  Two rules the page will not bend. A period nothing could score gets no row at
  all rather than a row reading R0.00 — so R0.00 there always means "checked,
  won nothing". And the periods start where the results
  record starts, not at your first ticket; a period nothing can score is not
  shown as zero, it is not offered at all. LOTTO-0006, in this same release,
  pushed that floor back to the year of the earliest ticket, so the periods
  now cover almost all of lifetime spend.

  The selector changes nothing in the address bar — no query string, no
  fragment, no history entry — because ticket data must never reach a URL.

- **The tray tells you a ticket is nearly used up, so you buy the next one (LOTTO-0034)**
  The project's primary job, and until now the one thing it did not do. Two
  draws before a ticket's last, the tray says so once — naming the game and
  the date of the final draw, so you know what to go and buy. Against the
  live dump the first notice fires on 2 September for the PowerBall ticket
  and 3 September for the Lotto one.

  It reads the CALENDAR, never the results, and that is the whole design. A
  ticket's last draw is fixed the moment it is bought — the tenth draw on or
  after the day you bought it — so the warning is right with the server
  stopped, with the scraped archive absent, and with the machine offline.
  `expiry.py` imports nothing else in the project and opens no file.

  The calendar was measured rather than recalled. Projecting the whole of
  2026 from 2025's draws alone gets the right count in every game and one
  wrong date in nineteen months. Against every ticket that has already
  finished, the projected final draw matches the real one exactly 257 times
  in 260, and is a day out in the other 3 — immaterial to a warning that
  fires several days ahead.

  Said once, never repeated: that was your call, and it means a record is
  written before the notice is shown rather than after, so a crash costs a
  missed notice rather than a repeated one. The record is pruned 90 days
  past a ticket's final draw, so the file settles at about a dozen entries.

  The bound that mattered most was the one that looks like decoration. A
  ticket with zero draws left is never warned about, however recently it
  expired — and `--break no_lower_bound` shows why: without it, the first
  run against the real dump of 561 mostly-finished tickets fires 559
  notices.

  The notice names the game, the final draw date and the number of draws
  left, and nothing else — no reference, no numbers, no cost, no prize.
  That is a deliberate, bounded exception to the project's rule that a
  desktop notification carries no ticket data: with two tickets running, a
  notice that will not name the game cannot say what to buy. INV-54 holds
  the line, and the rule stands unchanged everywhere else.

  A game the calendar does not know is loud, not silent — one notice per
  check, naming no game, recurring until the table is fixed. That is
  LOTTO-0031's failure caught from the other end.

  `tools/verify_expiry.py` holds INV-49 to INV-56. Eight cases, each
  observed failing under its own `--break`, and it joins local-CI.sh's
  local-only lane: the test suite goes from seven scripts to eight, and the
  data-dependent group from four to five.

- **The page shows the numbers you chose beside the numbers that were drawn (LOTTO-0035)**
  Every winning line now renders your board and that draw's numbers side by
  side, and every ticket with draws still to come shows what you played. The
  special number — the PowerBall, or Lotto's bonus ball — is marked apart from
  the mains rather than reading as a sixth main number. Holds INV-48.

  The item was filed as "the cheapest on the list, a rendering change alone"
  and that was wrong: the model carried `len(t.boards)`, the count, never the
  numbers. Both halves needed `build_model()` work. The scoring engine now
  reports the numbers it matched, rather than a consumer re-deriving them.

  Writing the red test found a defect in the test rather than in the code, the
  second time `--break` has done that. The break for the absence rule first
  patched `page._balls` and the case stayed green, because `_boards_cell()`
  answers the empty case itself and never calls it — the assertion was being
  satisfied by a path the break did not touch.

- **The bank's own payout messages, checked against every win this app computed. (LOTTO-0029/0010)**
  369 payout SMSes were sitting unread in the dump. `check.py` now joins them
  to tickets on the VAS reference and reports, per reference, what the bank
  paid beside what this project computed. The bank has paid R8,332.70; this
  app computes R3,343.20, and the difference is now visible instead of absent.

  Where the two disagree the disagreement is FLAGGED, never resolved in the
  SMS's favour (your decision, 2026-08-13). Adopting the bank's figure would
  price the archive era for free and erase the 15 references where the app
  computes LOW - which are the evidence that something in pricing is wrong.

  Seven categories, decided in a fixed order because as an unordered set they
  overlap. 61 references agree exactly. 15 are computed low and 2 high. 142
  were paid where an entry nothing can score may be the reason - correct
  silence, not a defect. 1 was paid against a reference with no purchase SMS
  at all. And 4 are fully checkable, paid, and reach no paying division: the
  real leads, kept in their own category so they cannot be buried in the 142.
  Zero references where the app claims a win the bank never paid.

  `tools/verify_payouts.py` holds INV-40 to INV-47, and joins local-CI.sh's
  local-only lane - it needs both the dump and the archive, and the payouts
  are the one thing that must never reach a public runner. Eight cases, each
  observed failing under its own `--break`.

- **New tickets arrive with no cable — `watch_sms.py` listens over KDE Connect and appends to the dump. (LOTTO-0003)**
  The tray starts it, stops it and re-scores the page when the dump grows,
  so a ticket bought on the phone reaches the page by itself. adb keeps
  bulk history; the two paths share one filter, checked against SQLite
  (INV-32), and one dump reader, `tickets.py::rows()`.
  The subscribe-don't-poll plan was half wrong and the correction is the
  interesting part: `conversationCreated` fires only the first time the
  KDE Connect daemon learns of a conversation — 202 signals on a first
  run, zero on every later one, against the same 2,325 conversations — so
  the first build of this reported "0 new" against a phone holding 951
  matching messages. Discovery now reads `activeConversations()` and
  waits for it to stop growing. Seven cases in `tools/verify_watch.py`,
  all observed failing; none of them could have caught that defect, and
  the spec says so (§7).
  Live, with the cable unplugged: 2,325 threads read in 21 seconds, two
  new payout SMSes collected, the 951 existing records untouched.

- **The tray says what a refresh found, instead of a flat "Results refreshed."** (LOTTO-0019)
  `GET /status` gains `found` — how many winning lines the last completed
  build found that its predecessor did not, and their total — and
  `supervise.refresh_message()` turns it into a sentence: "2 new winning
  lines, R240.00."
  Three DONE states, and the first two are this project's cardinal rule in
  notification form: `found: null` (nothing was compared — the first check
  this session) must never read like `new_wins: 0` (compared, nothing new).
  The first build of a process compares against no predecessor and reports
  null rather than announcing every existing win as new.
  The body is composed from two integers and nothing else — no ticket
  reference, no board label, no draw date, no division — because a desktop
  notification may be logged and synced off the machine, which is the
  reasoning LOTTO-0014 INV-21 already applies to the URL.
  Holds INV-29 and INV-30. Scheduling is deliberately not here: LOTTO-0019
  makes a refresh REPORT what it found, and LOTTO-0028 is what would make one
  HAPPEN unasked.

- **The building page says how many lookups it has done, instead of nothing for half a minute** (LOTTO-0020)
  `GET /status` gains `requests` — every HTTP attempt the build has made —
  and the opening page's notice interpolates it and the poll keeps it moving.
  No denominator: `check.py` fetches lazily, so this build's total is unknown
  until it ends, and LOTTO-0002's 27 is a dated measurement rather than a
  constant. It counts *attempts*, which is what makes it move during the
  retry storms LOTTO-0012 introduces.
  The counter resets in `serve.py::refresh()` before the worker thread
  starts, not on it: `begin()` has already set `building`, so a later reset
  leaves a window where `/status` reports the previous build's total for a
  build in flight. Holds INV-28, with three breaks observed red.

- **A pre-push gate, and a CI workflow that runs the same script.** (LOTTO-0025)
  `./local-CI.sh` runs before every push (wire it up with `git config
  core.hooksPath .githooks`); `.github/workflows/ci.yml` invokes
  `./local-CI.sh --ci`, so there is one list of checks rather than two
  copies to drift apart. **The two lanes are deliberately unequal.**
  Three verifiers need the SMS dump and the scraped archive, and neither
  may reach a public runner — in a fresh clone `verify_sources`,
  `verify_coverage` and `verify_pools` exit 1, while `verify_privacy.py`
  *passes* on a weaker pattern-only fallback. A green tick on GitHub is
  therefore worth less than a green `./local-CI.sh`, so the script
  asserts locally that the privacy check ran in `content+pattern` mode
  instead of trusting its exit code — an exit code read as "no leak"
  when the strong half never ran is this project's cardinal failure in
  CI clothing. Documentation-only pushes skip the gate, and the
  workflow's `paths-ignore` mirrors that. Every branch red-tested in a
  dump-less clone, not assumed.

- **The tray resolves the port the same way the server does.** (LOTTO-0024)
  `supervise.py` reads `$PORT`, then `$LOTTO_PORT`, then 4322 — one knob
  whichever way the page is started, so a shell that exports `$PORT` moves
  a hand-started tray too. Only the behaviour on a *bad* value diverges,
  deliberately and with the reasoning stated at both sites: `serve.py` is
  machine-facing and exits, the tray is human-facing and falls back to
  4322 with a notification, because a tray that exits just vanishes. That
  is safe because a manager range-checks before it sets and launches
  `serve.py` directly, so the fallback can never mislead one.

- **`LWSM_MANAGED=1` runs the tray with no icon, logging to stdout.** (LOTTO-0024)
  For processes an external manager starts, where a tray icon is redundant.
  No headless path can stop the server — the menu it skips contains "Quit
  (stops the server)", and the manager owns the tree it started. Any other
  value, or none, is the unchanged tray. The variable is a presentation
  hint with no security value; nothing is granted or relaxed on it.
  LOTTO-0013 §4.7, INV-25.

- **The bound port comes from `$PORT`, then `$LOTTO_PORT`, then 4322.** (LOTTO-0024)
  `$PORT` is the name an external process manager already sets, so it wins;
  the `$LOTTO_PORT` path is unchanged. `supervise.py` pins both variables
  in the child so a session's own `$PORT` cannot send the server to a port
  the tray is not watching. LOTTO-0002 INV-24.

- **A local web page for tickets, results and claimable winnings** (LOTTO-0002)
  `serve.py` builds the model and serves it; `page.py` renders it and is a pure
  function, so the whole page can be rendered in a test with no socket and no
  results file. The page leads with what is claimable and its expiry, then what
  is outstanding, then every entry, then spend against winnings.
  The honesty rules are structural rather than prose: an entry nothing can score
  carries `won_cents: None` and renders as "not checkable" with its reason,
  never as a blank, a dash or a zero — and `draws_covered` is `None` for the
  same entries, because "0 draws checked" on a 2019 ticket is the same failure
  one column left. An empty page is correct only when it names why: the dump is
  missing, the first build failed, or `LOTTO_NO_BUILD` is set.
  Spend is compared against winnings over the checkable entries of resolved
  tickets only, both sides scoped identically; lifetime spend is a separate,
  labelled line and the two are never subtracted. Comparing them would put a
  false loss of R25,592.90 on the page.

- **Tray icon and server supervisor** (LOTTO-0013)
  `tray.py` is PySide6 and nothing else; `supervise.py` owns the token, the port
  and the child process and imports no Qt, which is what makes the
  spawn-and-reap lifecycle checkable from a headless script rather than needing
  a display. Quitting reaps the server synchronously — dispatched to a thread
  pool it would return before `wait()` completed and orphan the child holding
  the port. The child is spawned with an explicit `cwd`, without which an
  autostarted tray starts a server that finds none of the data files and shows
  an empty page.

### Changed

- **The page and the terminal now say which wins the bank hasn't paid, instead of "still claimable"** (LOTTO-0011)
  The bank pays winnings into your account by itself, so "still claimable" was sending you after money you already had. Each win is now checked against the bank's own "winnings paid" messages. A win the bank paid in full is simply paid and carries no deadline. Every other win is listed under **Not yet paid** with its claim deadline, marked *unpaid*, *partly paid* (with what the bank paid out of what the app worked out for that ticket), or *payment unknown* when there is no payment message to check it against. Missing payment data never counts as paid. A "winnings paid" text from a sender the bank doesn't use never counts either, so a fake one can't hide a real unpaid win. There is no longer a total: for a partly paid ticket, what is still owed isn't known.

- **The current year and month now say "so far", and this month is always offered** (LOTTO-0051)
  The period list used to show "2026" right above "2025" as if both were whole years, and the current month didn't appear until a draw in it had been checked. Now the current year and month read "2026 so far" and "October 2026 so far". This month is offered even before anything in it is checked, with a note saying so and no money shown, so an unchecked month can never look like "checked, won nothing".

- **The Python requirement is now 3.9 or newer, instead of 3.8** (LOTTO-0065)
  The old claim could not be checked. Python 3.8 reached end of life, so no
  automated runner offers it any more — which meant the project promised to work
  on a version nothing could ever test it against. The promise was wider than
  the evidence, permanently.

  Nothing was actually using anything 3.8-specific. Before changing the claim,
  every module was checked for a function or syntax newer than 3.8 and none was
  found, and the whole project was compiled under 3.9 without error. So this
  narrows a promise nobody could keep to one that is true and testable, and no
  code changed.

  The linter now enforces the new floor, so a feature from a newer Python is an
  error on this machine and on the runner rather than something that quietly
  slips through.

- **Tests no longer talk to the lottery website when they have no need to** (LOTTO-0068)
  Five tests build their own fake tickets and were reaching the real site only to look up a date, so an outage failed them for a reason unconnected to the code. They now run with no network at all — verified with connections refused. The tests whose subject is real draw data still fetch it.

- **The Python 3.8 floor is enforced by the linter instead of only claimed** (LOTTO-0049)
  ruff.toml sets target-version = "py38", so syntax newer than the stated floor is an error on both machines. Measured 2026-09-02: every module compiles under CPython 3.8.20 and 3.9.25. Library use at that floor is still unproven and is tracked separately.

- **The period section says why it is empty instead of vanishing** (LOTTO-0054)
  It now renders its heading and a sentence saying no period has a scored draw yet, and that this is not a total of zero. It previously rendered nothing at all, which reads as a fault; the spec asked for a bare heading, which invites "so I won nothing". Settled by the user on 2026-09-02.

- **backfill refuses to write an incomplete archive** (LOTTO-0041)
  One HTTP failure aborted the run on the spot. Failures are now collected across every pool and reported together, and the archive is not written at all: a missing year is a hole that history.covered() would score an entry straight across. The current year's listing page is also no longer cached, since it is still growing.

- **One pool selector for the project, not two** (LOTTO-0042)
  check.py picked its division table by plusFlag where history.py picks the same feed rows by winPoolName, and nothing asserted the two agreed. The second selector is gone. Measured identical on all six live pools before removal.

- **The bank-vs-app comparison runs only over references that could be scored** (LOTTO-0042)
  A reference nothing could score was priced at R0.00 and its whole payout charged to the "unexplained difference". Both totals are now drawn over the scored references, the rest are counted beside them, and the line is renamed to say what it measures.

- **The re-buy warning's calendar check asserts direction, not distance** (LOTTO-0034)
  INV-51 required the projected final draw to be within one day of the real
  one. The wider archive falsified that with a fact about the world rather than
  a defect: there was no Lotto draw on 2024-12-25, so tickets spanning it
  project three days early. `DRAW_DAYS` is a weekly pattern and cannot express a
  schedule change, so a cancelled or later-moved draw lands the projection
  early — the safe side, since the warning still arrives before the ticket runs
  out. INV-51 now forbids the unsafe direction instead: never a date later than
  the real draw, which would warn too late to buy. Every irregularity in the
  archive is of the safe kind and nothing projects late, but that is a
  measurement rather than a guarantee and the spec carries the residual case.
  The 98%-exact floor that stops the calendar rotting silently is unchanged.
  User's decision, 2026-08-31.

- **Spend-against-winnings by period now covers almost all of lifetime spend** (LOTTO-0006)
  The period section is drawn over scorable entries, so widening the results
  record widened it: 46 month buckets from 2022-11 where there were 20 from
  2025-01, and 98.7% of lifetime spend compared where it was 38.5%. The page's
  own caption needed no change — it says the periods start where the results
  do, which is true whatever the floor is.

- **Backfill draw results to the earliest ticket, not just to 2025** (LOTTO-0006)
  `backfill.build()` scrapes from `FIRST_YEAR` to the current year instead of
  a literal `(2025, 2026)`. The floor is the year of the earliest purchase SMS;
  the top end is computed so it cannot stop fetching each January. Purely
  additive — every previously-known draw is unchanged.
  Uncheckable entries fell from 974 to 11, and no ticket is now excluded
  wholly: the 11 are the `daily/1` pool no source carries.

- **Catching up reads the message file once instead of once per message** (LOTTO-0007)
  543 messages took 543 full re-reads of the file (~114 MB) on every start;
  they now take one.

- **The SMS import now excludes prepaid-electricity messages** (LOTTO-0030)
  The widened `VAS00` clause turned out to catch more than lottery: VAS is
  the bank's value-added services platform, and prepaid electricity carries
  an identically formatted reference. Added `AND body NOT LIKE '%kWh%' AND
  body NOT LIKE '%Enter tokens%'` — two clauses, because the token
  continuation SMS carries no `kWh`. First re-pull over USB: 951 records
  (from 575), a strict superset, including 366 payout SMSes. `LOTTO-0001`
  §4.1 no longer claims "only lottery messages ever cross to the PC", which
  was never quite true and is now measurably not.

### Fixed

- **The message file is always read as UTF-8, and a few small fixes from a code review** (LOTTO-0007)
  The SMS dump is written as UTF-8 but was read in whatever encoding the machine's locale named, so on a non-UTF-8 setup an accented character in a message came back garbled; the settings and warning-state files had the same gap. `python3 results.py` no longer crashes when the feed lists a draw that has not happened yet. The page now says "(1 day)" instead of "(1 days)" beside a claim deadline. Scoring and the not-checkable report do less repeated work. The full record is `docs/reviews/review-code-2026-10-28.md`.

- **A ticket with a board too big for one line is reported as not checkable, never scored wrongly** (LOTTO-0007)
  A PowerBall board with more than six numbers (counting the PowerBall), or a Daily Lotto board with more than five, can't be a single line, and the price of each line is unknown. Before, the app would have scored such a board as one line anyway. Now every entry of that ticket is marked not checkable, and the page explains why: *on a ticket whose board holds more numbers than one line of its game*. That reason is checked first, so it is never blamed on missing draw data. The banner now says "none of them could be scored", which is true for every reason. None of your current tickets has such a board. Checked by `tools/verify_boards.py`. This is LOTTO-0007 (d).

- **The tray no longer crashes when it cannot save its reminder list, and a damaged ticket is named as damaged** (LOTTO-0007)
  If your settings folder can't be written to (a full disk, or a folder you aren't allowed to write in), the app used to crash its tray icon. Now it carries on and tells you once that re-buy reminders are paused until you restart it, so you are never told the same thing twice. A ticket whose text message lists no draws now gets its own notice saying the message may be damaged; before, the app wrongly said the draw calendar needed updating. These problem notices now show the warning icon, not the tick. This is LOTTO-0007 (p) and (q).

- **An abbreviated month in an archive link no longer stops the results download** (LOTTO-0007)
  `backfill.py` now reads "sep" or "sept" as September. A month it cannot
  read skips that one draw and says so, instead of crashing and losing the
  whole page.

- **The page counts in plain English, and money headings sit over their figures** (LOTTO-0007)
  It said "1 entries" and "1 are in a pool"; it now says "1 entry" and
  "1 is". In the spend-by-period table the Spent and Won headings now line up
  with the numbers under them.

- **Dates are South African time whatever the computer's clock is set to** (LOTTO-0066)
  Every date was the machine's local one, so on a machine set to another
  zone a draw could read as the day before or after, and a ticket bought
  just after midnight on handover day could land in the wrong era. The
  new `clock.py` reads SMS timestamps and "today" as a fixed UTC+2 (South
  Africa has no daylight saving). `tools/verify_expiry.py` checks it under
  the two zones furthest from SAST (INV-64).

- **Smaller test-suite fixes** (LOTTO-0074)
  The page tests no longer start a real results fetch in a child process, no longer leave thirteen temporary directories behind per run, and fail rather than pass silently when they cannot observe what they are measuring. The results-source check now distinguishes a stale archive from a renamed game, and fetches once per game instead of once per pool.

- **The collector tests no longer risk the live message file, and prove their own race ran** (LOTTO-0073)
  The test for two collectors writing at once could pass without ever making them collide; it now checks that they did. The one test that runs the real collector measures the live message file either side, children are always cleaned up, and the sample messages use a date no real message can carry — the old one would have blocked every push if a real message ever matched it.

- **The money rule is checked in both directions** (LOTTO-0071)
  "Nothing could be scored" was asserted never to read as zero, but zero was never asserted not to read as "nothing could be scored" — so that half could have broken silently. Also: a fixture that would have gone red for the wrong reason the next time the results archive is extended, and a rule about winnings conjuring a spending period that no test exercised.

- **The re-buy reminder's privacy bound is exact, and its selector is actually tested** (LOTTO-0072)
  The bound was a list of five exact strings, so a purchase date written the way the app itself writes dates would have passed. It is now an equality. The test that no ticket is warned about too early was comparing zero against zero against real data, so a positive control was added. The draw-calendar check is measured over 90 days rather than the whole archive, where one added draw day took months to show.

- **Every deliberate-defect test now proves the case it names, and only that case** (LOTTO-0067)
  One of them reddened because a module was missing from a copied directory rather than because of the fault it injects — and it reported success anyway, leaving the rule it guards with no working evidence. All 56 across the project now run and each reddens exactly what it is declared to; where a break changes a fact about the world rather than the code, the extra cases it should redden are declared with a reason.

- **The check that each ticket was scored against the right draws compares the draws, not just their dates** (LOTTO-0070)
  Every pool of a game is drawn in one event and shares its dates, so a scorer that lost track of which pool it was scoring returned the wrong pool's numbers on the right dates and passed every property. Verified: 0 entries flagged normally, 677 flagged when that fault is injected. Three sweeps that could report zeroes having checked nothing now say so instead.

- **The privacy gate can no longer pass having checked nothing** (LOTTO-0069)
  It ignored git's exit code, so a git that could not run left it reading no files at all and reporting a clean result — and the second guard, which greps that same output line, passed too. It now fails, asks for the strong mode explicitly on the local gate, checks that its own leak patterns still match anything, and names a tracked file it could not read instead of skipping it.

- **The message inspector no longer prints message text raw, or guesses which phone** (LOTTO-0048)
  Bodies and senders go through the same terminal-safe filter the scoring report uses, so an escape sequence in a message cannot drive the terminal. The device is chosen by asking KDE Connect for paired and reachable devices, rather than taking the first remembered one — which could be a phone last seen months ago. Its two fixed sleeps are replaced by the stop-growing poll the watcher already uses, so a slow link no longer produces a confident negative from a partial read.

- **A game with no draw days hung the tray instead of raising** (LOTTO-0048)
  The draw calendar walks a day at a time until it has collected enough draws, so an empty entry never terminated — on the GUI thread. It now raises, as the function's two other preconditions already did.

- **Two watchers can no longer destroy each other's remembered thread list** (LOTTO-0047)
  The thread state was written through a fixed temp path, so two watchers truncated each other's partial JSON and the reader swallowed it and returned an empty set — a loss that does not heal. The temp path now carries the pid, as every other atomic write in this project does. Its catch-up handler also survives a disk error rather than being silently removed by GLib, and the file is ignored by git along with its temp sibling.

- **One future-dated message could silence the catch-up for good** (LOTTO-0047)
  The high-water mark is the newest date the dump holds, and the date field is unbounded — so a single record from a skewed clock returned a value no real message can exceed, and the watcher asked for nothing thereafter. What that printed was the same line a healthy run prints. The mark is now bounded by now, and records outside it are named.

- **A failed server spawn no longer leaves a token behind with no server** (LOTTO-0046)
  The token was minted before the process started, so a failed spawn passed the "is the server running" guard and sent the token to whatever held the port. Readiness and refresh now agree about a supervisor that owns no child; a warned-ticket record with an unparsable date is dropped rather than silencing that ticket's re-buy notice for good; and the notice's day and month names no longer follow the desktop's language.

- **A non-ASCII token header no longer leaves the client with no response at all** (LOTTO-0045)
  compare_digest refuses any character above U+007F and raised, so the request died with a traceback. The page renderer is also guarded, and the settings and autostart files are written atomically — a truncated autostart entry reads as "on" and autostarts nothing.

- **A win with no expiry date no longer sorts to the top as the most urgent** (LOTTO-0044)
  An absent date compared below every real one. A win already past its claim date now names that date rather than being flattened to "today", and the two status regions the page updates by script announce themselves to a screen reader.

- **"The dump is missing" and "the first build failed" are separate again** (LOTTO-0043)
  The guard resolved the dump against the code and the loader against the working directory, so started from anywhere else the page reported the wrong one of two states it deliberately keeps apart. The page also refuses to render a merge of two tickets that carry no reference.

- **A missing price-table row no longer kills the whole page build** (LOTTO-0043)
  An unresolved ticket has one pool and no increment to look up, so its entry is priced at the ticket's own cost. Before, a post-handover Daily Lotto Plus purchase raised KeyError and the page rendered a bare "1" as the reason, blaming the operator's API for a gap in a hardcoded table.

- **The archive and its cache resolve from the code, not the working directory** (LOTTO-0041)
  backfill.CACHE and the archive path are anchored to __file__, and history.py imports the archive path from backfill rather than keeping its own copy. Verified by loading draws with the working directory outside the repository.

- **A draw the feed lists before it happens no longer aborts the whole app** (LOTTO-0041)
  An absent, empty or unparsable winNumList raised out of int() inside history.all_draws(), taking check.py, the page's build and six verifiers with it. Such a record is not a draw, and is skipped; a malformed one is named.

- **The dump is closed rather than left to the garbage collector** (LOTTO-0040)
  load() and load_payouts() now read it through a context manager.

- **A crafted ticket SMS could hang every later run, permanently** (LOTTO-0040)
  The board-line pattern nested a quantifier over a separator that matches empty, so a long run of digits was partitioned every way there is before failing. The record stays in the dump, so one such message poisons every run after it. Measured 1.2 s at 24 digits; the strict form rejects no board line in the dump.

- **Three silent failure modes in scoring and reconciliation** (LOTTO-0042)
  An unreadable archive payout page made the retired-division report print nothing and read as clean; it now raises, as its two sibling call sites already did. The NO PAYOUT DATA notice can no longer be swallowed by an exception guard whose stated cause cannot occur. The archive-page division key is read as ambiguous in both directions, so a draw spelling a tier the other way round is no longer reported as retired.

- **Notifications and switches were unusable with a screen reader** (LOTTO-0050)
  The two settings switches had no readable name at all. The visible text
  sat outside the label, so a screen reader announced "switch, not
  checked" twice with no way to tell which was which — on the page's only
  interactive controls.

  And every tray notification carried the green success tick, including
  "Refresh failed", "The server is not answering", "Could not open a
  browser", "Could not start it" and the notice saying new tickets have
  stopped arriving. Failures now carry the critical icon, which is what a
  screen reader and a high-contrast theme actually read.

- **The tray could leave the server running after it failed to start up** (LOTTO-0050)
  The tray spawned the server and the message watcher, then did several
  things that can fail — writing to your config directory, looking up a
  game name — and only AFTER those connected the handler that shuts the
  children down. Anything failing in that window left the server running
  with nobody owning it, holding the port. The handlers are now connected
  the moment the children exist.

  The cable-free message watcher had two faults of its own. When KDE
  Connect was not ready — the normal case at login, before the phone has
  re-paired — the failure raised a kind of error that slipped past both of
  the guards written specifically to catch it, killing the watcher
  outright and blaming the phone. And `--once`, which is documented as a
  catch-up that runs and exits, could never reach either of its two
  endings: it waited silently and indefinitely instead. Both fixed.

- **The page could sit on "Checking your tickets…" forever after the server stopped** (LOTTO-0050)
  The page asks the server how the build is going every two seconds. It
  read the ANSWER but never checked whether the request had succeeded, so
  when the server was no longer running the empty reply fell through every
  case and it simply asked again, forever, under a notice saying a check
  was in progress. It now says the connection was lost and stops.

  A first build that failed had a second version of the same problem: the
  sentence explaining the failure was written into an element that does
  not exist on that page, so it vanished, and the reload that would have
  fixed things could never trigger. The tab sat there claiming to be
  working indefinitely.

  Also: the entries table has always carried a pool marker on every row
  with nothing reading it, while the design promised filtering by game AND
  pool. The pool filter now exists.

- **One malformed message could stop every ticket being read** (LOTTO-0050)
  The message parser checked the SHAPE of a date or an amount but never
  the values, so a date like 32/13/2020, a month spelled "Xyz" or an
  amount like "1.2.3" raised an error that nothing caught. One such
  message took out all 558 tickets — on the page, in the terminal, and in
  every check. The contract says a message the parser cannot read is
  skipped and everything else carries on, and now it is.

  The archive scraper had the matching problem from the other direction:
  it read whatever ball markup the site gave it without checking the
  result looked like the game it was filed under. One extra word in that
  free third-party site's HTML would have filed the PowerBall as an
  ordinary number, and every PowerBall ticket from before June 2026 would
  have been scored one match too high while never matching the PowerBall
  — silently, in the years where most of the wins are. Rows that do not
  have the right number of balls are now skipped and said out loud.

  The scraper also wrote its cached pages and the archive file in place,
  so an interrupted write left a half-file that every later run trusted
  forever — and a half-written prize table would have priced a win from
  the wrong division. All three writes now go to a temporary file and are
  renamed into place. The same fix went to the file that remembers which
  re-buy warnings you have already been shown, where an interrupted write
  destroyed the whole history rather than one line.

- **An empty page could read as "you won nothing" — the one thing this project exists to prevent** (LOTTO-0050)
  The page branched on one condition only: is a build in flight. So all
  three of the states where NOTHING was checked — the messages file
  missing, the first build failing, or builds switched off — fell through
  to the full page and rendered R0.00 three times, "No unexpired winning
  lines", and an entries table with headings and no rows. A notice sat
  above all that saying why, which is not a discharge: the figures below
  it still said zero. The wins section even pointed at "the banner above",
  which in those states is not there.

  This is the failure the whole project was built after hitting, and it
  was on the common path rather than an exotic one — four of seven
  measured build attempts against the operator's site fail. Those three
  states now render the notice and the settings switches and nothing else.

  A refresh that fails AFTER a good build is deliberately untouched: it
  still shows the previous figures and says they are stale, which is a
  different and correct state.

  While fixing it, the settings switches on those pages turned out to
  render unchecked whatever was actually stored, because the view carries
  no settings when there is no model. Also fixed.

- **Most of the gap against the bank's own record is now explained** (LOTTO-0006)
  With the wider archive, reconciliation moves from `unscored` 142 to 3 and
  `agree` 61 to 198 over the same 225 references. Computed lifetime rises from
  R3,343.20 to R7,994.30 against R8,332.70 paid, so the unexplained difference
  falls from R4,989.50 to R338.40. `unpaid` — a win claimed that the bank
  never paid — is still zero.
  The residue is not explained and stays with LOTTO-0033/0037: 15 computed low,
  4 unexplained, and 4 computed high, up from 2.

- **README sent the Wi-Fi import path to a script that imports nothing** (LOTTO-0007)
  § Getting your messages told the user to run `find_lotto_sms.py`, which
  prints by design; the importer is `watch_sms.py`. Anyone following the
  README over KDE Connect imported zero tickets with nothing to show it.
  Setup now also installs `dbus-python`, which both scripts import and
  neither package line had; the entry count is 1,238 in both places it
  appears; and § How it fits together lists the five files it omitted —
  `watch_sms.py`, `serve.py`, `page.py`, `supervise.py` and `tray.py`.

- **The CI header said three verifiers need the SMS dump; four do (LOTTO-0007m)**
  `local-CI.sh`'s header and `.github/workflows/ci.yml` both predated
  `verify_payouts.py` and still said three. This mattered more than a stale
  count usually would: `CLAUDE.md` sends the reader to that header as the
  authoritative statement of why the two lanes are unequal, so anyone adding a
  fifth data-dependent verifier would have reasoned from a comment that was
  already wrong.

  Surfaced by the `review-contract` gate on `CLAUDE.md` in all three of its
  loops, and fixed in none of them — a documentation gate does not edit code.

- **The watcher no longer dies when the phone link is merely not ready yet** (LOTTO-0007)
  Starting the tray at login, before the phone has re-paired, used to kill
  the collector outright. It now waits and retries.

- **The new-ticket notice no longer points at a menu item you cannot click** (LOTTO-0007)
  With the server stopped it said to use “Refresh results now”, which the
  tray greys out in that very state. It now says “Start server”.

- **Two watchers appending at once can no longer lose a message or repeat a row** (LOTTO-0007)
  The read and the append are now one locked step. Measured without the
  lock: 105 of 120 row numbers collided.

- **A KDE Connect restart no longer silently stops new tickets being caught up** (LOTTO-0007)
  Killing the phone-link daemon used to leave the watcher alive but unable
  to ask the phone for anything, and nothing said so. It now notices, brings
  the daemon back itself, and re-runs the catch-up.

- **A ticket naming the rebranded game was silently never scored** (LOTTO-0031)
  `tickets.py::GAME_MAP` had no entry for the June-2026 rebrand names, so
  the first SMS to use one — a R200.00 ten-draw two-board `LOTTO 5 MAX`
  ticket bought 2026-08-08 — parsed to `None` and was dropped without a
  word. Three sibling tables (`PAYOUT_SLUG`, `POOL_NAMES`, the README game
  list) were updated at the rebrand; this one was missed because no message
  had used the new wording until now. Added `lotto 5 max` and `powerball
  xtra` as aliases, keeping the old names for the archive era. Coverage went
  from a red `PARSE GAP: 561 purchase SMSes, 560 parsed` to 561 tickets /
  1,238 entries / 0 with wrong draw coverage.

- **The SMS import filter matched game names, so it excluded every payout SMS** (LOTTO-0030)
  The documented adb import filtered `body LIKE '%lotto%' OR body LIKE
  '%powerball%'`, and a payout SMS ("The winnings of R<amount> for ticket
  ref: VAS00000000000 will be paid in your account…") names no game — note
  also that `lotto` is not a substring of `lottery`. Every other message
  shape happens to name one, so the filter looked complete. Added a third
  clause, `OR body LIKE '%VAS00%'`, to both copies of the command
  (`README.md`, `docs/specs/LOTTO-0001` §4.1), and `vas00` to
  `find_lotto_sms.py::KEYWORDS`, where one `matches()` drives both thread
  discovery and the within-thread filter. Measured against the phone: the
  old list matched 386 of 2,324 threads, the new one matches 560, and 149
  of the additions are payout SMSes — each carrying an amount and a VAS
  reference, 122 distinct refs, 2022-11-23 to 2026-01-14. Re-running the
  import needs the USB cable, so the dump on disk is unchanged for now.

- **A division the archive era paid and the current set cannot name is now reported, not dropped** (LOTTO-0023)
  `check()` gates every line against the division set of the pool's NEWEST
  draw, so a division retired at the June 2026 handover took all of its
  winners with it, before `amount()` could refuse — INV-22's omission form,
  one step earlier. `check.py::retired_divisions()` now compares each pool's
  archive-era division structure against the current set and reports any
  gap; `tools/verify_pools.py` sweeps it with three probes (INV-31).
  Per pool and one sampled payout page, not per line: every LOSING line
  reaches the same branch, so a per-line answer meant a page scrape per
  (pool, draw) scored — several hundred fetches to settle a structural
  question that six answer.
  Measured while building it: there is no retired division. All six live
  pools compare clean. The bare `2` bottom row on some Lotto archive pages
  is Division 8 spelled differently — both page shapes state "eight prize
  divisions" and carry exactly eight rows — and reading it as a distinct
  division would have reported a false gap on all three Lotto pools and
  flagged every match-2-without-bonus line in the archive era as a possible
  win, which is the cardinal failure inverted.

- **A failed opening build no longer leaves a live-looking counter under "Checking your tickets…"** (LOTTO-0019)
  A browser open since the bind never re-renders, so the poll's `stale` arm
  now blanks the progress span as well as showing the failure line. Without
  it the new counter would freeze mid-count under a notice that still reads
  as in flight — the cardinal rule arriving through the one element this
  change added.

- **The results API is retried instead of dying on its first refusal** (LOTTO-0012)
  `results.py::_post()` now makes up to three attempts with 1 s/2 s backoff
  and re-raises the ORIGINAL exception on exhaustion. Four of seven measured
  builds died on an SSL EOF, and one failure aborted the whole run — this is
  the single funnel every caller reaches the network through, so bounding it
  here fixes `check.py`, the page's build and the fetching verifiers at once.
  An `HTTPError` is never retried: the server answered, and a retry gets the
  same answer. `socket.timeout` is caught explicitly because it is only an
  alias of `TimeoutError` from Python 3.10 and this project pins 3.8+.
  Holds INV-27, checked by `tools/verify_page.py::post_retries_transport_failure`
  with breaks `no_retry` and `retry_http_error` observed red.

- **A feed-side division rename no longer scores every win in that division as a loss** (LOTTO-0026)
  `check.py::check()` decides a line won by joining `api_label()`'s string
  against the division table `paying_combinations()` read from the feed. A
  division this project cannot name is therefore a hole that scores exactly
  its own winners as losers while every other division goes on looking
  healthy — which is what happened on 2026-08-03, when the feed's
  `MATCH 5 + PowerBall` met a built `MATCH 5 + PB` and 53 wins read as
  losses (LOTTO-0027).
  `paying_combinations()` now subtracts the new `check.py::buildable_labels()`
  from the table it just built and raises on anything left over, aborting the
  run like the no-recent-draw raise beside it: a grammar that moved for one
  pool has almost certainly moved for its siblings, and a run that pressed on
  would report a partial win list indistinguishable from a complete one. The
  domain is bounded by `check.py::MAINS` and by which games `match()` can
  report a special hit for at all, and the rule is one-way — every division
  the feed publishes must be buildable, never the converse, since Daily Lotto
  publishes nothing for the `MATCH 0` and `MATCH 1` that `api_label()` still
  builds.
  `tools/verify_pools.py` gains three probes driving the raise (the `+ PB`
  state that shipped, the daily-domain bound, and the converse that a subset
  must not raise) and keeps its own transcription of the domain rather than
  importing the new function, so a domain widened by mistake still fails the
  sweep. Red-tested both ways: guard disabled → 2 probes `NO RAISE`, exit 1;
  direction reversed to set equality → `FALSE RAISE` plus six unreachable
  divisions across three live pools, exit 1. Scoring is unchanged on live
  data (R2,731.60 claimable, as before).
  Completes LOTTO-0026 step 2; INV-26's pending markers come off LOTTO-0001
  §4.4, §5, §6 and §11, and §7 records the red test.

- **Cold-eyes loop 7 on LOTTO-0001: 19 findings verified, 19 fixed, and the reach check no longer passes vacuously** (LOTTO-0026)
  All 19 distinct findings across the loop's two lanes were verified
  against current files and every one was true, so none was dropped. The
  CRITICAL, found by both lanes: INV-26 described `paying_combinations()`
  raising on an unreachable division in the present tense, when that is
  LOTTO-0026's own step 2 and is not built — so a reader would have closed
  step 2 believing the guard already shipped. The raise is now marked
  pending in §4.4, §5, §6 and §11 rather than step 2 being landed first,
  because three further findings were the contract holes step 2 must build
  against.
  Two fixes landed in `tools/verify_pools.py`. INV-26's division-label
  reach check had no anti-vacuity floor where INV-3 and INV-6 both carry
  one: its pool set is derived from the tickets an archive reaches, and
  every division in an *empty* division set is trivially reachable, so a
  feed returning no divisions at all would have printed `0 unreachable` and
  exited 0. It now fails on zero live pools and on any live pool with an
  empty division table, red-tested on both branches. The comment justifying
  the check's direction also carried a counter-example that cannot happen —
  `MATCH 6` for Daily Lotto, which the domain caps at five matches and
  therefore never builds.
  Prose fixes of substance: `division` is documented as coming from the
  win's own draw and always comes from the pool's newest API draw, so an
  archive-era win carries a current division name (69 of the 86 wins
  measured before LOTTO-0027 were archive-era); `amount()`'s archive
  plain-tier fallback was described as a bottom-tier repair when it applies
  to any match count on both games; §5's invariant-ownership map was wrong
  about four ranges and never named LOTTO-0014 at all; and §7 claimed
  `verify_coverage.py` resolves its inputs relative to its own file, where
  its tickets come from the working directory like every other script.

- **Every PowerBall win needing the PowerBall itself was scored as a loss.** (LOTTO-0027)
  `check.py::api_label()` built `MATCH 5 + PB`, and `MATCH 0 + PB` for a
  line matching only the PowerBall. The API publishes `MATCH 5 +
  POWERBALL`, and names the PowerBall-only division `MATCH POWERBALL` —
  no digit and no `+`. `check()`'s pay gate is `if api_label(...) not in
  pays: continue`, so those lines continued past as losses with no error
  anywhere and nothing on the page to tell them from a real miss: the
  project's cardinal rule broken by shipped code on the money path, one
  function earlier than the LOTTO-0007(a) hole it resembles. Found while
  reading the grammar off the live feed to write LOTTO-0026's spec
  amendment, rather than trusting the table LOTTO-0001 §4.4 already
  carried — which was itself wrong on both PowerBall rows and is now
  transcribed from the feed. On the current dump: **86 → 139 wins**,
  lifetime R2,650.60 → R3,213.30, claimable 62 lines / R2,417.90 → 92
  lines / R2,730.40. Nothing was repriced; 53 wins that were always
  there are now reported, and the archive branch needed no change
  because `site_label()` already built the payout table's own `0 +
  PowerBall` grammar. `tools/verify_pools.py` gained the case that
  catches it: every division the live feed publishes must be reachable
  by a label `api_label()` can build — directional on purpose, since the
  converse is false (`MATCH 6` for Daily Lotto, `MATCH 0` for a line
  that hit nothing). Red-tested against the shipped labels first: 12
  unreachable divisions across the two PowerBall pools, exit 1. This is
  the failure LOTTO-0026 was filed against, arriving before its guard
  did; that item keeps the runtime half, with its rule changed from
  grammar conformance to reachability — conformance would have sat quiet
  through this one, because only the PowerBall-qualified labels moved.

- **The lint rule set is stated in `ruff.toml` instead of inherited from whichever ruff is installed.** (LOTTO-0025)
  Found by the new CI on its first run, which is the whole point of it.
  `ruff` was unpinned, so the runner resolved 0.16.1 against 0.15.11
  locally, and 0.16 widened its default rule set to include SIM, EXE,
  RUF, FURB, DTZ, PLW, B, PIE and I. Identical bytes, 71 errors there,
  zero here — one shared script guarantees one list of checks, not one
  set of tools. `ruff.toml` now states the selection every module here
  was written against (`E4`, `E7`, `E9`, `F`, ruff's pre-0.16 default),
  verified clean under both 0.15.11 and 0.16.1, so a linter release can
  no longer change the verdict. The gate header prints the ruff and
  Python versions so the next divergence is visible rather than latent.
  The 71 findings were not adopted: they are style opinions on working
  code and deserve their own diff, not arrival as a side effect of
  `pip install`.

- **A non-numeric port variable died with a traceback instead of a message.** (LOTTO-0024)
  `LOTTO_PORT=abc python3 serve.py` raised an unhandled `ValueError` from a
  bare `int()`. Both variables now exit non-zero naming the variable and
  the value they rejected, and an out-of-range port is rejected before the
  bind rather than as a confusing "permission denied". Never a silent
  fallback: a caller that asked for port 80 and got 4322 has been lied to.

- **The tray waits for the build before reporting a refresh, and reports a failure as a failure (INV-23)** (LOTTO-0018)
  `POST /refresh` answers 202 = accepted, not finished — `serve.py::refresh()`
  starts a daemon thread and returns — and `tray.py` treated that as
  completion, so the icon said "Results refreshed." milliseconds into a
  thirty-second build, and said the same when the build raised. New
  `supervise.Supervisor.refresh()` POSTs, then polls `GET /status` (the signal
  the page already uses) on the page's own 2 s cadence until `building` clears,
  and returns one of four outcomes: done, failed, still running at the 300 s
  budget, or already running (the 409, which surfaced as
  `Refresh failed: HTTP Error 409: Conflict`). Only the first reads as success.
  The wording lives in Qt-free `supervise.REFRESH_MESSAGE` so a headless case
  can assert it. LOTTO-0013 §4.6, three cold-eyes loops, 43 verified findings
  fixed; `tools/verify_page.py::refresh_reports_the_build` and its three
  breaks (`notify_on_202`, `stale_is_success`, `success_wording`).

- **The cold-eyes gate INV-22 was owed, run to acceptance in two loops** (LOTTO-0022)
  LOTTO-0001 §13 loops 5 and 6. 23 verified findings fixed, 2 dismissed,
  1 filed as LOTTO-0023. §6 still described the pre-INV-22 behaviour, so
  the failure-modes section licensed the R0.00 default the invariant
  forbids; and INV-5's recorded test was red against correct code, its
  glob sweeping the `tools/` doubles — one of which is INV-22's own probe,
  so the obvious repair would have deleted a guard on the money path.
  §4.4 now carries `check()`'s win-record shape, which no document stated
  although `serve.py` spreads it into the page model.

- **A win whose prize cannot be read now raises instead of pricing at R0.00 (INV-22)** (LOTTO-0007)
  `check.py::amount()` is called only after a combination has matched a paying
  division, so every call prices a line already known to have won — there is no
  "did not win" answer for it to give. It nevertheless fell back to `0.0` when
  the archive payout page could not be parsed, or when neither the exact nor
  the plain division label appeared in the table, putting a figure on the page
  and in the terminal that is indistinguishable from a real losing line. That
  is this project's cardinal failure on the money path itself, and
  `paying_combinations()` already raised for the identical reason.
  Both branches now raise with a diagnostic naming the pool, the draw and the
  label. A division the source *does* carry and states as zero still returns
  `0.0` — that is an answer, not a gap, and the guard asserts both directions.
  Measured before the change: 86 wins, 69 archive-era, **0 priced at R0.00**,
  all 67 archive draws parsing. Figures after are identical (R2,651.60 total,
  62 claimable lines) — this closes a latent hole rather than repricing
  anything. `tools/verify_pools.py` gains four blind-lookup probes; red-tested
  by reverting the archive branch, which mispriced 2 and exited 1.

- **One settings reader, not two that agree today** (LOTTO-0013)
  `serve.py` imported `read_settings()` from `supervise` and then redefined
  it twenty lines below, so the local copy won and the file shipped with two
  readers of the same settings file. Both bodies were identical, so nothing
  misbehaved and all five checks were green over it — which is the shape of
  the defect rather than a mitigation: agreeing duplicates are
  indistinguishable from one reader until somebody edits one, and the
  divergence then surfaces as the settings panel and the tray disagreeing
  about `open_on_start`. The duplicate is gone; `serve.py` imports the reader
  and defines only `write_settings()`. No behaviour change.

- **Score every draw a ticket was entered in, not just the top one**
  (LOTTO-0009)
  A "plus" game cannot be bought alone: the operator requires the base game
  and runs a separate draw with its own prize pool for each tier, so a Lotto
  Plus 2 ticket is three entries with three prize pools. Only the top tier was
  being scored, so 675 of 1,233 paid entries — 55% — were never checked at
  all. Which tiers were bought is now derived from the ticket price in whole
  cents, because the printed game name states only the highest and, after the
  2026-06-01 handover, stops stating even that. All 1,233 entries resolve;
  a price matching no tier is reported, never guessed at.
  **This found 30 further winning lines worth R1,790.40, of which R1,722.90 is
  still claimable.** The claimable total moves R700.10 → R2,423.00. No
  previously reported win changed or disappeared.
- **Report what cannot be checked per entry, not per ticket** (LOTTO-0009)
  A ticket can now be checkable in one pool and not another — all 11
  `Daily Lotto Plus` tickets are, since no source publishes that pool while
  their base Daily Lotto entry scores normally. `check.py` counts uncheckable
  entries and splits the tickets behind them into wholly and partly
  uncheckable, so a ticket with one dead pool is still scored on the rest
  instead of being written off. The rule that no-data must never read as a
  loss now holds at the level the data actually varies.

### Security

- **A lottery text from a sender the bank doesn't use is flagged, never trusted silently** (LOTTO-0062)
  Until now the app believed any text worded like the bank's, whoever sent it. Anyone who could text your phone could add a ticket you never bought, or a fake "winnings paid" message.

  Every purchase and payout now carries its sender, checked against the one name the bank uses today and the long numbers it used before March 2025. A text from anyone else is still kept and counted — so a bank changing its sender name can never quietly stop your imports — but it is listed on the page under *From a sender not seen before*, and at the top of `check.py`'s output. It never appears in a desktop notification. If a flagged name turns out to be the bank's, it is added by hand to `tickets.KNOWN_SENDERS`.

  A text message's sender can be faked, so this makes a forgery visible rather than impossible. Checked by `tools/verify_senders.py`.

- **A commit carrying SMS content is now refused at the commit, not only at the push** (LOTTO-0004)
  `.githooks/pre-commit` runs `tools/verify_privacy.py --staged`, which reads
  the copy git is about to record rather than the working copy. A leak staged
  and then edited out of the file no longer slips past.
  `tools/verify_hooks.py` proves it in a throwaway repository and runs on the
  public CI. It still catches copied content only, not a figure that
  identifies a ticket without quoting it; the README now says so.

- **A documentation-only push ran no privacy check anywhere** (LOTTO-0050)
  The gate skips itself when every changed file is documentation, and the
  GitHub workflow ignored `.md` pushes to match. Between them, the one
  kind of push whose subject IS prose ran no privacy check at all — in a
  repository intended to be public that holds real message content, where
  the rule is never to paste that content into code, docs or commit
  messages, and where two leaks have already got past weaker checks.

  A documentation-only push now runs the privacy check, at full strength,
  before skipping the rest. The workflow's `paths-ignore` is gone, so the
  runner simply runs its lane — forty seconds, and Linux minutes are free
  on a public repository. (This supersedes the two earlier entries saying
  `paths-ignore` mirrors the local skip; they describe what was true when
  they were written.)

  Separately, the git hook that runs the gate threw away the information
  git hands it about what is actually being pushed, and the gate fell back
  to asking about the current branch's upstream instead — a different
  question with a different answer. Pushing one branch while standing on
  another could skip the gate entirely. The hook now passes the real
  ranges through.

- **A hostile web page could have read your tickets through the local server** (LOTTO-0050)
  The page runs on your own machine and refuses any request that does not
  come from your own machine — that check is the entire defence. It could
  be walked past.

  Every refusal answered without reading the rest of the request. Under
  the keep-alive rules the server speaks, whatever was left unread got
  read as the START OF THE NEXT REQUEST on the same connection. So a
  malicious page in your browser could send a refused request whose
  leftover text spelled out a second request claiming to come from your
  machine — and the server would answer that one in full: the whole page,
  your tickets, and the token that authorises changes.

  The server now hangs up whenever it answers without reading the
  request. Reproduced end to end first, then confirmed closed.

  Two related holes went with it. A request using any method other than
  GET or POST skipped the origin check completely and got a reply from
  Python's own error handler carrying none of the security headers — and
  HEAD is something any web page can send. And the read timeout meant to
  stop a client tying up the server forever was set on the wrong object
  and did nothing at all; the comment beside it described the exact attack
  it was not preventing.

- **The CI workflow runs against reviewed code, with the least token it needs** (LOTTO-0039)
  Three hardening fixes to `.github/workflows/ci.yml`, from a whole-tree
  `check-code` sweep.

  The two GitHub actions were pinned to `@v7`. A tag is mutable: whoever
  publishes it can point it at different code after the line was read and
  approved, and the workflow would pick that up silently on the next run.
  Both now name the exact commit `v7` resolved to on 2026-08-31 —
  `actions/checkout` v7.0.1 and `actions/setup-python` v7.0.0 — with the
  version kept beside each as a comment, so the readable half is still
  there and moves with the pin.

  The job declared no permissions, so the token GitHub hands it took the
  repository-wide default. It is now `contents: read`. The gate reads the
  repository, runs the tests and stops; it pushes no commit, opens no
  issue and uploads nothing, so nothing wider was ever used. Saying so
  explicitly also stops a job added later inheriting more by accident.

  And checkout leaves its credentials in `.git/config` unless told not
  to, which is the thing that turns a later artifact upload into a
  credential leak. Nothing after that step needs the token, so
  `persist-credentials: false`.

  None of this changes what the gate checks or what a green tick means.
  `./local-CI.sh` is green across all twelve checks, both lanes, with the
  privacy check at full strength.

- ****A PyQt import into the server could pass the "no Qt" check** (LOTTO-0017)**
  INV-19 says `serve.py` and `supervise.py` pull in no Qt at all — that is what
  keeps the page servable with no desktop. Its check looked for the name
  `PySide`, or a top-level package spelled exactly `Qt`, and `PyQt6.QtCore` is
  neither: an import of it passed a check whose invariant reads "no Qt". PyQt6
  is installed on this machine (6.10.2), so the wrong binding was one habit away.
  The predicate now carries a third arm, `Qt|PyQt\d*` on the top-level package.
  Observed failing before it was fixed, as the project requires: the new
  `--break pyqt_import` appends a real `import PyQt6.QtCore` to `serve.py`, and
  the case reported PASS before the widening and FAIL after. Thirty-one breaks
  now, all red; 17/17 cases green.

- **The local page's HTTP surface and security boundary** (LOTTO-0014)
  Four routes and nothing else. An exact, lowercased `Host` allowlist answering
  421 otherwise — a `127.0.0.1` bind stops the network but not the user's own
  browser being aimed at the port by a hostile page, which is CVE-2026-46611
  (Glances) exactly. A per-run token in an `X-Lotto-Token` header on both write
  routes, compared with `secrets.compare_digest`, reaching the tray through the
  child's environment rather than argv, which `ps` exposes. `X-Frame-Options:
  DENY` and `frame-ancestors 'none'` on every response including the 421s,
  without which the token guards a forged request but not a real one clicked
  through an invisible overlay. No `Access-Control-Allow-*` header ever, on any
  route. Nothing request-derived reaches a response header or a written file:
  header values come from a fixed table, the access log is silenced because it
  writes the request line to stderr, and the `Server` header is overridden
  because the default names both the server and the interpreter version.
  Bounded body reads (4 KiB, then 413) and a socket timeout, because reading
  exactly `Content-Length` bytes hangs just as completely when a client declares
  4000 and sends 1.

- **`tools/verify_page.py` — ten cases, INV-12 to INV-21** (LOTTO-0002/0013/0014)
  Joins the four existing checks; exit code is the signal. It needs no network
  and no real data: every case runs with both `$HOME` and `$XDG_CONFIG_HOME`
  redirected and tickets built from the `VAS00000000000` sentinel.
  Every case was observed **failing** before its invariant was accepted. These
  items are greenfield, so there was no pre-fix code to red-test against; the
  script carries a `--break <name>` flag that applies one deliberate defect and
  asserts the named case goes red. Thirteen breaks, all thirteen red.
  One of them caught a defect in a *case* rather than in the code, which is the
  whole argument for the practice: rendering an unscorable entry's amount as an
  em-dash did **not** turn INV-15 red, because the assertion compared raw markup
  (so `&mdash;` never equalled `—`) and had explicitly excluded the empty string
  from its forbidden set. Both are exactly the renderings the cardinal rule
  forbids, and the check could not see either. Fixed, then re-verified red.

- **Read lottery ticket SMSes off an Android phone** (LOTTO-0001)
  Two routes: `adb` over USB for bulk history, filtering on the device so only
  lottery messages are copied; and KDE Connect over Wi-Fi via
  `find_lotto_sms.py` for new tickets.
- **Parse Standard Bank ticket confirmations from both SMS eras** (LOTTO-0001)
  The bank changed its wording when Sizekhaya replaced Ithuba as licence
  holder on 2026-06-01. `tickets.py` reads both. 558 tickets parsed from
  messages dating back to 2022-11-09.
- **Fetch draw results from the operator's own public feed** (LOTTO-0001)
  `results.py` calls the endpoints the official results page itself uses. No
  API key, no registration, no cost.
- **Backfill results from before the operator handover** (LOTTO-0001)
  The official feed starts at 2026-06-01. `backfill.py` scrapes earlier draws
  and per-draw payout tables, cached so re-runs are free.
- **Score every ticket and price each win** (LOTTO-0001)
  `check.py` reports what is still claimable and when each prize expires,
  reading prize divisions from the source rather than hardcoding them. A
  ticket that nothing can score — one predating all draw data, or in a pool no
  source publishes — is reported as uncheckable, never scored against another
  game's draws and never counted as a loss.
- **Three contract checks** (LOTTO-0001)
  `tools/verify_sources.py` confirms the two results sources agree wherever
  they overlap; `tools/verify_coverage.py` confirms every ticket is scored
  over the right draws and that none were silently dropped in parsing;
  `tools/verify_privacy.py` confirms no real message content is tracked,
  comparing against the dump itself rather than a pattern.

- **Record what each ticket cost** (LOTTO-0008)
  `Ticket.cost` is the total the SMS charged for the whole ticket — every
  board, every draw, every tier. The same figure is what derives the entered
  pools, which is why the two were specified together.
- **A fourth contract check** (LOTTO-0009)
  `tools/verify_pools.py` asserts that every ticket's price resolves to real
  tiers and that a ticket checkable in one pool is never reported as wholly
  uncheckable. It transcribes the price table independently rather than
  importing the derivation it is testing.
- **Exclude all SMS content from version control** (LOTTO-0001)
  The repository is public. `.gitignore` covers the message dump and results
  cache; INV-4 asserts nothing matching them is ever tracked.
