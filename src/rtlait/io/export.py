"""Export des résultats : tableau de comparaison, classeur Excel d'un run."""
from __future__ import annotations

import io

import pandas as pd

from ..kpi.consolidation import KPI_LABELS, PCT

MAIN_KPIS = ["cout_total", "cout_approvisionnement", "cout_production", "cout_transport", "cout_stockage",
             "cout_rupture", "cout_peremption", "taux_service", "ruptures_u", "perimes_u", "stock_moyen_u",
             "utilisation_lignes", "utilisation_plateformes", "heures_sup_h", "plateformes_ouvertes",
             "km_tournees_jour", "distance_totale_km", "vehicules_utilises", "remplissage_moyen", "co2_total_kg"]


def comparison_table(runs, reference=None, kpis=MAIN_KPIS, relative=True) -> pd.DataFrame:
    """Une ligne par KPI, une colonne par scénario ; écarts relatifs à la référence (1er run par défaut)."""
    ref = reference or runs[0]
    rows = []
    for k in kpis:
        label, unit = KPI_LABELS.get(k, (k, ""))
        row = {"KPI": f"{label} ({unit})"}
        r0 = ref.kpis.get(k)
        for run in runs:
            v = run.kpis.get(k)
            if v is None:
                row[run.scenario_name] = None
                continue
            shown = v * 100 if k in PCT else v
            if relative and run is not ref and r0:
                row[run.scenario_name] = f"{shown:,.1f} ({(v - r0) / abs(r0) * 100:+.1f} %)"
            else:
                row[run.scenario_name] = f"{shown:,.1f}"
        rows.append(row)
    return pd.DataFrame(rows).set_index("KPI")


def run_to_excel(run) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf) as xw:
        pd.DataFrame([{"KPI": KPI_LABELS.get(k, (k, ""))[0], "unité": KPI_LABELS.get(k, ("", ""))[1], "valeur": v}
                      for k, v in run.kpis.items()]).to_excel(xw, sheet_name="KPI", index=False)
        pd.DataFrame([r.summary() for r in run.modules.values()]).to_excel(xw, sheet_name="Solveur", index=False)
        for step, r in run.modules.items():
            for name, df in r.tables.items():
                if isinstance(df, pd.DataFrame) and not df.empty:
                    df.to_excel(xw, sheet_name=f"{step}_{name}"[:31], index=False)
            if r.duals is not None and not r.duals.empty:
                r.duals.to_excel(xw, sheet_name=f"{step}_duaux"[:31], index=False)
    return buf.getvalue()
