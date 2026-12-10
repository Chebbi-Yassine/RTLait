"""Fonctions partagées par les pages Streamlit."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from rtlait.data.loader import load_dataset  # noqa: E402
from rtlait.io.results_db import ResultsDB  # noqa: E402
from rtlait.kpi.consolidation import KPI_LABELS, PCT  # noqa: E402
from rtlait.models.base import SolverSettings  # noqa: E402
from rtlait.models.objectives import PROFILES, make_profile  # noqa: E402
from rtlait.pipeline.orchestrator import STEP_LABELS, run_chain  # noqa: E402

SAMPLES = {"moyen (par défaut, sous la licence gratuite)": "moyen", "petit (validation rapide)": "petit",
           "grand (licence académique requise)": "grand"}


def setup(title: str, icon: str = "🥛"):
    st.set_page_config(page_title=f"RTLait · {title}", page_icon=icon, layout="wide")
    st.markdown("""<style>
        div[data-testid="stMetric"] {background:#f7f8fa;border:1px solid #e6e6e6;border-radius:10px;padding:10px 14px;}
        div[data-testid="stMetricLabel"] p {font-size:0.85rem;color:#555;}
        </style>""", unsafe_allow_html=True)
    init_state()
    sidebar()


def init_state():
    ss = st.session_state
    if "db" not in ss:
        ss.db = ResultsDB()
    if "dataset" not in ss:
        ss.dataset = load_dataset(ROOT / "data" / "sample" / "moyen", name="exemple moyen (synthétique)")
    ss.setdefault("runs", {})
    ss.setdefault("last_run_id", None)
    ss.setdefault("scenario", {"scenario_id": "S1_reference", "name": "Référence", "changes": [],
                               "objective_profile": "cout_minimal"})
    ss.setdefault("weights", {"cost": 0.5, "unmet": 0.3, "km": 0.1, "co2": 0.1})
    ss.setdefault("time_limit", float(ss.dataset.param("time_limit_s")))
    ss.setdefault("mip_gap", float(ss.dataset.param("mip_gap")))


def sidebar():
    ss = st.session_state
    with st.sidebar:
        st.markdown("### RTLait")
        st.caption("Aide à la décision pour une usine laitière · données synthétiques")
        st.markdown(f"**Jeu de données :** {ss.dataset.name}")
        st.markdown(f"**Scénario courant :** {ss.scenario['name']}")
        st.markdown(f"**Objectif :** {PROFILES[ss.scenario.get('objective_profile', 'cout_minimal')].label}")
        with st.expander("Réglages du solveur"):
            ss.time_limit = st.number_input("Limite de temps par modèle (s)", 5.0, 600.0, float(ss.time_limit), 5.0)
            ss.mip_gap = st.number_input("Écart d'optimalité (gap) accepté", 0.0, 0.1, float(ss.mip_gap), 0.001,
                                         format="%.3f")
        if ss.last_run_id:
            r = ss.runs[ss.last_run_id]
            st.markdown(f"**Dernier run :** {r.scenario_name} ({r.status})")


def current_profile():
    ss = st.session_state
    key = ss.scenario.get("objective_profile", "cout_minimal")
    scales = None
    if key == "compromis":
        ref = reference_run()
        if ref:
            scales = {"cost": ref.kpis.get("cout_total", 1), "unmet": max(ref.kpis.get("ruptures_u", 0), 1000),
                      "km": max(ref.kpis.get("km_tournees_jour", 1), 1), "co2": max(ref.kpis.get("co2_total_kg", 1), 1)}
        else:
            scales = {"cost": 1e6, "unmet": 1e3, "km": 1e3, "co2": 1e4}
        return make_profile(key, ss.weights, scales)
    return make_profile(key)


def reference_run():
    for r in st.session_state.runs.values():
        if r.scenario_id == "S1_reference":
            return r
    return None


def launch(scenario: dict | None = None, stop_after: str | None = None, label: str | None = None):
    ss = st.session_state
    sc = dict(scenario or ss.scenario)
    settings = SolverSettings(time_limit=ss.time_limit, mip_gap=ss.mip_gap)
    status = st.status(label or f"Optimisation : {sc['name']}", expanded=True)

    def progress(step):
        status.write(f"Résolution de {STEP_LABELS[step]}…")
    try:
        prof = current_profile() if scenario is None else make_profile(sc.get("objective_profile", "cout_minimal"))
        run = run_chain(ss.dataset, sc, profile=prof, settings=settings, db=ss.db, stop_after=stop_after,
                        progress=progress)
    except Exception as e:  # données invalides après scénario, etc.
        status.update(label=f"Échec : {e}", state="error")
        st.error(str(e))
        return None
    ss.runs[run.run_id] = run
    ss.last_run_id = run.run_id
    ok = run.status == "complet"
    status.update(label=f"{sc['name']} : chaîne {'complète' if ok else 'incomplète'} "
                        f"(coût total {run.kpis.get('cout_total', 0):,.0f} TND)", state="complete" if ok else "error",
                  expanded=not ok)
    return run


def last_run():
    ss = st.session_state
    return ss.runs.get(ss.last_run_id) if ss.last_run_id else None


def pick_run(key: str = "pick"):
    ss = st.session_state
    if not ss.runs:
        st.info("Aucun résultat pour l'instant. Lancez la chaîne depuis l'accueil ou la page « Paramètres du scénario ».")
        return None
    ids = list(ss.runs)[::-1]
    sel = st.selectbox("Résultat affiché", ids, index=0, key=key,
                       format_func=lambda i: f"{ss.runs[i].scenario_name} · {ss.runs[i].created[11:19]} · {ss.runs[i].status}")
    return ss.runs[sel]


def fmt_kpi(k: str, v: float | None) -> str:
    if v is None:
        return "–"
    unit = KPI_LABELS.get(k, ("", ""))[1]
    if unit == "-":
        unit = ""
    if k in PCT:
        return f"{v * 100:.1f} %"
    if unit == "TND":
        return f"{v:,.0f} TND".replace(",", " ")
    return f"{v:,.0f} {unit}".replace(",", " ").strip()


def kpi_cards(run, keys: list[str], ref=None, cols: int = 4):
    c = st.columns(cols)
    for i, k in enumerate(keys):
        v = run.kpis.get(k)
        delta = None
        if ref is not None and ref is not run and ref.kpis.get(k):
            d = (v - ref.kpis[k]) / abs(ref.kpis[k]) * 100 if v is not None else None
            delta = f"{d:+.1f} % vs réf." if d is not None else None
        inverse = k.startswith("cout") or k in ("ruptures_u", "perimes_u", "co2_total_kg", "distance_totale_km", "penalites")
        c[i % cols].metric(KPI_LABELS.get(k, (k,))[0], fmt_kpi(k, v), delta,
                           delta_color="inverse" if inverse else "normal")


def solver_report(run, steps: list[str]):
    rows = []
    for s in steps:
        r = run.modules.get(s)
        if r is None:
            continue
        d = r.summary()
        d["étape"] = STEP_LABELS[s]
        rows.append(d)
    if rows:
        df = pd.DataFrame(rows).set_index("étape").drop(columns=["module"])
        st.dataframe(df, width="stretch")
    for s in steps:
        r = run.modules.get(s)
        if r is None:
            st.warning(f"{STEP_LABELS[s]} n'a pas été résolu (un module amont a échoué).")
            continue
        if not r.ok:
            st.error(f"{STEP_LABELS[s]} : {r.status}")
        for m in r.messages:
            (st.error if not r.ok else st.caption)(m)


def components_table(r):
    if not r.components:
        return
    df = pd.DataFrame([{"composante": k.replace("_", " "), "TND": v} for k, v in r.components.items()])
    st.dataframe(df.style.format({"TND": "{:,.0f}"}), hide_index=True, width="stretch")


def module_header(step: str, title: str, intro: str):
    """En-tête commun aux pages de module : choix du run, relance partielle, rapport solveur.

    Retourne (run, ModuleResult) ou (run, None) si l'étape n'a pas été résolue.
    """
    st.title(title)
    st.markdown(intro)
    c1, c2 = st.columns([3, 1])
    with c2:
        st.write("")
        if st.button(f"Relancer jusqu'à {step.split('_')[0]}", width="stretch",
                     help="Résout la chaîne dans l'ordre M3, M1, M2, M1, M4 et s'arrête après ce module."):
            launch(stop_after=step, label=f"Chaîne jusqu'à {STEP_LABELS[step]}")
    with c1:
        run = pick_run(key=f"pick_{step}")
    if run is None:
        return None, None
    r = run.modules.get(step)
    if r is None:
        st.warning(f"{STEP_LABELS[step]} n'a pas été résolu dans ce run (un module amont a échoué ou la chaîne "
                   "s'est arrêtée avant).")
        solver_report(run, list(run.modules))
        return run, None
    with st.expander("Rapport du solveur", expanded=not r.ok):
        solver_report(run, [step])
        if r.iis:
            st.markdown("**Contraintes en conflit (IIS)**")
            st.code("\n".join(r.iis[:40]))
    return run, r
