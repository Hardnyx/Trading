# First monthly full-engine capture

**Milestone:** H3.1, integration of original forward-captured production decisions; confirmatory collection is not activated.

The existing daily `scripts/seal_forecast.mjs` invokes `referenceRequest` and `composeMultiStart`. When its first prospective post-close decision is made on the **last exchange session** of a New York month, the same computed proposal is passed to `scripts/capture_full_engine_origin.mjs`. This does not run a second optimizer or tune a parameter after observing outcomes.

The receipt saves the original market and volatility byte streams to immutable gzip archives, plus the unchanged JSON of the canonical reference request and full proposal. SHA256 hashes bind those inputs to the original code-file manifest, decision cut and calibration cutoff. The first `*.json.gz` receipt is never replaced; an already-sealed month is not silently overwritten. The nightly data workflow adds these files directly to `main` alongside the source snapshot. No brokerage API or trading action is called.

**Exchange calendar (since 15-dec-2026):** the cut is the last session of the month under NYSE Rule 7.2, the rule `scripts/exchange_calendar.py` derives from its Federal Register text (`monthEndSession`). Until then the code accepted only the last weekday, which would have lost May 2027, March 2029 and May 2032, whose last weekday is a holiday; their cuts are 28 May 2027, 29 March 2029 and 28 May 2032. An unscheduled closure on a month's last weekday is not foreseen, and that month would be missed; missing months are not filled after the fact. The original market must contain SPY's exact cut and reference and calibration dates no later than the cut. Future-observed source metadata causes a refusal.

**Clocks (since 13-dec-2026).** The market must be collected after 16:00 New York time **on the cut's own New York date**. The reason is that `referenceRequest` takes `informationAsOf` from the New York day of collection (`informationDate` in `policy.mjs`), and the cohort requires it to equal the cut. A snapshot collected the next morning, even before the open, is therefore a different information set. The issue may complete until the conservative next-session open, the next weekday at 09:30 New York; this is the window of the daily seal (`withinPostCloseWindow`), so a run that starts before midnight and ends after it is still captured. A blocked-attempt receipt is accepted for any market and attempt time in that close-to-open window. Before this date the capture and its receipt both required the cut's New York date. `tests/post-close-window-cases.json` holds the shared vectors that the capture and `prospective_study_registry.py` must both reproduce.

An infeasible optimizer or a rejected candidate now creates an immutable research attempt under `data/confirmatory/full-engine-v2/attempts/` with its reason and input hashes. Genuine candidate receipts live under `data/confirmatory/full-engine-v2/origins/` and inputs under `data/confirmatory/full-engine-v2/inputs/`. The audit checks the true first Git commit, original bytes, policy, proposal and source graph rather than trusting a claimed timestamp. Any code/source changes that prevent a compatible cohort from being formed remain visible.

**No forecast skill is certified by capturing a proposal.** The snapshot is a hypothetical account without a live broker ledger. The full-instrument forecasts, PIT vendor chain, cash-flow reconciliation, and independent materiality/power preregistration remain blockers. Recording a `hold` or CASH decision cannot be counted as an independently demonstrated economic advantage.

Reproduce the unit tests with `node --test tests/full-engine-first-capture.test.mjs` and run the read-only gate using `python scripts/prospective_study_registry.py --verify`.

The registry now also decompresses and verifies both original archives, rehashes the exact serialized request/proposal/source manifest, compares policy and proposal cut clocks, and checks every module against the first-publication Git commit. Source metadata and hashes still cannot establish vendor timestamp authenticity or economic eligibility.

If the original daily seal or month-end full-engine capture fails, the refresh
workflow preserves its first blocked-attempt receipt and original input hashes in
the data commit **before** reporting a failed refresh. The dependent signal
ledger therefore receives a failed upstream status rather than a false successful
capture. A blocked attempt has no forecast or account outcome and never becomes
an admissible confirmation origin. Later retries cannot overwrite the first
failure receipt, even if a real future seal for the same cut is subsequently
archived; no retrospective issuance is permitted. Non-month-end failures do
not fabricate a monthly attempt.

The original market and volatility JSON bytes of a blocked candidate are now
retained in immutable gzip archives under `attempts/inputs/`, alongside the
receipt. `prospective_study_registry.py --verify` checks that each byte stream
reproduces its hash, that the cut and New York capture time precede issuance,
that no successful forecast is claimed, and that the first Git publication
precedes the next estimated exchange opening. It cannot authenticate an
external data vendor's original timestamp and never increases the number of
eligible full-engine origins.

## November 2026: month lost, not filled

The scheduled refresh for the 30-nov-2026 close (cron 23:30 UTC) started at
2026-12-01T11:58Z, 12.5 h late (run 46641584650). It collected the market at
12:04:04Z and issued the daily seal `data/forecasts/2026-11-30.json` at
12:06:58Z (07:06 New York), which is valid as a daily seal. The monthly capture
refused the same-day clock, and the receipt writer applied the same clock and
also threw. Its error replaced the original one in the log, and nothing was
archived: there is no origin and no receipt for November 2026.

A local what-if on the archived November inputs (13-dec-2026, not evidence)
showed that widening the clock alone would not have saved the month. The
snapshot was dated `requested_as_of = 2026-12-01`, so the reference request's
`informationAsOf` was 2026-12-01, and the capture refuses an information date
different from the cut. The month is not reconstructed, and no input or code
was changed for it.

Changes made in response:

- `seal_forecast.mjs` logs the original failure first. A receipt that cannot
  be written is logged as a separate error and no longer replaces the original.
- Clocks as described above: the issue may run until the next open, the
  market still comes from the cut evening, and a late attempt leaves a
  receipt.
- `.github/workflows/close-watchdog.yml` runs every 3 hours and dispatches the
  existing refresh for a weekday close while no collection after the close
  carries that session, until 25 minutes before the next open
  (`scripts/close_watchdog.py`; a session still missing four hours after the
  close is treated as a holiday or outage and not retried;
  first added for month-ends only as `month-end-watchdog.yml`, extended to
  every close the same day). On a month-end close a refresh dispatched by
  23:00 New York can still collect a cut-evening market; a later one leaves
  the daily seal and a receipt. If the month-end capture or receipt exists
  but a file is not yet in a two-authority timestamp manifest, it dispatches
  the timestamp workflow until 25 minutes before the v3 deadline.
- 15 December 2026: the first refresh the watchdog dispatched (the 14
  December close) sealed before the open, but it started none of its
  workflow_run successors, and GitHub started 3 of 19 watchdog entries. The
  watchdog now waits for each refresh it dispatches and then starts the fund
  review and the signal ledger, followed by the timestamps and the
  publication. From 27 hours before a month-end close until its capture or
  receipt is stamped, each run sleeps up to 50 minutes and then dispatches
  the next one
  ([details](ci-ejecucion-selectiva.md#sucesores-del-refresh-lanzado-y-espera-de-fin-de-mes-15-dic-2026)).
- `v3_admission.py` lists each month-end whose stamp deadline has passed as
  `captured`, `blocked-attempt` or `absent`. November 2026 appears as
  `absent`.
- 15 December 2026: the capture, the registry, the admission audit and the
  watchdog take the month-end cut from NYSE Rule 7.2 instead of the last
  weekday. The JavaScript and Python versions are compared over the 468
  months of 2022 to 2060. With the archived 30-November inputs and the clocks
  moved to the cut evening, the engine gave the same weights as on 13
  December, and the capture passed every check. The code that captures hashes
  is part of the cohort, so this is changed before the first capture, not
  after. `scripts/v3_activation.py` writes the dated activation record once a
  capture is admitted ([v3 protocol](protocolo-confirmacion-integral-v3.md#preparación-de-la-activación-15-dic-2026)).
- 24 December 2026: the proposal records an expected return only for its
  simulated sample (23 of 149 eligible stocks in the 30-November rehearsal).
  Each capture now also seals, in `stock_signals_json`, the engine's expected
  return and the filed EPS/price of every stock of the snapshot, computed from
  the same preparation as the proposal. The capture checks that every
  simulated anchor is identical to the proposal's; if the computation fails,
  the proposal is kept and that month of `ranking_ic:21` is blocked
  ([amendment](protocolo-confirmacion-integral-v3.md#orden-de-acciones-qué-acciones-y-qué-dos-números-se-comparan-24-dic-2026)).
  Distributions of the unsimulated instruments are still not forecast.
  The same day a second amendment fixed the realized return those scores are
  ranked against: one share from the sealed cut price to the first-published
  close of the 21st session, plus the dividends of the stamped Yahoo index,
  with its splits undone, computed by `scripts/v3_ranking_ic.py`
  ([rule](protocolo-confirmacion-integral-v3.md#rendimiento-realizado-de-ranking_ic21-24-dic-2026)).
  A stock without that close takes the s21 close archived in the history of
  the admitted month-end capture of the month of s21, so that capture also
  holds the closes of an earlier origin
  ([second source](protocolo-confirmacion-integral-v3.md#segunda-fuente-del-cierre-de-s21-24-dic-2026)).
  The harm-monitor accounts use the same source for any session s1..s21
  without a first-published close of SPY or of a held instrument
  ([account closes](protocolo-confirmacion-integral-v3.md#segunda-fuente-de-los-cierres-de-la-cuenta-24-dic-2026)).

A second local what-if used the same inputs with the clocks moved to 23:50
New York on the cut day. The engine, the capture and the archive passed every
check, `prospective_study_registry.py` reconciled the archives, and
`v3_admission.py` reproduced every hash, admitting the bundle with a simulated
stamp at 12:30Z and refusing one at 13:31Z. Real stamping and Git publication
were not exercised.

25 December 2026: `scripts/month_end_rehearsal.py` runs the whole evening
beforehand in a throwaway clone, with the committed code and the commands
written in the workflow files: the watchdog decision, the refresh, the fund
review, the signal ledger, the timestamps, the v3 admission, the activation
record and the suites the Pages deployment runs. The clock is shifted with
faketime. The market is the published snapshot plus the missing sessions, each
repeating a recent return. Pushes go to a local remote and two local
authorities sign. It is never evidence, and it does not exercise GitHub's
scheduler, the data providers or the real authorities.

The first run, for the 31 December cut, reached an activation record with
first eligible cut 2027-01-29. It also found that a test required zero
archived origins. `pages.yml` runs that suite before publishing, so the site
would have stopped at the 30 December close, and every later push would have
failed, until someone changed the test. The test now counts the archived
origins. Repeat the rehearsal before a month-end whenever this chain changes.

A second run on 25 December, on commit 356689c2, failed before the capture:
"Reference request uses future information or an unregistered account". The
cause was the rehearsal, not the capture. The published snapshot had been
refreshed after midnight in New York on 25 December, so it requested that
holiday, and the rehearsal kept the date. On the cut evening `refresh_data.py`
requests the New York date of its run, which is the cut. The rehearsal now
does the same. Run again, it archived the capture, stamped and admitted it,
and wrote the activation record with first eligible cut 2027-01-29. It sealed
160 stock signals: 149 eligible, 149 scored and 18 simulated.

Since 26 December, while the activation record does not exist, `npm test`
fails if any module the capture loads differs from commit 356689c2, the one
rehearsed (`tests/capture-code-freeze.test.mjs`). On 26 December the 29 files
were identical. A change before the capture needs a new rehearsal and that
commit named in the test and in the plan. From the activation on,
`v3_activation.py --verify` guards the same files. The daily sealed proposals
run this code too; `npm test` does not recompute them (197 s each), and the
audit of 24 December reproduced all 38.

A third run on 26 December first rehearsed c7213854, not the published code:
the script clones the local main branch, which had stayed behind
origin/main and lacked four commits. It now refuses a local main behind
origin/main (one ahead is allowed, to rehearse a fix before publishing it)
and records origin/main in its summary. Run again on ecc11422, the
published code, it passed the 14 checks in 7.5 minutes: capture issued at
21:40:49 and stamped at 21:41:19 UTC, 160 stock signals (149 eligible, 149
scored, 18 simulated), activation with first eligible cut 2027-01-29, and
both suites passing with the capture in place, the reproduction tests of
26 December included. The freeze test skipped there, as it should once the
activation record exists.

Since 26 December the activation record no longer waits for anyone: the stamp
run that first admits a capture writes it with
`v3_activation.py record --once-admitted`, after committing its tokens, in a
commit of its own, and keeps it only if it verifies at once. Until then it
was written by hand, and a record written on or after 29 January would have
left January out. Rehearsed on b26496c8: the capture was issued at
21:40:50, the record was committed at 21:41:32 with recording day 31 December
and first eligible cut 2027-01-29, and the next stamp run stamped it at
21:41:41. All 15 checks passed in 8 minutes, both suites included. On a real
evening the close watchdog drives a single stamp run, so the record is stamped
by a later one, which comes with another refresh, before the close of 29
January.

Since 26 December the collector also keeps HON's twelve-month EPS aside
(`eps_unverified`, flag `eps_share_basis_change_unlisted`). It added the
FY2025 value of the 10-K, filed before HON halved its shares, to nine-month
values the later 10-Qs restated to the new basis, and the price provider
lists no split. The capture of 31 December will therefore list HON as
unavailable at issue instead of scoring it. The collector is not in the
capture's code cohort: this is a data correction, audited with frozen
inputs in [base-por-accion-2026-12-26.json](auditorias/base-por-accion-2026-12-26.json).

Since 27 December a later refresh cannot replace the capture. GitHub started
the refresh cron 2.9 to 4.5 hours late from 16 to 26 December, so on 31
December it will repeat the refresh a few hours after the capture. A refresh
queued behind another one used to start from its own event's commit and to
rebase its snapshot with `-X theirs`; had it sealed the same close, it would
have replaced the capture without an error. The refresh now checks out main
and refuses to push a commit that modifies or deletes a file under the data
folders it adds ([detail](ci-ejecucion-selectiva.md#refresh-en-cola-y-cron-tardío-27-dic-2026)).
Rehearsed on e124c70a, which repeats the refresh at 02:40 UTC the next day,
first from the commit before the capture and then from main: all 21 checks
passed in 15.8 minutes. The stale refresh failed at its commit and pushed
nothing; the later one published its market with the capture unchanged, and
after its successors the capture was still admitted. The capture was issued
at 21:42:09 and stamped at 21:42:45 UTC, with 160 stock signals (148
eligible, 148 scored, 18 simulated).

27 December 2026: a longer rehearsal went past the cut. After the 31
December evening it ran every NYSE session through 2 April 2027 in the same
clone: each evening's refresh, fund review, signal ledger and stamps, the
captures of 29 January, 26 February and 31 March, and after the decision days
the v3 record builder, the account, ranking_ic:21 and the confirmatory
analysis. The issuer histories and SEC declarations observed after each
margin are copies of the latest real files with a later observation time.
It found two defects. The rehearsal wrote the market without archiving it in
`data/snapshots`, as `refresh_data.py` does, so nothing that reads the daily
archives was exercised; it now archives first. Then the account failed:
`forward_account_bridge.mjs` reads each archived snapshot through `git show`,
Node keeps 1 MiB of a command's output unless told otherwise, and a snapshot
is 5.4 MB. From the first record set, which `v3_cashflow_evidence.py` can
write for 31 December from 2 March 2027, `npm test` would have failed in CI,
in the Pages deployment and in the research run, and so would
`v3_confirmatory_analysis.py`. The bridge now allows 1 GiB, and a new test
with a snapshot over 2 MiB fails with the old code. With the fix the clone
gave two complete accounts, 31 December outside the harm monitor and 29
January inside; both origins scored for ranking_ic:21, with 148 stocks each
and no fallback close; and one month for each registered test (ranking_ic:21
waiting for 120, net_economic_value:21 monitoring until its first look after
12). In the clone `npm test` passed; the Python suite failed only in two
tests that check how issuer histories are named, because the rehearsal's
copies are not named by their hash. The markets after the cut repeat recent
real returns, so these values say nothing about the engine.

The same day this became `scripts/post_capture_rehearsal.py --work DIR
--through DAY`, and the copies are gone: it leaves what each collector would
leave. `distributions.py` names each iShares history by the hash of the issuer
page, which changes every day, so it writes a new one, and the 12 funds it
reads pay on the first session of each month, three sessions later; the new
history adds those distributions at the last amount. The receipt collectors
(issuer pages, State Street, SEC) write a receipt for the history they hold.
Before, no record had a distribution inside its window. Run with the code of b759d620
through 2 April 2027, all 52 checks passed in 82 minutes, both suites
included: 62 sessions without a workflow error, the captures of 29 January,
26 February and 31 March admitted with their stock signals sealed, and the
record sets of 31 December and 29 January written, each listing the two
distributions of its window for LQD and IGSB, and for IGSB, SHV and TIP. In
both accounts one ex-date falls on s1, which the account does not collect,
and the other on s20, paid after s21, which it counts as pending. Both
accounts are complete, 31 December outside the harm monitor and 29 January
inside; both origins are scored for ranking_ic:21, only 29 January counting;
and the analysis counts one month for each test. Repeat it before 1 March
2027, the first decision day, whenever this chain changes.

None of this has been observed in CI yet. The first test is the 31-dec-2026
close, with v3 stamp deadline 2027-01-01T13:30Z. A month can still be lost if
GitHub does not start any run between 16:30 and 23:00 New York on the cut day,
or if the refresh itself fails.
