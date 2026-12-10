"""M1 — Approvisionnement et standardisation du lait cru (PL).

Ensembles : S centres de collecte, K familles de lait (LAIT, YAOURT, LBEN, FROMAGE),
A = {MG, PROT}, T jours.
Variables continues ≥ 0 : x_skt lait du centre s pour k ; e_st lait collecté puis revendu ;
c_kt crème retirée ; w_kt poudre ajoutée ; u_kt besoin non couvert (variable d'écart).
q_kt = Σ_s x_skt − c_kt + w_kt (lait standardisé).
min Σ_t [Σ_s (c_s + γ δ_s)(Σ_k x_skt + e_st) − v_e Σ_s e_st + c_w Σ_k w_kt − v_c (Σ_k c_kt − CR_t) + π_u Σ_k u_kt]
s.c. (1) Σ_k x_skt + e_st ≤ r_s a_st            disponibilité fiable          [L/j]
     (2) Σ_k x_skt + e_st ≥ m_s r_s a_st        enlèvement minimal contractuel [L/j]
     (3) Σ_s,k x_skt + Σ_s e_st ≤ R               réception                     [L/j]
     (4) q_kt + u_kt = B_kt                        besoin                        [L/j]
     (5) ℓ-_ka q_kt ≤ Σ_s f_sa x_skt − f_c,a c_kt + f_w,a w_kt ≤ ℓ+_ka q_kt   [L·%]
     (6) x_skt absent si acidité_s > acidité max_k
     (7) w_kt ≤ ω_k q_kt ; Σ_k w_kt ≤ W           poudre                        [kg/j]
     (8) Σ_k c_kt + cb_t ≥ CR_t                    crème pour le beurre (cb : crème achetée) [L/j]
"""
from __future__ import annotations

import gurobipy as gp
import pandas as pd

from ..data.distances import road_km
from .base import OptimizationModule, split_name

ATTR_COL = {"MG": "fat_pct", "PROT": "protein_pct"}


def requirements_from_demand(data, margin: float | None = None) -> tuple[pd.DataFrame, pd.Series]:
    """1re passe : besoins en lait standardisé par famille et par jour, déduits de la demande."""
    if margin is None:
        margin = data.param("milk_plan_margin")
    dem = data["demand"]
    dem = dem[dem["day"].isin(data.days)].merge(data["products"][["product_id", "family", "milk_per_unit"]],
                                                on="product_id")
    dem["need"] = dem["qty"] * dem["milk_per_unit"] * (1 + margin)
    per = dem.groupby(["family", "day"], as_index=False)["need"].sum()
    cream = per[per["family"] == "CREME"].set_index("day")["need"].reindex(data.days).fillna(0.0)
    milk = per[per["family"] != "CREME"].rename(columns={"need": "liters"})
    return milk, cream


def requirements_from_production(data, production: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """2e passe : besoins exacts, à partir de la production planifiée par M2."""
    prod = production.merge(data["products"][["product_id", "family", "milk_per_unit"]], on="product_id")
    prod["need"] = prod["qty"] * prod["milk_per_unit"]
    per = prod.groupby(["family", "day"], as_index=False)["need"].sum()
    cream = per[per["family"] == "CREME"].set_index("day")["need"].reindex(data.days).fillna(0.0)
    milk = per[per["family"] != "CREME"].rename(columns={"need": "liters"})
    return milk, cream


class SupplyModel(OptimizationModule):
    name = "M1"
    label = "Approvisionnement et standardisation du lait cru"
    problem_class = "PL"

    def _prepare(self):
        d = self.data
        self.S = d["suppliers"].set_index("supplier_id")
        req = self.upstream.get("requirements")
        cream = self.upstream.get("cream_need")
        if req is None:
            req, cream = requirements_from_demand(d, self.upstream.get("margin"))
        self.T = list(d.days)
        self.K = sorted(set(req["family"]))
        self.B = {(r.family, int(r.day)): float(r.liters) for r in req.itertuples()}
        self.CR = {t: float(cream.get(t, 0.0)) if cream is not None else 0.0 for t in self.T}
        av = d["supplier_availability"]
        self.a = {(r.supplier_id, int(r.day)): float(r.available_l) for r in av.itertuples()}
        fam = d["families"].set_index("family")
        self.acmax = fam["max_acidity"].to_dict()
        self.omega = fam["powder_max_share"].to_dict()
        self.spec = {(r.family, r.attribute): (r.min_pct, r.max_pct) for r in d["quality_specs"].itertuples()}
        det = d.param("detour_factor")
        self.dist = {s: road_km(r.lat, r.lon, d.param("plant_lat"), d.param("plant_lon"), det)
                     for s, r in self.S.iterrows()}

    def precheck(self) -> list[str]:
        self._prepare()
        msgs = []
        for t in self.T:
            avail = sum(self.a.get((s, t), 0) * self.S.at[s, "reliability"] for s in self.S.index)
            need = sum(self.B.get((k, t), 0) for k in self.K)
            if avail < 0.5 * need:
                msgs.append(f"Jour {t} : lait disponible ({avail:,.0f} L) inférieur à la moitié du besoin "
                            f"({need:,.0f} L). Vérifiez la disponibilité des centres.")
        return msgs

    def build(self) -> None:
        d, m, S = self.data, self.model, self.S
        T, K = self.T, self.K
        fc = {"MG": d.param("cream_fat_pct"), "PROT": d.param("cream_protein_pct")}
        fw = {"MG": d.param("powder_fat_pct"), "PROT": d.param("powder_protein_pct")}
        idx = [(s, k, t) for s in S.index for k in K for t in T if S.at[s, "acidity_dornic"] <= self.acmax.get(k, 99)]
        self.x = m.addVars(idx, name="x")
        self.e = m.addVars(S.index, T, name="e")
        self.c = m.addVars(K, T, name="creme")
        self.w = m.addVars(K, T, name="poudre")
        self.u = m.addVars(K, T, name="u")
        self.cb = m.addVars(T, name="creme_achetee")
        x, e, c, w, u = self.x, self.e, self.c, self.w, self.u
        for k in K:
            if self.omega.get(k, 0) <= 0:
                for t in T:
                    w[k, t].UB = 0
        self.q = {(k, t): x.sum("*", k, t) - c[k, t] + w[k, t] for k in K for t in T}
        for s in S.index:
            r_s, m_s = S.at[s, "reliability"], S.at[s, "min_offtake_pct"]
            for t in T:
                a = self.a.get((s, t), 0.0)
                m.addConstr(x.sum(s, "*", t) + e[s, t] <= r_s * a, name=f"dispo[{s},{t}]")
                m.addConstr(x.sum(s, "*", t) + e[s, t] >= m_s * r_s * a, name=f"enlevement[{s},{t}]")
        R = d.param("reception_capacity_l")
        for t in T:
            m.addConstr(x.sum("*", "*", t) + e.sum("*", t) <= R, name=f"reception[{t}]")
            m.addConstr(c.sum("*", t) + self.cb[t] >= self.CR[t], name=f"creme_beurre[{t}]")
            m.addConstr(w.sum("*", t) <= d.param("powder_stock_kg"), name=f"poudre_stock[{t}]")
        for k in K:
            for t in T:
                q = self.q[k, t]
                m.addConstr(q + u[k, t] == self.B.get((k, t), 0.0), name=f"besoin[{k},{t}]")
                for a_ in ("MG", "PROT"):
                    if (k, a_) not in self.spec:
                        continue
                    lo, hi = self.spec[k, a_]
                    content = (gp.quicksum(S.at[s, ATTR_COL[a_]] * x[s, k, t] for s in S.index if (s, k, t) in x)
                               - fc[a_] * c[k, t] + fw[a_] * w[k, t])
                    m.addConstr(content >= lo * q, name=f"min_{a_}[{k},{t}]")
                    if hi < 10:
                        m.addConstr(content <= hi * q, name=f"max_{a_}[{k},{t}]")
                if self.omega.get(k, 0) > 0:
                    m.addConstr(w[k, t] <= self.omega[k] * q, name=f"poudre_part[{k},{t}]")
        gam = d.param("collection_cost_l_km")
        coll = {(s, t): x.sum(s, "*", t) + e[s, t] for s in S.index for t in T}
        self.components = {
            "achat_lait": gp.quicksum(S.at[s, "price_tnd_l"] * coll[s, t] for s in S.index for t in T),
            "collecte": gp.quicksum(gam * self.dist[s] * coll[s, t] for s in S.index for t in T),
            "poudre": d.param("powder_cost_tnd_kg") * w.sum(),
            "creme_achetee": d.param("cream_purchase_tnd_l") * self.cb.sum(),
            "credit_creme": -d.param("cream_value_tnd_l") * (c.sum() + self.cb.sum() - sum(self.CR.values())),
            "revente_excedent": -d.param("surplus_value_tnd_l") * e.sum(),
            "penalite_ecart": d.param("unmet_milk_penalty") * u.sum(),
        }
        self.criteria = {"unmet": u.sum(), "unmet_w": u.sum(),
                         "km": gp.quicksum(self.dist[s] * coll[s, t] / 10000 for s in S.index for t in T)}

    def describe_constraint(self, cname: str) -> str:
        base, idx = split_name(cname)
        lab = {"dispo": "disponibilité du centre {} le jour {}", "enlevement": "enlèvement minimal du centre {} le jour {}",
               "reception": "capacité de réception de l'usine le jour {}", "besoin": "besoin en lait {} le jour {}",
               "min_MG": "matière grasse minimale {} jour {}", "max_MG": "matière grasse maximale {} jour {}",
               "min_PROT": "protéines minimales {} jour {}", "creme_beurre": "crème nécessaire au beurre le jour {}",
               "poudre_stock": "stock de poudre le jour {}", "poudre_part": "part maximale de poudre {} jour {}"}
        return lab.get(base, cname).format(*idx) if base in lab else cname

    def extract(self):
        S, T, K = self.S, self.T, self.K
        coll = []
        for s in S.index:
            for t in T:
                used = sum(v.X for (ss, k, tt), v in self.x.items() if ss == s and tt == t)
                coll.append({"supplier_id": s, "name": S.at[s, "name"], "day": t, "used_l": used,
                             "surplus_l": self.e[s, t].X, "collected_l": used + self.e[s, t].X,
                             "available_l": self.a.get((s, t), 0.0) * S.at[s, "reliability"],
                             "dist_km": self.dist[s]})
        coll = pd.DataFrame(coll)
        fam = []
        for k in K:
            for t in T:
                q = self.q[k, t].getValue()
                row = {"family": k, "day": t, "need_l": self.B.get((k, t), 0.0), "standardized_l": q,
                       "cream_l": self.c[k, t].X, "powder_kg": self.w[k, t].X, "unmet_l": self.u[k, t].X}
                for a_ in ("MG", "PROT"):
                    num = sum(S.at[s, ATTR_COL[a_]] * v.X for (s, kk, tt), v in self.x.items() if kk == k and tt == t)
                    fc = self.data.param("cream_fat_pct" if a_ == "MG" else "cream_protein_pct")
                    fw = self.data.param("powder_fat_pct" if a_ == "MG" else "powder_protein_pct")
                    num += -fc * self.c[k, t].X + fw * self.w[k, t].X
                    row[f"{a_}_pct"] = num / q if q > 1e-6 else None
                try:
                    row["marginal_cost_tnd_l"] = self.model.getConstrByName(f"besoin[{k},{t}]").Pi
                except (AttributeError, gp.GurobiError):  # pas de dual en multi-objectif
                    row["marginal_cost_tnd_l"] = None
                fam.append(row)
        fam = pd.DataFrame(fam)
        mix = pd.DataFrame([{"supplier_id": s, "family": k, "day": t, "liters": v.X}
                            for (s, k, t), v in self.x.items() if v.X > 1e-6])
        cream_avail = fam.groupby("day")["cream_l"].sum() + pd.Series({t: self.cb[t].X for t in T})
        kpis = {"lait_collecte_l": float(coll["collected_l"].sum()), "lait_revendu_l": float(coll["surplus_l"].sum()),
                "creme_l": float(fam["cream_l"].sum()), "poudre_kg": float(fam["powder_kg"].sum()),
                "creme_achetee_l": float(sum(self.cb[t].X for t in T)),
                "besoin_non_couvert_l": float(fam["unmet_l"].sum()),
                "km_collecte_equiv": float(sum(r.collected_l * r.dist_km for r in coll.itertuples()) / 10000)}
        return {"collection": coll, "families": fam, "mix": mix,
                "cream_available": cream_avail.rename("cream_l").reset_index()}, kpis
