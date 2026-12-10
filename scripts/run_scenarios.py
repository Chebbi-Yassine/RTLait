"""Lance tous les scénarios du catalogue sur un jeu de données et affiche la comparaison à la référence.

Usage : python scripts/run_scenarios.py [dossier_du_jeu] (par défaut data/sample/moyen)
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402

from rtlait.data.loader import load_dataset  # noqa: E402
from rtlait.io.export import comparison_table  # noqa: E402
from rtlait.io.results_db import ResultsDB  # noqa: E402
from rtlait.pipeline.orchestrator import run_chain  # noqa: E402
from rtlait.scenarios.engine import load_catalog  # noqa: E402

if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "sample" / "moyen"
    ds = load_dataset(folder)
    db = ResultsDB()
    runs = []
    for sc in load_catalog():
        t = time.time()
        run = run_chain(ds, sc, db=db)
        runs.append(run)
        print(f"{sc['name']:<60} {run.status:<10} {time.time() - t:5.1f} s  coût total {run.kpis.get('cout_total', 0):>12,.0f}")
        for m in run.messages:
            if "instance(s)" not in m:
                print("     ", m)
    table = comparison_table(runs)
    pd.set_option("display.width", 250)
    print(table.to_string())
    out = ROOT / "results" / "exports"
    out.mkdir(parents=True, exist_ok=True)
    table.to_csv(out / "comparaison_scenarios.csv")
    print("Comparaison écrite dans", out / "comparaison_scenarios.csv")
