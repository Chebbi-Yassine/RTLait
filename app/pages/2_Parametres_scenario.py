from common import launch, setup  # noqa: I001

import streamlit as st

from rtlait.models.objectives import PROFILES
from rtlait.scenarios.engine import describe_change, load_catalog

setup("Paramètres du scénario")
ss = st.session_state
ds = ss.dataset
st.title("Paramètres du scénario")
st.caption("Chaque réglage est un multiplicateur (1,00 = inchangé) ou une valeur. Seuls les réglages modifiés "
           "entrent dans le scénario. Lancez ensuite l'optimisation et comparez à la référence.")

catalog = load_catalog()
cc1, cc2 = st.columns([3, 1])
with cc1:
    pick = st.selectbox("Partir d'un scénario du catalogue", ["(réglages ci-dessous)"] + [c["name"] for c in catalog])
with cc2:
    st.write("")
    if pick != "(réglages ci-dessous)" and st.button("Lancer ce scénario", width="stretch"):
        sc = next(c for c in catalog if c["name"] == pick)
        st.info(sc["description"])
        ss.scenario = sc
        launch(sc)

changes: list[dict] = []
SUP = ds["suppliers"]["supplier_id"].tolist()
PROD = ds["products"]["product_id"].tolist()
LINES = ds["lines"]["line_id"].tolist()
PLAT = ds["platforms"]["platform_id"].tolist()
VEH = ds["vehicles"]["vehicle_type"].tolist()
DAYS = ds.days


def mult(label, table, column, where=None, lo=0.5, hi=2.0, key=None, help=None):
    v = st.slider(label, lo, hi, 1.0, 0.05, key=key or f"{table}.{column}.{where}", help=help)
    if abs(v - 1.0) > 1e-9:
        changes.append({"table": table, "column": column, "op": "mul", "value": round(v, 4),
                        **({"where": where} if where else {})})


def param(label, key, lo, hi, step, fmt=None):
    cur = float(ds.param(key))
    v = st.number_input(label, lo, hi, cur, step, key=f"p.{key}", format=fmt)
    if abs(v - cur) > 1e-12:
        changes.append({"table": "parameters", "column": "value", "op": "set", "value": v, "where": {"key": [key]}})


t1, t2, t3, t4, t5 = st.tabs(["Approvisionnement", "Production", "Stockage", "Distribution", "Réseau et pilotage"])
with t1:
    a, b = st.columns(2)
    with a:
        mult("Prix du lait cru", "suppliers", "price_tnd_l")
        mult("Disponibilité des centres", "supplier_availability", "available_l")
        mult("Fiabilité des centres", "suppliers", "reliability", lo=0.5, hi=1.0)
        off = st.multiselect("Centres indisponibles", SUP, format_func=lambda s: ds["suppliers"].set_index("supplier_id").at[s, "name"])
        if off:
            changes.append({"table": "supplier_availability", "column": "available_l", "op": "set", "value": 0,
                            "where": {"supplier_id": off}})
    with b:
        param("Capacité de réception (L/j)", "reception_capacity_l", 10000.0, 300000.0, 1000.0)
        param("Coût de collecte (TND/(L·km))", "collection_cost_l_km", 0.0, 0.01, 0.0001, "%.4f")
        param("Prix de revente des excédents (TND/L)", "surplus_value_tnd_l", 0.0, 3.0, 0.05)
        dprot = st.slider("Exigence en protéines (points de % ajoutés)", -0.3, 0.5, 0.0, 0.05)
        if dprot:
            changes.append({"table": "quality_specs", "column": "min_pct", "op": "add", "value": dprot,
                            "where": {"attribute": "PROT"}})
        omin = st.slider("Part minimale d'enlèvement contractuelle", 0.0, 1.0,
                         float(ds["suppliers"]["min_offtake_pct"].mean()), 0.05)
        if abs(omin - float(ds["suppliers"]["min_offtake_pct"].mean())) > 1e-9:
            changes.append({"table": "suppliers", "column": "min_offtake_pct", "op": "set", "value": omin})
with t2:
    a, b = st.columns(2)
    with a:
        mult("Cadence des lignes", "line_products", "rate_u_h")
        mult("Coût de lancement", "line_products", "setup_cost")
        mult("Taille de lot minimale", "line_products", "lot_min")
        mult("Coût variable de production", "line_products", "var_cost")
        mult("Rendement : lait par unité (> 1 = moins bon)", "products", "milk_per_unit", lo=0.8, hi=1.3)
    with b:
        h = st.slider("Heures normales par jour (toutes lignes)", 4, 24, int(ds["lines"]["regular_h"].iloc[0]))
        if h != int(ds["lines"]["regular_h"].iloc[0]):
            changes.append({"table": "lines", "column": "regular_h", "op": "set", "value": float(h)})
        o = st.slider("Heures supplémentaires maximales par jour", 0, 8, int(ds["lines"]["max_overtime_h"].iloc[0]))
        if o != int(ds["lines"]["max_overtime_h"].iloc[0]):
            changes.append({"table": "lines", "column": "max_overtime_h", "op": "set", "value": float(o)})
        mult("Coût de l'heure supplémentaire", "lines", "overtime_cost")
        st.markdown("**Panne d'une ligne**")
        pl = st.selectbox("Ligne en panne", ["aucune"] + LINES)
        if pl != "aucune":
            d1, d2 = st.select_slider("Jours de panne", DAYS, (DAYS[min(3, len(DAYS) - 1)], DAYS[min(5, len(DAYS) - 1)]))
            changes.append({"table": "line_calendar", "column": "availability", "op": "set", "value": 0,
                            "where": {"line_id": pl, "day": [d for d in DAYS if d1 <= d <= d2]}})
with t3:
    a, b = st.columns(2)
    with a:
        mult("Capacité des chambres froides et du stockage", "cold_rooms", "capacity_pal", lo=0.3)
        mult("Coût de stockage", "products", "holding_cost")
        mult("Stock de sécurité", "products", "safety_stock", lo=0.0)
    with b:
        mult("Coût de rupture (pénalité)", "products", "shortage_penalty", lo=0.2, hi=3.0)
        mult("Coût de péremption", "products", "waste_cost")
        sl = st.slider("Durée de vie du lait pasteurisé (jours)", 2, 7,
                       int(ds["products"].set_index("product_id").at["LP", "shelf_life_d"]) if "LP" in PROD else 3)
        if "LP" in PROD and sl != int(ds["products"].set_index("product_id").at["LP", "shelf_life_d"]):
            changes.append({"table": "products", "column": "shelf_life_d", "op": "set", "value": sl,
                            "where": {"product_id": "LP"}})
with t4:
    a, b = st.columns(2)
    with a:
        st.markdown("**Demande**")
        dm = st.slider("Multiplicateur de la demande", 0.5, 1.6, 1.0, 0.05)
        dprod = st.multiselect("Produits concernés (vide = tous)", PROD)
        dd = st.select_slider("Jours concernés", DAYS, (DAYS[0], DAYS[-1]))
        if abs(dm - 1) > 1e-9:
            w = {"day": [d for d in DAYS if dd[0] <= d <= dd[1]]}
            if dprod:
                w["product_id"] = dprod
            changes.append({"table": "demand", "column": "qty", "op": "mul", "value": dm, "where": w})
        mult("Coût au kilomètre des véhicules", "vehicles", "cost_km")
        mult("Coût des transferts usine → plateformes", "parameters", "value", where={"key": ["trunk_cost_pal_km"]},
             key="trunk")
    with b:
        for v in VEH:
            row = ds["vehicles"].set_index("vehicle_type").loc[v]
            n = st.number_input(f"Véhicules « {row['name']} » par plateforme", 0, 10, int(row.count_per_platform), key=f"veh{v}")
            if n != int(row.count_per_platform):
                changes.append({"table": "vehicles", "column": "count_per_platform", "op": "set", "value": n,
                                "where": {"vehicle_type": v}})
        param("Amplitude maximale des chauffeurs (min)", "max_shift_min", 120.0, 900.0, 30.0)
        param("Délai maximal hors froid pour le frais (min)", "cold_max_min", 60.0, 600.0, 15.0)
        param("Clients maximum par tournée", "max_clients_route", 1.0, 10.0, 1.0)
with t5:
    a, b = st.columns(2)
    with a:
        offp = st.multiselect("Plateformes indisponibles", PLAT,
                              format_func=lambda p: ds["platforms"].set_index("platform_id").at[p, "name"])
        if offp:
            changes.append({"table": "platforms", "column": "available", "op": "set", "value": 0,
                            "where": {"platform_id": offp}})
        param("Nombre maximal de plateformes (usine comprise)", "max_platforms", 1.0, 8.0, 1.0)
        param("Budget d'investissement logistique (TND)", "invest_budget_tnd", 0.0, 1e7, 50000.0)
        param("Rayon de la chaîne du froid (min)", "cold_radius_min", 30.0, 400.0, 10.0)
    with b:
        param("Taux de service minimal imposé (0 = libre)", "min_service_rate", 0.0, 1.0, 0.01)
        prof = st.selectbox("Objectif", list(PROFILES), format_func=lambda k: PROFILES[k].label,
                            index=list(PROFILES).index(ss.scenario.get("objective_profile", "cout_minimal")))
        if prof == "compromis":
            st.caption("Poids (chaque critère est normalisé par sa valeur dans le run de référence)")
            ss.weights = {"cost": st.slider("Poids du coût", 0.0, 1.0, ss.weights["cost"], 0.05),
                          "unmet": st.slider("Poids des ruptures", 0.0, 1.0, ss.weights["unmet"], 0.05),
                          "km": st.slider("Poids des kilomètres", 0.0, 1.0, ss.weights["km"], 0.05),
                          "co2": st.slider("Poids du CO₂", 0.0, 1.0, ss.weights["co2"], 0.05)}

st.divider()
name = st.text_input("Nom du scénario", "Scénario personnalisé" if changes or prof != "cout_minimal" else "Référence")
st.markdown("**Modifications appliquées**")
if changes:
    st.code("\n".join(describe_change(c) for c in changes), language="text")
else:
    st.caption("Aucune : c'est le scénario de référence.")
sc = {"scenario_id": "S1_reference" if not changes and prof == "cout_minimal" else "perso", "name": name,
      "changes": changes, "objective_profile": prof}
if st.button("▶ Lancer l'optimisation avec ces paramètres", type="primary"):
    ss.scenario = sc
    launch()
