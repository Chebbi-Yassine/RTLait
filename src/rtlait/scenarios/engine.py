"""Moteur de scénarios : un scénario est une liste nommée de modifications des tables.

Exemple :
{"scenario_id": "S2", "name": "Transport +20 %", "objective_profile": "cout_minimal",
 "changes": [{"table": "vehicles", "column": "cost_km", "op": "mul", "value": 1.2},
             {"table": "parameters", "column": "value", "op": "mul", "value": 1.2,
              "where": {"key": ["trunk_cost_pal_km", "collection_cost_l_km"]}}]}
Opérations : mul (multiplier), add (ajouter), set (fixer). Filtre ``where`` facultatif :
colonne -> valeur ou liste de valeurs.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from ..data.loader import Dataset, validate_tables

CATALOG = Path(__file__).with_name("catalog.json")


def load_catalog(path: Path | None = None) -> list[dict]:
    return json.loads((path or CATALOG).read_text(encoding="utf-8"))


def _mask(df: pd.DataFrame, where: dict | None) -> pd.Series:
    m = pd.Series(True, index=df.index)
    for col, val in (where or {}).items():
        if col not in df.columns:
            raise KeyError(f"colonne de filtre inconnue : {col}")
        vals = val if isinstance(val, list) else [val]
        m &= df[col].isin(vals)
    return m


def describe_change(ch: dict) -> str:
    sym = {"mul": "×", "add": "+", "set": "="}[ch["op"]]
    where = ""
    if ch.get("where"):
        where = " si " + ", ".join(f"{k} ∈ {v}" if isinstance(v, list) else f"{k} = {v}" for k, v in ch["where"].items())
    return f"{ch['table']}.{ch['column']} {sym} {ch['value']}{where}"


def apply_scenario(ds: Dataset, scenario: dict) -> Dataset:
    out = ds.copy()
    for ch in scenario.get("changes", []):
        t, col, op, val = ch["table"], ch["column"], ch["op"], ch["value"]
        if t == "parameters" and ch.get("where", {}).get("key"):
            keys = ch["where"]["key"]
            for k in (keys if isinstance(keys, list) else [keys]):
                cur = out.param(k)
                new = cur * val if op == "mul" else cur + val if op == "add" else val
                out.set_param(k, new)
            continue
        df = out.tables[t]
        if col not in df.columns:
            raise KeyError(f"colonne inconnue : {t}.{col}")
        m = _mask(df, ch.get("where"))
        if op in ("mul", "add") or isinstance(val, float):
            df[col] = df[col].astype(float)
        if op == "mul":
            df.loc[m, col] = df.loc[m, col] * val
        elif op == "add":
            df.loc[m, col] = df.loc[m, col] + val
        elif op == "set":
            df.loc[m, col] = val
        else:
            raise ValueError(f"opération inconnue : {op}")
        if df[col].dtype.kind == "i":
            df[col] = df[col].round().astype(int)
    clean, report = validate_tables(out.tables)
    if not report.ok:
        raise ValueError("Le scénario rend les données invalides :\n" + report.summary())
    out.tables = clean
    out.name = f"{ds.name} | {scenario.get('name', scenario.get('scenario_id', 'scénario'))}"
    return out
