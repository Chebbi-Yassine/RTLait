"""Génère les jeux de données synthétiques (petit, moyen, grand) en CSV, Excel et JSON."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rtlait.data.generator import generate  # noqa: E402
from rtlait.data.loader import load_dataset, save_dataset  # noqa: E402

if __name__ == "__main__":
    for size in ("petit", "moyen", "grand"):
        ds = generate(size, seed=42)
        out = ROOT / "data" / "sample" / size
        save_dataset(ds, out)
        load_dataset(out)  # relit et valide ce qui vient d'être écrit
        n = {k: len(v) for k, v in ds.tables.items()}
        print(f"{size}: {n['suppliers']} centres, {n['clients']} clients, {ds.param('horizon_days'):.0f} jours, "
              f"{n['demand']} lignes de demande -> {out}")
