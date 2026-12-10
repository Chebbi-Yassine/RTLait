"""KPI consolidés de la chaîne, sans double comptage.

Règles (document de conception, section 4) :
1. Approvisionnement : seulement la 2e passe de M1 (hors pénalité d'écart, rapportée à part).
2. Transfert usine -> plateformes : compté dans M2 ; l'estimation de M3 n'entre pas dans le total.
3. Dernier kilomètre : M4 (jour représentatif) extrapolé à l'horizon par le rapport des kg livrés.
4. Plateformes : coûts fixes et modules de M3 (journaliers) × nombre de jours.
5. Ruptures : comptées une fois, dans M2. La valorisation du lait de M2 est exclue.
"""
from __future__ import annotations

KPI_LABELS = {
    "cout_total": ("Coût total", "TND"), "cout_approvisionnement": ("Coût d'approvisionnement", "TND"),
    "cout_production": ("Coût de production", "TND"), "cout_transport": ("Coût de transport", "TND"),
    "cout_stockage": ("Coût de stockage et plateformes", "TND"), "cout_rupture": ("Coût de rupture", "TND"),
    "cout_peremption": ("Coût de péremption", "TND"), "penalites": ("Pénalités (écarts, retards, stock de sécurité)", "TND"),
    "taux_service": ("Taux de satisfaction de la demande", "%"), "ruptures_u": ("Quantités non servies", "u"),
    "perimes_u": ("Produits périmés", "u"), "stock_moyen_u": ("Stock moyen", "u"),
    "utilisation_lignes": ("Utilisation des lignes (jours actifs)", "%"),
    "utilisation_plateformes": ("Utilisation des plateformes (pointe)", "%"),
    "utilisation_froid_max": ("Utilisation maximale des chambres froides", "%"),
    "plateformes_ouvertes": ("Plateformes ouvertes", "-"), "heures_sup_h": ("Heures supplémentaires", "h"),
    "lancements": ("Lancements de production", "-"), "lait_collecte_l": ("Lait collecté", "L"),
    "poudre_kg": ("Poudre de lait utilisée", "kg"),
    "km_tournees_jour": ("Distance des tournées (jour représentatif)", "km"),
    "distance_totale_km": ("Distance totale estimée sur l'horizon", "km"),
    "vehicules_utilises": ("Véhicules utilisés (jour représentatif)", "-"),
    "remplissage_moyen": ("Taux de remplissage moyen des véhicules", "%"),
    "co2_total_kg": ("Émissions estimées de CO₂ sur l'horizon", "kg"),
    "retard_total_min": ("Retards cumulés (jour représentatif)", "min"),
}

PCT = {"taux_service", "utilisation_lignes", "utilisation_plateformes", "utilisation_froid_max", "remplissage_moyen"}


def consolidate(data, modules: dict) -> dict[str, float]:
    k: dict[str, float] = {}
    H = len(data.days)
    m3, m1, m2, m4 = modules.get("M3"), modules.get("M1_passe2") or modules.get("M1_passe1"), modules.get("M2"), modules.get("M4")
    pen = 0.0
    if m1 and m1.ok:
        c = m1.components
        k["cout_approvisionnement"] = sum(v for n, v in c.items() if n != "penalite_ecart")
        pen += c.get("penalite_ecart", 0.0)
        k["lait_collecte_l"] = m1.kpis.get("lait_collecte_l", 0.0)
        k["poudre_kg"] = m1.kpis.get("poudre_kg", 0.0)
    if m2 and m2.ok:
        c = m2.components
        k["cout_production"] = c["production_variable"] + c["lancements"] + c["activation_lignes"] + c["heures_sup"]
        k["cout_stockage"] = c["stockage"]
        k["cout_rupture"] = c["rupture"]
        k["cout_peremption"] = c["peremption"]
        pen += c["stock_securite"]
        k["cout_transport"] = c["transfert_plateformes"]
        for n in ("taux_service", "ruptures_u", "perimes_u", "stock_moyen_u", "utilisation_lignes",
                  "utilisation_froid_max", "heures_sup_h", "lancements"):
            k[n] = m2.kpis.get(n, 0.0)
        pal_km = c["transfert_plateformes"] / max(data.param("trunk_cost_pal_km"), 1e-9)
        k["co2_total_kg"] = pal_km * data.param("trunk_co2_kg_pal_km")
    if m3 and m3.ok:
        c = m3.components
        k["cout_stockage"] = k.get("cout_stockage", 0.0) + H * (c["fixe_plateformes"] + c["modules_froid"] + c["manutention"])
        k["plateformes_ouvertes"] = m3.kpis["plateformes_ouvertes"]
        s = m3.tables["sites"]
        k["utilisation_plateformes"] = float(s.loc[s.open == 1, "utilization"].mean())
    if m4 and m4.ok and m4.kpis:
        orders = m4.tables["orders"]
        dem = data["demand"]
        dem = dem[dem["day"].isin(data.days)].merge(data["products"][["product_id", "kg_per_unit"]], on="product_id")
        kg_h = float((dem["qty"] * dem["kg_per_unit"]).sum())
        kg_day = float(orders["kg"].sum()) if not orders.empty else 0.0
        factor = kg_h / kg_day if kg_day else H
        k["facteur_extrapolation"] = factor
        k["cout_transport"] = k.get("cout_transport", 0.0) + factor * (m4.components["km_vehicules"] + m4.components["fixe_vehicules"])
        pen += factor * m4.components.get("retards", 0.0)
        k["km_tournees_jour"] = m4.kpis["km_tournees"]
        k["vehicules_utilises"] = m4.kpis["vehicules_utilises"]
        k["remplissage_moyen"] = m4.kpis["remplissage_moyen"]
        k["retard_total_min"] = m4.kpis["retard_total_min"]
        k["co2_total_kg"] = k.get("co2_total_kg", 0.0) + factor * m4.kpis["co2_tournees_kg"]
        k["distance_totale_km"] = factor * m4.kpis["km_tournees"]
    k["penalites"] = pen
    k["cout_total"] = sum(k.get(n, 0.0) for n in ("cout_approvisionnement", "cout_production", "cout_transport",
                                                  "cout_stockage", "cout_rupture", "cout_peremption"))
    return k
