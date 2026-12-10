import pandas as pd
import pytest

from rtlait.data.loader import Dataset
from rtlait.models.m1_supply import SupplyModel
from rtlait.models.m3_location import LocationModel
from rtlait.models.m4_routing import RoutingModel, build_orders, make_fleet, split_large
from rtlait.pipeline.orchestrator import run_chain
from rtlait.scenarios.engine import apply_scenario


def test_m3_respects_cold_radius_and_capacity(moyen):
    r = LocationModel(moyen).run()
    assert r.ok and r.problem_class == "PLNE"
    a = r.tables["assignment"]
    assert a["zone_id"].is_unique and len(a) == len(moyen["zones"])
    speed, rmax = moyen.param("network_speed_kmh"), moyen.param("cold_radius_min")
    assert (a["dist_km"] / speed * 60 <= rmax + 1e-6).all()
    s = r.tables["sites"]
    assert (s["load_pal"] <= s["capacity_pal"] + 1e-6).all()
    assert s.loc[s.platform_id == "P0", "open"].item() == 1  # l'usine sert toujours


def test_m3_unavailable_site_is_closed(moyen):
    sc = {"name": "x", "changes": [{"table": "platforms", "column": "available", "op": "set", "value": 0,
                                     "where": {"platform_id": "P1"}}]}
    r = LocationModel(apply_scenario(moyen, sc)).run()
    assert r.ok
    assert r.tables["sites"].set_index("platform_id").at["P1", "open"] == 0


def test_m1_quality_and_fat_balance(moyen):
    r = SupplyModel(moyen).run()
    assert r.ok and r.n_bin == 0 and r.n_int == 0  # PL pur
    fam = r.tables["families"]
    specs = moyen["quality_specs"].set_index(["family", "attribute"])
    for row in fam.itertuples():
        if row.standardized_l > 1:
            lo, hi = specs.loc[(row.family, "MG")]
            assert lo - 1e-6 <= row.MG_pct <= hi + 1e-6
    # bilan de matière : lait utilisé = lait standardisé + crème − poudre
    used = r.tables["collection"]["used_l"].sum()
    assert used == pytest.approx(fam["standardized_l"].sum() + fam["cream_l"].sum() - fam["powder_kg"].sum(), rel=1e-6)
    assert r.duals is not None and not r.duals.empty


def test_m1_license_error_is_explained():
    from rtlait.data.generator import generate
    r = SupplyModel(generate("grand")).run()
    assert not r.ok and r.status == "erreur de licence"
    assert "2000" in r.messages[0]


def test_full_chain_petit(petit):
    run = run_chain(petit)
    assert run.status == "complet", run.messages
    k = run.kpis
    assert 0.95 <= k["taux_service"] <= 1.0
    total = sum(k[n] for n in ("cout_approvisionnement", "cout_production", "cout_transport", "cout_stockage",
                               "cout_rupture", "cout_peremption"))
    assert k["cout_total"] == pytest.approx(total)
    # M2 : bilan production = expéditions + périmés + variation de stock
    m2 = run.modules["M2"].tables
    prod = m2["production_total"]["qty"].sum()
    shipped = m2["shipments"]["shipped"].sum()
    inv = m2["inventory"]
    last = inv[inv.day == inv.day.max()]["stock"].sum()
    init = petit["initial_stock"]["qty"].sum()
    assert prod + init == pytest.approx(shipped + inv["waste"].sum() + last, rel=1e-5)
    # M4 : chaque commande servie une fois, frais en véhicule frigorifique
    stops = run.modules["M4"].tables["stops"]
    assert stops["order_id"].is_unique
    assert len(stops) == len(run.modules["M4"].tables["orders"])
    veh = run.modules["M4"].tables["vehicles"].set_index(["instance", "vehicle_id"])
    for s in stops.itertuples():
        if s.fresh:
            assert veh.loc[(s.instance, s.vehicle_id), "refrigerated"] == 1


def test_m4_infeasible_gives_iis(petit):
    orders = split_large(build_orders(petit, None, None), 6000)
    cl = orders[orders["fresh"] == 1].head(4).reset_index(drop=True)
    plat = petit["platforms"].set_index("platform_id").loc["P0"]
    fleet = make_fleet(petit, cl["kg"].sum(), 4)
    fleet = fleet[fleet["refrigerated"] == 0].head(1)  # aucun véhicule frigorifique
    r = RoutingModel(petit, cl, plat, fleet).run()
    assert not r.ok and r.status == "irréalisable"
    assert any("frigorifique" in m for m in r.messages)


def test_transport_cost_monotone(petit):
    sc = {"name": "t", "changes": [{"table": "vehicles", "column": "cost_km", "op": "mul", "value": 1.5}]}
    base = run_chain(petit)
    up = run_chain(petit, sc)
    assert up.modules["M4"].components["km_vehicules"] >= base.modules["M4"].components["km_vehicules"] - 1e-6
