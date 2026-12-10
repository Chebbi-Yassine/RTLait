"""Graphiques Plotly de RTLait.

Palette catégorielle validée (ordre fixe, jamais recyclée) ; un seul axe par graphique ;
marques fines ; info-bulles au survol (comportement par défaut de Plotly).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
GOOD, WARNING, CRITICAL = "#0aac23", "#fbb315", "#dc3c3d"
GRID = "#e6e6e6"
TEXT2 = "#666666"


def _style(fig: go.Figure, title: str | None = None, height: int = 380) -> go.Figure:
    fig.update_layout(
        title=dict(text=title, x=0, xanchor="left", y=0.985, yanchor="top") if title else None, height=height + (30 if title else 0),
        margin=dict(l=10, r=10, t=95 if title else 40, b=10),
        plot_bgcolor="white", paper_bgcolor="white", font=dict(size=13),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, title=None),
        hoverlabel=dict(bgcolor="white"), bargap=0.25, bargroupgap=0.05,
    )
    fig.update_xaxes(showgrid=False, linecolor=GRID, tickfont=dict(color=TEXT2))
    fig.update_yaxes(gridcolor=GRID, zeroline=False, linecolor=GRID, tickfont=dict(color=TEXT2))
    fig.update_traces(marker_line_color="white", marker_line_width=1, selector=dict(type="bar"))
    return fig


def color_map(keys) -> dict:
    """Couleur attachée à l'entité (ordre trié, stable quand un filtre retire des séries)."""
    return {k: SERIES[i % len(SERIES)] for i, k in enumerate(sorted(keys))}


# ------------------------------------------------------------------ M1
def collection_by_supplier(coll: pd.DataFrame) -> go.Figure:
    cm = color_map(coll["supplier_id"].unique())
    fig = px.bar(coll, x="day", y="collected_l", color="supplier_id", color_discrete_map=cm,
                 labels={"day": "Jour", "collected_l": "Lait collecté (L)", "supplier_id": "Centre"},
                 hover_data={"name": True, "available_l": ":,.0f", "surplus_l": ":,.0f"})
    return _style(fig, "Lait collecté par centre et par jour")


def quality_vs_specs(fam: pd.DataFrame, specs: pd.DataFrame, attr: str = "MG") -> go.Figure:
    f = fam.dropna(subset=[f"{attr}_pct"])
    cm = color_map(f["family"].unique())
    fig = go.Figure()
    for k, g in f.groupby("family"):
        fig.add_scatter(x=g["day"], y=g[f"{attr}_pct"], mode="lines+markers", name=k, line=dict(width=2, color=cm[k]),
                        marker=dict(size=8))
        s = specs[(specs.family == k) & (specs.attribute == attr)]
        if len(s):
            lo, hi = float(s.min_pct.iloc[0]), float(s.max_pct.iloc[0])
            fig.add_hrect(y0=lo, y1=min(hi, lo + 3), fillcolor=cm[k], opacity=0.07, line_width=0)
    fig.update_yaxes(title=f"Teneur {attr} (%)")
    fig.update_xaxes(title="Jour")
    return _style(fig, f"Teneur en {'matière grasse' if attr == 'MG' else 'protéines'} obtenue (bandes : spécification)")


# ------------------------------------------------------------------ M2
def production_gantt(prod: pd.DataFrame) -> go.Figure:
    p = prod[prod["qty"] > 0].copy()
    cm = color_map(p["product_id"].unique())
    fig = px.bar(p, x="day", y="qty", color="product_id", facet_row="line_id", color_discrete_map=cm,
                 labels={"day": "Jour", "qty": "Quantité (u)", "product_id": "Produit", "line_id": "Ligne"})
    fig.for_each_annotation(lambda a: a.update(text=a.text.split("=")[-1]))
    fig.update_yaxes(matches=None)
    return _style(fig, "Plan de production par ligne", height=140 * p["line_id"].nunique() + 80)


def line_heatmap(lines: pd.DataFrame) -> go.Figure:
    pv = lines.pivot(index="line_id", columns="day", values="utilization")
    fig = go.Figure(go.Heatmap(z=pv.values * 100, x=pv.columns, y=pv.index,
                               colorscale=[[0, "#f2f2f2"], [0.5, "#84b9f3"], [1, "#0e3d7e"]], zmin=0, zmax=100,
                               colorbar=dict(title="%"), hovertemplate="Ligne %{y}, jour %{x} : %{z:.0f} %<extra></extra>",
                               xgap=2, ygap=2))
    fig.update_xaxes(title="Jour")
    return _style(fig, "Utilisation des lignes (heures utilisées / heures disponibles)", height=300)


def stock_curves(inv: pd.DataFrame, product: str) -> go.Figure:
    g = inv[inv.product_id == product]
    fig = go.Figure()
    fig.add_scatter(x=g["day"], y=g["stock"], mode="lines+markers", name="Stock fin de jour",
                    line=dict(width=2, color=SERIES[0]), marker=dict(size=8))
    fig.add_scatter(x=g["day"], y=g["safety_stock"], mode="lines", name="Stock de sécurité",
                    line=dict(width=2, color=TEXT2, dash="dash"))
    if g["waste"].sum() > 0:
        fig.add_bar(x=g["day"], y=g["waste"], name="Périmés", marker_color=CRITICAL)
    fig.update_xaxes(title="Jour")
    fig.update_yaxes(title="Unités")
    return _style(fig, f"Stock du produit {product}")


def service_bars(ships: pd.DataFrame) -> go.Figure:
    s = ships.groupby("product_id", as_index=False)[["shipped", "unmet"]].sum()
    fig = go.Figure()
    fig.add_bar(x=s["product_id"], y=s["shipped"], name="Servi", marker_color=SERIES[0])
    fig.add_bar(x=s["product_id"], y=s["unmet"], name="Non servi", marker_color=SERIES[1])
    fig.update_layout(barmode="stack")
    fig.update_yaxes(title="Unités sur l'horizon")
    return _style(fig, "Demande servie et ruptures par produit")


# ------------------------------------------------------------------ M4
def route_timeline(stops: pd.DataFrame, vehicles: pd.DataFrame, instance: str) -> go.Figure:
    s = stops[stops.instance == instance]
    v = vehicles[vehicles.instance == instance]
    fig = go.Figure()
    cm = color_map(v["vehicle_id"])
    for vid, g in s.groupby("vehicle_id"):
        row = v[v.vehicle_id == vid].iloc[0]
        fig.add_scatter(x=[row.start_min / 60, row.end_min / 60], y=[vid, vid], mode="lines",
                        line=dict(color=cm[vid], width=2), name=vid, showlegend=False, hoverinfo="skip")
        fig.add_scatter(x=g["arrival_min"] / 60, y=[vid] * len(g), mode="markers+text", text=g["client_id"],
                        textposition="top center", marker=dict(size=10, color=cm[vid], line=dict(color="white", width=2)),
                        name=vid, customdata=np.stack([g["tw_open_min"] / 60, g["tw_close_min"] / 60, g["kg"]], axis=1),
                        hovertemplate="%{text} : arrivée %{x:.2f} h<br>fenêtre %{customdata[0]:.1f}-%{customdata[1]:.1f} h"
                                      "<br>%{customdata[2]:,.0f} kg<extra></extra>")
    fig.update_xaxes(title="Heure de la journée", range=[4.5, 20])
    return _style(fig, f"Chronologie des tournées ({instance})", height=120 + 45 * max(len(v), 1))


# ------------------------------------------------------------------ comparaison
def grouped_kpi_bars(df: pd.DataFrame, kpis: list[str], labels: dict) -> go.Figure:
    """df : index = kpi, colonnes = scénarios (valeurs brutes)."""
    fig = go.Figure()
    cols = list(df.columns)
    for i, c in enumerate(cols):
        fig.add_bar(x=[labels.get(k, k) for k in kpis], y=[df.at[k, c] if k in df.index else None for k in kpis],
                    name=c, marker_color=SERIES[i % len(SERIES)])
    fig.update_layout(barmode="group")
    fig.update_yaxes(title="TND")
    return _style(fig, "Décomposition des coûts par scénario", height=420)


def delta_bars(df: pd.DataFrame, ref: str, kpis: list[str], labels: dict) -> go.Figure:
    """Écarts relatifs à la référence (%), un panneau par scénario : barres autour de zéro."""
    others = [c for c in df.columns if c != ref]
    rows = []
    for c in others:
        for k in kpis:
            if k in df.index and df.at[k, ref]:
                rows.append({"scénario": c, "KPI": labels.get(k, k),
                             "écart": (df.at[k, c] - df.at[k, ref]) / abs(df.at[k, ref]) * 100})
    d = pd.DataFrame(rows)
    if d.empty:
        return _style(go.Figure(), "Aucun écart à afficher")
    cm = {c: SERIES[(i + 1) % len(SERIES)] for i, c in enumerate(others)}
    fig = px.bar(d, x="écart", y="KPI", color="scénario", barmode="group", orientation="h", color_discrete_map=cm,
                 labels={"écart": "Écart à la référence (%)", "KPI": ""})
    fig.add_vline(x=0, line_color=TEXT2, line_width=1)
    return _style(fig, f"Écarts relatifs à « {ref} »", height=140 + 26 * len(kpis) * max(len(others), 1) ** 0.5)


def pareto_front(points: pd.DataFrame) -> go.Figure:
    fig = go.Figure(go.Scatter(x=points["taux_service"] * 100, y=points["cout_total"], mode="lines+markers+text",
                               text=[f"α={a:.2f}" for a in points["alpha"]], textposition="top left",
                               line=dict(color=SERIES[0], width=2), marker=dict(size=9),
                               hovertemplate="Service %{x:.1f} %<br>Coût %{y:,.0f} TND<extra></extra>"))
    fig.update_xaxes(title="Taux de satisfaction de la demande (%)")
    fig.update_yaxes(title="Coût total (TND)")
    return _style(fig, "Frontière coût-service (ε-contrainte sur le taux de service)")
