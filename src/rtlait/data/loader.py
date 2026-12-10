"""Chargement et validation des jeux de données (CSV, Excel, JSON).

Formats acceptés :
- un dossier contenant un fichier CSV par table (``suppliers.csv``...) ;
- un classeur Excel avec une feuille par table ;
- un fichier JSON ``{"suppliers": [{...}, ...], ...}``.
"""
from __future__ import annotations

import copy
import hashlib
import io
import json
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from .schemas import DEFAULT_PARAMETERS, SCHEMAS


class DataValidationError(Exception):
    def __init__(self, report: "ValidationReport"):
        super().__init__(report.summary())
        self.report = report


@dataclass
class Issue:
    table: str
    row: int | None
    rule: str
    message: str
    severity: str = "erreur"  # ou "avertissement"


@dataclass
class ValidationReport:
    issues: list[Issue] = field(default_factory=list)

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "erreur"]

    @property
    def ok(self) -> bool:
        return not self.errors

    def add(self, table, row, rule, message, severity="erreur"):
        self.issues.append(Issue(table, row, rule, message, severity))

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame([i.__dict__ for i in self.issues],
                            columns=["table", "row", "rule", "message", "severity"])

    def summary(self) -> str:
        if self.ok:
            return f"Données valides ({len(self.issues)} avertissement(s))."
        lines = [f"{len(self.errors)} erreur(s) dans les données :"]
        for i in self.errors[:15]:
            where = f"{i.table}" + (f", ligne {i.row}" if i.row is not None else "")
            lines.append(f"- {where} : {i.message} [{i.rule}]")
        return "\n".join(lines)


@dataclass
class Dataset:
    tables: dict[str, pd.DataFrame]
    name: str = "jeu"

    def __getitem__(self, key: str) -> pd.DataFrame:
        return self.tables[key]

    def param(self, key: str) -> float:
        p = self.tables["parameters"]
        hit = p.loc[p["key"] == key, "value"]
        if len(hit):
            return float(hit.iloc[0])
        return float(DEFAULT_PARAMETERS[key][0])

    def set_param(self, key: str, value: float) -> None:
        p = self.tables["parameters"]
        if (p["key"] == key).any():
            p.loc[p["key"] == key, "value"] = float(value)
        else:
            unit, desc = DEFAULT_PARAMETERS.get(key, (None, "", ""))[1:]
            self.tables["parameters"] = pd.concat(
                [p, pd.DataFrame([{"key": key, "value": float(value), "unit": unit, "description": desc}])],
                ignore_index=True)

    def copy(self) -> "Dataset":
        return Dataset({k: v.copy(deep=True) for k, v in self.tables.items()}, self.name)

    @property
    def days(self) -> list[int]:
        horizon = int(self.param("horizon_days"))
        days = sorted(self.tables["demand"]["day"].unique().tolist())
        return [d for d in days if d <= horizon]

    def fingerprint(self) -> str:
        h = hashlib.sha256()
        for k in sorted(self.tables):
            h.update(k.encode())
            h.update(pd.util.hash_pandas_object(self.tables[k], index=False).values.tobytes())
        return h.hexdigest()[:12]


# ---------------------------------------------------------------- lecture
def _read_folder(path: Path) -> dict[str, pd.DataFrame]:
    tables = {}
    for name in SCHEMAS:
        f = path / f"{name}.csv"
        if f.exists():
            tables[name] = pd.read_csv(f)
    return tables


def _read_excel(src) -> dict[str, pd.DataFrame]:
    sheets = pd.read_excel(src, sheet_name=None)
    return {k: v for k, v in sheets.items() if k in SCHEMAS}


def _read_json(text: str) -> dict[str, pd.DataFrame]:
    raw = json.loads(text)
    return {k: pd.DataFrame(v) for k, v in raw.items() if k in SCHEMAS}


def read_tables(source, filename: str | None = None) -> dict[str, pd.DataFrame]:
    """Lit un dossier, un fichier ou un flux téléversé (Streamlit)."""
    if isinstance(source, (str, Path)):
        p = Path(source)
        if p.is_dir():
            return _read_folder(p)
        filename = filename or p.name
        if p.suffix.lower() in (".xlsx", ".xls"):
            return _read_excel(p)
        if p.suffix.lower() == ".json":
            return _read_json(p.read_text(encoding="utf-8"))
        if p.suffix.lower() == ".csv":
            return {p.stem: pd.read_csv(p)}
        raise ValueError(f"Format non reconnu : {p.suffix}")
    # flux (BytesIO ou UploadedFile)
    data = source.read() if hasattr(source, "read") else source
    name = (filename or getattr(source, "name", "")).lower()
    if name.endswith((".xlsx", ".xls")):
        return _read_excel(io.BytesIO(data))
    if name.endswith(".json"):
        return _read_json(data.decode("utf-8"))
    if name.endswith(".csv"):
        return {Path(name).stem: pd.read_csv(io.BytesIO(data))}
    raise ValueError(f"Format non reconnu : {name}")


# ---------------------------------------------------------------- validation
def _coerce(df: pd.DataFrame, table: str, report: ValidationReport) -> pd.DataFrame:
    schema = SCHEMAS[table]
    df = df.copy()
    for col, spec in schema.columns.items():
        if col not in df.columns:
            if spec.required:
                report.add(table, None, "colonne-manquante", f"colonne obligatoire « {col} » absente")
            else:
                df[col] = None
            continue
        if spec.dtype in ("float", "int"):
            conv = pd.to_numeric(df[col], errors="coerce")
            bad = conv.isna() & df[col].notna()
            for r in df.index[bad][:5]:
                report.add(table, int(r) + 2, "type", f"« {col} » doit être numérique (valeur : {df.at[r, col]!r})")
            if spec.required:
                for r in df.index[df[col].isna()][:5]:
                    report.add(table, int(r) + 2, "valeur-manquante", f"« {col} » est vide")
            df[col] = conv
            if spec.dtype == "int" and not conv.isna().any():
                df[col] = conv.round().astype(int)
            if spec.min is not None:
                for r in df.index[conv < spec.min][:5]:
                    report.add(table, int(r) + 2, "borne", f"« {col} » = {conv[r]} < {spec.min}")
            if spec.max is not None:
                for r in df.index[conv > spec.max][:5]:
                    report.add(table, int(r) + 2, "borne", f"« {col} » = {conv[r]} > {spec.max}")
        else:
            if spec.required and df[col].isna().any():
                for r in df.index[df[col].isna()][:5]:
                    report.add(table, int(r) + 2, "valeur-manquante", f"« {col} » est vide")
            df[col] = df[col].astype("string").str.strip().astype(object)
    dup = df.duplicated(subset=list(schema.key), keep=False)
    if dup.any():
        report.add(table, int(df.index[dup][0]) + 2, "cle-dupliquee",
                   f"clé {schema.key} dupliquée ({int(dup.sum())} lignes)")
    return df


def _cross_checks(t: dict[str, pd.DataFrame], report: ValidationReport) -> None:
    for table, schema in SCHEMAS.items():
        if table not in t:
            continue
        for col, (rt, rc) in schema.refs.items():
            if rt in t and col in t[table].columns:
                missing = set(t[table][col].dropna()) - set(t[rt][rc].dropna())
                if missing:
                    report.add(table, None, "reference",
                               f"« {col} » contient des valeurs absentes de {rt}.{rc} : {sorted(missing)[:5]}")
    if "products" in t:
        p = t["products"]
        bad = p[p["min_residual_life_d"] >= p["shelf_life_d"]]
        for r in bad.index:
            report.add("products", int(r) + 2, "coherence",
                       f"durée de vie résiduelle exigée ≥ durée de vie pour {p.at[r, 'product_id']}")
        if "families" in t:
            missing = set(p["family"]) - set(t["families"]["family"])
            if missing:
                report.add("products", None, "reference", f"familles inconnues : {sorted(missing)}")
    if "quality_specs" in t:
        q = t["quality_specs"]
        for r in q.index[q["min_pct"] > q["max_pct"]]:
            report.add("quality_specs", int(r) + 2, "coherence", "min_pct > max_pct")
    if "line_products" in t:
        lp = t["line_products"]
        for r in lp.index[lp["lot_min"] > lp["lot_max"]]:
            report.add("line_products", int(r) + 2, "coherence", "lot_min > lot_max")
        if "products" in t:
            orphan = set(t["products"]["product_id"]) - set(lp["product_id"])
            if orphan:
                report.add("products", None, "coherence", f"produits sans ligne de production : {sorted(orphan)}")
    if "clients" in t:
        c = t["clients"]
        for r in c.index[c["tw_open_min"] >= c["tw_close_min"]]:
            report.add("clients", int(r) + 2, "coherence", "fenêtre horaire vide (ouverture ≥ fermeture)")
    if "vehicles" in t and "products" in t:
        if (t["products"]["temp_class"] == "FROID").any() and not (
                (t["vehicles"]["refrigerated"] == 1) & (t["vehicles"]["count_per_platform"] > 0)).any():
            report.add("vehicles", None, "chaine-du-froid", "aucun véhicule frigorifique disponible pour des produits frais")
    if "platforms" in t:
        pl = t["platforms"]
        if not (pl["available"] == 1).any():
            report.add("platforms", None, "coherence", "aucune plateforme disponible")


def validate_tables(tables: dict[str, pd.DataFrame]) -> tuple[dict[str, pd.DataFrame], ValidationReport]:
    report = ValidationReport()
    out = {}
    for name in SCHEMAS:
        if name not in tables:
            if name == "parameters":
                out[name] = pd.DataFrame(columns=["key", "value", "unit", "description"])
                continue
            if name == "initial_stock":
                out[name] = pd.DataFrame(columns=["product_id", "age_d", "qty"])
                continue
            if name == "line_calendar":
                out[name] = pd.DataFrame(columns=["line_id", "day", "availability"])
                continue
            report.add(name, None, "table-manquante", f"table « {name} » absente")
            continue
        out[name] = _coerce(tables[name], name, report)
    if report.ok:
        _cross_checks(out, report)
    for extra in set(tables) - set(SCHEMAS):
        report.add(extra, None, "table-inconnue", "table ignorée", severity="avertissement")
    return out, report


def load_dataset(source, filename: str | None = None, name: str | None = None) -> Dataset:
    """Lit et valide ; lève DataValidationError si une erreur bloque l'optimisation."""
    tables = read_tables(source, filename)
    clean, report = validate_tables(tables)
    if not report.ok:
        raise DataValidationError(report)
    label = name or (Path(source).name if isinstance(source, (str, Path)) else (filename or "import"))
    return Dataset(clean, label)


def save_dataset(ds: Dataset, folder: str | Path, excel: bool = True, as_json: bool = True) -> None:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for k, df in ds.tables.items():
        df.to_csv(folder / f"{k}.csv", index=False)
    if excel:
        with pd.ExcelWriter(folder / "dataset.xlsx") as xw:
            for k, df in ds.tables.items():
                df.to_excel(xw, sheet_name=k, index=False)
    if as_json:
        payload = {k: json.loads(df.to_json(orient="records", force_ascii=False)) for k, df in ds.tables.items()}
        (folder / "dataset.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")


def deep_copy(ds: Dataset) -> Dataset:
    return copy.deepcopy(ds)
