"""Rule-by-rule audit of the v3 confirmatory contract.

The contract is the frozen v3 registration, the v2 fields it inherits and eight
dated amendments. The plan closes H0.3 when seven kinds of rule are machine
readable and checked: eligibility, targets, references, exclusions,
multiplicity, reviews and sample size. This audit

- follows the hashes that tie every document to the one it amends;
- requires every field of the contract to belong to one of the seven kinds;
- runs the code of the confirmation on small synthetic cases and compares what
  it does with the registered value;
- names the test of the suite that runs a rule from end to end when the rule
  needs a whole archived month or the account program.

It reads no return, no forecast and no score of the project.

    python scripts/v3_contract_audit.py            # one line per rule
    python scripts/v3_contract_audit.py --verify   # fails when a rule does not hold
"""
import argparse
import functools
import gzip
import hashlib
import json
import re
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

try:
    from . import confirmatory_v3_power as power
    from . import exchange_calendar as calendar
    from . import v3_activation as activation
    from . import v3_admission as admission
    from . import v3_confirmatory_analysis as analysis
    from . import v3_ranking_ic as ranking
except ImportError:  # run as a script
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import confirmatory_v3_power as power
    import exchange_calendar as calendar
    import v3_activation as activation
    import v3_admission as admission
    import v3_confirmatory_analysis as analysis
    import v3_ranking_ic as ranking

ROOT = Path(__file__).resolve().parents[1]
DOCS = "docs/protocolo-confirmacion-integral-"
AMENDMENTS = ("flujos", "cuenta", "orden", "rendimiento", "serie", "cierre", "cierre-cuenta", "analisis")
# Fields that identify the documents or describe their state, not rules of the study.
IDENTITY = {"schema", "registration_day_utc", "status", "predecessor", "evidence_for_redesign", "inherited_from_v2_unchanged",
            "activation.registration_recorded", "activation.confirmatory_collection_open", "activation.formal_inference_enabled",
            "activation.resolved_blockers", "activation.remaining_blockers"}
KINDS = {
    "eligibility": ("v2:sampling.first_possible_cut", "v2:sampling.cut_rule", "v2:fixed_cohort", "v2:admission",
                    "activation.first_eligible_origin"),
    "targets": ("v2:forecast_target", "v2:execution_rule", "sampling.horizon_sessions", "confirmatory_test.effect", "harm_monitor.effect"),
    "references": ("v2:primary_references", "v2:costs_rule"),
    "exclusions": ("sampling.retain_absent_months", "sampling.no_outcome_driven_selection"),
    "multiplicity": ("confirmatory_test.id", "confirmatory_test.null_hypothesis", "confirmatory_test.method", "confirmatory_test.alpha",
                     "confirmatory_test.claim_rule", "harm_monitor.id", "harm_monitor.null_hypothesis", "harm_monitor.method",
                     "harm_monitor.alpha_per_look", "descriptive_only"),
    "reviews": ("harm_monitor.schedule", "harm_monitor.action_if_rejected", "post_hoc_changes_permitted"),
    "sample_size": ("v2:sampling.units", "sampling.origin_frequency", "sampling.overlap_between_origins",
                    "sampling.fixed_analysis_after_mature_eligible_months", "confirmatory_test.material_threshold",
                    "confirmatory_test.power_note", "economic_effect_thresholds"),
}


# Tests that apply a rule to a whole synthetic month or account; the suite runs them.
COVERED = {
    "orders": ("tests/forward-account-bridge.test.mjs", "both accounts pay the sealed base costs on what they buy at s1"),
    "next_close": ("tests/forward-account-bridge.test.mjs", "unobserved first execution session cannot be skipped"),
    "same_stocks": ("tests/test_v3_ranking_ic.py", "test_a_mature_origin_ranks_both_scores_on_the_same_stocks"),
    "beta": ("tests/forward-account-bridge.test.mjs", "the reference weight is the beta clipped to [0, 1]"),
    "not_imputed": ("tests/test_v3_ranking_ic.py", "test_stocks_without_an_index_or_too_few_outcomes_are_unscored_not_imputed"),
    "harm_series": ("tests/forward-account-bridge.test.mjs", "only origins of the activated cohort from the first eligible cut enter the harm series"),
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(root=ROOT):
    """Both registrations and the amendments, by short name, with the hash of every file."""
    paths = {"v1": "docs/protocolo-replay-integral-v1.json", "v2": f"{DOCS}v2.json", "v3": f"{DOCS}v3.json",
             **{a: f"{DOCS}v3-enmienda-{a}.json" for a in AMENDMENTS}}
    found = {p.relative_to(root).as_posix() for p in root.glob(f"{DOCS}v3-enmienda-*.json")}
    return {"documents": {k: json.loads((root / p).read_text(encoding="utf-8")) for k, p in paths.items()},
            "paths": paths, "sha256": {p: digest(root / p) for p in paths.values()},
            "unaudited": sorted(found - set(paths.values()))}


def value(contract, name):
    """The value of a field, `v2:` for those inherited from v2."""
    source, _, field = name.rpartition(":")
    node = contract["documents"][source or "v3"]
    for key in field.split("."):
        node = node[key]
    return node


def fields(contract):
    """Every rule of the contract: the fields of v3 and the ones it inherits from v2."""
    v3, names = contract["documents"]["v3"], set()
    for key, node in v3.items():
        names |= {f"{key}.{k}" for k in node} if isinstance(node, dict) and key not in ("economic_effect_thresholds", "predecessor") else {key}
    return (names - IDENTITY) | {f"v2:{name}" for name in v3["inherited_from_v2_unchanged"]}


def constant(root, path, name):
    """A constant of a JavaScript module that the confirmation runs."""
    found = re.search(rf"\b{name}\s*=\s*['\"]?([\w.\-]+)", (root / path).read_text(encoding="utf-8"))
    return found and found[1]


def covered(root, name):
    path, title = COVERED[name]
    return title in (root / path).read_text(encoding="utf-8")


def overlaps(cuts, horizon):
    """Sessions by which the window of each cut passes the next one."""
    out = []
    for cut, following in zip(cuts, cuts[1:]):
        between = calendar.sessions(date.fromisoformat(cut) + timedelta(days=1), date.fromisoformat(following))
        out.append(max(0, horizon - len(between)))
    return out


scenarios = functools.lru_cache(power.scenarios)  # analytic and slow to repeat


def scored(first, months, step=0.0, value=0.05):
    """`months` synthetic scored months in a row; none is a result of the project."""
    cuts, year, month = [], int(first[:4]), int(first[5:7])
    while len(cuts) < months:
        cuts.append(admission.month_end_cut(year, month).isoformat())
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    rows = [{"cut": c, "status": "scored", "confirmatory_series_eligible": True, "ic_difference": value + step*(-1)**i} for i, c in enumerate(cuts)]
    return rows, date.fromisoformat(cuts[-1]) + timedelta(days=120)


def accounts(first, months, value, step):
    rows, today = scored(first, months)
    return [{"cut": r["cut"], "status": "complete", "harm_monitor_eligible": True, "monthly_value": value + step*(-1)**i}
            for i, r in enumerate(rows)], today


def rejected_capture():
    """Reasons to refuse a capture without hashes, decision, inputs or stamps."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / admission.CAPTURES / "origins/2027-01-29.json.gz"
        path.parent.mkdir(parents=True)
        path.write_bytes(gzip.compress(json.dumps({"cut": "2027-01-29"}).encode()))
        return admission.admit_origin(Path(folder), path.relative_to(folder).as_posix(), [])


def checks(c, root=ROOT, reference=None):
    """(kind, rule, holds) for every rule, from the registered value and what the code does."""
    get, docs = (lambda name: value(c, name)), c["documents"]
    reference = analysis.reference() if reference is None else reference
    first = "2027-01-29"
    cohort, js = get("v2:fixed_cohort"), "dist/assets/js/"
    month = lambda n: [r["month"] for r in admission.month_ends(root, datetime(2027, n, 28, tzinfo=timezone.utc))]
    capture = rejected_capture()
    other = ranking.series_eligibility({"first_eligible_cut": first, "code_cohort": {"model_sha256": "a"*64}},
                                       {"cut": "2027-02-26", "evidence": {"model_sha256": "b"*64}})
    horizon, sessions = get("sampling.horizon_sessions"), calendar.session_after(first, get("sampling.horizon_sessions")[0])
    simple = ranking.total_return(100, 110, [("2027-02-10", 2.0)], [], first, sessions, "2027-04-01")
    half = ranking.total_return(100, 55, [], [("2027-02-10", 2)], first, sessions, "2027-04-01")
    needed = get("sampling.fixed_analysis_after_mature_eligible_months")
    rows, today = scored(first, needed + 1, .01)
    run = lambda n, r=rows: analysis.primary_test(r[:n], first, today, reference)
    gap = run(needed, [r for i, r in enumerate(rows) if i != 3])
    every, looks = map(int, re.findall(r"\d+", get("harm_monitor.schedule")))
    calm, later = accounts(first, every*looks + every, .001, .01)
    bad, _ = accounts(first, every*3, -.01, .001)
    watch, harm = analysis.harm_looks(calm, first, later, reference), analysis.harm_looks(bad, first, later, reference)
    claims, limit = get("confirmatory_test.claim_rule"), get("confirmatory_test.material_threshold")
    alpha = get("confirmatory_test.alpha")
    best = min((r["months_phi0"], r["months_phi03"]) for r in scenarios()
               if r["test"] == get("confirmatory_test.id") and r["threshold"] == limit)
    note = tuple(map(int, re.findall(r"\((\d+)-(\d+) months", get("confirmatory_test.power_note"))[0]))
    shared = overlaps([r["cut"] for r in rows], horizon[0])
    return [
        ("eligibility", "months count from the first possible cut", month(1)[0] == get("v2:sampling.first_possible_cut")[:7]),
        ("eligibility", "each cut is the last session of its month, holidays included",
         "last observed US-exchange closing session" in get("v2:sampling.cut_rule")
         and admission.month_end_cut(2027, 5).isoformat() == "2027-05-28" and admission.month_end_cut(2026, 12).isoformat() == "2026-12-31"),
        ("eligibility", "the first eligible cut follows the dated activation", get("activation.first_eligible_origin").startswith("first monthly cut after")
         and activation.first_eligible_cut(date(2027, 1, 29)).isoformat() == "2027-02-26"),
        ("eligibility", "engine, kernel and reference are the registered ones",
         (cohort["engine_version"], cohort["price_kernel_version"], cohort["reference_id"]) ==
         (json.loads((root / "package.json").read_text())["version"], constant(root, js + "path-model.mjs", "PRICE_KERNEL_VERSION"),
          constant(root, js + "reference-preset.mjs", "REFERENCE_ID"))),
        ("eligibility", "another code cohort never enters the series", cohort["never_pool_code_or_source_cohorts"] is True
         and cohort["restart_incompatible_changes"] is True and other["eligibility_blockers"] == ["different-code-cohort"]
         and covered(root, "harm_series")
         and activation.cohort_changes(root, {"m": "1"}, {"m": "2"}) == ["m"]),
        ("eligibility", "a capture without hashes, decision, inputs or stamps is refused", all(get("v2:admission").values())
         and not capture["admitted"] and len(capture["reasons"]) >= 5),
        ("targets", "the return is arithmetic, in dollars and with distributions", "arithmetic total return in USD" in get("v2:forecast_target")
         and abs(simple - .12) < 1e-12 and abs(half - .10) < 1e-12),
        ("targets", "the horizon is 21 sessions in both programs", horizon == [ranking.HORIZON_SESSIONS]
         and horizon == [int(constant(root, "scripts/forward_account_bridge.mjs", "HORIZON"))]),
        ("targets", "orders wait for the close of the next session", "no same-close execution" in get("v2:execution_rule")
         and "close of s1" in docs["cierre-cuenta"]["rule"]["candidate"] and covered(root, "next_close")),
        ("references", "both scores rank the same stocks", "same eligible instruments" in get("confirmatory_test.effect")
         and docs["orden"]["cross_section"]["rule"].endswith("the same stocks for both scores")
         and docs["orden"]["benchmark_score"].startswith("earnings_yield") and covered(root, "same_stocks")),
        ("references", "the account is compared with SPY and cash at its own beta", "beta-matched SPY plus cash" in get("v2:primary_references")
         and "clip(beta, 0, 1)" in docs["cierre-cuenta"]["rule"]["reference"] and covered(root, "beta")),
        ("references", "both accounts pay the same registered costs", "base and triple spread/slippage" in get("v2:costs_rule")
         and "with the same costs" in docs["cierre-cuenta"]["rule"]["reference"] and covered(root, "orders")),
        ("exclusions", "a month without a value is listed, never filled", get("sampling.retain_absent_months") is True
         and gap["scored_months"] == needed and gap["absent_months"][0]["cut"] == rows[3]["cut"]
         and gap.get("last_cut") == rows[needed]["cut"]),
        ("exclusions", "no selection depends on results", get("sampling.no_outcome_driven_selection") is True
         and ranking.MINIMUM_STOCKS == 10 and "never imputed" in docs["cierre"]["rule"]["missing_data"] and covered(root, "not_imputed")),
        ("multiplicity", "one confirmatory test, at its registered level", (analysis.ALPHA, analysis.MATERIAL) == (alpha, limit)
         and run(needed)["test"] == get("confirmatory_test.id") and not isinstance(get("confirmatory_test.id"), list)),
        ("multiplicity", "the claim follows p and size", set(claims) == {"not_supported", "supported_and_material", "supported_not_material"}
         and [analysis.claim(alpha, 1), analysis.claim(alpha - 1e-9, limit), analysis.claim(0, limit - 1e-9)]
         == ["not_supported", "supported_and_material", "supported_not_material"]),
        ("multiplicity", "all the looks for harm together stay within 5 percent", analysis.ALPHA_PER_LOOK == get("harm_monitor.alpha_per_look")
         and analysis.LOOKS*analysis.ALPHA_PER_LOOK <= .05 + 1e-12 and watch["test"] == get("harm_monitor.id")),
        ("reviews", "looks every 12 months, ten at most", (every, looks) == (analysis.LOOK_MONTHS, analysis.LOOKS)
         and [k["months"] for k in watch["looks"]] == [every*(i + 1) for i in range(looks)] and watch["status"] == "looks-complete"),
        ("reviews", "a recorded harm ends the looks", harm["status"] == "harm-recorded" and len(harm["looks"]) == 1
         and "never extend or restart" in get("harm_monitor.action_if_rejected")),
        ("reviews", "no document admits changes after the results", not any(d.get("post_hoc_changes_permitted", False) for d in docs.values())),
        ("sample_size", "nothing is computed before the registered months", run(needed - 1)["status"] == "waiting"
         and "p_value" not in run(needed - 1) and analysis.PRIMARY_MONTHS == needed),
        ("sample_size", "later months never enter", run(needed)["status"] == "tested"
         and run(needed)["p_value"] == run(needed + 1)["p_value"]),
        # The contract says "none by construction". It is not exact: short months share one or two sessions
        # with the next one, far less dependence than the AR(1) of 0.3 with which the test was calibrated.
        ("sample_size", "consecutive windows share two sessions at most", get("sampling.origin_frequency") == "monthly"
         and get("sampling.overlap_between_origins").startswith("none") and max(shared) <= 2 and sum(shared) <= .05*horizon[0]*len(shared)),
        ("sample_size", "the size to detect and the power were fixed before any score", get("economic_effect_thresholds")["ranking_ic"] == limit
         and get("economic_effect_thresholds")["status"].startswith("justified") and note == best),
    ]


def chain(c):
    """Every document names the unchanged document it amends, completes, applies or supersedes."""
    sha = c["sha256"]
    links = [(c["documents"][k]["predecessor"]["path"], c["documents"][k]["predecessor"]["sha256"]) for k in ("v2", "v3")]
    links.append((activation.CONTRACT, activation.CONTRACT_SHA256))
    for name in AMENDMENTS:
        document = c["documents"][name]
        links += [(document[k]["path"], document[k]["sha256"]) for k in ("amends", "completes", "applies", "supersedes") if document.get(k)]
    return [path for path, expected in links if sha.get(path) != expected]


def audit(root=ROOT, contract=None, reference=None):
    c = contract or load(root)
    named = [name for group in KINDS.values() for name in group]
    rows = [{"kind": k, "rule": r, "holds": bool(ok)} for k, r, ok in checks(c, root, reference)]
    unclassified, unknown = sorted(fields(c) - set(named)), sorted(set(named) - fields(c))
    broken = chain(c)
    return {"schema": "v3-contract-audit-v1", "documents": len(c["paths"]), "fields": len(named),
            "complete": not (unclassified or unknown or broken or c["unaudited"]) and len(named) == len(set(named))
            and all(r["holds"] for r in rows) and {r["kind"] for r in rows} == set(KINDS),
            "unaudited_amendments": c["unaudited"], "broken_hashes": broken, "fields_without_kind": unclassified, "unknown_fields": unknown, "rules": rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--verify", action="store_true", help="exit with an error when a rule does not hold")
    options = parser.parse_args(argv)
    report = audit()
    print(json.dumps(report, indent=1))
    return int(options.verify and not report["complete"])


if __name__ == "__main__":
    raise SystemExit(main())
