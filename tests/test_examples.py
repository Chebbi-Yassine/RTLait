"""Les exemples numériques du document de conception (section 6) refaits avec les classes du projet."""
import pandas as pd
import pytest

from rtlait.data.generator import generate
from rtlait.data.loader import Dataset
from rtlait.models.m3_location import LocationModel


def _m3_example(sfax_available: int = 1, transport: float = 1.0) -> Dataset:
    ds = generate("petit")
    t = ds.tables
    # 5 zones et 3 sites aux distances de l'exemple : on fixe les coordonnées pour retrouver
    # les distances via un facteur de détour 1, et on neutralise l'usine.
    zones = pd.DataFrame({"zone_id": ["Z1", "Z2", "Z3", "Z4", "Z5"], "name": list("ABCDE"),
                          "lat": [36.0] * 5, "lon": [10.0] * 5})
    t["zones"] = zones
    t["clients"] = pd.DataFrame([{"client_id": f"C{z}", "name": z, "zone_id": z, "lat": 36.0, "lon": 10.0,
                                  "tw_open_min": 360, "tw_close_min": 600, "service_min": 10, "priority": 1}
                                 for z in zones.zone_id])
    pal = {"Z1": 40, "Z2": 15, "Z3": 25, "Z4": 30, "Z5": 10}
    t["products"] = t["products"].head(1).assign(pallet_per_unit=1.0)
    pid = t["products"]["product_id"].iloc[0]
    t["demand"] = pd.DataFrame([{"client_id": f"C{z}", "product_id": pid, "day": 1, "qty": q} for z, q in pal.items()])
    t["platforms"] = pd.DataFrame([
        dict(platform_id=j, name=j, lat=36.0, lon=10.0, is_plant=0, fixed_cost_day=F, invest_tnd=0, base_cap_pal=cap,
             module_cap_pal=20, module_cost_day=150, module_invest_tnd=0, max_modules=2, handling_cost=0,
             available=av) for j, F, cap, av in [("P1", 900, 60, 1), ("P2", 700, 40, 1), ("P3", 650, 40, sfax_available)]])
    ds.set_param("horizon_days", 1)
    ds.set_param("peak_factor", 1)
    ds.set_param("min_platforms", 1)
    ds.set_param("max_platforms", 3)
    ds.set_param("trunk_cost_pal_km", 0.08 * transport)
    ds.set_param("lastmile_cost_pal_km", 0.25 * transport)
    return ds


class _ExampleM3(LocationModel):
    D0 = {"P1": 100, "P2": 230, "P3": 360}
    DIST = {"P1": [10, 65, 140, 270, 160], "P2": [140, 200, 10, 130, 60], "P3": [270, 330, 130, 10, 140]}

    def _prepare(self):
        super()._prepare()
        self.d0 = dict(self.D0)
        self.dist = {(j, z): self.DIST[j][n] for j in self.DIST for n, z in enumerate(["Z1", "Z2", "Z3", "Z4", "Z5"])}
        self.reach = {(j, i) for (j, i), km in self.dist.items() if km <= 200}


@pytest.mark.parametrize("av,tr,expected,opened", [
    (1, 1.0, 4829.25, {"P1", "P2", "P3"}),
    (1, 1.2, 5345.10, {"P1", "P2", "P3"}),
    (0, 1.0, 5067.25, {"P1", "P2"}),
])
def test_m3_example_section6(av, tr, expected, opened):
    r = _ExampleM3(_m3_example(av, tr)).run()
    assert r.ok
    assert r.cost == pytest.approx(expected, abs=0.01)
    s = r.tables["sites"]
    assert set(s.loc[s.open == 1, "platform_id"]) == opened
