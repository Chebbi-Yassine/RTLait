from common import launch, setup  # noqa: I001

import pandas as pd
import streamlit as st

from rtlait.io.export import MAIN_KPIS, comparison_table
from rtlait.kpi.consolidation import KPI_LABELS
from rtlait.scenarios.engine import load_catalog
from rtlait.viz.charts import delta_bars, grouped_kpi_bars, pareto_front

setup("Comparaison", "⚖️")
ss = st.session_state
st.title("Comparaison de scénarios")
st.markdown("Chaque scénario relance toute la chaîne M3 → M1 → M2 → M1 → M4 sur les mêmes données de base. "
            "Les écarts sont calculés par rapport au scénario choisi comme référence.")

catalog = load_catalog()
with st.expander("Lancer des scénarios du catalogue", expanded=not ss.runs):
    chosen = st.multiselect("Scénarios", [s["scenario_id"] for s in catalog],
                            default=["S1_reference", "S2_transport_20", "S3_demande_15", "S4_panne_ligne"],
                            format_func=lambda i: next(s["name"] for s in catalog if s["scenario_id"] == i))
    if st.button("Lancer les scénarios choisis", type="primary"):
        for sid in chosen:
            launch(next(s for s in catalog if s["scenario_id"] == sid))

if not ss.runs:
    st.info("Aucun résultat pour l'instant.")
    st.stop()

ids = list(ss.runs)
default = []
seen = set()
for i in ids[::-1]:  # dernier run de chaque scénario
    if ss.runs[i].scenario_name not in seen:
        seen.add(ss.runs[i].scenario_name)
        default.append(i)
sel = st.multiselect("Runs comparés", ids, default=default[::-1],
                     format_func=lambda i: f"{ss.runs[i].scenario_name} · {ss.runs[i].created[11:19]}")
if not sel:
    st.stop()
runs = [ss.runs[i] for i in sel]
names = [r.scenario_name for r in runs]
if len(set(names)) < len(names):
    st.warning("Deux runs portent le même nom de scénario : seul le dernier apparaît dans les graphiques.")
ref_name = st.selectbox("Référence", names, index=names.index("Référence") if "Référence" in names else 0)
ref = runs[names.index(ref_name)]

st.subheader("Tableau des indicateurs")
relative = st.toggle("Afficher les écarts en % de la référence", value=True)
table = comparison_table(runs, ref, MAIN_KPIS, relative)
st.dataframe(table, width="stretch")
st.download_button("Télécharger le tableau (CSV)", table.to_csv().encode("utf-8-sig"), "comparaison_scenarios.csv",
                   "text/csv")

raw = pd.DataFrame({r.scenario_name: r.kpis for r in runs})
labels = {k: v[0] for k, v in KPI_LABELS.items()}
cost_kpis = ["cout_approvisionnement", "cout_production", "cout_transport", "cout_stockage", "cout_rupture",
             "cout_peremption"]
st.plotly_chart(grouped_kpi_bars(raw, cost_kpis, labels), width="stretch")
if len(runs) > 1:
    dk = st.multiselect("Indicateurs des écarts", MAIN_KPIS,
                        default=["cout_total", "taux_service", "cout_transport", "co2_total_kg", "perimes_u",
                                 "km_tournees_jour"], format_func=lambda k: labels.get(k, k))
    st.plotly_chart(delta_bars(raw, ref_name, dk, labels), width="stretch")

st.subheader("Frontière coût-service")
st.markdown("On impose un taux de service minimal α dans M2 (méthode ε-contrainte) et on minimise le coût. "
            "Chaque point est une résolution complète de la chaîne. Si α est trop élevé pour la capacité, la "
            "chaîne devient infaisable et le point est omis.")
c1, c2, c3 = st.columns(3)
a0 = c1.number_input("α minimal", 0.5, 1.0, 0.80, 0.01)
a1 = c2.number_input("α maximal", 0.5, 1.0, 1.00, 0.01)
n = c3.number_input("Nombre de points", 2, 11, 5)
base = st.selectbox("Scénario de base", [s["scenario_id"] for s in catalog], index=7,
                    format_func=lambda i: next(s["name"] for s in catalog if s["scenario_id"] == i),
                    help="Un scénario sous tension (demande élevée) rend la frontière plus parlante.")
if st.button("Calculer la frontière"):
    sc = next(s for s in catalog if s["scenario_id"] == base)
    pts = []
    for k in range(int(n)):
        a = a0 + (a1 - a0) * k / (int(n) - 1)
        ch = list(sc["changes"]) + [{"table": "parameters", "column": "value", "op": "set", "value": round(a, 4),
                                     "where": {"key": ["min_service_rate"]}}]
        r = launch({"scenario_id": f"pareto_{a:.2f}", "name": f"{sc['name']} α={a:.2f}", "changes": ch,
                    "objective_profile": "cout_minimal"})
        if r is not None and r.status == "complet":
            pts.append({"alpha": a, "taux_service": r.kpis["taux_service"], "cout_total": r.kpis["cout_total"]})
    ss.pareto = pd.DataFrame(pts)
if isinstance(ss.get("pareto"), pd.DataFrame) and not ss.pareto.empty:
    st.plotly_chart(pareto_front(ss.pareto), width="stretch")
    st.dataframe(ss.pareto, hide_index=True)
