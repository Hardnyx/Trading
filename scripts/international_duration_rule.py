"""Apply the registered replication of the US duration-from-the-curve test outside the United States.

Fifteen countries of the Jordà-Schularick-Taylor Macrohistory Database (release 6):
hold the long-term government bond in a calendar year only when the long-term rate
exceeded the short-term rate in the previous year, and bills otherwise, against
always holding the long-term bond.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy.stats import norm

sys.path.insert(0, str(Path(__file__).resolve().parent))
from duration_curve_gate import bootstrap_p, path  # noqa: E402  same bootstrap and wealth path as the US test
from fund_v2_acceptance import drawdown_stats  # noqa: E402  same drawdown as the US test
from international_bond_anchor_oos import load  # noqa: E402  same pinned archive and hash check

ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / "docs/estudio-duracion-internacional-v1.json"
OUTPUT = ROOT / "docs/auditorias/duracion-internacional-1960-2020.json"
US_RESULT = ROOT / "docs/auditorias/duracion-curva-1937-2018.json"


def holdings(rows, design):
    """(outcome year, signal, rule return, bond return, bill return) for each admissible year of one country.

    The signal uses the rates of the origin year only; a switch costs design["costs"]["per_switch"]
    against the holding of the country's previous admissible year, and nothing in its first year."""
    sample, cost = design["sample"], design["costs"]["per_switch"]
    out, held = [], None
    for origin in range(sample["first_origin_year"], sample["last_origin_year"] + 1):
        now, nxt = rows.get(origin, {}), rows.get(origin + 1, {})
        if any(v is None for v in (now.get("ltrate"), now.get("stir"), nxt.get("bond_tr"), nxt.get("bill_rate"))):
            continue
        signal = now["ltrate"] > now["stir"]
        choice = "bond" if signal else "bill"
        rule = (nxt["bond_tr"] if signal else nxt["bill_rate"]) - (cost if held is not None and choice != held else 0.0)
        held = choice
        out.append((origin + 1, signal, rule, nxt["bond_tr"], nxt["bill_rate"]))
    return out


def yearly(by_country):
    """Outcome year -> cross-country means of the rule, bond and bill returns, over the countries present."""
    years = {}
    for recs in by_country.values():
        for year, _, rule, bond, bill in recs:
            years.setdefault(year, []).append((rule, bond, bill))
    return {y: tuple(sum(v[i] for v in vals) / len(vals) for i in range(3)) for y, vals in sorted(years.items())}


def sharpe(returns, bills):
    x = np.asarray(returns) - np.asarray(bills)
    return float(x.mean() / x.std(ddof=1)) if len(x) > 1 and x.std(ddof=1) > 0 else None


def summary(by_country, test=None):
    """Mean yearly difference (rule minus always-bond) of the cross-country means; bootstrap p when a test is given."""
    means = yearly(by_country)
    years = list(means)
    rule, bond, bills = (np.array([means[y][i] for y in years]) for i in range(3))
    diff = rule - bond
    labels = [str(years[0] - 1)] + [str(y) for y in years]
    dd_rule, dd_bond = (drawdown_stats(path(x), labels, "years")["max_drawdown"] for x in (rule, bond))
    out = {"country_years": sum(len(r) for r in by_country.values()), "years": len(years),
           "first_year": years[0], "last_year": years[-1],
           "years_in_bills": sum(not s for recs in by_country.values() for _, s, _, _, _ in recs),
           "mean_difference": float(diff.mean()),
           "pooled_country_year_difference": float(np.mean([r - b for recs in by_country.values()
                                                            for _, _, r, b, _ in recs])),
           "sharpe_over_bills": {"rule": sharpe(rule, bills), "always": sharpe(bond, bills)},
           "max_drawdown": {"rule": dd_rule, "always": dd_bond}}
    if test:
        out["bootstrap_p_one_sided"] = bootstrap_p(diff, test["draws"], test["seed"], block=test["mean_block_years"])
    return out


def verdict(s):
    """The registered rule of the US test: positive, significant and no deeper drawdown."""
    if s["mean_difference"] <= 0:
        return "not-supported"
    if s["bootstrap_p_one_sided"] < 0.05 and s["max_drawdown"]["rule"] >= s["max_drawdown"]["always"]:
        return "supported"
    return "inconclusive"


def rounded(value):
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, dict):
        return {k: rounded(v) for k, v in value.items()}
    return value


def sensitivity(design):
    """Approximate chance that the pooled bootstrap test is significant, from the published US statistics only.

    Each country is assumed to carry the US signal-to-noise per year (the normal quantile of its one-sided
    p over the square root of its years), half of it or none, with a common correlation across countries."""
    s = design["sensitivity_assumptions"]
    us = json.loads(US_RESULT.read_text(encoding="utf-8"))
    delta = float(norm.isf(us["bootstrap_p_one_sided"])) / math.sqrt(us["months"] / 12)
    k, n, critical = len(design["countries"]), s["outcome_years"], float(norm.isf(0.05))
    out = {}
    for effect, scale in (("as_us", 1.0), ("half_of_us", 0.5), ("none", 0.0)):
        for rho in s["cross_country_correlations"]:
            shift = scale * delta * math.sqrt(k / (1 + (k - 1) * rho)) * math.sqrt(n)
            out[f"{effect}/rho={rho}"] = round(float(norm.sf(critical - shift)), 2)
    return out


def run(design):
    table = load(design)
    by_country = {c: holdings(table[c], design) for c in design["countries"]}
    primary = summary(by_country, design["test"])
    countries = {}
    for c, recs in by_country.items():
        d = [r - b for _, _, r, b, _ in recs]
        countries[c] = {"years": len(recs), "years_in_bills": sum(not s for _, s, _, _, _ in recs),
                        "mean_difference": round(sum(d) / len(d), 4) if d else None}
    periods = {}
    for label, (a, b) in design["descriptive_periods"].items():
        part = {c: [r for r in recs if a <= r[0] <= b] for c, recs in by_country.items()}
        periods[label] = rounded({k: v for k, v in summary(part).items()
                                  if k in ("country_years", "years", "years_in_bills", "mean_difference", "max_drawdown")})
    usa = holdings(table["USA"], design)
    return {"schema": "international-duration-rule-result-v1", "design": DESIGN.name,
            "data_sha256": design["data"]["sha256"], "verdict": verdict(primary), "primary": primary,
            "subperiods": periods,
            "countries_with_positive_difference": sum((v["mean_difference"] or 0) > 0 for v in countries.values()),
            "by_country": countries,
            "usa_same_rule": rounded(summary({"USA": usa}, design["test"])),
            "limits": design["limits"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--sensitivity", action="store_true", help="print the registered sensitivity table and stop")
    options = parser.parse_args()
    design = json.loads(DESIGN.read_text(encoding="utf-8"))
    if options.sensitivity:
        print(json.dumps(sensitivity(design), indent=1))
        return
    result = run(design)
    options.output.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    p = result["primary"]
    print(json.dumps({"verdict": result["verdict"], "mean_difference": round(p["mean_difference"], 4),
                      "p": round(p["bootstrap_p_one_sided"], 4), "max_drawdown": rounded(p["max_drawdown"])}))


if __name__ == "__main__":
    main()
