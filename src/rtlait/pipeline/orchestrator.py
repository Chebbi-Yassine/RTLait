"""Orchestrateur : M3 -> M1 (1re passe) -> M2 -> M1 (2e passe) -> M4, puis KPI et sauvegarde."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from ..data.loader import Dataset
from ..io.results_db import ResultsDB
from ..kpi.consolidation import consolidate
from ..models.base import ModuleResult, SolverSettings
from ..models.m1_supply import SupplyModel, requirements_from_production
from ..models.m2_production import ProductionModel
from ..models.m3_location import LocationModel
from ..models.m4_routing import run_routing
from ..models.objectives import ObjectiveProfile, make_profile
from ..scenarios.engine import apply_scenario, describe_change

STEPS = ["M3", "M1_passe1", "M2", "M1_passe2", "M4"]
STEP_LABELS = {"M3": "M3 · Plateformes (PLNE)", "M1_passe1": "M1 · Lait cru, 1re passe (PL)",
               "M2": "M2 · Production et stocks (PLM)", "M1_passe2": "M1 · Lait cru, 2e passe (PL)",
               "M4": "M4 · Tournées (PLNE)"}


@dataclass
class RunResult:
    run_id: str
    scenario_id: str
    scenario_name: str
    dataset_name: str
    data_hash: str
    profile: str
    changes: list[str] = field(default_factory=list)
    modules: dict[str, ModuleResult] = field(default_factory=dict)
    kpis: dict[str, float] = field(default_factory=dict)
    created: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))

    @property
    def status(self) -> str:
        if all(r.ok for r in self.modules.values()) and len(self.modules) == len(STEPS):
            return "complet"
        return "incomplet"

    @property
    def messages(self) -> list[str]:
        out = []
        for step, r in self.modules.items():
            out += [f"[{STEP_LABELS[step]}] {m}" for m in r.messages]
        return out


def milk_value_from_m1(r1: ModuleResult, data: Dataset) -> dict[str, float]:
    """Valorisation de la matière première dans l'objectif de M2 (hors coût consolidé).

    On retient le coût d'opportunité : un litre de lait que M2 n'utilise pas est revendu
    (prix de revente des excédents), un litre de crème non transformé en beurre est vendu
    (valeur de la crème). Les contrats d'enlèvement minimal rendent en effet le lait déjà
    collecté peu coûteux à la marge ; le coût moyen d'achat surestimerait ce coût, et le
    dual de M1 s'envole les jours où la réception sature (constaté sur les scénarios de tension).
    """
    fams = r1.tables["families"]["family"].unique()
    out = {f: data.param("surplus_value_tnd_l") for f in fams}
    out["CREME"] = data.param("cream_value_tnd_l")
    return out


def run_chain(data: Dataset, scenario: dict | None = None, profile: str | ObjectiveProfile = "cout_minimal",
              settings: SolverSettings | None = None, db: ResultsDB | None = None,
              stop_after: str | None = None, progress=None) -> RunResult:
    scenario = scenario or {"scenario_id": "S1_reference", "name": "Référence", "changes": []}
    ds = apply_scenario(data, scenario) if scenario.get("changes") else data
    settings = settings or SolverSettings(time_limit=data.param("time_limit_s"), mip_gap=data.param("mip_gap"))
    if isinstance(profile, str):
        profile = make_profile(scenario.get("objective_profile") or profile)
    run = RunResult(ResultsDB.new_run_id(), scenario.get("scenario_id", "perso"), scenario.get("name", "Personnalisé"),
                    data.name, ds.fingerprint(), profile.key, [describe_change(c) for c in scenario.get("changes", [])])

    def step(name, fn):
        if progress:
            progress(name)
        r = fn()
        run.modules[name] = r
        return r

    r3 = step("M3", lambda: LocationModel(ds, settings=settings, profile=profile).run())
    if r3.ok and stop_after != "M3":
        r1 = step("M1_passe1", lambda: SupplyModel(ds, {}, settings=settings, profile=profile).run())
        if r1.ok and stop_after != "M1_passe1":
            up2 = {"client_platform": r3.tables["client_platform"], "sites": r3.tables["sites"],
                   "milk_available": r1.tables["families"], "cream_available": r1.tables["cream_available"],
                   "milk_value": milk_value_from_m1(r1, ds)}
            r2 = step("M2", lambda: ProductionModel(ds, up2, settings=settings, profile=profile).run())
            if r2.ok and stop_after != "M2":
                req, cream = requirements_from_production(ds, r2.tables["production_total"])
                step("M1_passe2", lambda: SupplyModel(ds, {"requirements": req, "cream_need": cream},
                                                      settings=settings, profile=profile).run())
                up4 = {"client_platform": r3.tables["client_platform"], "shipments": r2.tables["shipments"]}
                step("M4", lambda: run_routing(ds, up4, settings, profile))
    run.kpis = consolidate(ds, run.modules)
    if db is not None:
        db.save(run)
    return run
