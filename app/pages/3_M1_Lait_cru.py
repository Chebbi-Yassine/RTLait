from common import components_table, module_header, setup  # noqa: I001

import streamlit as st

from rtlait.viz.charts import collection_by_supplier, quality_vs_specs

setup("M1 · Lait cru", "🐄")
ss = st.session_state
run, _ = module_header(
    "M1_passe2", "M1 · Approvisionnement et standardisation du lait cru (PL)",
    "Choix des quantités collectées par centre, mélange par famille de produits sous contraintes de matière grasse, "
    "de protéines et d'acidité, écrémage et ajout de poudre. La 1re passe part de la demande, la 2e passe des "
    "besoins exacts issus du plan de production M2 : c'est elle qui compte dans le coût total.")
if run:
    passes = [s for s in ("M1_passe2", "M1_passe1") if s in run.modules]
    if passes:
        step = st.radio("Passe affichée", passes, horizontal=True,
                        format_func=lambda s: "2e passe (besoins de M2)" if s == "M1_passe2" else "1re passe (demande)")
        r = run.modules[step]
        k = r.kpis
        c = st.columns(4)
        c[0].metric("Lait collecté", f"{k.get('lait_collecte_l', 0):,.0f} L".replace(",", " "))
        c[1].metric("Excédent revendu", f"{k.get('lait_revendu_l', 0):,.0f} L".replace(",", " "))
        c[2].metric("Poudre ajoutée", f"{k.get('poudre_kg', 0):,.0f} kg".replace(",", " "))
        c[3].metric("Besoin non couvert", f"{k.get('besoin_non_couvert_l', 0):,.0f} L".replace(",", " "))
        if k.get("besoin_non_couvert_l", 0) > 1:
            st.warning("Une partie du besoin n'est pas couverte : disponibilité, réception ou qualité du lait limitent "
                       "le plan. Voir les variables d'écart dans le tableau des familles.")
        t = r.tables
        st.plotly_chart(collection_by_supplier(t["collection"]), width="stretch")
        a, b = st.columns(2)
        specs = ss.dataset["quality_specs"]
        a.plotly_chart(quality_vs_specs(t["families"], specs, "MG"), width="stretch")
        b.plotly_chart(quality_vs_specs(t["families"], specs, "PROT"), width="stretch")
        st.subheader("Coûts")
        components_table(r)
        tab1, tab2, tab3, tab4 = st.tabs(["Familles", "Collecte", "Mélange", "Prix duaux"])
        tab1.dataframe(t["families"], hide_index=True, width="stretch")
        tab2.dataframe(t["collection"], hide_index=True, width="stretch")
        tab3.dataframe(t["mix"], hide_index=True, width="stretch")
        with tab4:
            if r.duals is not None and not r.duals.empty:
                st.caption("Coût marginal d'une unité supplémentaire de chaque contrainte (PL mono-objectif). "
                           "Un dual non nul signale une contrainte saturée.")
                d = r.duals[r.duals["dual"].abs() > 1e-6]
                st.dataframe(d, hide_index=True, width="stretch")
            else:
                st.info("Prix duaux indisponibles (objectif lexicographique ou modèle non résolu).")
