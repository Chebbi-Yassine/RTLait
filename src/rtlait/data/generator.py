"""Générateur de jeux de données SYNTHÉTIQUES à graine fixe.

Toutes les valeurs (prix, qualités, demandes, capacités, coûts) sont des
hypothèses d'ordre de grandeur, non officielles. Seuls les noms de villes et
leurs coordonnées approximatives correspondent à des lieux réels ; les centres
de collecte, l'usine et les clients sont fictifs.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .loader import Dataset
from .schemas import DEFAULT_PARAMETERS

# Villes (coordonnées approximatives)
CITIES = {
    "TUN": ("Tunis", 36.806, 10.181), "ARI": ("Ariana", 36.862, 10.195),
    "BAR": ("Ben Arous", 36.753, 10.219), "BIZ": ("Bizerte", 37.274, 9.873),
    "NAB": ("Nabeul", 36.456, 10.737), "SOU": ("Sousse", 35.825, 10.636),
    "MON": ("Monastir", 35.778, 10.826), "SFX": ("Sfax", 34.740, 10.760),
    "KAI": ("Kairouan", 35.678, 10.096), "BEJ": ("Béja", 36.725, 9.182),
    "JEN": ("Jendouba", 36.501, 8.780), "GAB": ("Gabès", 33.881, 10.098),
}
ZONE_SHARE = {"TUN": .16, "ARI": .09, "BAR": .09, "BIZ": .07, "NAB": .09, "SOU": .09,
              "MON": .07, "SFX": .12, "KAI": .07, "BEJ": .04, "JEN": .05, "GAB": .06}

SUPPLIERS = [  # id, nom fictif, lat, lon, disponibilité de base (L/j)
    ("CC01", "Centre de collecte Béja Nord (fictif)", 36.78, 9.20, 12000),
    ("CC02", "Centre de collecte Mateur (fictif)", 37.04, 9.66, 11000),
    ("CC03", "Centre de collecte Jendouba (fictif)", 36.50, 8.78, 10000),
    ("CC04", "Centre de collecte Bou Salem (fictif)", 36.61, 8.97, 9000),
    ("CC05", "Centre de collecte Siliana (fictif)", 36.08, 9.37, 8000),
    ("CC06", "Centre de collecte Zaghouan (fictif)", 36.40, 10.14, 9000),
    ("CC07", "Centre de collecte Mornag (fictif)", 36.68, 10.29, 10000),
    ("CC08", "Centre de collecte Kairouan (fictif)", 35.68, 10.10, 11000),
    ("CC09", "Centre de collecte Sidi Bouzid (fictif)", 35.04, 9.48, 9000),
    ("CC10", "Centre de collecte Mahdia (fictif)", 35.50, 11.06, 8000),
    ("CC11", "Centre de collecte Nabeul (fictif)", 36.45, 10.70, 8000),
    ("CC12", "Centre de collecte Sfax (fictif)", 34.74, 10.70, 9000),
    ("CC13", "Centre de collecte Kef (fictif)", 36.17, 8.71, 7000),
    ("CC14", "Centre de collecte Bizerte (fictif)", 37.27, 9.86, 8000),
]

PRODUCTS = [  # id, nom, famille, classe, unité, SL, RSL, lait/u, pal/u, kg/u, stock, péremption, rupture, priorité, SS, demande/j
    ("LP", "Lait pasteurisé demi-écrémé 1 L", "LAIT", "FROID", "L", 3, 2, 1.0, 1 / 600, 1.03, 0.010, 1.6, 4.0, 1.0, 1500, 18000),
    ("UHT", "Lait UHT demi-écrémé 1 L", "LAIT", "AMBIANT", "L", 90, 30, 1.0, 1 / 720, 1.04, 0.004, 1.8, 3.5, 0.8, 4000, 14000),
    ("YA", "Yaourt nature (kg)", "YAOURT", "FROID", "kg", 21, 10, 1.0, 1 / 500, 1.0, 0.012, 3.0, 6.0, 1.0, 600, 6000),
    ("LB", "Lben 1 L", "LBEN", "FROID", "L", 5, 3, 1.0, 1 / 600, 1.03, 0.010, 1.5, 4.0, 0.9, 400, 5000),
    ("FF", "Fromage frais (kg)", "FROMAGE", "FROID", "kg", 10, 5, 5.0, 1 / 400, 1.0, 0.030, 9.0, 15.0, 0.8, 150, 1500),
    ("BE", "Beurre (kg)", "CREME", "FROID", "kg", 60, 20, 2.2, 1 / 500, 1.0, 0.020, 12.0, 18.0, 0.7, 80, 400),
]

FAMILIES = pd.DataFrame([
    {"family": "LAIT", "max_acidity": 18, "powder_max_share": 0.0},
    {"family": "YAOURT", "max_acidity": 18, "powder_max_share": 0.05},
    {"family": "LBEN", "max_acidity": 20, "powder_max_share": 0.0},
    {"family": "FROMAGE", "max_acidity": 17.5, "powder_max_share": 0.0},
    {"family": "CREME", "max_acidity": 20, "powder_max_share": 0.0},
])
SPECS = pd.DataFrame([
    ("LAIT", "MG", 1.5, 1.8), ("LAIT", "PROT", 2.9, 10),
    ("YAOURT", "MG", 2.8, 3.5), ("YAOURT", "PROT", 3.5, 10),
    ("LBEN", "MG", 1.0, 2.0), ("LBEN", "PROT", 2.9, 10),
    ("FROMAGE", "MG", 3.3, 4.5), ("FROMAGE", "PROT", 3.1, 10),
], columns=["family", "attribute", "min_pct", "max_pct"])

LINES = pd.DataFrame([
    ("PAST", "Pasteurisation et conditionnement", 16, 4, 60, 400, 2),
    ("UHT", "Stérilisation UHT", 16, 4, 60, 500, 1),
    ("FERM", "Fermentation (yaourt)", 16, 4, 60, 350, 1),
    ("FROM", "Fromagerie et beurrerie", 16, 4, 60, 300, 2),
], columns=["line_id", "name", "regular_h", "max_overtime_h", "overtime_cost", "fixed_cost_day", "max_setups_day"])

LINE_PRODUCTS = pd.DataFrame([
    ("PAST", "LP", 4000, 0.5, 150, 3000, 40000, 0.10),
    ("PAST", "LB", 2500, 0.5, 150, 1500, 20000, 0.14),
    ("UHT", "UHT", 2500, 1.0, 300, 5000, 40000, 0.16),
    ("FERM", "YA", 800, 1.0, 250, 2000, 12000, 0.35),
    ("FROM", "FF", 200, 1.0, 200, 400, 3000, 0.90),
    ("FROM", "BE", 100, 1.0, 200, 200, 1500, 1.10),
], columns=["line_id", "product_id", "rate_u_h", "setup_h", "setup_cost", "lot_min", "lot_max", "var_cost"])

PLATFORMS = [  # id, ville, plante?, coût fixe/j, invest, cap base, module cap, module coût/j, module invest, max modules, manutention
    ("P0", "BEJ", 1, 0, 0, 20, 10, 100, 150000, 2, 1.0),
    ("P1", "BAR", 0, 900, 900000, 40, 15, 120, 180000, 3, 1.5),
    ("P2", "BIZ", 0, 600, 600000, 20, 10, 110, 150000, 2, 1.5),
    ("P3", "NAB", 0, 650, 650000, 20, 10, 110, 150000, 2, 1.5),
    ("P4", "SOU", 0, 750, 750000, 30, 15, 120, 180000, 2, 1.5),
    ("P5", "SFX", 0, 750, 750000, 30, 15, 120, 180000, 2, 1.5),
    ("P6", "KAI", 0, 550, 550000, 20, 10, 100, 150000, 2, 1.5),
    ("P7", "GAB", 0, 600, 600000, 20, 10, 110, 150000, 2, 1.5),
]

VEHICLES = pd.DataFrame([
    ("FR8", "Camion frigorifique 8 t", 1, 6000, 1.10, 180, 50, 0.95, 3),
    ("FR3", "Fourgon frigorifique 3,5 t", 1, 1500, 0.70, 110, 60, 0.45, 2),
    ("ISO3", "Fourgon isotherme 3,5 t", 0, 1500, 0.60, 90, 60, 0.38, 1),
], columns=["vehicle_type", "name", "refrigerated", "capacity_kg", "cost_km", "fixed_cost_day",
            "speed_kmh", "co2_kg_km", "count_per_platform"])

WEEK = [1.00, 0.95, 0.95, 1.00, 1.10, 1.20, 0.90]

SIZES = {
    "petit": dict(n_sup=4, zones=["TUN", "BAR", "BIZ", "BEJ", "SOU", "NAB"], clients_per_zone=2, days=7,
                  platforms=["P0", "P1", "P2", "P4"], scale=0.5, max_platforms=3),
    "moyen": dict(n_sup=8, zones=list(CITIES), clients_per_zone=3, days=14,
                  platforms=[p[0] for p in PLATFORMS], scale=1.0, max_platforms=4),
    "grand": dict(n_sup=14, zones=list(CITIES), clients_per_zone=6, days=28,
                  platforms=[p[0] for p in PLATFORMS], scale=1.4, max_platforms=6),
}


def generate(size: str = "moyen", seed: int = 42) -> Dataset:
    cfg = SIZES[size]
    rng = np.random.default_rng(seed)
    days = list(range(1, cfg["days"] + 1))
    scale = cfg["scale"]

    # Fournisseurs
    sup_rows, avail_rows = [], []
    for sid, name, lat, lon, base in SUPPLIERS[: cfg["n_sup"]]:
        base_s = base * scale * (14 / max(cfg["n_sup"], 1)) / (14 / 8)  # capacité totale ~ constante par taille
        sup_rows.append({
            "supplier_id": sid, "name": name, "lat": lat, "lon": lon,
            "price_tnd_l": round(float(rng.uniform(1.22, 1.45)), 3),
            "fat_pct": round(float(rng.uniform(3.1, 4.1)), 2),
            "protein_pct": round(float(rng.uniform(3.0, 3.4)), 2),
            "acidity_dornic": 18.6 if sid == "CC05" else round(float(rng.uniform(15, 17.2)), 1),
            "reliability": round(float(rng.uniform(0.85, 0.98)), 2),
            "min_offtake_pct": 0.6,
        })
        for d in days:
            avail_rows.append({"supplier_id": sid, "day": d,
                               "available_l": round(base_s * float(rng.uniform(0.92, 1.08)))})

    products = pd.DataFrame([{
        "product_id": p[0], "name": p[1], "family": p[2], "temp_class": p[3], "unit": p[4],
        "shelf_life_d": p[5], "min_residual_life_d": p[6], "milk_per_unit": p[7],
        "pallet_per_unit": round(p[8], 6), "kg_per_unit": p[9], "holding_cost": p[10], "waste_cost": p[11],
        "shortage_penalty": p[12], "priority": p[13], "safety_stock": round(p[14] * scale),
    } for p in PRODUCTS])
    base_demand = {p[0]: p[15] * scale for p in PRODUCTS}

    zones = pd.DataFrame([{"zone_id": z, "name": CITIES[z][0], "lat": CITIES[z][1], "lon": CITIES[z][2]}
                          for z in cfg["zones"]])
    share_total = sum(ZONE_SHARE[z] for z in cfg["zones"])

    clients, demand = [], []
    weights = {1: [1.0], 2: [0.6, 0.4], 3: [0.5, 0.3, 0.2]}
    for z in cfg["zones"]:
        n = cfg["clients_per_zone"]
        w = weights.get(n, list(np.full(n, 1 / n)))
        _, zlat, zlon = CITIES[z]
        for k in range(n):
            cid = f"{z}{k + 1:02d}"
            kind = ["Grande surface", "Grossiste", "Supérette"][k % 3]
            open_min = int(rng.choice([360, 420, 480, 540]))
            clients.append({
                "client_id": cid, "name": f"{kind} {CITIES[z][0]} {k + 1} (fictif)", "zone_id": z,
                "lat": round(zlat + float(rng.normal(0, 0.04)), 4), "lon": round(zlon + float(rng.normal(0, 0.04)), 4),
                "tw_open_min": open_min, "tw_close_min": open_min + int(rng.choice([180, 240, 300])),
                "service_min": 20, "priority": 1.0,
            })
            for d in days:
                f = WEEK[(d - 1) % 7]
                for pid, q in base_demand.items():
                    qty = q * ZONE_SHARE[z] / share_total * w[k] * f * float(rng.uniform(0.95, 1.05))
                    demand.append({"client_id": cid, "product_id": pid, "day": d, "qty": round(qty)})

    plat = []
    for pid, city, is_plant, fc, inv, cap, mcap, mcost, minv, mmax, hand in PLATFORMS:
        if pid not in cfg["platforms"]:
            continue
        name = "Usine (fictive), " + CITIES[city][0] if is_plant else "Plateforme " + CITIES[city][0]
        plat.append({"platform_id": pid, "name": name, "lat": CITIES[city][1], "lon": CITIES[city][2],
                     "is_plant": is_plant, "fixed_cost_day": fc, "invest_tnd": inv,
                     "base_cap_pal": round(cap * scale, 1), "module_cap_pal": round(mcap * scale, 1),
                     "module_cost_day": mcost, "module_invest_tnd": minv, "max_modules": mmax,
                     "handling_cost": hand, "available": 1})

    cal = pd.DataFrame([{"line_id": l, "day": d, "availability": 1.0} for l in LINES["line_id"] for d in days])
    lp = LINE_PRODUCTS.copy()
    lp["lot_min"] = (lp["lot_min"] * scale).round()
    cold = pd.DataFrame([{"temp_class": "FROID", "capacity_pal": round(120 * scale)},
                         {"temp_class": "AMBIANT", "capacity_pal": round(150 * scale)}])
    init = pd.DataFrame([{"product_id": "UHT", "age_d": 5, "qty": round(8000 * scale)},
                         {"product_id": "YA", "age_d": 2, "qty": round(1500 * scale)},
                         {"product_id": "BE", "age_d": 5, "qty": round(300 * scale)}])

    params = []
    for k, (v, unit, desc) in DEFAULT_PARAMETERS.items():
        params.append({"key": k, "value": float(v), "unit": unit, "description": desc})
    params = pd.DataFrame(params)
    params.loc[params["key"] == "horizon_days", "value"] = float(cfg["days"])
    params.loc[params["key"] == "max_platforms", "value"] = float(cfg["max_platforms"])
    params.loc[params["key"] == "reception_capacity_l", "value"] = round(76000 * scale)
    params.loc[params["key"] == "powder_stock_kg", "value"] = round(600 * scale)

    tables = {
        "suppliers": pd.DataFrame(sup_rows), "supplier_availability": pd.DataFrame(avail_rows),
        "products": products, "quality_specs": SPECS.copy(), "families": FAMILIES.copy(),
        "lines": LINES.copy(), "line_products": lp, "line_calendar": cal, "cold_rooms": cold,
        "initial_stock": init, "platforms": pd.DataFrame(plat), "zones": zones,
        "clients": pd.DataFrame(clients), "demand": pd.DataFrame(demand), "vehicles": VEHICLES.copy(),
        "parameters": params,
    }
    return Dataset(tables, f"synthetique-{size}")
