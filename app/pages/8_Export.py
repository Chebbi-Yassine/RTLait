from common import pick_run, setup  # noqa: I001

import pandas as pd
import streamlit as st

from rtlait.io.export import MAIN_KPIS, comparison_table, run_to_excel
from rtlait.viz.maps import network_map, routes_map

setup("Export", "📤")
ss = st.session_state
st.title("Export des résultats")
st.markdown("Tous les runs sont aussi enregistrés dans la base SQLite `results/rtlait.db` (tables `runs`, `kpis`, "
            "`module_runs` et une table par sortie de module).")
run = pick_run("pick_export")
if run:
    safe = run.scenario_name.replace(" ", "_").replace("/", "-")
    st.download_button("Classeur Excel du run (KPI, solveur, toutes les tables)", run_to_excel(run),
                       f"rtlait_{safe}.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")
    if "M3" in run.modules and run.modules["M3"].ok:
        t = run.modules["M3"].tables
        st.download_button("Carte du réseau (HTML)", network_map(ss.dataset, t["sites"], t["assignment"])
                           .get_root().render().encode(), f"reseau_{safe}.html", "text/html")
        if "M4" in run.modules and run.modules["M4"].ok:
            st.download_button("Carte des tournées (HTML)",
                               routes_map(ss.dataset, run.modules["M4"].tables["stops"], t["sites"])
                               .get_root().render().encode(), f"tournees_{safe}.html", "text/html")
    msgs = run.messages
    if msgs:
        st.download_button("Messages du solveur (TXT)", "\n".join(msgs).encode(), f"messages_{safe}.txt")

if len(ss.runs) > 1:
    st.subheader("Comparaison de tous les runs de la session")
    runs = list(ss.runs.values())
    tab = comparison_table(runs, runs[0], MAIN_KPIS, relative=False)
    st.download_button("Tableau comparatif (CSV)", tab.to_csv().encode("utf-8-sig"), "comparaison.csv", "text/csv")

st.subheader("Historique de la base")
hist = ss.db.runs()
if isinstance(hist, pd.DataFrame) and not hist.empty:
    st.dataframe(hist, hide_index=True, width="stretch")
