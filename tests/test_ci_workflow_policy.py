"""Check that expensive workflows cannot silently return to every push."""
import unittest
from scripts.ci_workflow_policy import (
    EDGAR_RESEARCH, FAST, FULL, GATE, PAGES, REFRESH, STAMPER, STAMPER_STEPS, WATCHDOG, WORKFLOW_DIR, validate,
    validate_actions_budget, validate_audit_only_distributions, validate_refresh_write_once,
    validate_close_watchdog, validate_edgar_research_queue, validate_release_gate,
    validate_timestamp_persistence, validate_activation_record, ACTIVATION_STEP, ACTIVATION_ADD,
)


class SelectiveCiPolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fast = FAST.read_text(encoding="utf-8")
        cls.full = FULL.read_text(encoding="utf-8")
        cls.pages = PAGES.read_text(encoding="utf-8")

    def test_repository_workflow_contract(self):
        self.assertTrue(all(validate(
            self.fast, self.full, self.pages).values()))

    def test_full_audit_must_be_manual(self):
        with self.assertRaisesRegex(ValueError, "manual"):
            validate(self.fast, self.full.replace(
                "  workflow_dispatch:\n",
                "  push:\n    branches: [main]\n  workflow_dispatch:\n", 1),
                self.pages)

    def test_monte_carlo_not_enabled_in_fast_ci(self):
        with self.assertRaisesRegex(ValueError, "expensive"):
            validate(self.fast + "\n      - run: python scripts/confirmatory_hac_stress.py",
                     self.full, self.pages)

    def test_causal_gate_kept_on_fast_runs(self):
        with self.assertRaisesRegex(ValueError, "mandatory"):
            validate(self.fast.replace(
                "scripts/overfit_policy_guard.py --verify",
                "scripts/overfit_policy_guard.py --skip"),
                self.full, self.pages)

    def test_full_familywise_calibration_not_dropped(self):
        with self.assertRaisesRegex(ValueError, "lost"):
            validate(self.fast, self.full.replace(
                "scripts/confirmatory_calibration_gate.py --verify",
                "scripts/confirmatory_calibration_gate.py --skip"),
                self.pages)

    def test_pages_push_only_through_validated_fast_ci(self):
        with self.assertRaisesRegex(ValueError, "Pages"):
            validate(self.fast, self.full, self.pages.replace(
                "  workflow_dispatch:\n",
                "  push:\n    branches: [main]\n  workflow_dispatch:\n", 1))
        with self.assertRaisesRegex(ValueError, "Pages"):
            validate(self.fast, self.full,
                     self.pages.replace("  workflow_call:\n",
                                        "  renamed_call:\n", 1))
        for old, new in (
                ("    needs: checks\n", "    needs: []\n"),
                ("if: needs.checks.outputs.deploy == 'true'", "if: always()"),
                ("        id: release\n", "        id: renamed\n"),
                ("scripts/pages_release_gate.py", "scripts/other_gate.py")):
            with self.subTest(old=old):
                self.assertIn(old, self.fast)
                with self.assertRaisesRegex(ValueError, "same commit"):
                    validate(self.fast.replace(old, new, 1), self.full, self.pages)

    def test_release_gate_compares_every_published_path(self):
        gate = GATE.read_text(encoding="utf-8")
        self.assertTrue(all(validate_release_gate(gate).values()))
        with self.assertRaisesRegex(ValueError, "published path"):
            validate_release_gate(gate.replace('"package.json", ', "", 1))
        with self.assertRaisesRegex(ValueError, "publishing"):
            validate_release_gate(gate.replace(
                'return True, "public build commit unknown"',
                'return False, "public build commit unknown"', 1))

    def test_standard_runner_and_schedule_inventory(self):
        workflows = {
            path.name: path.read_text(encoding="utf-8")
            for path in WORKFLOW_DIR.glob("*.yml")
        }
        self.assertTrue(all(validate_actions_budget(workflows).values()))

    def test_unreviewed_paid_runner_is_rejected(self):
        workflows = {
            path.name: path.read_text(encoding="utf-8")
            for path in WORKFLOW_DIR.glob("*.yml")
        }
        target = "pool-opportunity.yml"
        self.assertIn("runs-on: ubuntu-latest", workflows[target])
        workflows[target] = workflows[target].replace(
            "runs-on: ubuntu-latest", "runs-on: ubuntu-16-cores", 1)
        with self.assertRaisesRegex(ValueError, "Nonstandard"):
            validate_actions_budget(workflows)

    def test_excessive_job_timeout_is_rejected(self):
        workflows = {
            path.name: path.read_text(encoding="utf-8")
            for path in WORKFLOW_DIR.glob("*.yml")
        }
        target = "pool-opportunity.yml"
        self.assertIn("timeout-minutes: 15", workflows[target])
        workflows[target] = workflows[target].replace(
            "timeout-minutes: 15", "timeout-minutes: 240", 1)
        with self.assertRaisesRegex(ValueError, "timeout"):
            validate_actions_budget(workflows)

    def test_unreviewed_automatic_schedule_is_rejected(self):
        workflows = {
            path.name: path.read_text(encoding="utf-8")
            for path in WORKFLOW_DIR.glob("*.yml")
        }
        target = "portfolio-robustness.yml"
        self.assertIn("  workflow_dispatch:\n", workflows[target])
        workflows[target] = workflows[target].replace(
            "  workflow_dispatch:\n",
            "  workflow_dispatch:\n  schedule:\n    - cron: '0 * * * *'\n", 1)
        with self.assertRaisesRegex(ValueError, "Scheduled"):
            validate_actions_budget(workflows)
        workflows = {
            path.name: path.read_text(encoding="utf-8")
            for path in WORKFLOW_DIR.glob("*.yml")
        }
        target = "pool-opportunity.yml"
        self.assertIn("- cron: '37 2 * * 0'", workflows[target])
        workflows[target] = workflows[target].replace(
            "- cron: '37 2 * * 0'", "- cron: '37 2 * * *'", 1)
        with self.assertRaisesRegex(ValueError, "Scheduled"):
            validate_actions_budget(workflows)

    def test_multiline_runner_or_timeout_cannot_hide_below_valid_job(self):
        workflows = {
            path.name: path.read_text(encoding="utf-8")
            for path in WORKFLOW_DIR.glob("*.yml")
        }
        target = "pool-opportunity.yml"
        extra = workflows[target] + (
            "\n  unreviewed:\n    runs-on:\n      group: premium\n"
            "    timeout-minutes: 10\n"
        )
        with self.assertRaisesRegex(ValueError, "Nonstandard"):
            validate_actions_budget({**workflows, target: extra})
        extra = workflows[target] + (
            "\n  unreviewed:\n    runs-on: ubuntu-latest\n"
            "    timeout-minutes: \n"
        )
        with self.assertRaisesRegex(ValueError, "timeout"):
            validate_actions_budget({**workflows, target: extra})

    def test_close_watchdog_only_dispatches_the_refresh_its_successors_and_itself(self):
        watchdog = WATCHDOG.read_text(encoding="utf-8")
        self.assertTrue(all(validate_close_watchdog(watchdog).values()))
        hold = "if: ${{ !cancelled() && steps.decide.outputs.hold == 'true' }}"
        for old, new in (
                ("      actions: write\n", "      actions: write\n      contents: write\n"),
                ("  workflow_dispatch:\n", "  workflow_dispatch:\n  push:\n    branches: [main]\n"),
                ("    timeout-minutes: 55\n", "    timeout-minutes: 60\n"),
                ("if: steps.decide.outputs.dispatch == 'true'", "if: always()"),
                ("refresh-data.yml/dispatches", "research-full.yml/dispatches"),
                ("fund-review.yml/dispatches", "research-full.yml/dispatches"),
                ("signal-validation.yml/dispatches", "research-full.yml/dispatches"),
                ("publish-data.yml/dispatches", "pages.yml/dispatches"),
                ("close-watchdog.yml/dispatches", "refresh-data.yml/dispatches"),
                ("timestamp-evidence.yml/dispatches", "research-full.yml/dispatches"),
                ("if: steps.decide.outputs.stamp == 'true'", "if: always()"),
                ("if: steps.refresh.outputs.since != ''", "if: always()"),
                ("if: steps.successors.outputs.since != ''", "if: always()"),
                (hold, "if: always()"),
                (hold, "if: steps.decide.outputs.hold == 'true'"),
                ("timestamp-evidence.yml/runs?", "refresh-data.yml/runs?"),
                ("close-watchdog.yml/runs?", "refresh-data.yml/runs?"),
                ("          if [ \"$conclusion\" != 'success' ]; then\n",
                 "          if [ \"$conclusion\" = 'never' ]; then\n"),
                ("--wait-for refresh-data.yml", "--wait-for fund-review.yml"),
                ("for workflow in fund-review.yml signal-validation.yml; do",
                 "for workflow in fund-review.yml; do"),
                ("python3 scripts/close_watchdog.py --sleep-until \"$SLEEP_UNTIL\"\n", ""),
                (" and .id != ${GITHUB_RUN_ID}", ""),
                ("          exit 0\n", "          exit 0\n        run: git push origin HEAD:main\n"),
                ("select(.status != \"completed\")", "select(.status == \"queued\")"),
                ("      - name: Report a failed refresh that this watchdog dispatched\n",
                 "      - name: Report a failed refresh that this watchdog dispatched\n"
                 "        if: steps.decide.outputs.dispatch == 'true'\n"),
                ("[ \"$actor\" = 'github-actions[bot]' ]", "[ \"$actor\" = 'nobody' ]"),
                ("failure|timed_out|startup_failure)", "timed_out)"),
                ("                exit 1 ;;", "                exit 0 ;;")):
            with self.subTest(old=old, new=new):
                self.assertIn(old, watchdog)
                with self.assertRaisesRegex(ValueError, "watchdog"):
                    validate_close_watchdog(watchdog.replace(old, new, 1))
        # A dispatch moved ahead of its check, or one more dispatch anywhere.
        refresh = ('          echo "since=$(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$GITHUB_OUTPUT"\n'
                   '          gh api --method POST "repos/${GITHUB_REPOSITORY}/actions/workflows/'
                   'refresh-data.yml/dispatches" -f ref=main\n')
        self.assertIn(refresh, watchdog)
        moved = watchdog.replace(refresh, "", 1).replace(
            "          active=\"$(gh api \"repos/${GITHUB_REPOSITORY}/actions/workflows/refresh-data.yml/runs?",
            refresh + "          active=\"$(gh api \"repos/${GITHUB_REPOSITORY}/actions/workflows/refresh-data.yml/runs?", 1)
        extra = watchdog.replace(
            '          echo "Dispatched the next watchdog run."\n',
            '          echo "Dispatched the next watchdog run."\n'
            '          gh api --method POST "repos/${GITHUB_REPOSITORY}/actions/workflows/'
            'refresh-data.yml/dispatches" -f ref=main\n', 1)
        for changed in (moved, extra):
            self.assertNotEqual(changed, watchdog)
            with self.assertRaisesRegex(ValueError, "watchdog"):
                validate_close_watchdog(changed)

    def test_close_watchdog_schedule_is_reviewed(self):
        workflows = {
            path.name: path.read_text(encoding="utf-8")
            for path in WORKFLOW_DIR.glob("*.yml")
        }
        target = "close-watchdog.yml"
        self.assertIn("- cron: '47 */3 * * *'", workflows[target])
        for changed in ("- cron: '47 */3 26-31 * *'", "- cron: '47 */1 * * *'"):
            with self.subTest(changed=changed):
                edited = dict(workflows)
                edited[target] = workflows[target].replace(
                    "- cron: '47 */3 * * *'", changed, 1)
                with self.assertRaisesRegex(ValueError, "Scheduled"):
                    validate_actions_budget(edited)

    def test_audit_only_distribution_collector_cannot_delay_or_fail_a_capture(self):
        refresh = REFRESH.read_text(encoding="utf-8")
        self.assertTrue(all(validate_audit_only_distributions(refresh).values()))
        step = "      - name: Record State Street distribution histories for v3 cash flows (audit only)\n"
        block = refresh[refresh.index(step):refresh.index("      - name: Commit the updated snapshot\n")]
        seal = "      - name: Seal one prospective proposal per original market close\n"
        mutations = (
            ("        continue-on-error: true\n        timeout-minutes: 3\n        run: python scripts/ssga",
             "        timeout-minutes: 3\n        run: python scripts/ssga"),
            ("timeout-minutes: 3\n        run: python scripts/ssga", "timeout-minutes: 30\n        run: python scripts/ssga"),
            ("run: python scripts/ssga_distributions.py\n", "run: python scripts/ssga_distributions.py --root dist\n"),
        )
        for old, new in mutations:
            with self.subTest(old=old):
                self.assertIn(old, refresh)
                with self.assertRaisesRegex(ValueError, "Audit-only"):
                    validate_audit_only_distributions(refresh.replace(old, new, 1))
        moved = refresh.replace(block, "", 1).replace(seal, block + seal, 1)
        with self.assertRaisesRegex(ValueError, "Audit-only"):
            validate_audit_only_distributions(moved)
        twice = refresh.replace(block, block + "      - run: python scripts/ssga_distributions.py\n", 1)
        with self.assertRaisesRegex(ValueError, "Audit-only"):
            validate_audit_only_distributions(twice)

    def test_refresh_starts_from_main_and_never_replaces_a_published_record(self):
        refresh = REFRESH.read_text(encoding="utf-8")
        self.assertTrue(all(validate_refresh_write_once(refresh).values()))
        checkout = "      - uses: actions/checkout@v4\n        with:\n          ref: main\n"
        mutations = {
            "start from the current main": (
                (checkout, "      - uses: actions/checkout@v4\n"),
                (checkout, checkout.replace("ref: main", "ref: ${{ github.sha }}")),
                ("      - name: Remove the retired review branch\n",
                 "      - uses: actions/checkout@v4\n      - name: Remove the retired review branch\n"),
            ),
            "refuse to replace": (
                ("--diff-filter=MDT", "--diff-filter=D"),
                ("--no-renames --name-only", "--name-only"),
                ("              exit 1\n            fi\n            if git push",
                 "            fi\n            if git push"),
                (" data/confirmatory/full-engine-v2'", "'"),
                ("git add data/forecasts data/holdings || true",
                 "git add data/forecasts data/holdings data/new-ledger || true"),
                ("          records='", "          # records='"),
            ),
        }
        for message, changes in mutations.items():
            for old, new in changes:
                with self.subTest(old=old, new=new):
                    self.assertIn(old, refresh)
                    with self.assertRaisesRegex(ValueError, message):
                        validate_refresh_write_once(refresh.replace(old, new, 1))
        guard = refresh[refresh.index('            replaced="'):refresh.index("            if git push origin HEAD:main")]
        after = refresh.replace(guard, "", 1).replace("              break\n", "              break\n" + guard, 1)
        with self.assertRaisesRegex(ValueError, "refuse to replace"):
            validate_refresh_write_once(after)

    def test_failed_admission_audit_cannot_discard_signed_tokens(self):
        stamper = STAMPER.read_text(encoding="utf-8")
        self.assertTrue(all(validate_timestamp_persistence(stamper).values()))
        audit, commit, fail = STAMPER_STEPS[1:]
        fail_block = stamper[stamper.index(fail):]
        mutations = (
            ("        continue-on-error: true\n        run: |\n          python scripts/v3_admission.py",
             "        run: |\n          python scripts/v3_admission.py"),
            ('python scripts/v3_admission.py > "$RUNNER_TEMP/v3-admission.json"',
             "python scripts/v3_admission.py > data/timestamps/v3-admission.json"),
            ("        if: steps.admission.outcome == 'failure'\n", "        if: false\n"),
            (fail_block, fail_block.replace("exit 1", "exit 0")),
            (fail_block, ""),
            (commit, fail_block + commit),
            (audit, ""),
            (commit, audit + commit),
            (fail_block, fail_block + "      - run: python scripts/v3_admission.py\n"),
            (fail_block, fail_block + "      - run: echo after\n"),
        )
        for old, new in mutations:
            with self.subTest(new=new[:60]):
                self.assertIn(old, stamper)
                with self.assertRaisesRegex(ValueError, "Timestamp tokens"):
                    validate_timestamp_persistence(stamper.replace(old, new, 1))

    def test_the_admitting_stamp_run_records_the_activation_alone_and_loudly(self):
        stamper = STAMPER.read_text(encoding="utf-8")
        self.assertTrue(all(validate_activation_record(stamper).values()))
        audit, commit, fail = STAMPER_STEPS[1:]
        start = stamper.index(ACTIVATION_STEP)
        step = stamper[start:stamper.index(fail)]
        mutations = (
            (step, ""),
            (commit, step + commit),
            (step, step + step),
            ("        if: steps.admission.outcome == 'success'\n        run", "        if: always()\n        run"),
            (ACTIVATION_STEP, ACTIVATION_STEP.replace("        run: |\n", "        continue-on-error: true\n        run: |\n")),
            (ACTIVATION_ADD, "          git add data/confirmatory\n"),
            (ACTIVATION_ADD, ACTIVATION_ADD + "          git add data/timestamps\n"),
            ("record --once-admitted", "record"),
            ('          echo "Activation push failed after 4 attempts" >&2\n          exit 1\n',
             '          echo "Activation push failed after 4 attempts" >&2\n          exit 0\n'),
            ("            if git push origin HEAD:main; then\n              exit 0\n            fi\n            sleep 3\n          done\n"
             '          echo "Activation push failed',
             "            sleep 3\n          done\n"
             '          echo "Activation push failed'),
            (step, step + "      - run: python scripts/v3_activation.py verify\n"),
        )
        for old, new in mutations:
            with self.subTest(new=new[:70]):
                self.assertIn(old, stamper)
                with self.assertRaisesRegex(ValueError, "record the v3 activation alone"):
                    validate_activation_record(stamper.replace(old, new, 1))

    def test_sec_declaration_collector_follows_state_street_with_its_own_limits(self):
        refresh = REFRESH.read_text(encoding="utf-8")
        ssga = refresh[refresh.index("      - name: Record State Street"):
                       refresh.index("      - name: Record SEC dividend declarations")]
        sec = refresh[refresh.index("      - name: Record SEC dividend declarations"):
                      refresh.index("      - name: Commit the updated snapshot\n")]
        mutations = (
            ("        continue-on-error: true\n        timeout-minutes: 6\n", "        timeout-minutes: 6\n"),
            ("timeout-minutes: 6\n", "timeout-minutes: 20\n"),
            ("          SEC_USER_AGENT: ${{ secrets.SEC_USER_AGENT || vars.SEC_USER_AGENT }}\n"
             "        run: python scripts/sec_dividend_declarations.py collect\n",
             "          SEC_USER_AGENT: contact\n        run: python scripts/sec_dividend_declarations.py collect\n"),
            ("run: python scripts/sec_dividend_declarations.py collect\n",
             "run: python scripts/sec_dividend_declarations.py collect --all\n"),
            ("      - 'scripts/sec_dividend_declarations.py'\n", ""),
        )
        for old, new in mutations:
            with self.subTest(old=old):
                self.assertIn(old, refresh)
                with self.assertRaisesRegex(ValueError, "Audit-only"):
                    validate_audit_only_distributions(refresh.replace(old, new, 1))
        swapped = refresh.replace(ssga + sec, sec + ssga, 1)
        with self.assertRaisesRegex(ValueError, "Audit-only"):
            validate_audit_only_distributions(swapped)

    def test_edgar_research_probes_wait_for_each_other(self):
        workflows = {name: (WORKFLOW_DIR / name).read_text(encoding="utf-8") for name in EDGAR_RESEARCH}
        self.assertTrue(all(validate_edgar_research_queue(workflows).values()))
        mutations = (
            ("sec-dividend-probe.yml", "  group: sec-edgar-research\n", "  group: sec-dividend-probe\n"),
            ("sec-periodic-probe.yml", "  cancel-in-progress: false\n", "  cancel-in-progress: true\n"),
            ("sec-periodic-probe.yml", "      max-parallel: 1\n", "      max-parallel: 3\n"),
            ("sec-periodic-probe.yml", "      max-parallel: 1\n", ""),
            ("sec-dividend-probe.yml", "  workflow_dispatch:\n", "  schedule:\n    - cron: '0 3 * * *'\n"),
        )
        for name, old, new in mutations:
            with self.subTest(name=name, old=old):
                self.assertIn(old, workflows[name])
                changed = dict(workflows, **{name: workflows[name].replace(old, new, 1)})
                with self.assertRaises(ValueError):
                    validate_edgar_research_queue(changed)


if __name__ == "__main__":
    unittest.main()
