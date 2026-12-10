"""Schémas des tables d'entrée de RTLait.

Chaque table est décrite par ses colonnes (type, obligatoire, bornes), sa clé
et ses références vers d'autres tables. Le validateur s'appuie uniquement sur
ces descriptions : ajouter une colonne ou une table se fait ici.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Col:
    dtype: str  # "str", "float", "int"
    required: bool = True
    min: float | None = None
    max: float | None = None
    description: str = ""


@dataclass(frozen=True)
class TableSchema:
    columns: dict[str, Col]
    key: tuple[str, ...]
    refs: dict[str, tuple[str, str]] = field(default_factory=dict)
    description: str = ""


S, F, I = "str", "float", "int"

SCHEMAS: dict[str, TableSchema] = {
    "suppliers": TableSchema(
        description="Centres de collecte de lait cru (données synthétiques)",
        key=("supplier_id",),
        columns={
            "supplier_id": Col(S),
            "name": Col(S),
            "lat": Col(F, min=30, max=38),
            "lon": Col(F, min=7, max=12),
            "price_tnd_l": Col(F, min=0, description="Prix d'achat du lait (TND/L)"),
            "fat_pct": Col(F, min=0, max=10, description="Matière grasse (%)"),
            "protein_pct": Col(F, min=0, max=10, description="Protéines (%)"),
            "acidity_dornic": Col(F, min=0, max=40, description="Acidité (°D)"),
            "reliability": Col(F, min=0, max=1, description="Part de la disponibilité réellement livrée"),
            "min_offtake_pct": Col(F, min=0, max=1, description="Part minimale d'enlèvement contractuelle"),
        },
    ),
    "supplier_availability": TableSchema(
        key=("supplier_id", "day"),
        refs={"supplier_id": ("suppliers", "supplier_id")},
        columns={
            "supplier_id": Col(S),
            "day": Col(I, min=1),
            "available_l": Col(F, min=0),
        },
    ),
    "products": TableSchema(
        key=("product_id",),
        columns={
            "product_id": Col(S),
            "name": Col(S),
            "family": Col(S, description="Famille de lait de M1 (LAIT, YAOURT, LBEN, FROMAGE, CREME)"),
            "temp_class": Col(S, description="FROID ou AMBIANT"),
            "unit": Col(S),
            "shelf_life_d": Col(I, min=1),
            "min_residual_life_d": Col(I, min=0),
            "milk_per_unit": Col(F, min=0, description="Lait standardisé (ou crème) par unité (L/u)"),
            "pallet_per_unit": Col(F, min=0),
            "kg_per_unit": Col(F, min=0),
            "holding_cost": Col(F, min=0, description="TND/(u·j)"),
            "waste_cost": Col(F, min=0, description="TND/u"),
            "shortage_penalty": Col(F, min=0, description="TND/u"),
            "priority": Col(F, min=0),
            "safety_stock": Col(F, min=0),
        },
    ),
    "quality_specs": TableSchema(
        key=("family", "attribute"),
        columns={
            "family": Col(S),
            "attribute": Col(S),
            "min_pct": Col(F, min=0),
            "max_pct": Col(F, min=0),
        },
    ),
    "families": TableSchema(
        key=("family",),
        columns={
            "family": Col(S),
            "max_acidity": Col(F, min=0),
            "powder_max_share": Col(F, min=0, max=1),
        },
    ),
    "lines": TableSchema(
        key=("line_id",),
        columns={
            "line_id": Col(S),
            "name": Col(S),
            "regular_h": Col(F, min=0, max=24),
            "max_overtime_h": Col(F, min=0, max=24),
            "overtime_cost": Col(F, min=0),
            "fixed_cost_day": Col(F, min=0),
            "max_setups_day": Col(I, min=1),
        },
    ),
    "line_products": TableSchema(
        key=("line_id", "product_id"),
        refs={"line_id": ("lines", "line_id"), "product_id": ("products", "product_id")},
        columns={
            "line_id": Col(S),
            "product_id": Col(S),
            "rate_u_h": Col(F, min=0.0001),
            "setup_h": Col(F, min=0),
            "setup_cost": Col(F, min=0),
            "lot_min": Col(F, min=0),
            "lot_max": Col(F, min=0),
            "var_cost": Col(F, min=0),
        },
    ),
    "line_calendar": TableSchema(
        key=("line_id", "day"),
        refs={"line_id": ("lines", "line_id")},
        columns={"line_id": Col(S), "day": Col(I, min=1), "availability": Col(F, min=0, max=1)},
    ),
    "cold_rooms": TableSchema(
        key=("temp_class",),
        columns={"temp_class": Col(S), "capacity_pal": Col(F, min=0)},
    ),
    "initial_stock": TableSchema(
        key=("product_id", "age_d"),
        refs={"product_id": ("products", "product_id")},
        columns={"product_id": Col(S), "age_d": Col(I, min=0), "qty": Col(F, min=0)},
    ),
    "platforms": TableSchema(
        key=("platform_id",),
        columns={
            "platform_id": Col(S),
            "name": Col(S),
            "lat": Col(F, min=30, max=38),
            "lon": Col(F, min=7, max=12),
            "is_plant": Col(I, min=0, max=1),
            "fixed_cost_day": Col(F, min=0),
            "invest_tnd": Col(F, min=0),
            "base_cap_pal": Col(F, min=0),
            "module_cap_pal": Col(F, min=0),
            "module_cost_day": Col(F, min=0),
            "module_invest_tnd": Col(F, min=0),
            "max_modules": Col(I, min=0),
            "handling_cost": Col(F, min=0, description="TND/palette"),
            "available": Col(I, min=0, max=1),
        },
    ),
    "zones": TableSchema(
        key=("zone_id",),
        columns={"zone_id": Col(S), "name": Col(S), "lat": Col(F, min=30, max=38), "lon": Col(F, min=7, max=12)},
    ),
    "clients": TableSchema(
        key=("client_id",),
        refs={"zone_id": ("zones", "zone_id")},
        columns={
            "client_id": Col(S),
            "name": Col(S),
            "zone_id": Col(S),
            "lat": Col(F, min=30, max=38),
            "lon": Col(F, min=7, max=12),
            "tw_open_min": Col(I, min=0, max=1440),
            "tw_close_min": Col(I, min=0, max=1440),
            "service_min": Col(I, min=0),
            "priority": Col(F, min=0),
        },
    ),
    "demand": TableSchema(
        key=("client_id", "product_id", "day"),
        refs={"client_id": ("clients", "client_id"), "product_id": ("products", "product_id")},
        columns={"client_id": Col(S), "product_id": Col(S), "day": Col(I, min=1), "qty": Col(F, min=0)},
    ),
    "vehicles": TableSchema(
        key=("vehicle_type",),
        columns={
            "vehicle_type": Col(S),
            "name": Col(S),
            "refrigerated": Col(I, min=0, max=1),
            "capacity_kg": Col(F, min=1),
            "cost_km": Col(F, min=0),
            "fixed_cost_day": Col(F, min=0),
            "speed_kmh": Col(F, min=1),
            "co2_kg_km": Col(F, min=0),
            "count_per_platform": Col(I, min=0),
        },
    ),
    "parameters": TableSchema(
        key=("key",),
        columns={"key": Col(S), "value": Col(F), "unit": Col(S, required=False), "description": Col(S, required=False)},
    ),
}

# Paramètres globaux attendus dans la table "parameters" (valeur par défaut si absent).
DEFAULT_PARAMETERS: dict[str, tuple[float, str, str]] = {
    "plant_lat": (36.73, "deg", "Latitude de l'usine (fictive)"),
    "plant_lon": (9.18, "deg", "Longitude de l'usine (fictive)"),
    "detour_factor": (1.3, "-", "Facteur de détour route / vol d'oiseau (hypothèse)"),
    "collection_cost_l_km": (0.0004, "TND/(L.km)", "Coût de collecte du lait cru"),
    "milk_plan_margin": (0.10, "-", "Marge du plan de lait de la 1re passe de M1 (flexibilité laissée à M2)"),
    "reception_capacity_l": (76000, "L/j", "Capacité de réception de l'usine"),
    "cream_fat_pct": (40, "%", "Matière grasse de la crème"),
    "cream_protein_pct": (2, "%", "Protéines de la crème"),
    "cream_value_tnd_l": (4.0, "TND/L", "Valeur de la crème vendue"),
    "cream_purchase_tnd_l": (6.0, "TND/L", "Prix de la crème achetée à l'extérieur"),
    "powder_protein_pct": (34, "%", "Protéines de la poudre de lait écrémé"),
    "powder_fat_pct": (1, "%", "Matière grasse de la poudre"),
    "powder_cost_tnd_kg": (9.0, "TND/kg", "Prix de la poudre"),
    "powder_stock_kg": (600, "kg/j", "Poudre disponible par jour"),
    "surplus_value_tnd_l": (0.9, "TND/L", "Prix de revente du lait excédentaire"),
    "unmet_milk_penalty": (50.0, "TND/L", "Pénalité de besoin en lait non couvert (écart)"),
    "safety_stock_penalty": (0.5, "TND/u", "Pénalité de déficit de stock de sécurité"),
    "min_service_rate": (0.0, "-", "Taux de service minimal imposé (contrainte epsilon)"),
    "trunk_cost_pal_km": (0.08, "TND/(pal.km)", "Coût du transfert usine -> plateforme"),
    "lastmile_cost_pal_km": (0.25, "TND/(pal.km)", "Coût estimé du dernier kilomètre (M3 uniquement)"),
    "trunk_co2_kg_pal_km": (0.03, "kg/(pal.km)", "Émissions du transfert massifié (hypothèse)"),
    "cold_radius_min": (180, "min", "Délai maximal plateforme -> zone (chaîne du froid)"),
    "network_speed_kmh": (60, "km/h", "Vitesse moyenne pour le rayon de froid"),
    "min_platforms": (1, "-", "Nombre minimal de plateformes"),
    "max_platforms": (4, "-", "Nombre maximal de plateformes (usine comprise)"),
    "invest_budget_tnd": (2_500_000, "TND", "Budget d'investissement logistique"),
    "peak_factor": (1.0, "-", "Multiplicateur de la demande de pointe pour M3"),
    "depot_open_min": (300, "min", "Ouverture des plateformes (5h00)"),
    "max_shift_min": (600, "min", "Amplitude maximale d'un chauffeur"),
    "cold_max_min": (300, "min", "Durée maximale départ -> livraison d'un produit frais"),
    "max_clients_route": (6, "-", "Nombre maximal de clients par tournée"),
    "late_penalty_min": (2.0, "TND/min", "Pénalité de retard (fenêtres souples)"),
    "cluster_size": (7, "-", "Clients maximum par instance de tournées (licence restreinte)"),
    "rep_day": (1, "-", "Jour représentatif pour les tournées"),
    "horizon_days": (14, "j", "Nombre de jours planifiés (<= jours de la demande)"),
    "time_limit_s": (60, "s", "Limite de temps du solveur par modèle"),
    "mip_gap": (0.002, "-", "Écart d'optimalité relatif accepté"),
}
