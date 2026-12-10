"""Cartes Folium : réseau (centres, usine, plateformes, zones) et tournées."""
from __future__ import annotations

import folium
import pandas as pd

from .charts import SERIES

CENTER = (35.8, 10.0)


def network_map(data, sites: pd.DataFrame | None = None, assignment: pd.DataFrame | None = None,
                show_suppliers: bool = True) -> folium.Map:
    m = folium.Map(location=CENTER, zoom_start=7, tiles="OpenStreetMap")
    plant = (data.param("plant_lat"), data.param("plant_lon"))
    if show_suppliers:
        for r in data["suppliers"].itertuples():
            folium.CircleMarker((r.lat, r.lon), radius=5, color=SERIES[2], fill=True, fill_opacity=0.9,
                                tooltip=f"{r.name}<br>MG {r.fat_pct} %, PROT {r.protein_pct} %, {r.acidity_dornic} °D").add_to(m)
            folium.PolyLine([(r.lat, r.lon), plant], color=SERIES[2], weight=1, opacity=0.4).add_to(m)
    folium.Marker(plant, tooltip="Usine (fictive)", icon=folium.Icon(color="darkblue", icon="industry", prefix="fa")).add_to(m)
    zones = data["zones"].set_index("zone_id")
    if sites is not None:
        S = sites.set_index("platform_id")
        if assignment is not None:
            for a in assignment.itertuples():
                z, p = zones.loc[a.zone_id], S.loc[a.platform_id]
                folium.PolyLine([(p.lat, p.lon), (z.lat, z.lon)], color=SERIES[0], weight=2, opacity=0.7,
                                tooltip=f"{a.zone} ← {a.platform} ({a.dist_km:.0f} km, {a.peak_pal:.1f} pal/j)").add_to(m)
        for j, s in S.iterrows():
            if s.open:
                color, label = "blue", f"{s['name']} : ouverte, {s.modules} module(s), {s.utilization * 100:.0f} % utilisée"
            elif not s.available:
                color, label = "red", f"{s['name']} : indisponible"
            else:
                color, label = "lightgray", f"{s['name']} : fermée"
            folium.Marker((s.lat, s.lon), tooltip=label, icon=folium.Icon(color=color, icon="warehouse", prefix="fa")).add_to(m)
    peak = None
    try:
        from ..models.m3_location import zone_peak_pallets
        peak = zone_peak_pallets(data)
    except Exception:
        pass
    for z, r in zones.iterrows():
        v = float(peak.get(z, 0)) if peak is not None else 5
        folium.CircleMarker((r.lat, r.lon), radius=4 + v ** 0.5 * 1.5, color=SERIES[1], fill=True, fill_opacity=0.35,
                            weight=1, tooltip=f"Zone {r['name']} : {v:.1f} palettes/j (pointe)").add_to(m)
    return m


def routes_map(data, stops: pd.DataFrame, sites: pd.DataFrame, platform_id: str | None = None) -> folium.Map:
    S = sites.set_index("platform_id")
    m = folium.Map(location=CENTER, zoom_start=7, tiles="OpenStreetMap")
    st = stops if platform_id is None else stops[stops.platform_id == platform_id]
    for i, ((inst, vid), g) in enumerate(st.groupby(["instance", "vehicle_id"])):
        p = S.loc[g["platform_id"].iloc[0]]
        pts = [(p.lat, p.lon)] + list(zip(g.sort_values("stop")["lat"], g.sort_values("stop")["lon"])) + [(p.lat, p.lon)]
        col = SERIES[i % len(SERIES)]
        folium.PolyLine(pts, color=col, weight=3, opacity=0.85, tooltip=f"{inst} · {vid}").add_to(m)
        for r in g.itertuples():
            folium.CircleMarker((r.lat, r.lon), radius=5, color=col, fill=True, fill_opacity=1,
                                tooltip=f"{r.client} ({'frais' if r.fresh else 'sec'}) : {r.kg:,.0f} kg, "
                                        f"arrivée {r.arrival_min // 60:02d}h{r.arrival_min % 60:02d}").add_to(m)
    for j, s in S[S.open == 1].iterrows():
        folium.Marker((s.lat, s.lon), tooltip=s["name"], icon=folium.Icon(color="blue", icon="warehouse", prefix="fa")).add_to(m)
    return m
