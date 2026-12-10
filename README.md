# RTLait

**Aide à la décision pour la chaîne logistique d'une usine laitière : collecte du lait cru, production et stocks,
plateformes régionales et tournées de livraison, optimisés avec Gurobi.**

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![Gurobi](https://img.shields.io/badge/solveur-Gurobi-red)
![Streamlit](https://img.shields.io/badge/interface-Streamlit-ff4b4b)
![Licence](https://img.shields.io/badge/licence-MIT-green)

Projet de **Recherche opérationnelle**, INSAT (Institut National des Sciences Appliquées et de Technologie),
année universitaire 2026–2027.

| | |
|---|---|
| **Enseignante** | Mme Imen AJILI |
| **Équipe** | Yassine Chebbi, Youssef Trabelsi, Mohamed Outay, Amine Aouam, Amen Ouederni |

Quatre modèles d'optimisation enchaînés (PL, PLM, PLNE), une interface Streamlit, 12 scénarios de comparaison et
14 tests reproductibles.

> **Toutes les données fournies sont synthétiques.** Seules les coordonnées des villes tunisiennes sont réelles.
> Les centres de collecte, capacités, coûts, demandes et spécifications sont des hypothèses d'ordre de grandeur,
> générées par `scripts/generate_data.py` avec une graine fixe. Elles ne doivent pas être présentées comme des
> données officielles.

## Documents du projet

| Document | Fichier |
|---|---|
| Rapport final | [PDF](docs/rapport/Rapport_RTLait_final.pdf) · [Word](docs/rapport/Rapport_RTLait_final.docx) |
| Conception et modèles mathématiques | [PDF](docs/conception/Conception_RO_usine_laitiere.pdf) · [Word](docs/conception/Conception_RO_usine_laitiere.docx) |
| Guide d'utilisation de l'application | [PDF](docs/guide/Guide_RTLait.pdf) |
| Script de la présentation orale | [Markdown](docs/presentation/Script_presentation_RTLait.md) |

## Démarrage rapide

```bash
git clone <url-du-depot> RTLait && cd RTLait
python -m venv .venv && source .venv/bin/activate     # Windows : .venv\Scripts\activate
pip install -r requirements.txt
pytest -q                                              # 14 passed
streamlit run app/Accueil.py
```

## 1. Installation

```bash
python -m venv .venv
source .venv/bin/activate          # Windows : .venv\Scripts\activate
pip install -r requirements.txt
```

### Licence Gurobi

`pip install gurobipy` installe une **licence restreinte : 2000 variables et 2000 contraintes au plus** par modèle.

| Jeu de données | Taille du plus gros modèle | Licence gratuite pip |
|---|---|---|
| `petit` (7 jours, 12 clients) | 483 variables, 572 contraintes | oui |
| `moyen` (14 jours, 36 clients, **par défaut**) | M2 : 1358 variables, 1274 contraintes | oui |
| `grand` (28 jours, 72 clients) | dépasse 2000 | non : licence académique requise |

Si un modèle dépasse la limite, l'application ne plante pas : le module affiche le statut « erreur de licence » et
explique comment réduire l'horizon ou installer une licence académique gratuite
(<https://www.gurobi.com/academia/academic-program-and-licenses/>, puis `grbgetkey <clé>`).

## 2. Lancer

```bash
streamlit run app/Accueil.py        # interface
pytest -q                           # 14 tests (modèles, exemple chiffré du rapport, interface)
python scripts/generate_data.py     # régénère data/sample/{petit,moyen,grand}
python scripts/run_scenarios.py     # lance les 12 scénarios et écrit results/exports/comparaison_scenarios.csv
```

La chaîne complète sur `moyen` se résout en 5 secondes environ.

## 3. Les modèles et l'ordre de calcul

| Ordre | Module | Classe | Décision |
|---|---|---|---|
| 1 | **M3** Plateformes | PLNE | Plateformes ouvertes, modules froids, affectation unique des zones (capacité, rayon froid, budget) |
| 2 | **M1** Lait cru, 1re passe | PL | Collecte par centre, standardisation (MG, protéines, acidité), écrémage, poudre, à partir de la demande |
| 3 | **M2** Production et stocks | PLM | Production par ligne et jour, lancements, lots min et max, heures sup, stocks par âge, péremption, chambres froides, expéditions |
| 4 | **M1** Lait cru, 2e passe | PL | Même modèle, avec les besoins exacts du plan de production |
| 5 | **M4** Tournées | PLNE | CVRPTW par secteurs (balayage, 7 commandes au plus), véhicules frigorifiques, retards pénalisés |

**Consolidation sans double comptage** : l'achat de lait vient de la 2e passe de M1 uniquement ; M2 utilise une
valorisation du lait (coût d'opportunité) qui guide le plan mais n'est pas ajoutée au coût total ; les tournées du
jour représentatif sont extrapolées à l'horizon au prorata des kg livrés ; les coûts fixes de M3 sont multipliés par
le nombre de jours.

**Objectifs** : coût minimal, service maximal, ruptures minimales, km minimaux, CO₂ minimal (lexicographiques) et
compromis pondéré. **Infaisabilité** : calcul de l'IIS et messages en français.

## 4. Données d'entrée

Format accepté : un dossier de CSV, un classeur Excel (un onglet par table) ou un fichier JSON. Les 16 tables et leurs
colonnes sont décrites dans `src/rtlait/data/schemas.py` (types, bornes, clés, références). Le chargement vérifie
tout et signale chaque erreur avec la table, la ligne et la colonne.

Tables : `suppliers`, `supplier_availability`, `products`, `quality_specs`, `families`, `lines`, `line_products`,
`line_calendar`, `cold_rooms`, `initial_stock`, `platforms`, `zones`, `clients`, `demand`, `vehicles`, `parameters`.

Pour partir d'un modèle, téléchargez `data/sample/moyen/dataset.xlsx`, modifiez-le, puis importez-le depuis la page
« Données ».

## 5. Scénarios

Définis dans `src/rtlait/scenarios/catalog.json` (modifications `mul`, `add` ou `set` sur une colonne, avec filtre
`where`) : référence, transport +20 %, demande +15 %, panne de la ligne de fermentation, plateforme indisponible,
perte d'un fournisseur, stockage +30 %, coût minimal contre service maximal sous tension, Ramadan, canicule, pire cas.
La page « Comparaison » trace aussi la frontière coût-service par ε-contrainte sur le taux de service.

## 6. Structure

```
app/                     interface Streamlit (Accueil + 8 pages)
data/sample/             jeux synthétiques petit, moyen, grand (CSV, xlsx, json)
docs/
  conception/            document de conception (modèles mathématiques), PDF et Word
  guide/                 guide d'utilisation de l'application (PDF)
  rapport/               rapport final du projet, PDF et Word
  presentation/          script de la présentation orale
scripts/                 génération des données, lancement des scénarios
src/rtlait/
  data/                  schémas, chargement et validation, distances, générateur
  models/                base commune (licence, IIS, duaux), objectifs, M1, M2, M3, M4
  pipeline/              orchestrateur de la chaîne
  scenarios/             catalogue et moteur de scénarios
  kpi/                   consolidation des indicateurs
  io/                    base SQLite des résultats, exports Excel et CSV
  viz/                   graphiques Plotly, cartes Folium
tests/                   tests pytest
results/                 base rtlait.db (créée au premier run, ignorée par git) et exports
.github/workflows/       intégration continue : pytest à chaque push
```

## 7. Reproductibilité

Graine fixe (42) pour les données, paramètres du solveur dans la table `parameters` (`time_limit_s`, `mip_gap`),
empreinte des données enregistrée avec chaque run dans `results/rtlait.db`.

## Licence

Code publié sous licence MIT (voir [LICENSE](LICENSE)). Gurobi est un logiciel commercial soumis à sa propre licence.
