import io

from common import ROOT, SAMPLES, setup  # noqa: I001

import pandas as pd
import streamlit as st

from rtlait.data.loader import DataValidationError, Dataset, load_dataset, read_tables, validate_tables
from rtlait.data.schemas import SCHEMAS

setup("Données")
ss = st.session_state
st.title("Données")
st.caption("Importez un jeu complet (Excel une feuille par table, JSON, ou plusieurs CSV nommés comme les tables) "
           "ou partez d'un jeu d'exemple synthétique. Chaque import est validé : types, bornes, clés, références.")

c1, c2 = st.columns(2)
with c1:
    st.markdown("**Jeu d'exemple**")
    choice = st.selectbox("Taille", list(SAMPLES))
    if st.button("Charger ce jeu d'exemple"):
        ss.dataset = load_dataset(ROOT / "data" / "sample" / SAMPLES[choice], name=f"exemple {SAMPLES[choice]} (synthétique)")
        st.success(f"Jeu « {SAMPLES[choice]} » chargé.")
        if SAMPLES[choice] == "grand":
            st.warning("Le jeu « grand » dépasse la licence gratuite de gurobipy (2 000 variables) pour M1 et M2 : "
                       "il faut une licence académique Gurobi.")
with c2:
    st.markdown("**Importer mes fichiers**")
    files = st.file_uploader("CSV, Excel ou JSON", type=["csv", "xlsx", "xls", "json"], accept_multiple_files=True)
    if files and st.button("Valider et utiliser ces données", type="primary"):
        tables = {}
        for f in files:
            tables.update(read_tables(io.BytesIO(f.getvalue()), filename=f.name))
        # tables non fournies : reprises du jeu courant
        missing = [t for t in SCHEMAS if t not in tables]
        for t in missing:
            tables[t] = ss.dataset.tables[t].copy()
        clean, report = validate_tables(tables)
        if report.ok:
            ss.dataset = Dataset(clean, "import : " + ", ".join(f.name for f in files))
            st.success(f"Import réussi. Tables reprises du jeu précédent : {', '.join(missing) or 'aucune'}.")
        else:
            st.error(report.summary())
            st.dataframe(report.to_frame(), width="stretch")

st.divider()
ds = ss.dataset
n = {k: len(v) for k, v in ds.tables.items()}
m = st.columns(6)
m[0].metric("Centres de collecte", n["suppliers"])
m[1].metric("Produits", n["products"])
m[2].metric("Lignes", n["lines"])
m[3].metric("Jours planifiés", len(ds.days))
m[4].metric("Plateformes candidates", n["platforms"])
m[5].metric("Clients", n["clients"])

st.subheader("Consulter et modifier une table")
table = st.selectbox("Table", list(SCHEMAS), format_func=lambda t: f"{t} ({n.get(t, 0)} lignes)")
desc = {c: s.description for c, s in SCHEMAS[table].columns.items() if s.description}
if desc:
    st.caption(" · ".join(f"**{c}** : {d}" for c, d in desc.items()))
edited = st.data_editor(ds.tables[table], num_rows="dynamic", width="stretch", key=f"ed_{table}")
if st.button("Enregistrer les modifications de cette table"):
    t = dict(ds.tables)
    t[table] = edited
    clean, report = validate_tables(t)
    if report.ok:
        ss.dataset = Dataset(clean, ds.name + " (modifié)")
        st.success("Modifications validées et enregistrées.")
    else:
        st.error(report.summary())

buf = io.BytesIO()
with pd.ExcelWriter(buf) as xw:
    for k, v in ds.tables.items():
        v.to_excel(xw, sheet_name=k, index=False)
st.download_button("Télécharger le jeu courant (Excel)", buf.getvalue(), "rtlait_donnees.xlsx")
