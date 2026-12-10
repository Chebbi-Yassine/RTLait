"""M2 — Planification de la production et des stocks (PLM).

Ensembles : K produits, L lignes, KL couples réalisables, T jours, J plateformes ouvertes (M3),
G_k âges du produit k (produits frais dont la durée de vie tient dans l'horizon).
Variables : X_klt ≥ 0 production ; z_klt ∈ {0,1} lancement ; y_lt ∈ {0,1} ligne active ; O_lt ≥ 0 heures sup. ;
I_kgt ≥ 0 stock par âge ; S_kgt ≥ 0 sorties par âge ; E_jkt ≥ 0 expéditions ; P_kt ≥ 0 périmés ;
U_jkt ≥ 0 ruptures ; δ_kt ≥ 0 déficit de stock de sécurité.
Contraintes (unités entre crochets) :
 (1) bilans de stock par âge ; P_kt = I_k,SL-1,t-1                                       [u]
 (2) S_kgt = 0 si g > SL_k − RSL_k  (durée de vie résiduelle exigée)                    [u]
 (3) Σ_g S_kgt = Σ_j E_jkt                                                              [u/j]
 (4) E_jkt + U_jkt = D_jkt                                                              [u/j]
 (5) Σ E_jkt ≥ α Σ D_jkt (service minimal, si α > 0)                                    [u]
 (6) Σ_k (X/ρ + τ z) ≤ α_lt H_l y_lt + O_lt ; O_lt ≤ Ō_l y_lt                           [h/j]
 (7) LMin z ≤ X ≤ M z, M = min(LMax, ρ(α H + Ō))                                         [u]
 (8) z ≤ y ; Σ_k z_klt ≤ N_l                                                             [-]
 (9) Σ_{k∈φ} β_k X_klt ≤ L_φt (lait standardisé ou crème fourni par M1)                 [L/j]
(10) Σ_{k∈θ} vol_k Σ_g I_kgt ≤ CAP_θ (chambres froides)                                 [pal]
(11) Σ_g I_kgt + δ_kt ≥ SS_k                                                             [u]
(12) Σ_k vol_k E_jkt ≤ KT_j (capacité de transit de la plateforme, M3)                  [pal/j]
"""
from __future__ import annotations

import gurobipy as gp
import pandas as pd
from gurobipy import GRB

from ..data.distances import road_km
from .base import OptimizationModule, split_name


def platform_demand(data, client_platform: pd.DataFrame | None) -> pd.DataFrame:
    dem = data["demand"]
    dem = dem[dem["day"].isin(data.days)]
    if client_platform is None:
        plant = data["platforms"].query("is_plant == 1")["platform_id"].iloc[0]
        dem = dem.assign(platform_id=plant)
    else:
        dem = dem.merge(client_platform[["client_id", "platform_id"]], on="client_id")
    return dem.groupby(["platform_id", "product_id", "day"], as_index=False)["qty"].sum()


class ProductionModel(OptimizationModule):
    name = "M2"
    label = "Planification de la production et des stocks"
    problem_class = "PLM"
    excluded_components = {"valorisation_lait"}
    # La valorisation du lait gonfle l'objectif : on resserre l'écart relatif pour que
    # l'écart absolu reste petit devant les coûts de rupture.
    gap_factor = 0.1

    def _prepare(self):
        d = self.data
        self.T = list(d.days)
        self.Kd = d["products"].set_index("product_id")
        self.K = list(self.Kd.index)
        self.Ld = d["lines"].set_index("line_id")
        self.LP = d["line_products"].set_index(["product_id", "line_id"])
        self.KL = list(self.LP.index)
        cal = d["line_calendar"]
        self.alpha = {(r.line_id, int(r.day)): float(r.availability) for r in cal.itertuples()}
        dem = platform_demand(d, self.upstream.get("client_platform"))
        self.J = sorted(dem["platform_id"].unique())
        self.D = {(r.platform_id, r.product_id, int(r.day)): float(r.qty) for r in dem.itertuples()}
        P = d["platforms"].set_index("platform_id")
        sites = self.upstream.get("sites")
        self.cap = {}
        for j in self.J:
            if sites is not None and j in set(sites["platform_id"]):
                self.cap[j] = float(sites.set_index("platform_id").at[j, "capacity_pal"])
            else:
                self.cap[j] = float(P.at[j, "base_cap_pal"] + P.at[j, "module_cap_pal"] * P.at[j, "max_modules"])
        det = d.param("detour_factor")
        self.d0 = {j: 0.0 if P.at[j, "is_plant"] else road_km(d.param("plant_lat"), d.param("plant_lon"),
                                                              P.at[j, "lat"], P.at[j, "lon"], det) for j in self.J}
        # Lait disponible (sortie de M1). Sans M1 : pas de limite.
        milk = self.upstream.get("milk_available")
        self.milk = None if milk is None else {(r.family, int(r.day)): float(r.standardized_l) for r in milk.itertuples()}
        cream = self.upstream.get("cream_available")
        self.cream = None if cream is None else {int(r.day): float(r.cream_l) for r in cream.itertuples()}
        self.milk_value = self.upstream.get("milk_value", {})
        H = len(self.T)
        self.aged = [k for k in self.K if int(self.Kd.at[k, "shelf_life_d"]) <= H]
        self.flat = [k for k in self.K if k not in self.aged]
        init = d["initial_stock"]
        self.init = {(r.product_id, int(r.age_d)): float(r.qty) for r in init.itertuples()}

    def precheck(self) -> list[str]:
        self._prepare()
        msgs = []
        for k in self.K:
            if not any(kk == k for kk, _ in self.KL):
                msgs.append(f"Le produit {k} n'a aucune ligne de production.")
        return msgs

    def build(self) -> None:
        d, m = self.data, self.model
        T, K, J, KL = self.T, self.K, self.J, self.KL
        Kd, Ld, LP = self.Kd, self.Ld, self.LP
        L = list(Ld.index)
        t0 = T[0]
        prev = {t: T[i - 1] for i, t in enumerate(T) if i > 0}

        self.X = m.addVars([(k, l, t) for (k, l) in KL for t in T], name="X")
        self.z = m.addVars([(k, l, t) for (k, l) in KL for t in T], vtype=GRB.BINARY, name="z")
        self.y = m.addVars(L, T, vtype=GRB.BINARY, name="y")
        self.O = m.addVars(L, T, name="O")
        self.E = m.addVars(J, K, T, name="E")
        self.U = m.addVars(J, K, T, name="U")
        self.dss = m.addVars(K, T, name="dSS")
        X, z, y, O, E, U = self.X, self.z, self.y, self.O, self.E, self.U

        SL = {k: int(Kd.at[k, "shelf_life_d"]) for k in K}
        RSL = {k: int(Kd.at[k, "min_residual_life_d"]) for k in K}
        ages = {k: range(SL[k]) for k in self.aged}
        self.I = m.addVars([(k, g, t) for k in self.aged for g in ages[k] for t in T], name="I")
        self.S = m.addVars([(k, g, t) for k in self.aged for g in ages[k] for t in T if g <= SL[k] - RSL[k]],
                           name="S")
        self.P = m.addVars(self.aged, T, name="P")
        self.Inv = m.addVars(self.flat, T, name="Inv")
        I, S, Pw, Inv = self.I, self.S, self.P, self.Inv

        prod = {(k, t): gp.LinExpr(gp.quicksum(X[k, l, t] for (kk, l) in KL if kk == k)) for k in K for t in T}
        ship = {(k, t): E.sum("*", k, t) for k in K for t in T}

        # (1)-(3) bilans
        for k in self.aged:
            for t in T:
                out0 = S[k, 0, t] if (k, 0, t) in S else 0
                m.addConstr(I[k, 0, t] == prod[k, t] - out0, name=f"stock_age[{k},0,{t}]")
                for g in ages[k]:
                    if g == 0:
                        continue
                    before = I[k, g - 1, prev[t]] if t in prev else self.init.get((k, g - 1), 0.0)
                    outg = S[k, g, t] if (k, g, t) in S else 0
                    m.addConstr(I[k, g, t] == before - outg, name=f"stock_age[{k},{g},{t}]")
                last = I[k, SL[k] - 1, prev[t]] if t in prev else self.init.get((k, SL[k] - 1), 0.0)
                m.addConstr(Pw[k, t] == last, name=f"peremption[{k},{t}]")
                m.addConstr(gp.quicksum(S[k, g, t] for g in ages[k] if (k, g, t) in S) == ship[k, t],
                            name=f"sorties[{k},{t}]")
        for k in self.flat:
            init_k = sum(q for (kk, _), q in self.init.items() if kk == k)
            for t in T:
                before = Inv[k, prev[t]] if t in prev else init_k
                m.addConstr(Inv[k, t] == before + prod[k, t] - ship[k, t], name=f"stock[{k},{t}]")
        stock = {(k, t): (gp.quicksum(I[k, g, t] for g in ages[k]) if k in self.aged else gp.LinExpr(Inv[k, t]))
                 for k in K for t in T}
        self.stock = stock

        # (4)-(5) demande et service
        for j in J:
            for k in K:
                for t in T:
                    m.addConstr(E[j, k, t] + U[j, k, t] == self.D.get((j, k, t), 0.0), name=f"demande[{j},{k},{t}]")
        alpha_min = d.param("min_service_rate")
        if alpha_min > 0:
            for k in K:
                tot = sum(v for (j, kk, t), v in self.D.items() if kk == k)
                m.addConstr(gp.quicksum(E[j, k, t] for j in J for t in T) >= alpha_min * tot, name=f"service_min[{k}]")

        # (6)-(8) lignes
        for l in L:
            Hreg, Omax = float(Ld.at[l, "regular_h"]), float(Ld.at[l, "max_overtime_h"])
            for t in T:
                a = self.alpha.get((l, t), 1.0)
                m.addConstr(gp.quicksum(X[k, ll, t] / LP.at[(k, ll), "rate_u_h"] + LP.at[(k, ll), "setup_h"] * z[k, ll, t]
                                        for (k, ll) in KL if ll == l) <= a * Hreg * y[l, t] + O[l, t], name=f"heures[{l},{t}]")
                m.addConstr(O[l, t] <= (Omax if a > 0 else 0.0) * y[l, t], name=f"heures_sup[{l},{t}]")
                m.addConstr(gp.quicksum(z[k, ll, t] for (k, ll) in KL if ll == l) <= int(Ld.at[l, "max_setups_day"]),
                            name=f"lancements[{l},{t}]")
        for (k, l) in KL:
            r = LP.loc[(k, l)]
            for t in T:
                a = self.alpha.get((l, t), 1.0)
                M = min(float(r.lot_max), float(r.rate_u_h) * (a * float(Ld.at[l, "regular_h"]) + float(Ld.at[l, "max_overtime_h"])))
                m.addConstr(X[k, l, t] <= max(M, 0.0) * z[k, l, t], name=f"lot_max[{k},{l},{t}]")
                m.addConstr(X[k, l, t] >= float(r.lot_min) * z[k, l, t], name=f"lot_min[{k},{l},{t}]")
                m.addConstr(z[k, l, t] <= y[l, t], name=f"ligne_active[{k},{l},{t}]")

        # (9) lait et crème de M1
        fam = Kd["family"].to_dict()
        beta = Kd["milk_per_unit"].to_dict()
        for t in T:
            for f in sorted(set(fam.values())):
                ks = [k for k in K if fam[k] == f]
                use = gp.quicksum(beta[k] * prod[k, t] for k in ks)
                if f == "CREME":
                    if self.cream is not None:
                        m.addConstr(use <= self.cream.get(t, 0.0), name=f"creme[{t}]")
                elif self.milk is not None:
                    m.addConstr(use <= self.milk.get((f, t), 0.0), name=f"lait[{f},{t}]")

        # (10)-(12) froid, stock de sécurité, plateformes
        cold = d["cold_rooms"].set_index("temp_class")["capacity_pal"].to_dict()
        for th, cap in cold.items():
            ks = [k for k in K if Kd.at[k, "temp_class"] == th]
            for t in T:
                m.addConstr(gp.quicksum(Kd.at[k, "pallet_per_unit"] * stock[k, t] for k in ks) <= cap,
                            name=f"chambre[{th},{t}]")
        for k in K:
            for t in T:
                m.addConstr(stock[k, t] + self.dss[k, t] >= float(Kd.at[k, "safety_stock"]), name=f"stock_securite[{k},{t}]")
        for j in J:
            for t in T:
                m.addConstr(gp.quicksum(Kd.at[k, "pallet_per_unit"] * E[j, k, t] for k in K) <= self.cap[j],
                            name=f"transit[{j},{t}]")

        ct = d.param("trunk_cost_pal_km")
        palkm = gp.quicksum(self.d0[j] * Kd.at[k, "pallet_per_unit"] * E[j, k, t] for j in J for k in K for t in T)
        self.components = {
            "production_variable": gp.quicksum(LP.at[(k, l), "var_cost"] * X[k, l, t] for (k, l) in KL for t in T),
            "lancements": gp.quicksum(LP.at[(k, l), "setup_cost"] * z[k, l, t] for (k, l) in KL for t in T),
            "activation_lignes": gp.quicksum(Ld.at[l, "fixed_cost_day"] * y[l, t] for l in L for t in T),
            "heures_sup": gp.quicksum(Ld.at[l, "overtime_cost"] * O[l, t] for l in L for t in T),
            "stockage": gp.quicksum(Kd.at[k, "holding_cost"] * stock[k, t] for k in K for t in T),
            "peremption": gp.quicksum(Kd.at[k, "waste_cost"] * Pw[k, t] for k in self.aged for t in T),
            "rupture": gp.quicksum(Kd.at[k, "shortage_penalty"] * U[j, k, t] for j in J for k in K for t in T),
            "stock_securite": d.param("safety_stock_penalty") * self.dss.sum(),
            "transfert_plateformes": ct * palkm,
            "valorisation_lait": gp.quicksum(self.milk_value.get(fam[k], 0.0) * beta[k] * prod[k, t]
                                             for k in K for t in T),
        }
        self.criteria = {
            "unmet": U.sum(),
            "unmet_w": gp.quicksum(Kd.at[k, "priority"] * U[j, k, t] for j in J for k in K for t in T),
            "km": palkm, "co2": d.param("trunk_co2_kg_pal_km") * palkm,
        }
        self._prod = prod

    def describe_constraint(self, cname: str) -> str:
        base, idx = split_name(cname)
        lab = {"stock_age": "bilan de stock par âge ({})", "peremption": "péremption ({})",
               "sorties": "sorties de stock ({})", "stock": "bilan de stock ({})", "demande": "demande ({})",
               "service_min": "taux de service minimal du produit {}", "heures": "heures disponibles de la ligne ({})",
               "heures_sup": "heures supplémentaires maximales ({})", "lancements": "nombre maximal de lancements ({})",
               "lot_max": "taille de lot maximale ({})", "lot_min": "taille de lot minimale ({})",
               "ligne_active": "lancement sur une ligne active ({})", "lait": "lait standardisé fourni par M1 ({})",
               "creme": "crème fournie par M1 (jour {})", "chambre": "capacité de la chambre froide ({})",
               "stock_securite": "stock de sécurité ({})", "transit": "capacité de transit de la plateforme ({})"}
        return lab[base].format(", ".join(idx)) if base in lab else cname

    def extract(self):
        T, K, J = self.T, self.K, self.J
        Kd = self.Kd
        prodrows = [{"product_id": k, "line_id": l, "day": t, "qty": v.X, "launched": int(round(self.z[k, l, t].X))}
                    for (k, l, t), v in self.X.items() if v.X > 1e-6 or self.z[k, l, t].X > 0.5]
        production = pd.DataFrame(prodrows, columns=["product_id", "line_id", "day", "qty", "launched"])
        lines = []
        for l in self.Ld.index:
            for t in T:
                used = sum(v.X / self.LP.at[(k, ll), "rate_u_h"] + self.LP.at[(k, ll), "setup_h"] * self.z[k, ll, t].X
                           for (k, ll, tt), v in self.X.items() if ll == l and tt == t)
                avail = self.alpha.get((l, t), 1.0) * float(self.Ld.at[l, "regular_h"])
                lines.append({"line_id": l, "day": t, "active": int(round(self.y[l, t].X)), "hours_used": used,
                              "regular_available_h": avail, "overtime_h": self.O[l, t].X,
                              "utilization": used / (avail + float(self.Ld.at[l, "max_overtime_h"])) if avail > 0 else 0.0})
        lines = pd.DataFrame(lines)
        inv = pd.DataFrame([{"product_id": k, "day": t, "stock": self.stock[k, t].getValue(),
                             "safety_stock": float(Kd.at[k, "safety_stock"]),
                             "waste": self.P[k, t].X if k in self.aged else 0.0,
                             "pallets": self.stock[k, t].getValue() * Kd.at[k, "pallet_per_unit"],
                             "temp_class": Kd.at[k, "temp_class"]} for k in K for t in T])
        ships = pd.DataFrame([{"platform_id": j, "product_id": k, "day": t, "demand": self.D.get((j, k, t), 0.0),
                               "shipped": self.E[j, k, t].X, "unmet": self.U[j, k, t].X}
                              for j in J for k in K for t in T])
        prod_tot = pd.DataFrame([{"product_id": k, "day": t, "qty": self._prod[k, t].getValue()} for k in K for t in T])
        dem_tot = ships["demand"].sum()
        kpis = {
            "taux_service": float(ships["shipped"].sum() / dem_tot) if dem_tot else 1.0,
            "ruptures_u": float(ships["unmet"].sum()),
            "perimes_u": float(inv["waste"].sum()),
            "taux_perimes": float(inv["waste"].sum() / max(prod_tot["qty"].sum(), 1e-9)),
            "stock_moyen_u": float(inv.groupby("day")["stock"].sum().mean()),
            "heures_sup_h": float(lines["overtime_h"].sum()),
            "lancements": int(production["launched"].sum()),
            "utilisation_lignes": float(lines.loc[lines.active == 1, "utilization"].mean()) if (lines.active == 1).any() else 0.0,
            "utilisation_froid_max": float(inv[inv.temp_class == "FROID"].groupby("day")["pallets"].sum().max()
                                           / self.data["cold_rooms"].set_index("temp_class").at["FROID", "capacity_pal"]),
        }
        by_prod = ships.groupby("product_id")[["demand", "shipped"]].sum()
        for k, r in by_prod.iterrows():
            kpis[f"service_{k}"] = float(r.shipped / r.demand) if r.demand else 1.0
        return {"production": production, "lines": lines, "inventory": inv, "shipments": ships,
                "production_total": prod_tot}, kpis
