"""M4 — Distribution et tournées (PLNE, CVRPTW à flotte hétérogène, chaîne du froid).

Une instance = une plateforme ouverte × le jour représentatif × une grappe d'au plus
``cluster_size`` commandes (découpage par balayage angulaire, à cause de la licence restreinte).
Chaque client a jusqu'à deux commandes : « frais » (produits FROID, véhicule frigorifique
obligatoire) et « sec » (UHT, tout véhicule).

Variables (toutes entières) : x_ijv ∈ {0,1}, y_iv ∈ {0,1}, u_v ∈ {0,1}, heures t_iv, t0_v, te_v et
retards λ_i en minutes entières.
min Σ_v (F_v u_v + Σ_ij ck_v δ_ij x_ijv) + π Σ_i λ_i
s.c. (1) Σ_v y_iv = 1 ; (2) y_iv = 0 si commande fraîche et v non frigorifique ;
     (3) Σ_j x_ijv = Σ_j x_jiv = y_iv ; (4) Σ_j x_0jv = Σ_i x_i0v = u_v ;
     (5) Σ_i q_i y_iv ≤ Q_v u_v [kg] ; (6) Σ_i y_iv ≤ n̄ ;
     (7) t_jv ≥ t_iv + s_i + t_ijv − M(1 − x_ijv) [min] ; (8) e_i y_iv ≤ t_iv ≤ l_i + λ_i + M(1 − y_iv) ;
     (9) t0_v ≥ T0, te_v − t0_v ≤ T̄ ; (10) t_iv − t0_v ≤ Λ + M(1 − y_iv) pour les commandes fraîches.
"""
from __future__ import annotations

import math

import gurobipy as gp
import numpy as np
import pandas as pd
from gurobipy import GRB

from ..data.distances import road_km
from .base import ModuleResult, OptimizationModule, split_name

BIG_M = 2880


def build_orders(data, client_platform: pd.DataFrame | None, shipments: pd.DataFrame | None) -> pd.DataFrame:
    """Commandes du jour représentatif, réduites au prorata des quantités réellement expédiées par M2."""
    day = int(data.param("rep_day"))
    dem = data["demand"].query("day == @day")
    prods = data["products"].set_index("product_id")
    if client_platform is None:
        plant = data["platforms"].query("is_plant == 1")["platform_id"].iloc[0]
        cp = data["clients"][["client_id"]].assign(platform_id=plant)
    else:
        cp = client_platform[["client_id", "platform_id"]]
    dem = dem.merge(cp, on="client_id")
    if shipments is not None:
        s = shipments.query("day == @day").copy()
        s["ratio"] = np.where(s["demand"] > 0, s["shipped"] / s["demand"].where(s["demand"] > 0, 1), 1.0)
        dem = dem.merge(s[["platform_id", "product_id", "ratio"]], on=["platform_id", "product_id"], how="left")
        dem["ratio"] = dem["ratio"].fillna(1.0)
    else:
        dem["ratio"] = 1.0
    dem["kg"] = dem["qty"] * dem["ratio"] * dem["product_id"].map(prods["kg_per_unit"])
    dem["fresh"] = (dem["product_id"].map(prods["temp_class"]) == "FROID").astype(int)
    orders = dem.groupby(["platform_id", "client_id", "fresh"], as_index=False)["kg"].sum()
    orders = orders[orders["kg"] > 1]
    return orders.merge(data["clients"], on="client_id")


def split_large(orders: pd.DataFrame, max_cap: float) -> pd.DataFrame:
    rows = []
    for r in orders.to_dict("records"):
        n = max(1, math.ceil(r["kg"] / (0.95 * max_cap)))
        for p in range(n):
            rr = dict(r)
            rr["kg"] = r["kg"] / n
            rr["part"] = p + 1
            rows.append(rr)
    out = pd.DataFrame(rows)
    out["order_id"] = out["client_id"] + np.where(out["fresh"] == 1, "-F", "-S") + out["part"].astype(str)
    return out


def sweep_clusters(orders: pd.DataFrame, plat_lat: float, plat_lon: float, size: int) -> list[pd.DataFrame]:
    o = orders.copy()
    o["angle"] = np.arctan2(o["lat"] - plat_lat, o["lon"] - plat_lon)
    o = o.sort_values(["angle", "client_id", "fresh"]).reset_index(drop=True)
    return [o.iloc[i:i + size].reset_index(drop=True) for i in range(0, len(o), size)]


class RoutingModel(OptimizationModule):
    name = "M4"
    label = "Distribution et tournées"
    problem_class = "PLNE"

    def __init__(self, data, orders: pd.DataFrame, platform: pd.Series, fleet: pd.DataFrame, **kw):
        self.orders = orders
        self.platform = platform
        self.fleet = fleet  # une ligne par véhicule (vehicle_id, type…)
        super().__init__(data, **kw)

    def build(self) -> None:
        d, m = self.data, self.model
        o, P, V = self.orders, self.platform, self.fleet
        det = d.param("detour_factor")
        N = list(range(1, len(o) + 1))
        nodes = [0] + N
        coord = {0: (P["lat"], P["lon"])}
        for i in N:
            coord[i] = (o.at[i - 1, "lat"], o.at[i - 1, "lon"])
        self.N, self.nodes = N, nodes
        self.km = {(i, j): road_km(*coord[i], *coord[j], det) for i in nodes for j in nodes if i != j}
        vids = list(V["vehicle_id"])
        Vd = V.set_index("vehicle_id")
        self.Vd = Vd
        tt = {(i, j, v): int(math.ceil(self.km[i, j] / Vd.at[v, "speed_kmh"] * 60)) for (i, j) in self.km for v in vids}
        q = {i: float(o.at[i - 1, "kg"]) for i in N}
        fresh = {i: int(o.at[i - 1, "fresh"]) for i in N}
        e = {i: int(o.at[i - 1, "tw_open_min"]) for i in N}
        l = {i: int(o.at[i - 1, "tw_close_min"]) for i in N}
        s = {i: int(o.at[i - 1, "service_min"]) for i in N}
        self.q, self.fresh = q, fresh
        T0, Tmax = d.param("depot_open_min"), d.param("max_shift_min")
        Lam, nmax = d.param("cold_max_min"), int(d.param("max_clients_route"))

        arcs = [(i, j, v) for (i, j) in self.km for v in vids]
        self.x = m.addVars(arcs, vtype=GRB.BINARY, name="x")
        self.y = m.addVars(N, vids, vtype=GRB.BINARY, name="y")
        self.u = m.addVars(vids, vtype=GRB.BINARY, name="u")
        self.t = m.addVars(N, vids, vtype=GRB.INTEGER, lb=0, ub=BIG_M, name="t")
        self.t0 = m.addVars(vids, vtype=GRB.INTEGER, lb=T0, ub=BIG_M, name="t0")
        self.te = m.addVars(vids, vtype=GRB.INTEGER, lb=0, ub=BIG_M, name="te")
        self.lam = m.addVars(N, vtype=GRB.INTEGER, lb=0, ub=600, name="retard")
        x, y, u, t, t0, te, lam = self.x, self.y, self.u, self.t, self.t0, self.te, self.lam

        m.addConstrs((y.sum(i, "*") == 1 for i in N), name="servi")
        for i in N:
            for v in vids:
                if fresh[i] and not Vd.at[v, "refrigerated"]:
                    m.addConstr(y[i, v] == 0, name=f"froid[{i},{v}]")
        m.addConstrs((x.sum(i, "*", v) == y[i, v] for i in N for v in vids), name="sortie")
        m.addConstrs((x.sum("*", i, v) == y[i, v] for i in N for v in vids), name="entree")
        m.addConstrs((x.sum(0, "*", v) == u[v] for v in vids), name="depart")
        m.addConstrs((x.sum("*", 0, v) == u[v] for v in vids), name="retour")
        m.addConstrs((gp.quicksum(q[i] * y[i, v] for i in N) <= Vd.at[v, "capacity_kg"] * u[v] for v in vids), name="cap")
        m.addConstrs((y.sum("*", v) <= nmax for v in vids), name="nb_clients")
        for v in vids:
            for j in N:
                m.addConstr(t[j, v] >= t0[v] + tt[0, j, v] - BIG_M * (1 - x[0, j, v]), name=f"temps[0,{j},{v}]")
                m.addConstr(te[v] >= t[j, v] + s[j] + tt[j, 0, v] - BIG_M * (1 - x[j, 0, v]), name=f"temps[{j},0,{v}]")
                for i in N:
                    if i != j:
                        m.addConstr(t[j, v] >= t[i, v] + s[i] + tt[i, j, v] - BIG_M * (1 - x[i, j, v]),
                                    name=f"temps[{i},{j},{v}]")
            for i in N:
                m.addConstr(t[i, v] >= e[i] * y[i, v], name=f"ouverture[{i},{v}]")
                m.addConstr(t[i, v] <= l[i] + lam[i] + BIG_M * (1 - y[i, v]), name=f"fermeture[{i},{v}]")
                if fresh[i]:
                    m.addConstr(t[i, v] - t0[v] <= Lam + BIG_M * (1 - y[i, v]), name=f"delai_froid[{i},{v}]")
            m.addConstr(te[v] - t0[v] <= Tmax, name=f"amplitude[{v}]")
        # symétrie : véhicules identiques utilisés dans l'ordre
        for typ, grp in V.groupby("vehicle_type"):
            ids = list(grp["vehicle_id"])
            for a, b in zip(ids, ids[1:]):
                m.addConstr(u[a] >= u[b], name=f"symetrie[{a},{b}]")
        kmexpr = gp.quicksum(self.km[i, j] * x[i, j, v] for (i, j, v) in arcs)
        self.components = {
            "km_vehicules": gp.quicksum(Vd.at[v, "cost_km"] * self.km[i, j] * x[i, j, v] for (i, j, v) in arcs),
            "fixe_vehicules": gp.quicksum(Vd.at[v, "fixed_cost_day"] * u[v] for v in vids),
            "retards": d.param("late_penalty_min") * lam.sum(),
        }
        self.criteria = {"km": kmexpr,
                         "co2": gp.quicksum(Vd.at[v, "co2_kg_km"] * self.km[i, j] * x[i, j, v] for (i, j, v) in arcs),
                         "unmet": lam.sum(), "unmet_w": lam.sum()}

    def describe_constraint(self, cname: str) -> str:
        base, idx = split_name(cname)

        def who(i):
            try:
                return self.orders.at[int(i) - 1, "order_id"]
            except (ValueError, KeyError):
                return "plateforme"
        if base in ("servi", "ouverture", "fermeture", "delai_froid", "froid", "sortie", "entree"):
            lab = {"servi": "commande {} à livrer", "ouverture": "ouverture de la fenêtre de {}",
                   "fermeture": "fermeture de la fenêtre de {}", "delai_froid": "délai maximal hors froid pour {}",
                   "froid": "{} exige un véhicule frigorifique", "sortie": "continuité de tournée ({})",
                   "entree": "continuité de tournée ({})"}[base]
            return lab.format(who(idx[0]))
        if base == "cap":
            return f"capacité du véhicule {idx[0]}"
        if base == "amplitude":
            return f"amplitude du chauffeur du véhicule {idx[0]}"
        if base == "temps":
            return "enchaînement des horaires (temps de trajet)"
        return cname

    def extract(self):
        rows, veh = [], []
        Vd = self.Vd
        for v in Vd.index:
            if self.u[v].X < 0.5:
                continue
            seq, cur, km, load = [0], 0, 0.0, 0.0
            while True:
                nxt = [j for j in self.nodes if j != cur and self.x[cur, j, v].X > 0.5]
                if not nxt:
                    break
                km += self.km[cur, nxt[0]]
                cur = nxt[0]
                if cur == 0:
                    break
                seq.append(cur)
            for pos, i in enumerate(seq[1:], start=1):
                o = self.orders.iloc[i - 1]
                load += self.q[i]
                rows.append({"instance": self.instance, "vehicle_id": v, "stop": pos, "order_id": o["order_id"],
                             "client_id": o["client_id"], "client": o["name"], "fresh": int(o["fresh"]),
                             "lat": o["lat"], "lon": o["lon"], "kg": self.q[i], "arrival_min": round(self.t[i, v].X),
                             "tw_open_min": int(o["tw_open_min"]), "tw_close_min": int(o["tw_close_min"]),
                             "late_min": round(self.lam[i].X)})
            veh.append({"instance": self.instance, "vehicle_id": v, "vehicle_type": Vd.at[v, "vehicle_type"],
                        "refrigerated": int(Vd.at[v, "refrigerated"]), "stops": len(seq) - 1, "km": km,
                        "load_kg": load, "fill_rate": load / Vd.at[v, "capacity_kg"],
                        "start_min": round(self.t0[v].X), "end_min": round(self.te[v].X),
                        "co2_kg": km * Vd.at[v, "co2_kg_km"], "cost": km * Vd.at[v, "cost_km"] + Vd.at[v, "fixed_cost_day"]})
        return {"stops": pd.DataFrame(rows), "vehicles": pd.DataFrame(veh)}, {}


def make_fleet(data, cluster_kg: float, n_fresh: int, extra_fr8: int = 0) -> pd.DataFrame:
    V = data["vehicles"]
    rows = []
    for r in V.itertuples():
        need = math.ceil(cluster_kg / r.capacity_kg) + 1
        n = min(int(r.count_per_platform), need) + (extra_fr8 if r.vehicle_type == V.loc[V.capacity_kg.idxmax(), "vehicle_type"] else 0)
        for k in range(n):
            rows.append({"vehicle_id": f"{r.vehicle_type}_{k + 1}", **r._asdict()})
    f = pd.DataFrame(rows).drop(columns=["Index"])
    return f


def run_routing(data, upstream: dict, settings, profile, max_rentals: int = 2) -> ModuleResult:
    """Découpe en instances, résout chacune (avec location de camion si irréalisable), agrège."""
    orders = build_orders(data, upstream.get("client_platform"), upstream.get("shipments"))
    maxcap = float(data["vehicles"]["capacity_kg"].max())
    orders = split_large(orders, maxcap)
    plats = data["platforms"].set_index("platform_id")
    size = int(data.param("cluster_size"))
    agg = ModuleResult("M4", RoutingModel.label, RoutingModel.problem_class, "optimal", True)
    stops, vehs, comps, msgs, n_inst = [], [], {}, [], 0
    worst_gap = 0.0
    for pid, grp in orders.groupby("platform_id"):
        P = plats.loc[pid]
        for c_idx, cl in enumerate(sweep_clusters(grp, P["lat"], P["lon"], size), start=1):
            n_inst += 1
            inst = f"{pid}-G{c_idx}"
            res = None
            for extra in range(max_rentals + 1):
                fleet = make_fleet(data, cl["kg"].sum(), int(cl["fresh"].sum()), extra)
                res = RoutingModel(data, cl, P, fleet, settings=settings, profile=profile, instance=inst).run()
                if res.ok:
                    if extra:
                        msgs.append(f"{inst} : {extra} camion(s) frigorifique(s) loué(s) pour rendre l'instance réalisable.")
                    break
            agg.n_vars = max(agg.n_vars, res.n_vars)
            agg.n_constrs = max(agg.n_constrs, res.n_constrs)
            agg.n_bin = max(agg.n_bin, res.n_bin)
            agg.n_int = max(agg.n_int, res.n_int)
            agg.runtime += res.runtime
            if not res.ok:
                agg.ok = False
                agg.status = res.status
                msgs.append(f"{inst} : {res.status}")
                msgs += res.messages
                agg.iis += res.iis
                continue
            worst_gap = max(worst_gap, res.gap or 0.0)
            stops.append(res.tables["stops"].assign(platform_id=pid))
            vehs.append(res.tables["vehicles"].assign(platform_id=pid))
            for k, v in res.components.items():
                comps[k] = comps.get(k, 0.0) + v
    stops = pd.concat(stops, ignore_index=True) if stops else pd.DataFrame()
    vehs = pd.concat(vehs, ignore_index=True) if vehs else pd.DataFrame()
    agg.tables = {"stops": stops, "vehicles": vehs, "orders": orders}
    agg.components = comps
    agg.cost = sum(comps.values())
    agg.objective = agg.cost
    agg.gap = worst_gap
    agg.messages = [f"{n_inst} instance(s) de tournées (≤ {size} commandes chacune) ; tailles affichées = plus grande instance."] + msgs
    if not vehs.empty:
        agg.kpis = {"km_tournees": float(vehs["km"].sum()), "vehicules_utilises": int(len(vehs)),
                    "remplissage_moyen": float(vehs["fill_rate"].mean()), "co2_tournees_kg": float(vehs["co2_kg"].sum()),
                    "retard_total_min": float(stops["late_min"].sum()) if not stops.empty else 0.0,
                    "clients_en_retard": int((stops["late_min"] > 0).sum()) if not stops.empty else 0,
                    "kg_livres": float(vehs["load_kg"].sum())}
    return agg
