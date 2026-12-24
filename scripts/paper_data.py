"""Write the data behind the figures of docs/paper/trading.tex from the audit files.

No number of a figure is typed by hand. `--verify` fails when a stored file no
longer matches its audit.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDITS = ROOT / "docs/auditorias"
OUTPUT = ROOT / "docs/paper/datos"


def audit(name):
    return json.loads((AUDITS / f"{name}.json").read_text())


def table(header, rows):
    lines = [" ".join(header)]
    lines += [" ".join(v if isinstance(v, str) else f"{v:.4f}" for v in row) for row in rows]
    return "\n".join(lines) + "\n"


def r2():
    anchors, lab = audit("valuation-anchor-oos-1900-2018"), audit("laboratorio-fondo-v1")
    values = [
        ("acciones-1", anchors["equity_anchor"]["primary"]["r2_os"]),
        ("acciones-5", lab["L1"]["5_years"]["engine_trailing_earnings"]["r2_os"]),
        ("acciones-10", lab["L1"]["10_years"]["engine_trailing_earnings"]["r2_os"]),
        ("plazos", lab["L2"]["r2_os"]),
        ("bonos-1", anchors["bond_anchor"]["primary"]["r2_os"]),
    ]
    return table(["id", "r2"], [(k, 100 * v) for k, v in values])


def intervals(items):
    return table(["id", "media", "menos", "mas"],
                 [(k, m, m - low, high - m) for k, m, (low, high) in items])


def ranking():
    month, horizons = audit("orden-acciones-2011-2022")["primary"], audit("horizontes-acciones-2011-2022")["primary"]
    items = [(k, month[k]["mean"], month[k]["interval95"]) for k in ("H1", "H2", "H3")]
    items += [(f"H1-{h}m", horizons[f"ic:{h}"]["mean"], horizons[f"ic:{h}"]["interval95"]) for h in (3, 12)]
    return intervals(items)


def losses():
    fund, abroad = audit("riesgo-fondo-1928-2018"), audit("perdida-mensual-1992-2021")
    items = [(f"{kind}-{x['target']}", x) for kind, key in (("anual", "C"), ("mensual", "A")) for x in fund[key]]
    items += [(f"corregida-{x['target']}", x) for x in abroad["A"]]
    return intervals([(k, 100 * x["rate"], [100 * v for v in x["exact95"]]) for k, x in items])


FILES = {"r2.dat": r2, "orden.dat": ranking, "perdidas.dat": losses}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    verify = parser.parse_args().verify
    for name, build in FILES.items():
        path, text = OUTPUT / name, build()
        if not verify:
            OUTPUT.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        elif not path.exists() or path.read_text() != text:
            sys.exit(f"{path.relative_to(ROOT)} no coincide con sus auditorías")
    print("Datos del paper verificados." if verify else "Datos del paper listos.")


if __name__ == "__main__":
    main()
