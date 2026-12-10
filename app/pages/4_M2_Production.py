from common import components_table, kpi_cards, module_header, setup  # noqa: I001

import pandas as pd
import streamlit as st

from rtlait.viz.charts import line_heatmap, production_gantt, service_bars, stock_curves

setup("M2 · Production", "🏭")
run, r = module_header(
    "M2", "M2 · Planification de la production et des stocks (PLM)",
    "Quantités par produit, ligne et jour ; lancements (binaires) avec lots minimum et maximum ; heures "
    "supplémentaires ; stocks par âge pour les produits frais (péremption, durée de vie résiduelle à l'expédition) ; "
    "chambres froides ; expéditions vers les plateformes ouvertes par M3.")
if r is not None:
    kpi_cards(run, ["taux_service", "ruptures_u", "perimes_u", "stock_moyen_u",
                    "utilisation_lignes", "utilisation_froid_max", "heures_sup_h", "lancements"])
    t = r.tables
    st.plotly_chart(production_gantt(t["production"]), width="stretch")
    a, b = st.columns(2)
    a.plotly_chart(line_heatmap(t["lines"]), width="stretch")
    b.plotly_chart(service_bars(t["shipments"]), width="stretch")
    prods = sorted(t["inventory"]["product_id"].unique())
    p = st.selectbox("Produit pour la courbe de stock", prods)
    st.plotly_chart(stock_curves(t["inventory"], p), width="stretch")
    svc = pd.DataFrame([{"produit": k.replace("service_", ""), "taux de service (%)": v * 100}
                        for k, v in r.kpis.items() if k.startswith("service_")])
    st.subheader("Service par produit et coûts")
    c1, c2 = st.columns(2)
    c1.dataframe(svc.style.format({"taux de service (%)": "{:.1f}"}), hide_index=True, width="stretch")
    with c2:
        components_table(r)
        st.caption("La valorisation du lait (coût d'opportunité issu de M1) guide M2 mais n'entre pas dans le coût "
                   "total : l'achat de lait est compté une seule fois, dans la 2e passe de M1.")
    tabs = st.tabs(["Production", "Lignes", "Stocks", "Expéditions"])
    for tab, name in zip(tabs, ["production", "lines", "inventory", "shipments"]):
        tab.dataframe(t[name], hide_index=True, width="stretch")
