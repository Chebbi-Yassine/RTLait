from common import kpi_cards, last_run, launch, reference_run, setup, solver_report  # noqa: I001

import streamlit as st
from streamlit_folium import st_folium

from rtlait.viz.maps import network_map

setup("Accueil")
ss = st.session_state

st.title("RTLait · chaîne logistique d'une usine laitière")
st.markdown(
    "Quatre modèles Gurobi enchaînés : **M3** choisit les plateformes (PLNE), **M1** achète et standardise le lait "
    "cru (PL), **M2** planifie la production et les stocks (PLM), **M1** est relancé avec les besoins réels, "
    "puis **M4** construit les tournées (PLNE). Toutes les données sont **synthétiques** (hypothèses d'ordre de grandeur).")

c1, c2 = st.columns([1, 1])
with c1:
    if st.button("▶ Lancer la chaîne complète (scénario courant)", type="primary", width="stretch"):
        launch()
with c2:
    if st.button("Lancer le scénario de référence", width="stretch"):
        launch({"scenario_id": "S1_reference", "name": "Référence", "changes": [], "objective_profile": "cout_minimal"})

run = last_run()
if run:
    st.subheader(f"Résultats : {run.scenario_name}")
    ref = reference_run()
    kpi_cards(run, ["cout_total", "taux_service", "co2_total_kg", "plateformes_ouvertes",
                    "cout_approvisionnement", "cout_production", "cout_transport", "cout_stockage",
                    "perimes_u", "vehicules_utilises", "km_tournees_jour", "utilisation_lignes"], ref)
    with st.expander("Rapport du solveur pour chaque étape", expanded=run.status != "complet"):
        solver_report(run, list(run.modules))

st.subheader("Architecture et ordre de calcul")
st.graphviz_chart("""
digraph {
  rankdir=LR; node [shape=box, style="rounded", fontname="Helvetica", fontsize=11];
  D [label="Données importées\\n(CSV, Excel, JSON)\\n+ paramètres du scénario"];
  M3 [label="M3 · Plateformes\\nPLNE"]; M1 [label="M1 · Lait cru\\nPL (1re passe)"];
  M2 [label="M2 · Production et stocks\\nPLM"]; M1b [label="M1 · Lait cru\\nPL (2e passe)"];
  M4 [label="M4 · Tournées\\nPLNE"]; K [label="KPI consolidés\\nComparaison des scénarios"];
  DB [label="Base commune SQLite", shape=cylinder];
  D -> M3 -> M1 -> M2 -> M1b -> K; M2 -> M4 -> K; M3 -> M4 [style=dashed, label="affectations"];
  M3 -> M2 [style=dashed, label="demande par plateforme"];
  K -> DB [dir=both];
}""")

st.subheader("Réseau")
sites = run.modules["M3"].tables.get("sites") if run and "M3" in run.modules and run.modules["M3"].ok else None
assign = run.modules["M3"].tables.get("assignment") if sites is not None else None
st_folium(network_map(ss.dataset, sites, assign), height=520, use_container_width=True, returned_objects=[])
