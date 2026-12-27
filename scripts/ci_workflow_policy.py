"""Guard mandatory checks and explicit manual research workflows using stdlib."""
import argparse
import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FAST = ROOT / ".github/workflows/check.yml"
FULL = ROOT / ".github/workflows/research-full.yml"
PAGES = ROOT / ".github/workflows/pages.yml"
GATE = ROOT / "scripts/pages_release_gate.py"
REQUIRED_FAST = (
    "npm run check", "npm test",
    "python -m unittest discover -s tests -p 'test_*.py'",
    "scripts/first_cut_source_audit.py --verify",
    "scripts/prospective_study_registry.py --verify",
    "scripts/overfit_policy_guard.py --verify",
    "scripts/ci_workflow_policy.py --verify",
)
REQUIRED_FULL = (
    "scripts/confirmatory_bootstrap_diagnostic.py --verify",
    "scripts/confirmatory_familywise_bootstrap.py --verify",
    "scripts/confirmatory_partial_null_bootstrap.py --verify",
    "scripts/confirmatory_calibration_gate.py --verify",
    "scripts/confirmatory_power_feasibility.py --verify",
    "scripts/confirmatory_economic_materiality.py --verify",
    "scripts/confirmatory_hac_stress.py --verify",
    "scripts/confirmatory_fixed_b_stress.py --verify",
    "scripts/confirmatory_calendar_floor.py --verify",
    "scripts/historical_spy_membership_audit.py",
    "scripts/historical_sec_numeric_concordance.py --help",
    "scripts/archived_ewma_independent_replay.py",
    "scripts/benchmark_expanding_mean.mjs",
    "name: confirmatory-calibration-gate",
    "name: historical-sec-fsd-source-request",
    "name: historical-sec-original-source-request",
)
HEAVY_FORBIDDEN_FAST = (
    "confirmatory_bootstrap_diagnostic.py",
    "confirmatory_familywise_bootstrap.py",
    "confirmatory_partial_null_bootstrap.py",
    "confirmatory_hac_stress.py",
    "confirmatory_fixed_b_stress.py",
    "historical_spy_membership_audit.py",
    "actions/upload-artifact@",
)
SOURCE_PATH_FILTERS = (
    "'dist/**'", "'scripts/**'", "'tests/**'", "'data/**'",
    "'docs/*.json'", "'docs/**/*.json'", "'docs/*.md'",
    "'.github/workflows/**'", "'requirements-research.txt'",
    "'package.json'", "'AGENTS.md'",
)
DEPLOY_PATHS = (
    "dist", "package.json", "scripts/stamp-release.mjs",
    ".github/workflows/pages.yml",
)
FAST_DEPLOY = (
    "    outputs:\n      deploy: ${{ steps.release.outputs.deploy }}\n",
    "        id: release\n        if: github.ref == 'refs/heads/main'\n"
    "        run: python scripts/pages_release_gate.py",
    "  deploy:\n    needs: checks\n"
    "    if: needs.checks.outputs.deploy == 'true'\n",
    "    uses: ./.github/workflows/pages.yml\n    with:\n"
    "      ref: ${{ github.sha }}\n      skip_python_revalidation: true\n",
)


def require(condition, explanation):
    if not condition:
        raise ValueError(explanation)


def events(workflow):
    require(workflow.startswith("name: ") and "\non:\n" in workflow,
            "Missing workflow name or triggers")
    suffix = workflow.split("\non:\n", 1)[1]
    require("\npermissions:\n" in suffix, "Missing permissions stanza")
    return suffix.split("\npermissions:\n", 1)[0]


def validate(fast, full, pages):
    f, r, p = (events(workflow) for workflow in (fast, full, pages))
    require("  push:\n    branches: [main]\n    paths:\n" in f and
            "  workflow_dispatch:" in f and
            all(name in f for name in SOURCE_PATH_FILTERS) and
            "  pull_request:" not in f and "  schedule:" not in f,
            "Fast CI source triggers were weakened")
    require("  workflow_dispatch:" in r and
            all("  " + event + ":" not in r for event in
                ("push", "pull_request", "schedule", "workflow_call")),
            "Full statistical audit must be manual")
    require("  push:" not in p and "  schedule:" not in p and
            "  workflow_dispatch:" in p and "  workflow_call:" in p,
            "Pages must publish pushes only through the validated fast CI")
    require(all(piece in fast for piece in FAST_DEPLOY) and
            fast.index("  checks:\n") < fast.index("  deploy:\n"),
            "Pages deployment must follow the full fast suite on the same commit")
    require(all(command in fast for command in REQUIRED_FAST),
            "Fast CI lost mandatory unit tests or causal guards")
    require(not any(command in fast for command in HEAVY_FORBIDDEN_FAST),
            "Fast CI contains an expensive full-research diagnostic")
    require(all(command in full for command in REQUIRED_FULL) and
            "fetch-depth: 0" in full and
            "git fetch --no-tags --depth=1 origin" in full,
            "Manual full audit lost evidence generation or source lineage")
    require("actions/deploy-pages@v4" in pages and
            "Verify public site serves this exact build" in pages,
            "Pages build attestation was removed")
    return {
        "fast_ci_scoped": True, "full_audit_manual_only": True,
        "full_evidence_preserved": True, "pages_scoped": True,
        "pages_after_fast_ci": True,
    }


def validate_release_gate(gate):
    """The publication gate must compare every file that reaches the site."""
    assigned = [node.value for node in ast.parse(gate).body
                if isinstance(node, ast.Assign)
                and any(getattr(t, "id", None) == "DEPLOY_PATHS" for t in node.targets)]
    require(len(assigned) == 1 and ast.literal_eval(assigned[0]) == DEPLOY_PATHS,
            "Pages release gate no longer compares every published path")
    require('"diff", "--name-only", served, head, "--", *DEPLOY_PATHS' in gate and
            'return True, "public build commit unknown"' in gate,
            "Pages release gate must fail towards publishing")
    return {"pages_release_gate_complete": True}


POOL = ROOT / ".github/workflows/pool-opportunity.yml"
SIGNAL = ROOT / ".github/workflows/signal-validation.yml"
PUBLISHER = ROOT / ".github/workflows/publish-data.yml"


def validate_refresh_dependents(pool, signal):
    """Check daily evidence capture and weekly exploratory research scheduling."""
    pool_on, signal_on = events(pool), events(signal)
    require(
        "  workflow_dispatch:" in pool_on
        and "  schedule:" in pool_on
        and "- cron: '37 2 * * 0'" in pool_on
        and "  push:\n    branches: [main]\n    paths:\n" in pool_on
        and "  workflow_run:" not in pool_on,
        "Exploratory pool audit must be weekly rather than after each refresh",
    )
    require(
        all(command in pool for command in (
            "node scripts/pool_opportunity_audit.mjs",
            "node scripts/antithetic_selection_research.mjs",
            "node scripts/antithetic_matrix_research.mjs --quick",
            "node scripts/economic_sensitivity_research.mjs --quick",
            "name: finite-pool-opportunity",
        )),
        "Exploratory pool workflow lost preserved research and artifacts",
    )
    require(
        "  workflow_run:\n    workflows: [Refresh market data]\n    types: [completed]\n"
        in signal_on
        and "  workflow_dispatch:" in signal_on
        and "  push:\n    branches: [main]\n    paths:\n" in signal_on,
        "Prospective evidence must follow each completed refresh",
    )
    require(
        ("DATA_REFRESH_RESULT: " + "$" +
         "{{ github.event_name == 'workflow_run' &&"
         " github.event.workflow_run.conclusion || 'not-requested' }}") in signal
        and 'python scripts/validation_watch.py --upstream-status "$DATA_REFRESH_RESULT"'
        in signal
        and "node scripts/signal_ledger.mjs" in signal,
        "Prospective ledger lost failed refresh recording",
    )
    require(
        all(value in signal for value in ("id: persist", "id: verify", "steps.persist.outputs.changed",
                                          "steps.verify.outputs.changed"))
        and "\n  deploy:" not in signal,
        "Signal evidence must be committed and left to the single data publisher",
    )
    return {
        "weekly_exploratory_audit": True,
        "daily_prospective_ledger": True,
        "failed_refresh_evidence": True,
        "single_data_publisher": True,
    }



def validate_page_reuse(pages, signal_or_publisher):
    """Pages runs the full suite except after a push whose checks passed; data updates never skip it."""
    require(
        "skip_python_revalidation:" in pages
        and "type: boolean" in pages
        and "default: false" in pages
        and pages.count("if: " + "$" + "{{ !inputs.skip_python_revalidation }}") == 3
        and "npm run check" in pages
        and "npm test" in pages
        and "python -m unittest discover -s tests -p 'test_*.py'" in pages,
        "Pages must run full Python except on explicitly verified upstream reuse",
    )
    require(
        "uses: ./.github/workflows/pages.yml" in signal_or_publisher
        and "python3 scripts/pages_release_gate.py" in signal_or_publisher
        and "if: needs.gate.outputs.deploy == 'true'" in signal_or_publisher
        and "skip_python_revalidation" not in signal_or_publisher
        and "workflows: [Simulated fund review, Stock signal validation (prospective), Refresh historical archive]"
        in signal_or_publisher,
        "Data updates must publish once, through the release gate and the full Python suite",
    )
    return {"safe_pages_test_reuse": True}



# Guard repository-wide runner costs and expected automatic scheduling. This
# is a static policy; GitHub billing and completed-run costs are not inferred.
WORKFLOW_DIR = ROOT / ".github/workflows"
STANDARD_RUNNERS = frozenset(("ubuntu-latest", "ubuntu-24.04"))
EXPECTED_SCHEDULES = {
    "refresh-data.yml": ("30 23 26-31 * *",),
    "history-archive.yml": ("17 13 * * 6",),
    "pool-opportunity.yml": ("37 2 * * 0",),
    "close-watchdog.yml": ("47 */3 * * *",),
}


def validate_actions_budget(workflows):
    """Reject nonstandard runners, excessive timeouts and new automatic cron."""
    require(bool(workflows), "No workflows supplied for the budget audit")
    scheduled = {}
    for filename, source in sorted(workflows.items()):
        triggers = events(source)
        runners = re.findall(r"(?m)^[ \t]+runs-on:[ \t]*([^\r\n]*)$", source)
        require(
            runners and all(value.strip() in STANDARD_RUNNERS for value in runners),
            f"Nonstandard or unreviewed runner in {filename}",
        )
        timeouts = re.findall(r"(?m)^[ \t]+timeout-minutes:[ \t]*([^\r\n]*)$", source)
        require(
            timeouts and all(value.strip().isdigit() and 0 < int(value.strip()) <= 60
                             for value in timeouts),
            f"Missing or excessive timeout in {filename}",
        )
        crons = tuple(re.findall(r"(?m)^    - cron: '([^']+)'$", triggers))
        if "  schedule:\n" in triggers or crons:
            scheduled[filename] = crons
    require(
        scheduled == EXPECTED_SCHEDULES,
        "Scheduled workflow inventory or cadence changed without review",
    )
    return {
        "standard_runners_only": True,
        "bounded_workflow_timeouts": True,
        "scheduled_cadence_reviewed": True,
    }



REFRESH = ROOT / ".github/workflows/refresh-data.yml"


def validate_prospective_refresh_persistence(refresh):
    """A failed first capture must be committed before the refresh fails."""
    steps = (
        "      - name: Seal one prospective proposal per original market close\n"
        "        id: prospective_seal\n"
        "        continue-on-error: true\n",
        "      - name: Commit the updated snapshot\n",
        "      - name: Fail refresh after preserving an unsuccessful prospective seal\n"
        "        if: steps.prospective_seal.outcome == 'failure'\n",
    )
    require(all(step in refresh for step in steps) and
            refresh.index(steps[0]) < refresh.index(steps[1]) < refresh.index(steps[2])
            and "git add data/confirmatory/full-engine-v2" in refresh
            and 'exit 1' in refresh.split(steps[2], 1)[1].split("\n  deploy:", 1)[0],
            "Prospective seal failures must persist before the refresh reports failure")
    return {"failed_prospective_capture_preserved": True}


REFRESH_CHECKOUT = ("      - uses: actions/checkout@v4\n"
                    "        with:\n"
                    "          ref: main\n")
REFRESH_GUARD = (
    "            git rebase -X theirs origin/main\n"
    '            replaced="$(git diff --no-renames --name-only --diff-filter=MDT origin/main HEAD -- $records)"\n'
    '            if [ -n "$replaced" ]; then\n'
    '              echo "::error::Refusing to replace records already on main: $(echo $replaced | cut -c1-600)" >&2\n'
    "              exit 1\n"
    "            fi\n"
    "            if git push origin HEAD:main; then\n")


def validate_refresh_write_once(refresh):
    """A refresh never replaces a record that another run already published.

    A run queued behind another one starts from its own event's commit unless it
    checks out main, and the snapshot rebase keeps this job's side ('theirs'). The
    commit step must refuse to push a modified or deleted file under every data
    folder it adds; data/research is left out because only a private repository
    commits it."""
    job = refresh.split("\njobs:\n", 1)[-1]
    retired = "      - name: Remove the retired review branch\n"
    require(refresh.count("actions/checkout@") == 1 and REFRESH_CHECKOUT in job and retired in job
            and job.index(REFRESH_CHECKOUT) < job.index(retired),
            "The refresh must start from the current main")
    step = "      - name: Commit the updated snapshot\n"
    body = refresh.split(step, 1)[1].split("\n      - ", 1)[0] if step in refresh else ""
    listed = re.findall(r"^          records='([^']+)'$", body, re.M)
    added = {path for line in body.splitlines() if "git add" in line
             for path in re.findall(r"(?<![\w/-])data/[\w./-]+", line)} - {"data/research"}
    require(body.count(REFRESH_GUARD) == 1 and len(listed) == 1
            and body.index("records='") < body.index(REFRESH_GUARD)
            and added and added <= set(listed[0].split()),
            "The refresh must refuse to replace a record already on main")
    return {"refresh_records_written_once": True}


STAMPER = ROOT / ".github/workflows/timestamp-evidence.yml"
# In this order, each exactly once: a failed admission audit must not discard
# tokens that cannot be signed again for the same time.
STAMPER_STEPS = (
    "      - name: Stamp new or changed evidence with independent authorities\n"
    "        run: python scripts/timestamp_evidence.py\n",
    "      - name: Audit v3 admission of monthly captures\n"
    "        id: admission\n"
    "        continue-on-error: true\n"
    "        run: |\n"
    "          python scripts/v3_admission.py > \"$RUNNER_TEMP/v3-admission.json\"\n"
    "          mv \"$RUNNER_TEMP/v3-admission.json\" data/timestamps/v3-admission.json\n",
    "      - name: Commit the tokens\n"
    "        run: |\n"
    "          git add data/timestamps\n",
    "      - name: Fail after committing the tokens when the admission audit failed\n"
    "        if: steps.admission.outcome == 'failure'\n"
    "        run: |\n",
)


def validate_timestamp_persistence(stamper):
    """Signed tokens are committed before an admission-audit failure fails the run."""
    positions = [stamper.find(step) for step in STAMPER_STEPS]
    last = stamper[positions[-1]:] if positions[-1] >= 0 else ""
    require(all(p >= 0 and stamper.count(step) == 1 for p, step in zip(positions, STAMPER_STEPS))
            and positions == sorted(positions)
            and stamper.count("scripts/v3_admission.py") == 1
            and "exit 1" in last and "\n      - " not in last,
            "Timestamp tokens must be committed before an admission-audit failure fails the run")
    return {"timestamp_tokens_committed_before_audit_failure": True}


# The v3 cohort opens with a dated commit recording the first admitted capture.
# The stamp run that first admits one writes it, after its own tokens are
# committed and before the step that fails a run whose audit failed; it adds
# the record alone and a failure here must fail the run.
ACTIVATION_STEP = (
    "      - name: Record the v3 activation when a capture is first admitted\n"
    "        if: steps.admission.outcome == 'success'\n"
    "        run: |\n"
    "          python scripts/v3_activation.py record --once-admitted\n"
)
ACTIVATION_ADD = "          git add data/confirmatory/v3-activation.json\n"


def validate_activation_record(stamper):
    """The first stamp run that admits a capture records the activation, alone and loudly."""
    commit, fail = stamper.find(STAMPER_STEPS[2]), stamper.find(STAMPER_STEPS[3])
    start = stamper.find(ACTIVATION_STEP)
    block = stamper[start:fail] if 0 <= start < fail else ""
    tail = block.rstrip("\n").rsplit("\n", 1)[-1].strip()
    require(stamper.count(ACTIVATION_STEP) == 1 and 0 <= commit < start < fail
            and stamper.count("scripts/v3_activation.py") == 1
            and "\n      - " not in block[len("      - "):]
            and "continue-on-error" not in block
            and re.findall(r"git add .*", block) == [ACTIVATION_ADD.strip()]
            and "git push origin HEAD:main" in block and tail == "exit 1",
            "The stamp run that first admits a capture must record the v3 activation alone, "
            "after committing its tokens and without hiding a failure")
    return {"v3_activation_recorded_by_the_admitting_stamp_run": True}


AUDIT_ONLY_COLLECTORS = (
    ("scripts/ssga_distributions.py",
     "      - name: Record State Street distribution histories for v3 cash flows (audit only)\n"
     "        continue-on-error: true\n"
     "        timeout-minutes: 3\n"
     "        run: python scripts/ssga_distributions.py\n"),
    ("scripts/sec_dividend_declarations.py",
     "      - name: Record SEC dividend declarations of held stocks for v3 cash flows (audit only)\n"
     "        continue-on-error: true\n"
     "        timeout-minutes: 6\n"
     "        env:\n"
     "          SEC_USER_AGENT: ${{ secrets.SEC_USER_AGENT || vars.SEC_USER_AGENT }}\n"
     "        run: python scripts/sec_dividend_declarations.py collect\n"),
    ("scripts/issuer_page_distributions.py",
     "      - name: Record iShares, Vanguard and KraneShares distribution histories for v3 cash flows (audit only)\n"
     "        continue-on-error: true\n"
     "        timeout-minutes: 5\n"
     "        run: python scripts/issuer_page_distributions.py\n"),
)


def validate_audit_only_distributions(refresh):
    """The audit-only distribution collectors run after every seal, in order,
    and cannot fail the refresh or delay its commit by more than 14 minutes."""
    seals = ("        run: node scripts/seal_forecast.mjs --skip-ineligible\n",
             "        run: node scripts/simulator_validation.mjs --skip-ineligible\n")
    commit = "      - name: Commit the updated snapshot\n"
    require(all(seal in refresh for seal in seals) and commit in refresh,
            "Refresh lost its seals or its snapshot commit")
    previous = max(refresh.index(seal) for seal in seals)
    for script, step in AUDIT_ONLY_COLLECTORS:
        require(refresh.count(script) == 2 and step in refresh
                and previous < refresh.index(step) < refresh.index(commit),
                "Audit-only distribution collector must follow every seal and never fail the refresh")
        previous = refresh.index(step)
    return {"audit_only_distributions_after_seals": True}


EDGAR_RESEARCH = ("sec-dividend-probe.yml", "sec-periodic-probe.yml")
EDGAR_QUEUE = "concurrency:\n  group: sec-edgar-research\n  cancel-in-progress: false\n"


def validate_edgar_research_queue(workflows):
    """EDGAR research probes queue one behind the other and never run on a
    schedule: two at once, next to the refresh, would exceed EDGAR's 10
    requests per second for one declared contact."""
    for name in EDGAR_RESEARCH:
        source = workflows.get(name, "")
        triggers = events(source)
        require(EDGAR_QUEUE in source and source.count("concurrency:") == 1,
                f"{name} must wait in the EDGAR research queue without cancelling")
        require("schedule:" not in triggers and "workflow_dispatch:" in triggers,
                f"{name} must stay manual or push-triggered")
        parallel = re.findall(r"(?m)^[ \t]+max-parallel:[ \t]*([^\r\n]*)$", source)
        require(source.count("strategy:") == len(parallel) and all(v.strip() == "1" for v in parallel),
                f"{name} must run its parts one at a time")
    return {"edgar_research_queued": True}


WATCHDOG = ROOT / ".github/workflows/close-watchdog.yml"
# Each watchdog step that dispatches: its exact condition, the checks that
# must precede its first dispatch, and the workflows it dispatches, in order.
WATCHDOG_STEPS = {
    "Dispatch the market refresh unless one is queued or running": (
        "if: steps.decide.outputs.dispatch == 'true'",
        ("actions/workflows/refresh-data.yml/runs?", "select(.status != \"completed\")",
         "if [ \"$active\" -gt 0 ]; then"),
        ("refresh-data.yml",)),
    "Start the fund review and the signal ledger after that refresh": (
        "if: steps.refresh.outputs.since != ''",
        ("python3 scripts/close_watchdog.py --wait-for refresh-data.yml",
         "if [ \"$conclusion\" != 'success' ]; then"),
        ("fund-review.yml", "signal-validation.yml")),
    "Stamp and publish after the review and the signal ledger": (
        "if: steps.successors.outputs.since != ''",
        ("for workflow in fund-review.yml signal-validation.yml; do",
         "python3 scripts/close_watchdog.py --wait-for \"$workflow\""),
        ("timestamp-evidence.yml", "publish-data.yml")),
    "Dispatch the evidence timestamps unless a run is queued or running": (
        "if: steps.decide.outputs.stamp == 'true'",
        ("actions/workflows/timestamp-evidence.yml/runs?", "select(.status != \"completed\")",
         "if [ \"$active\" -gt 0 ]; then"),
        ("timestamp-evidence.yml",)),
    "Keep watching the month-end close until it is captured and stamped": (
        "if: ${{ !cancelled() && steps.decide.outputs.hold == 'true' }}",
        ("python3 scripts/close_watchdog.py --sleep-until \"$SLEEP_UNTIL\"",
         "actions/workflows/close-watchdog.yml/runs?",
         "select(.status != \\\"completed\\\" and .id != ${GITHUB_RUN_ID})",
         "if [ \"$queued\" -gt 0 ]; then"),
        ("close-watchdog.yml",)),
}


def watchdog_steps(watchdog):
    """Step blocks of the watchdog job keyed by name."""
    blocks = {}
    for block in watchdog.split("\n      - ")[1:]:
        first = block.split("\n", 1)[0]
        if first.startswith("name: "):
            blocks[first[len("name: "):]] = block
    return blocks


def validate_close_watchdog(watchdog):
    """The watchdog may only dispatch the refresh, the successors that a
    token-dispatched refresh does not start, the timestamps and itself, each
    after its own check; it writes nothing."""
    triggers = events(watchdog)
    require(
        "  schedule:\n" in triggers and "  workflow_dispatch:" in triggers
        and all("  " + event + ":" not in triggers
                for event in ("push", "pull_request", "workflow_run", "workflow_call")),
        "Close watchdog must run only on its schedule or by hand",
    )
    steps = watchdog_steps(watchdog)
    message = ("Close watchdog may only dispatch the refresh, its successors, the timestamps "
               "and itself, each after its check, without writing evidence")
    require(
        "contents: write" not in watchdog and "git push" not in watchdog
        and "git commit" not in watchdog
        and "      actions: write\n" in watchdog
        and "    timeout-minutes: 55\n" in watchdog
        and "python3 scripts/close_watchdog.py --github-output" in watchdog
        and watchdog.count("--method POST") == sum(len(rule[2]) for rule in WATCHDOG_STEPS.values())
        and watchdog.count("/dispatches") == watchdog.count("--method POST"),
        message,
    )
    for name, (condition, gates, targets) in WATCHDOG_STEPS.items():
        block = steps.get(name, "")
        conditions = [line.strip() for line in block.split("\n") if line.startswith("        if:")]
        posts = [line.strip() for line in block.split("\n") if "--method POST" in line]
        expected = ['gh api --method POST "repos/${GITHUB_REPOSITORY}/actions/workflows/'
                    + target + '/dispatches" -f ref=main' for target in targets]
        head = block.split("--method POST", 1)[0]
        require(conditions == [condition] and posts == expected
                and all(gate in head for gate in gates), message)
    report = watchdog.split("      - name: Report a failed refresh that this watchdog dispatched\n", 1)
    require(
        len(report) == 2 and "        if:" not in report[1].split("\n      - name:", 1)[0]
        and "refresh-data.yml/runs?status=completed&per_page=1" in report[1]
        and "[ \"$actor\" = 'github-actions[bot]' ]" in report[1]
        and "failure|timed_out|startup_failure)" in report[1]
        and "exit 1 ;;" in report[1],
        "Close watchdog must fail visibly after a failed refresh it dispatched",
    )
    return {"close_watchdog_dispatch_only": True, "dispatched_refresh_failures_reported": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    options = parser.parse_args()
    result = validate(FAST.read_text(encoding="utf-8"),
                      FULL.read_text(encoding="utf-8"),
                      PAGES.read_text(encoding="utf-8"))
    result.update(validate_release_gate(GATE.read_text(encoding="utf-8")))
    result.update(validate_refresh_dependents(
        POOL.read_text(encoding="utf-8"),
        SIGNAL.read_text(encoding="utf-8")))
    result.update(validate_page_reuse(
        PAGES.read_text(encoding="utf-8"),
        PUBLISHER.read_text(encoding="utf-8")))
    for name in ("refresh-data.yml", "fund-review.yml", "signal-validation.yml", "history-archive.yml"):
        require("uses: ./.github/workflows/pages.yml" not in (WORKFLOW_DIR / name).read_text(encoding="utf-8"),
                f"{name} must leave Pages to the single data publisher")
    result.update(validate_prospective_refresh_persistence(
        REFRESH.read_text(encoding="utf-8")))
    result.update(validate_refresh_write_once(
        REFRESH.read_text(encoding="utf-8")))
    result.update(validate_audit_only_distributions(
        REFRESH.read_text(encoding="utf-8")))
    result.update(validate_timestamp_persistence(STAMPER.read_text(encoding="utf-8")))
    result.update(validate_activation_record(STAMPER.read_text(encoding="utf-8")))
    result.update(validate_close_watchdog(WATCHDOG.read_text(encoding="utf-8")))
    result.update(validate_edgar_research_queue({
        name: (WORKFLOW_DIR / name).read_text(encoding="utf-8") for name in EDGAR_RESEARCH}))
    result.update(validate_actions_budget({
        path.name: path.read_text(encoding="utf-8")
        for path in sorted(WORKFLOW_DIR.glob("*.yml"))
    }))
    if options.verify:
        require(all(result.values()), "Selective Actions policy failed")
    print(result)


if __name__ == "__main__":
    main()
