"""M3 — Localisation des plateformes frigorifiques et affectation des zones (PLNE).

Ensembles : J sites candidats (dont l'usine), I zones.
Variables : o_j ∈ {0,1} ouverture, n_j ∈ Z+ modules de froid, a_ij ∈ {0,1} affectation.
min Σ_j (F_j o_j + cm_j n_j) + Σ_ij (c_tr δ0_j + c_lm δ_ji + cop_j) d_i a_ij
s.c. (1) Σ_j a_ij = 1                       affectation unique
     (2) a_ij ≤ o_j                          site ouvert (forme désagrégée)
     (3) a_ij = 0 si τ_ji > τmax             rayon de la chaîne du froid
     (4) Σ_i d_i a_ij ≤ Cap_j o_j + κ_j n_j  capacité de transit [pal/j]
     (5) n_j ≤ n̄_j o_j
     (6) p- ≤ Σ_j o_j ≤ p+
     (7) Σ_j (Inv_j o_j + Inv_m n_j) ≤ B     budget (sac à dos)
     (8) o_j ≤ av_j ; o_usine = 1 si disponible
Tous les coûts sont journaliers (équivalent par jour).
"""
from __future__ import annotations

import gurobipy as gp
import pandas as pd
from gurobipy import GRB

from ..data.distances import road_km
from .base import OptimizationModule, split_name


def zone_peak_pallets(data) -> pd.Series:
    """Demande de pointe par zone, tous produits, en palettes par jour."""
    dem = data["demand"]
    dem = dem[dem["day"].isin(data.days)]
    dem = dem.merge(data["clients"][["client_id", "zone_id"]], on="client_id")
    dem = dem.merge(data["products"][["product_id", "pallet_per_unit"]], on="product_id")
    dem["pal"] = dem["qty"] * dem["pallet_per_unit"]
    per_day = dem.groupby(["zone_id", "day"])["pal"].sum()
    return per_day.groupby("zone_id").max() * data.param("peak_factor")


class LocationModel(OptimizationModule):
    name = "M3"
    label = "Localisation des plateformes et affectation"
    problem_class = "PLNE"

    def _prepare(self):
        d = self.data
        self.P = d["platforms"].set_index("platform_id")
        self.Z = d["zones"].set_index("zone_id")
        self.dem = zone_peak_pallets(d).reindex(self.Z.index).fillna(0.0)
        det = d.param("detour_factor")
        plat, plon = d.param("plant_lat"), d.param("plant_lon")
        self.d0 = {j: 0.0 if r.is_plant else road_km(plat, plon, r.lat, r.lon, det) for j, r in self.P.iterrows()}
        self.dist = {(j, i): road_km(self.P.at[j, "lat"], self.P.at[j, "lon"], self.Z.at[i, "lat"], self.Z.at[i, "lon"], det)
                     for j in self.P.index for i in self.Z.index}
        speed = d.param("network_speed_kmh")
        rmax = d.param("cold_radius_min")
        self.reach = {(j, i) for (j, i), km in self.dist.items() if km / speed * 60 <= rmax}

    def precheck(self) -> list[str]:
        self._prepare()
        avail = set(self.P.index[self.P["available"] == 1])
        msgs = []
        for i in self.Z.index:
            if not any((j, i) in self.reach for j in avail):
                msgs.append(f"La zone {self.Z.at[i, 'name']} n'est atteignable par aucune plateforme disponible "
                            f"dans le délai de froid ({self.data.param('cold_radius_min'):.0f} min).")
        return msgs

    def build(self) -> None:
        d, m, P = self.data, self.model, self.P
        J, I = list(P.index), list(self.Z.index)
        arcs = [(i, j) for i in I for j in J if (j, i) in self.reach]
        self.o = m.addVars(J, vtype=GRB.BINARY, name="o")
        self.n = m.addVars(J, vtype=GRB.INTEGER, lb=0, name="n")
        self.a = m.addVars(arcs, vtype=GRB.BINARY, name="a")
        o, n, a = self.o, self.n, self.a
        m.addConstrs((a.sum(i, "*") == 1 for i in I), name="affect")
        m.addConstrs((a[i, j] <= o[j] for (i, j) in arcs), name="ouvert")
        m.addConstrs((gp.quicksum(self.dem[i] * a[i, j] for i in I if (i, j) in a)
                      <= P.at[j, "base_cap_pal"] * o[j] + P.at[j, "module_cap_pal"] * n[j] for j in J), name="cap")
        m.addConstrs((n[j] <= int(P.at[j, "max_modules"]) * o[j] for j in J), name="modules")
        m.addConstr(o.sum() >= d.param("min_platforms"), name="nb_min")
        m.addConstr(o.sum() <= d.param("max_platforms"), name="nb_max")
        m.addConstr(gp.quicksum(P.at[j, "invest_tnd"] * o[j] + P.at[j, "module_invest_tnd"] * n[j] for j in J)
                    <= d.param("invest_budget_tnd"), name="budget")
        for j in J:
            if P.at[j, "available"] == 0:
                m.addConstr(o[j] == 0, name=f"indispo[{j}]")
            elif P.at[j, "is_plant"] == 1:
                m.addConstr(o[j] == 1, name=f"usine[{j}]")
        ct, clm = d.param("trunk_cost_pal_km"), d.param("lastmile_cost_pal_km")
        self.components = {
            "fixe_plateformes": gp.quicksum(P.at[j, "fixed_cost_day"] * o[j] for j in J),
            "modules_froid": gp.quicksum(P.at[j, "module_cost_day"] * n[j] for j in J),
            "transfert_estime": gp.quicksum(ct * self.d0[j] * self.dem[i] * a[i, j] for (i, j) in arcs),
            "dernier_km_estime": gp.quicksum(clm * self.dist[j, i] * self.dem[i] * a[i, j] for (i, j) in arcs),
            "manutention": gp.quicksum(P.at[j, "handling_cost"] * self.dem[i] * a[i, j] for (i, j) in arcs),
        }
        self.criteria = {
            "km": gp.quicksum((self.d0[j] + self.dist[j, i]) * self.dem[i] * a[i, j] for (i, j) in arcs),
            "co2": gp.quicksum(d.param("trunk_co2_kg_pal_km") * (self.d0[j] + self.dist[j, i]) * self.dem[i] * a[i, j]
                               for (i, j) in arcs),
        }

    def describe_constraint(self, cname: str) -> str:
        base, idx = split_name(cname)
        lab = {"affect": "chaque zone doit être affectée à une plateforme ({})",
               "ouvert": "affectation seulement à un site ouvert ({})",
               "cap": "capacité de transit de la plateforme {}",
               "modules": "nombre maximal de modules de froid ({})",
               "nb_min": "nombre minimal de plateformes", "nb_max": "nombre maximal de plateformes",
               "budget": "budget d'investissement", "indispo": "site {} indisponible (scénario)",
               "usine": "l'usine {} sert toujours de plateforme"}
        return lab.get(base, cname).format(", ".join(idx))

    def extract(self):
        P = self.P
        sites, assign = [], []
        for j in P.index:
            load = sum(self.dem[i] * v.X for (i, jj), v in self.a.items() if jj == j)
            cap = P.at[j, "base_cap_pal"] * round(self.o[j].X) + P.at[j, "module_cap_pal"] * round(self.n[j].X)
            sites.append({"platform_id": j, "name": P.at[j, "name"], "lat": P.at[j, "lat"], "lon": P.at[j, "lon"],
                          "available": int(P.at[j, "available"]), "open": int(round(self.o[j].X)),
                          "modules": int(round(self.n[j].X)), "capacity_pal": cap, "load_pal": round(load, 2),
                          "utilization": round(load / cap, 3) if cap else 0.0, "dist_plant_km": self.d0[j]})
        for (i, j), v in self.a.items():
            if v.X > 0.5:
                assign.append({"zone_id": i, "zone": self.Z.at[i, "name"], "platform_id": j,
                               "platform": P.at[j, "name"], "dist_km": self.dist[j, i],
                               "peak_pal": round(self.dem[i], 2)})
        sites, assign = pd.DataFrame(sites), pd.DataFrame(assign)
        cmap = self.data["clients"][["client_id", "zone_id"]].merge(assign[["zone_id", "platform_id"]], on="zone_id")
        kpis = {"plateformes_ouvertes": int(sites["open"].sum()),
                "modules_installes": int(sites["modules"].sum()),
                "utilisation_moyenne_plateformes": float(sites.loc[sites.open == 1, "utilization"].mean())}
        return {"sites": sites, "assignment": assign, "client_platform": cmap}, kpis
