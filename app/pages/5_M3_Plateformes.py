from common import components_table, kpi_cards, module_header, setup  # noqa: I001

import streamlit as st
from streamlit_folium import st_folium

from rtlait.viz.maps import network_map

setup("M3 · Plateformes", "📍")
ss = st.session_state
run, r = module_header(
    "M3", "M3 · Localisation des plateformes et affectation des zones (PLNE)",
    "Ouverture des plateformes candidates (l'usine est toujours ouverte), nombre de modules froids installés, "
    "affectation unique de chaque zone de clients sous contraintes de capacité, de rayon froid et de budget "
    "d'investissement.")
if r is not None:
    kpi_cards(run, ["plateformes_ouvertes", "utilisation_plateformes", "cout_transport", "distance_totale_km"])
    t = r.tables
    st_folium(network_map(ss.dataset, t["sites"], t["assignment"]), height=520, use_container_width=True,
              returned_objects=[])
    st.caption("Carte : plateformes ouvertes (grands marqueurs), zones reliées à leur plateforme, centres de collecte "
               "en vert. Coordonnées de villes réelles, toutes les autres données sont synthétiques.")
    a, b = st.columns([3, 2])
    s = t["sites"].copy()
    s["utilization"] = s["utilization"] * 100
    a.markdown("**Sites candidats**")
    a.dataframe(s.rename(columns={"utilization": "utilisation (%)"}), hide_index=True, width="stretch")
    with b:
        st.markdown("**Coûts (par jour d'activité)**")
        components_table(r)
    st.markdown("**Affectation des zones**")
    st.dataframe(t["assignment"], hide_index=True, width="stretch")
