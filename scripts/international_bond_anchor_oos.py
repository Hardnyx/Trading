"""Apply the registered replication of the two US bond claims outside the United States.

Fifteen countries of the Jordà-Schularick-Taylor Macrohistory Database (release 6):
the long-term government bond yield and the term spread, known at the end of each
year, against the expanding historical mean, for the next calendar year.
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import sys
from pathlib import Path

from scipy.stats import nct, t as student

sys.path.insert(0, str(Path(__file__).resolve().parent))
from valuation_anchor_oos import score, verdict  # noqa: E402  same per-series score and rule as the US test

ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / "docs/estudio-bonos-internacionales-v1.json"
OUTPUT = ROOT / "docs/auditorias/bonos-internacionales-1960-2020.json"
US_RESULTS = {"yield_anchor": ("docs/auditorias/valuation-anchor-oos-1900-2018.json", ("bond_anchor", "primary"), "n"),
              "term_spread": ("docs/auditorias/laboratorio-fondo-v1.json", ("L2",), "origins")}


def load(design):
    """Country -> year -> {variable: float or None}, from the pinned archive."""
    data = design["data"]
    raw = (ROOT / data["path"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != data["sha256"]:
        raise ValueError("the archived JST subset does not match the registration")
    table = {}
    for row in csv.DictReader(io.StringIO(gzip.decompress(raw).decode("utf-8"))):
        values = {k: (float(v) if v != "" else None) for k, v in row.items() if k not in ("country", "iso", "year")}
        table.setdefault(row["country"], {})[int(row["year"])] = values
    return table


def forecast(rows, year, claim):
    """Known at the end of the year: annual long-term and short-term rates, percent per year."""
    if claim not in ("yield_anchor", "term_spread"):
        raise ValueError(f"unregistered claim {claim}")
    r = rows.get(year, {})
    if claim == "yield_anchor":
        return None if r.get("ltrate") is None else r["ltrate"] / 100
    if r.get("ltrate") is None or r.get("stir") is None:
        return None
    return (r["ltrate"] - r["stir"]) / 100


def realized(rows, year, claim):
    """Calendar-year bond total return, or its excess over the bill return of the same year."""
    r = rows.get(year, {})
    if r.get("bond_tr") is None:
        return None
    if claim == "yield_anchor":
        return r["bond_tr"]
    return None if r.get("bill_rate") is None else r["bond_tr"] - r["bill_rate"]


def records(rows, claim, design):
    """(forecast year, forecast, benchmark, realized) for each admissible origin of one country.

    The benchmark only uses values realized by the end of the origin year."""
    sample, benchmark = design["sample"], design["benchmark"]
    out = []
    for origin in range(sample["first_origin_year"], sample["last_origin_year"] + 1):
        a, r = forecast(rows, origin, claim), realized(rows, origin + 1, claim)
        known = [v for v in (realized(rows, s, claim) for s in range(benchmark["first_year"], origin + 1)) if v is not None]
        if a is None or r is None or len(known) < benchmark["minimum_years"]:
            continue
        out.append((str(origin + 1), a, sum(known) / len(known), r))
    return out


def pooled(by_country):
    """Pooled R2_OS and one-sided Clark-West on the yearly cross-country means of the adjusted differences."""
    every = [rec for recs in by_country.values() for rec in recs]
    e_a = [r - a for _, a, _, r in every]
    e_b = [r - b for _, _, b, r in every]
    years = {}
    for year, a, b, r in every:
        years.setdefault(year, []).append((r - b) ** 2 - ((r - a) ** 2 - (a - b) ** 2))
    means = [sum(v) / len(v) for _, v in sorted(years.items())]
    n = len(means)
    mean = sum(means) / n
    sd = math.sqrt(sum((m - mean) ** 2 for m in means) / (n - 1))
    tstat = mean / (sd / math.sqrt(n)) if sd > 0 else (math.inf if mean > 0 else 0.0)
    return {"country_years": len(every), "years": n, "first_year": min(years), "last_year": max(years),
            "r2_os": 1 - sum(e * e for e in e_a) / sum(e * e for e in e_b), "clark_west_t": tstat,
            "p_one_sided": float(student.sf(tstat, n - 1)),
            "mean_error_forecast": sum(e_a) / len(every), "mean_error_benchmark": sum(e_b) / len(every)}


def sensitivity(design):
    """Approximate chance that the pooled Clark-West test is significant, from the published US statistics.

    Each country is assumed to carry the US signal-to-noise of the adjusted differences (or half of it,
    or none), with a common correlation across countries; normal theory, noncentral t."""
    s = design["sensitivity_assumptions"]
    k, n = len(design["countries"]), s["forecast_years"]
    critical = student.ppf(0.95, n - 1)
    out = {}
    for claim, (path, keys, count) in US_RESULTS.items():
        found = json.loads((ROOT / path).read_text(encoding="utf-8"))
        for key in keys:
            found = found[key]
        delta = found["clark_west_t"] / math.sqrt(found[count])
        for effect, scale in (("as_us", 1.0), ("half_of_us", 0.5), ("none", 0.0)):
            for rho in s["cross_country_correlations"]:
                shift = scale * delta * math.sqrt(k / (1 + (k - 1) * rho)) * math.sqrt(n)
                out[f"{claim}/{effect}/rho={rho}"] = round(float(nct.sf(critical, n - 1, shift)), 2)
    return out


def run(design):
    table = load(design)
    result = {"schema": "international-bond-anchor-result-v1", "design": DESIGN.name, "data_sha256": design["data"]["sha256"]}
    for claim in design["claims"]:
        by_country = {c: records(table[c], claim, design) for c in design["countries"]}
        primary = pooled(by_country)
        countries = {c: {k: (round(v, 4) if isinstance(v, float) else v) for k, v in score(recs).items()
                         if k in ("n", "r2_os", "p_one_sided", "mean_error_anchor")} for c, recs in by_country.items()}
        periods = {}
        for label, (a, b) in design["descriptive_periods"].items():
            part = {c: [r for r in recs if a <= int(r[0]) <= b] for c, recs in by_country.items()}
            periods[label] = {k: round(v, 4) if isinstance(v, float) else v for k, v in pooled(part).items()
                              if k in ("country_years", "years", "r2_os", "p_one_sided")}
        usa = score(records(table["USA"], claim, design))
        result[claim] = {"verdict": verdict(primary), "primary": primary, "subperiods": periods,
                         "countries_with_positive_r2": sum(v["r2_os"] > 0 for v in countries.values()),
                         "by_country": countries,
                         "usa_same_rule": {k: round(v, 4) if isinstance(v, float) else v for k, v in usa.items()
                                           if k in ("n", "r2_os", "p_one_sided")}}
    result["limits"] = design["limits"]
    return result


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
    print(json.dumps({k: (v["verdict"], round(v["primary"]["r2_os"], 4), round(v["primary"]["p_one_sided"], 4))
                      for k, v in result.items() if isinstance(v, dict) and "verdict" in v}))


if __name__ == "__main__":
    main()
