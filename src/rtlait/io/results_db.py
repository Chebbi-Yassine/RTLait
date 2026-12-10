"""Base de résultats SQLite commune : un run par scénario, sorties de chaque module, KPI."""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

import pandas as pd

DEFAULT_DB = Path(__file__).resolve().parents[3] / "results" / "rtlait.db"


class ResultsDB:
    def __init__(self, path: str | Path = DEFAULT_DB):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._con() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS runs (run_id TEXT PRIMARY KEY, created TEXT, scenario_id TEXT,
                         scenario_name TEXT, dataset TEXT, data_hash TEXT, profile TEXT, status TEXT, changes TEXT)""")
            c.execute("""CREATE TABLE IF NOT EXISTS module_runs (run_id TEXT, step TEXT, module TEXT, classe TEXT,
                         statut TEXT, objectif REAL, cout REAL, gap REAL, temps_s REAL, variables INTEGER,
                         binaires INTEGER, entieres INTEGER, contraintes INTEGER, messages TEXT)""")
            c.execute("CREATE TABLE IF NOT EXISTS kpis (run_id TEXT, kpi TEXT, value REAL)")

    def _con(self):
        return sqlite3.connect(self.path)

    @staticmethod
    def new_run_id() -> str:
        return datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]

    def save(self, run) -> None:
        with self._con() as c:
            c.execute("DELETE FROM runs WHERE run_id = ?", (run.run_id,))
            c.execute("INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?)",
                      (run.run_id, run.created, run.scenario_id, run.scenario_name, run.dataset_name, run.data_hash,
                       run.profile, run.status, json.dumps(run.changes, ensure_ascii=False)))
            for step, r in run.modules.items():
                s = r.summary()
                c.execute("INSERT INTO module_runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          (run.run_id, step, s["module"], s["classe"], s["statut"], s["objectif"], s["coût"], s["gap"],
                           s["temps_s"], s["variables"], s["binaires"], s["entières"], s["contraintes"],
                           "\n".join(r.messages)))
            c.executemany("INSERT INTO kpis VALUES (?,?,?)",
                          [(run.run_id, k, float(v)) for k, v in run.kpis.items() if v is not None])
            for step, r in run.modules.items():
                for name, df in r.tables.items():
                    if isinstance(df, pd.DataFrame) and not df.empty:
                        tab = f"out_{step}_{name}".lower()
                        df.assign(run_id=run.run_id).to_sql(tab, c, if_exists="append", index=False)

    def runs(self) -> pd.DataFrame:
        with self._con() as c:
            return pd.read_sql("SELECT * FROM runs ORDER BY created DESC", c)

    def kpis(self, run_ids: list[str]) -> pd.DataFrame:
        if not run_ids:
            return pd.DataFrame()
        q = ",".join("?" * len(run_ids))
        with self._con() as c:
            df = pd.read_sql(f"SELECT * FROM kpis WHERE run_id IN ({q})", c, params=run_ids)
        return df.pivot_table(index="kpi", columns="run_id", values="value")

    def module_runs(self, run_id: str) -> pd.DataFrame:
        with self._con() as c:
            return pd.read_sql("SELECT * FROM module_runs WHERE run_id = ?", c, params=[run_id])

    def table(self, run_id: str, step: str, name: str) -> pd.DataFrame:
        tab = f"out_{step}_{name}".lower()
        with self._con() as c:
            try:
                return pd.read_sql(f"SELECT * FROM {tab} WHERE run_id = ?", c, params=[run_id])
            except Exception:
                return pd.DataFrame()

    def delete(self, run_id: str) -> None:
        with self._con() as c:
            tabs = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")]
            for t in tabs:
                c.execute(f"DELETE FROM {t} WHERE run_id = ?", (run_id,))
