"""Which timestamp authorities stopped signing. Read-only.

docs/pendientes.md item 28: the stamp needs two of the authorities in
timestamp_evidence.AUTHORITIES. When one fails, timestamp_evidence.py deletes
its token and notes the error only in the run's output, so the evidence can fall
back to fewer authorities without anyone seeing it. This reads the manifests in
data/timestamps in time order and, for each authority, finds the manifests it
signed and the latest manifests in a row without its token. An authority is
expected from the first manifest it signed. One missing from the last `runs`
manifests in a row (default 2), or one that never signed, is an alert; with
--github each alert is also a workflow warning and a line of the job summary.
The script only counts token files; timestamp_evidence.py --verify verifies them.

  python scripts/timestamp_authority_watch.py [--runs 2] [--until STEM] [--github]
"""
import argparse
import json
import os
from pathlib import Path

try:
    from scripts import timestamp_evidence as te
except ImportError:  # run as a file from scripts/
    import timestamp_evidence as te

ROOT = Path(__file__).resolve().parents[1]
SUFFIX = ".manifest.json"


def stems(root=None, until=None):
    """Manifest names in time order (their UTC time, e.g. 2026-12-15T221948Z), up to `until` if given."""
    root = root or ROOT
    names = sorted(p.name[:-len(SUFFIX)] for p in (root / "data/timestamps").glob("*" + SUFFIX))
    return [s for s in names if until is None or s <= until]


def report(root=None, runs=2, until=None):
    root = root or ROOT
    if not (isinstance(runs, int) and runs >= 1):
        raise ValueError("runs must be a whole number of manifests, at least 1")
    names = stems(root, until)
    folder = root / "data/timestamps"
    authorities, alerts = {}, []
    for authority in te.AUTHORITIES:
        signed = [s for s in names if (folder / f"{s}.{authority}.tsr").exists()]
        row = {"signed": len(signed), "first": signed[0] if signed else None, "last": signed[-1] if signed else None}
        if not signed:
            row.update(missing_in_a_row=len(names), status="never-signed")
        else:
            expected = names[names.index(signed[0]):]
            streak = len(names) - 1 - names.index(signed[-1])
            gaps, run = [], []
            for s in expected:
                if (folder / f"{s}.{authority}.tsr").exists():
                    if len(run) >= runs:
                        gaps.append({"from": run[0], "to": run[-1], "manifests": len(run)})
                    run = []
                else:
                    run.append(s)
            if len(run) >= runs:
                gaps.append({"from": run[0], "to": run[-1], "manifests": len(run), "open": True})
            row.update(expected=len(expected), missing_in_a_row=streak,
                       status="signing" if streak == 0 else "missing" if streak >= runs else "gap", past_gaps=gaps)
        authorities[authority] = row
        if row["status"] in ("missing", "never-signed"):
            alerts.append({"authority": authority, "status": row["status"], "missing_in_a_row": row["missing_in_a_row"],
                           "last_signed": row["last"]})
    return {"manifests": len(names), "latest": names[-1] if names else None, "runs": runs,
            "minimum_tokens": te.MINIMUM_TOKENS, "authorities": authorities, "alerts": alerts}


def message(alert, result):
    if alert["status"] == "never-signed":
        return f"{alert['authority']} has never signed a manifest ({result['manifests']} read)"
    return (f"{alert['authority']} has not signed the last {alert['missing_in_a_row']} manifests "
            f"(last signed {alert['last_signed']}); the stamp needs {result['minimum_tokens']} authorities")


def main(argv=None, root=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", type=int, default=2)
    parser.add_argument("--until", help="read only manifests named up to this UTC stem")
    parser.add_argument("--github", action="store_true", help="also print workflow warnings and a job summary")
    options = parser.parse_args(argv)
    result = report(root, runs=options.runs, until=options.until)
    print(json.dumps(result, indent=1))
    if options.github:
        for alert in result["alerts"]:
            print(f"::warning title=Timestamp authority::{message(alert, result)}")
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary and result["alerts"]:
            with open(summary, "a", encoding="utf-8") as out:
                out.write("### Timestamp authorities\n\n" + "".join(f"- {message(a, result)}\n" for a in result["alerts"]))
    return result


if __name__ == "__main__":
    main()
