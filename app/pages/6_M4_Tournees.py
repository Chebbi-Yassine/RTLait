from common import kpi_cards, module_header, setup  # noqa: I001

import streamlit as st
from streamlit_folium import st_folium

from rtlait.viz.charts import route_timeline
from rtlait.viz.maps import routes_map

setup("M4 · Tournées", "🚚")
ss = st.session_state
run, r = module_header(
    "M4", "M4 · Tournées de livraison avec fenêtres horaires (PLNE)",
    "Un jour représentatif : les commandes sont regroupées par secteurs (méthode du balayage, 7 commandes au plus) "
    "et chaque secteur est un CVRPTW exact. Les produits frais exigent un véhicule frigorifique ; temps maximal hors "
    "froid, amplitude du chauffeur et retards pénalisés. Si un secteur est infaisable, un camion loué est ajouté.")
if r is not None:
    kpi_cards(run, ["km_tournees_jour", "vehicules_utilises", "remplissage_moyen", "retard_total_min"])
    t = r.tables
    stops, veh = t["stops"], t["vehicles"]
    if stops.empty:
        st.info("Aucune livraison ce jour-là.")
    else:
        sites = run.modules["M3"].tables["sites"]
        plats = sorted(stops["platform_id"].unique())
        p = st.selectbox("Plateforme", ["toutes"] + plats)
        st_folium(routes_map(ss.dataset, stops, sites, None if p == "toutes" else p), height=520,
                  width="stretch", returned_objects=[])
        insts = sorted(veh["instance"].unique() if p == "toutes" else veh[veh.platform_id == p]["instance"].unique())
        inst = st.selectbox("Secteur (instance résolue)", insts)
        st.plotly_chart(route_timeline(stops, veh, inst), width="stretch")
        late = stops[stops["late_min"] > 0]
        if len(late):
            st.warning(f"{len(late)} arrêt(s) en retard sur la fenêtre horaire (pénalisés dans l'objectif).")
        tab1, tab2, tab3 = st.tabs(["Véhicules", "Arrêts", "Commandes"])
        tab1.dataframe(veh, hide_index=True, width="stretch")
        tab2.dataframe(stops, hide_index=True, width="stretch")
        tab3.dataframe(t["orders"], hide_index=True, width="stretch")
        st.caption("Le coût des tournées sur l'horizon est extrapolé à partir de ce jour au prorata des kg livrés.")
