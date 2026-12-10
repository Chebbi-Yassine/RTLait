"""Profils d'objectif : coût, service, ruptures, km, CO2, compromis pondéré.

Chaque modèle expose des critères linéaires nommés :
- ``cost`` : coût en TND (toujours présent) ;
- ``unmet`` : quantités non servies ;  ``unmet_w`` : idem pondérées par la priorité ;
- ``km`` : kilomètres ;  ``co2`` : kg de CO2.
Un critère absent d'un modèle est ignoré : ce modèle optimise alors le coût.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import gurobipy as gp
from gurobipy import GRB


@dataclass
class ObjectiveProfile:
    key: str
    label: str
    order: list[str] = field(default_factory=lambda: ["cost"])  # lexicographique
    weights: dict[str, float] | None = None  # compromis pondéré
    scales: dict[str, float] = field(default_factory=dict)  # normalisation (valeurs de référence)

    def apply(self, model: gp.Model, crit: dict[str, gp.LinExpr]) -> None:
        model.ModelSense = GRB.MINIMIZE
        if self.weights:
            expr = gp.LinExpr()
            for c, w in self.weights.items():
                if c in crit and w:
                    expr += (w / max(self.scales.get(c, 1.0), 1e-9)) * crit[c]
            model.setObjective(expr, GRB.MINIMIZE)
            return
        present = [c for c in self.order if c in crit]
        if present == ["cost"] or len(present) <= 1:
            model.setObjective(crit[present[0]] if present else crit["cost"], GRB.MINIMIZE)
            return
        n = len(present)
        for i, c in enumerate(present):
            model.setObjectiveN(crit[c], index=i, priority=n - i, name=c,
                                reltol=1e-6 if i < n - 1 else 0.0)


PROFILES: dict[str, ObjectiveProfile] = {
    "cout_minimal": ObjectiveProfile("cout_minimal", "Minimiser le coût total"),
    "service_max": ObjectiveProfile("service_max", "Maximiser la satisfaction de la demande", ["unmet", "cost"]),
    "ruptures_min": ObjectiveProfile("ruptures_min", "Minimiser les ruptures (pondérées par priorité)",
                                     ["unmet_w", "cost"]),
    "km_min": ObjectiveProfile("km_min", "Minimiser les kilomètres parcourus", ["km", "cost"]),
    "co2_min": ObjectiveProfile("co2_min", "Minimiser les émissions de CO2", ["co2", "cost"]),
    "compromis": ObjectiveProfile("compromis", "Compromis pondéré coût / service / km / CO2",
                                  weights={"cost": 0.5, "unmet": 0.3, "km": 0.1, "co2": 0.1}),
}


def make_profile(key: str, weights: dict[str, float] | None = None,
                 scales: dict[str, float] | None = None) -> ObjectiveProfile:
    base = PROFILES[key]
    return ObjectiveProfile(base.key, base.label, list(base.order),
                            dict(weights) if weights else (dict(base.weights) if base.weights else None),
                            dict(scales or {}))
