"""Classe de base commune aux quatre modèles Gurobi."""
from __future__ import annotations

import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import gurobipy as gp
import pandas as pd
from gurobipy import GRB

from ..data.loader import Dataset
from .objectives import ObjectiveProfile, PROFILES

LICENSE_LIMIT = 2000  # licence restreinte livrée avec le package pip gurobipy

STATUS_LABELS = {
    GRB.OPTIMAL: "optimal", GRB.INFEASIBLE: "irréalisable", GRB.INF_OR_UNBD: "irréalisable ou non borné",
    GRB.UNBOUNDED: "non borné", GRB.TIME_LIMIT: "limite de temps", GRB.INTERRUPTED: "interrompu",
    GRB.SUBOPTIMAL: "sous-optimal",
}


@dataclass
class SolverSettings:
    time_limit: float = 60.0
    mip_gap: float = 0.01
    verbose: bool = False
    elastic: bool = False  # en cas d'irréalisabilité, tenter feasRelax


@dataclass
class ModuleResult:
    module: str
    label: str
    problem_class: str
    status: str
    ok: bool
    objective: float | None = None
    cost: float | None = None
    gap: float | None = None
    runtime: float = 0.0
    n_vars: int = 0
    n_bin: int = 0
    n_int: int = 0
    n_constrs: int = 0
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)
    components: dict[str, float] = field(default_factory=dict)
    kpis: dict[str, float] = field(default_factory=dict)
    duals: pd.DataFrame | None = None
    messages: list[str] = field(default_factory=list)
    iis: list[str] = field(default_factory=list)

    def summary(self) -> dict:
        return {"module": self.module, "classe": self.problem_class, "statut": self.status,
                "objectif": self.objective, "coût": self.cost, "gap": self.gap,
                "temps_s": round(self.runtime, 3), "variables": self.n_vars, "binaires": self.n_bin,
                "entières": self.n_int, "contraintes": self.n_constrs}


class ModelError(Exception):
    pass


class OptimizationModule(ABC):
    name = "M?"
    label = ""
    problem_class = ""
    excluded_components: set[str] = set()  # dans l'objectif mais hors coût consolidé

    def __init__(self, data: Dataset, upstream: dict | None = None, settings: SolverSettings | None = None,
                 profile: ObjectiveProfile | str | None = None, instance: str = ""):
        self.data = data
        self.upstream = upstream or {}
        self.settings = settings or SolverSettings()
        if isinstance(profile, str) or profile is None:
            profile = PROFILES[profile or "cout_minimal"]
        self.profile = profile
        self.instance = instance
        self.env = gp.Env(empty=True)
        self.env.setParam("OutputFlag", 1 if self.settings.verbose else 0)
        self.env.start()
        self.model = gp.Model(f"{self.name}{instance}", env=self.env)
        self.components: dict[str, gp.LinExpr] = {}
        self.criteria: dict[str, gp.LinExpr] = {}
        self.messages: list[str] = []

    # ------------------------------------------------------------ à définir
    @abstractmethod
    def build(self) -> None:
        """Crée variables, contraintes nommées, self.components (TND) et self.criteria."""

    @abstractmethod
    def extract(self) -> tuple[dict[str, pd.DataFrame], dict[str, float]]:
        """Renvoie les tables de sortie et les KPI du module."""

    def precheck(self) -> list[str]:
        """Contrôles métier avant résolution ; une liste non vide bloque la résolution."""
        return []

    def describe_constraint(self, cname: str) -> str:
        return cname

    # ------------------------------------------------------------ commun
    def _cost_expr(self) -> gp.LinExpr:
        return gp.quicksum(self.components.values())

    def _apply_objective(self) -> None:
        crit = dict(self.criteria)
        crit["cost"] = self._cost_expr()
        self.profile.apply(self.model, crit)

    def _result(self, status: str, ok: bool) -> ModuleResult:
        m = self.model
        r = ModuleResult(self.name, self.label, self.problem_class, status, ok, messages=list(self.messages))
        try:
            r.n_vars, r.n_constrs = m.NumVars, m.NumConstrs
            r.n_bin, r.n_int = m.NumBinVars, m.NumIntVars - m.NumBinVars
            r.runtime = m.Runtime
        except gp.GurobiError:
            pass
        return r

    def run(self) -> ModuleResult:
        problems = self.precheck()
        if problems:
            r = self._result("données incohérentes", False)
            r.messages += problems
            return r
        t0 = time.time()
        self.build()
        self.model.update()
        self._apply_objective()
        m = self.model
        m.Params.TimeLimit = self.settings.time_limit
        m.Params.MIPGap = self.settings.mip_gap * getattr(self, "gap_factor", 1.0)
        try:
            m.optimize()
        except gp.GurobiError as e:
            r = self._result("erreur de licence" if "size-limited" in str(e) else "erreur Gurobi", False)
            if "size-limited" in str(e):
                r.messages.append(
                    f"Le modèle {self.name}{self.instance} a {m.NumVars} variables et {m.NumConstrs} contraintes : "
                    f"la licence gratuite du package pip gurobipy est limitée à {LICENSE_LIMIT}. "
                    "Utilisez le jeu de données « moyen » ou « petit », réduisez l'horizon, ou installez "
                    "une licence académique Gurobi.")
            else:
                r.messages.append(str(e))
            return r
        status = STATUS_LABELS.get(m.Status, f"statut {m.Status}")
        if m.Status in (GRB.INFEASIBLE, GRB.INF_OR_UNBD):
            return self.diagnose()
        if m.SolCount == 0:
            r = self._result(status, False)
            r.messages.append("Aucune solution trouvée dans la limite de temps : augmentez la limite ou réduisez l'instance.")
            return r
        r = self._result(status, True)
        r.objective = m.ObjVal if m.NumObj <= 1 else self._cost_expr().getValue()
        r.components = {k: float(v.getValue()) for k, v in self.components.items()}
        r.cost = float(sum(v for k, v in r.components.items() if k not in self.excluded_components))
        try:
            r.gap = float(m.MIPGap) if m.IsMIP else 0.0
        except (gp.GurobiError, AttributeError):
            r.gap = 0.0
        r.tables, r.kpis = self.extract()
        r.runtime = time.time() - t0
        if not m.IsMIP and m.NumObj <= 1:
            r.duals = self._duals()
        return r

    def _duals(self) -> pd.DataFrame:
        rows = [{"contrainte": c.ConstrName, "dual": c.Pi, "écart": c.Slack}
                for c in self.model.getConstrs() if abs(c.Pi) > 1e-7]
        return pd.DataFrame(rows, columns=["contrainte", "dual", "écart"])

    def diagnose(self) -> ModuleResult:
        m = self.model
        r = self._result("irréalisable", False)
        try:
            if m.Status == GRB.INF_OR_UNBD:
                m.Params.DualReductions = 0
                m.optimize()
            m.computeIIS()
            names = [c.ConstrName for c in m.getConstrs() if c.IISConstr]
            bounds = [v.VarName for v in m.getVars() if v.IISLB or v.IISUB]
            if bounds:
                self.messages.append(f"({len(bounds)} borne(s) de variables font aussi partie du conflit.)")
            r.iis = names
            readable = []
            for n in names[:30]:
                txt = self.describe_constraint(n)
                if txt not in readable:
                    readable.append(txt)
            r.messages = list(self.messages) + ["Le modèle est irréalisable. Ensemble minimal de contraintes en conflit (IIS) :"]
            r.messages += [f"• {t}" for t in readable]
        except gp.GurobiError as e:
            r.messages.append(f"Diagnostic IIS impossible : {e}")
        return r


def split_name(cname: str) -> tuple[str, list[str]]:
    """'cap[FR8_1]' -> ('cap', ['FR8_1'])"""
    mt = re.match(r"([^\[]+)\[(.*)\]$", cname)
    if not mt:
        return cname, []
    return mt.group(1), mt.group(2).split(",")
