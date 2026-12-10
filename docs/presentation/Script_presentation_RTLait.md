# Script de présentation orale : RTLait

**Aide à la décision pour la chaîne logistique d'une usine laitière (Python, Gurobi, Streamlit)**

Durée visée : **20 minutes** de présentation, puis les questions.
Légende :
- 🗣️ ce qu'il faut dire à voix haute (à reformuler avec vos mots, ne pas lire mot à mot)
- 🖥️ action à faire dans l'application pendant la démo
- 💡 point à souligner ou piège à éviter

---

## Avant d'entrer dans la salle (checklist)

- [ ] `pytest -q` lancé le matin : **14 passed**.
- [ ] Application ouverte : `streamlit run app/Accueil.py`, jeu **moyen** chargé.
- [ ] **Scénario de référence déjà lancé** (bouton « Lancer le scénario de référence »), pour ne pas attendre devant la prof.
- [ ] Scénarios du catalogue déjà lancés sur la page « Comparaison » (au moins : Référence, Transport +20 %, Panne fermentation, Coût minimal et Service maximal sous tension, Canicule, Pire cas). Chacun prend environ 5 secondes, mais mieux vaut les avoir en base.
- [ ] Connexion Internet active (les cartes utilisent le fond OpenStreetMap).
- [ ] Le PDF de conception ouvert dans un onglet, à la page des modèles mathématiques, au cas où la prof demande une formulation.
- [ ] Plan B : le fichier `results/exports/comparaison_scenarios.csv` ouvert, si l'application plante.

---

## 1. Ouverture (1 min)

🗣️
> « Bonjour Madame. Je vais vous présenter RTLait, un outil d'aide à la décision pour la chaîne logistique d'une usine laitière tunisienne. L'idée est simple : un décideur doit choisir combien de lait acheter, quoi produire, où placer ses plateformes et comment livrer ses clients. Ces quatre décisions dépendent les unes des autres. Nous les avons modélisées avec quatre modèles d'optimisation résolus par Gurobi, enchaînés, et pilotés depuis une interface Streamlit où l'on peut modifier les paramètres et comparer des scénarios. »

🗣️ Annoncer le plan :
> « Je vais d'abord poser le problème, puis l'architecture et les quatre modèles, ensuite je ferai une démonstration en direct, et je terminerai par l'analyse des scénarios et les limites. »

---

## 2. Le problème (2 min)

🗣️
> « L'usine, fictive, est placée près de Béja. Elle achète du lait cru à des centres de collecte, le standardise en matière grasse, en protéines et en acidité, fabrique six produits sur quatre lignes, les stocke en chambres froides, les envoie vers des plateformes régionales, puis les livre à des supérettes et des grandes surfaces dans des fenêtres horaires. »

🗣️ Les quatre tensions qui rendent le problème non trivial :
> « Il y a quatre arbitrages.
> Un : qualité contre coût. Le lait le moins cher est souvent le moins riche ; le yaourt et le fromage exigent des taux minimaux qu'on corrige par écrémage ou ajout de poudre.
> Deux : lots contre fraîcheur. Produire en grands lots coûte moins cher, mais le lait pasteurisé ne vit que trois jours.
> Trois : centralisation contre proximité. Peu de plateformes, c'est moins de coûts fixes mais des tournées plus longues et plus de temps hors froid.
> Quatre : coût contre service. Accepter des ruptures coûte moins cher à court terme, et le décideur doit pouvoir arbitrer explicitement. »

🗣️ Les données, à dire tout de suite et clairement :
> « Toutes les données sont synthétiques, générées avec une graine fixe. Seules les coordonnées des villes tunisiennes sont réelles. Les prix, capacités et demandes sont des ordres de grandeur plausibles, pas des chiffres officiels. »

💡 Jeu présenté : **moyen** = 8 centres de collecte, 6 produits (lait pasteurisé, UHT, yaourt, lben, fromage frais, beurre), 4 lignes, 14 jours, 7 plateformes candidates plus l'usine, 36 clients.

---

## 3. Architecture et ordre de calcul (3 min)

🗣️
> « Le flux physique va des fournisseurs vers les clients. Mais l'ordre de calcul est différent : M3, puis M1, puis M2, puis M1 une deuxième fois, puis M4. »

🖥️ Page **Accueil**, ouvrir l'encadré **Architecture** pour montrer le schéma.

🗣️ Justifier l'ordre :
> « On commence par M3, la localisation des plateformes, parce que c'est la décision stratégique : elle fixe vers quelles plateformes on expédie et d'où partent les tournées.
> Ensuite M1, première passe : à partir de la demande plus une marge de 10 %, il calcule le lait disponible par famille et par jour. C'est l'enveloppe de matière première pour la production.
> M2 planifie la production dans cette enveloppe et expédie vers les plateformes choisies par M3.
> M1 est relancé une deuxième fois avec les besoins exacts du plan de production : c'est cette passe qui donne le vrai coût d'achat du lait.
> Enfin M4 construit les tournées à partir des quantités réellement expédiées. »

🗣️ Pas de double comptage (point fort, la prof va le chercher) :
> « Quand on additionne les coûts des modules, il faut éviter de compter deux fois la même chose. Nous avons quatre règles.
> L'achat du lait vient uniquement de la deuxième passe de M1.
> M2 utilise une valorisation du lait, un coût d'opportunité, pour guider ses choix, mais ce montant n'est pas ajouté au total.
> M4 résout un jour représentatif, extrapolé à l'horizon au prorata des kilos livrés.
> Les coûts fixes journaliers de M3 sont multipliés par le nombre de jours. »

💡 Si on demande « pourquoi pas l'ordre du flux physique ? » : sinon M2 ne connaît pas les plateformes, donc ne peut ni respecter leur capacité ni arbitrer le coût de transfert.

---

## 4. Les quatre modèles (5 min, environ 1 min 15 par modèle)

💡 Pour chaque modèle : la question, le type, les décisions, deux ou trois contraintes clés, et ce qu'il transmet au suivant. Ne pas réciter toutes les contraintes.

### M3 : Localisation des plateformes (PLNE)

🗣️
> « M3 répond à la question : quelles plateformes ouvrir, avec combien de modules froids, et quelle plateforme sert chaque zone ? Les variables d'ouverture et d'affectation sont binaires, le nombre de modules est entier : c'est un PLNE de localisation capacitaire à affectation unique.
> Les contraintes clés : la capacité de chaque plateforme doit couvrir la demande de pointe des zones affectées ; le temps de trajet plateforme vers zone doit rester sous le rayon de la chaîne du froid, 180 minutes ; et il y a un budget d'investissement de 2,5 millions de dinars.
> En référence, il ouvre trois sites : l'usine de Béja, Ben Arous avec un module froid, et Sfax. »

### M1 : Approvisionnement et standardisation (PL)

🗣️
> « M1 décide combien de litres prendre à chaque centre, chaque jour, et comment les répartir entre familles de produits. Il peut écrémer, ce qui produit de la crème pour le beurre, ou ajouter de la poudre pour remonter les protéines, dans la limite de 5 % pour le yaourt.
> La contrainte de qualité est linéarisée : on multiplie les bornes de teneur par la quantité produite, ce qui garde un modèle linéaire. Le lait trop acide est exclu des familles sensibles comme le fromage.
> Comme c'est un PL pur, on lit les prix duaux : le coût marginal d'un litre de plus, et les contraintes saturées comme la capacité de réception. Ils sont affichés dans l'application. »

### M2 : Production et stocks (PLM)

🗣️
> « M2 est le modèle le plus riche. Il décide quoi produire, sur quelle ligne, quel jour et en quelle quantité. Il a des binaires de lancement et d'activation des lignes, donc c'est un programme linéaire mixte.
> Trois points importants. Les lots ont une taille minimale et maximale, liées par un big-M serré. Le stock des produits frais est suivi par âge : un produit qui dépasse sa durée de vie est perdu, et on ne peut expédier que s'il reste une durée de vie résiduelle minimale. Et les chambres froides ont une capacité en palettes par classe de température.
> On peut aussi imposer un taux de service minimal : c'est la contrainte epsilon qu'on utilisera pour la frontière coût-service.
> Sur le jeu moyen, M2 fait 1 358 variables dont 140 binaires, et 1 274 contraintes : il tient dans la licence gratuite de Gurobi limitée à 2 000. »

### M4 : Tournées (PLNE, CVRPTW)

🗣️
> « M4 construit les tournées de livraison avec fenêtres horaires et flotte hétérogène. Les produits frais doivent partir en véhicule frigorifique, avec une durée maximale hors froid de 300 minutes, et l'amplitude des chauffeurs est limitée à 600 minutes. Les retards sont autorisés mais pénalisés à 2 dinars la minute.
> Un CVRPTW exact devient vite très lourd. Nous avons donc décomposé : les commandes de chaque plateforme sont regroupées en secteurs par balayage angulaire, au plus 7 commandes par secteur, et chaque secteur est résolu de façon exacte par Gurobi. Si un secteur est infaisable avec la flotte, un camion loué est ajouté automatiquement.
> En référence : 12 secteurs, 22 véhicules, environ 2 666 km sur le jour représentatif. »

### Les objectifs

🗣️
> « Le décideur choisit son objectif : coût minimal, service maximal, ruptures minimales, kilomètres minimaux, CO₂ minimal, ou un compromis pondéré. Les objectifs autres que le coût sont lexicographiques : Gurobi optimise d'abord le critère principal, puis le coût sans dégrader le premier. »

---

## 5. Démonstration en direct (5 min)

💡 Suivre l'ordre de calcul. Parler pendant que les pages chargent. Ne jamais rester silencieux.

### 5.1 Accueil et KPI (45 s)

🖥️ Page **Accueil**. Montrer les cartes de KPI du run de référence.

🗣️
> « Voici le résultat de la chaîne complète sur le scénario de référence. Le coût total est d'environ 1,22 million de dinars sur 14 jours, avec un taux de service de 100 %. Toute la chaîne se résout en environ 5 secondes. »

🖥️ Ouvrir **Rapport du solveur**.

🗣️
> « Pour chaque module, on voit le statut, le gap, le temps et la taille du modèle. Si un module est infaisable, ce rapport affiche les contraintes en conflit, calculées par l'IIS de Gurobi et traduites en français. »

### 5.2 M3 Plateformes (30 s)

🖥️ Page **M3 · Plateformes**. Montrer la carte du réseau.

🗣️
> « Sur la carte, les plateformes ouvertes et les zones reliées à leur plateforme. Le tableau montre la charge et l'utilisation de chaque site. »

### 5.3 M1 Lait cru (45 s)

🖥️ Page **M1 · Lait cru**, 2e passe. Montrer les graphiques de teneur en matière grasse et protéines avec la bande de spécification, puis l'onglet **Prix duaux**.

🗣️
> « Les teneurs obtenues restent dans la bande exigée pour chaque famille. Souvent le minimum de matière grasse est actif : le modèle écrème jusqu'à la limite pour récupérer la crème. Dans l'onglet des prix duaux, on ne voit que les contraintes saturées, celles qui coûtent. »

### 5.4 M2 Production (45 s)

🖥️ Page **M2 · Production**. Plan de production par ligne, carte de chaleur, puis la courbe de stock du **lait pasteurisé** (LP).

🗣️
> « Le plan par ligne et par jour, et l'utilisation des lignes. Sur la courbe de stock du lait pasteurisé, on voit le stock de sécurité et l'absence de produits périmés grâce au suivi par âge. »

### 5.5 M4 Tournées (30 s)

🖥️ Page **M4 · Tournées**. Choisir une plateforme, montrer la carte (une couleur par véhicule), puis la chronologie d'un secteur.

🗣️
> « Chaque couleur est un véhicule. Dans la chronologie, on voit l'heure d'arrivée chez chaque client par rapport à sa fenêtre horaire. »

### 5.6 Modifier un paramètre en direct (1 min 30)

🖥️ Page **Paramètres du scénario**, onglet **Production** : panne de la ligne **FERM** (fermentation), jours 4 à 6. Nommer le scénario « Panne fermentation démo ». Montrer la liste des modifications en bas, puis **Lancer l'optimisation**.

🗣️ Pendant le calcul :
> « Je mets la ligne de fermentation en panne trois jours. Chaque curseur est un multiplicateur ou une valeur, et seuls les réglages modifiés deviennent des modifications du scénario. L'interface en propose une soixantaine, regroupés par approvisionnement, production, stockage, distribution et réseau. »

🖥️ Retour sur **M2 · Production** : ruptures par produit.

🗣️
> « Le résultat : le coût augmente de 5,5 % et le service tombe à 97,4 %. Les ruptures portent sur le yaourt pendant la panne. Le modèle produit en avance ce qu'il peut, mais la capacité et la durée de vie limitent ce stock d'anticipation. »

💡 Si le temps manque, sauter 5.2 et 5.5 et garder 5.6 : c'est la partie qui compte le plus (scénarios et interface = 50 % de la grille).

---

## 6. Analyse des scénarios (3 min)

🖥️ Page **Comparaison des scénarios** : tableau des indicateurs avec les écarts en %, puis le graphique de décomposition des coûts.

🗣️
> « Nous avons défini douze scénarios dans un catalogue : hausse du transport, de la demande, panne de ligne, plateforme ou fournisseur indisponible, stockage réduit, Ramadan, canicule, et un pire cas combiné. Voici les résultats sur le jeu moyen. »

| Scénario | Coût total | Écart | Service |
|---|---|---|---|
| Référence | 1 224 522 TND | – | 100 % |
| Transport +20 % | 1 231 525 TND | +0,6 % | 100 % |
| Demande +15 % | 1 388 329 TND | +13,4 % | 100 % |
| Panne fermentation (j. 4 à 6) | 1 291 558 TND | +5,5 % | 97,4 % |
| Ramadan | 1 307 619 TND | +6,8 % | 100 % |
| Canicule | 1 222 853 TND | −0,1 % | 100 % |
| Pire cas combiné | 1 486 564 TND | +21,4 % | 96,2 % |

🗣️ Trois messages à faire passer :

> « Premier résultat : avec un transport 20 % plus cher, le coût total n'augmente que de 0,6 %. M3 réagit en ouvrant une quatrième plateforme, et les kilomètres de tournées baissent de 32 %. C'est exactement l'intérêt d'un modèle de localisation : le réseau s'adapte au prix. »

> « Deuxième résultat : sous une demande +30 %, on compare deux stratégies. En coût minimal, le modèle laisse 1,3 % de demande non servie, pour 1,524 million. En service maximal, il sert 100 % pour 1,541 million, soit environ 16 000 dinars de plus. Le décideur voit le prix exact du service. »

🖥️ Section **Frontière coût-service** : montrer la courbe (déjà calculée, ou lancer avec peu de points).

🗣️
> « La frontière est calculée par epsilon-contrainte : à chaque point, on impose un taux de service minimal et on relance la chaîne. La courbe montre combien coûte chaque point de service supplémentaire. »

> « Troisième résultat, et c'est une limite que je préfère présenter moi-même : la canicule coûte légèrement moins cher que la référence. Le rayon de froid réduit pousse M3 à ouvrir une quatrième plateforme, ce qui raccourcit les tournées. Mais M3 décide avec une estimation du coût du dernier kilomètre, pas avec les vraies tournées de M4. Dans une chaîne séquentielle, la décision stratégique n'est pas forcément optimale pour l'ensemble. La piste d'amélioration est d'itérer entre M3 et M4, ou de calibrer cette estimation. »

---

## 7. Limites et perspectives (1 min)

🗣️
> « Les principales limites :
> les données sont synthétiques ;
> la demande est déterministe, l'incertitude est traitée par scénarios ;
> les changements de produit sont limités par un nombre de lancements par jour, sans séquencement fin ;
> les tournées sont résolues sur un jour représentatif, par secteurs, ce qui est une heuristique de décomposition ;
> le CO₂ ne couvre que le transport ;
> et la chaîne est séquentielle, sans boucle de rétroaction.
> Les perspectives : une boucle M3 ↔ M2/M4 jusqu'à stabilité des sites, de la programmation stochastique pour la demande, et des données réelles sourcées, par exemple auprès de l'ONAGRI ou de l'INS. »

---

## 8. Conclusion (30 s)

🗣️
> « Pour conclure : RTLait couvre toute la chaîne, du lait cru au client, avec quatre modèles de nature différente, un PL, un PLM et deux PLNE, enchaînés sans double comptage. L'interface permet de modifier une soixantaine de paramètres, de lancer douze scénarios et de les comparer à la référence. Le projet est reproductible : graine fixe, 14 tests automatisés, et chaque run est enregistré avec l'empreinte de ses données. Merci, je suis prêt à répondre à vos questions. »

---

## 9. Questions probables et réponses

**« Pourquoi Gurobi et pas un solveur libre ? »**
> Gurobi gère nativement les objectifs lexicographiques (`setObjectiveN`), l'IIS et les duaux. La licence gratuite (2 000 variables et contraintes) suffit pour les jeux petit et moyen. Le jeu grand demande la licence académique gratuite.

**« Le modèle M4 est-il vraiment exact ? »**
> Chaque secteur est résolu de façon exacte. La décomposition par balayage est une heuristique : elle garde chaque modèle sous la limite de licence et un temps raisonnable. La formulation MTZ a une relaxation faible au-delà de 10 à 15 clients, d'où ce découpage.

**« Comment vous évitez qu'un modèle soit infaisable ? »**
> Trois niveaux : pré-contrôles des données à l'import (table, ligne, colonne de chaque erreur), variables d'écart pénalisées dans M1 (besoin non couvert) et M2 (ruptures), et en dernier recours l'IIS de Gurobi traduit en français. Si un module échoue, les suivants ne sont pas lancés.

**« Que veut dire le dual dans M1 ? »**
> Le dual de la contrainte de disponibilité d'un centre, c'est ce qu'on économiserait avec un litre de plus de ce centre. Le dual de la couverture du besoin, c'est le coût marginal du litre standardisé, qui sert à valoriser le lait dans M2.

**« Pourquoi dimensionner M3 sur la demande de pointe ? »**
> C'est robuste mais coûteux. L'alternative est de dimensionner sur le 90e centile et d'accepter un peu de rupture.

**« Pourquoi le stockage −30 % ne change rien ? »**
> Dans la référence, les chambres froides ne sont pas le goulot. Le scénario le montre, c'est une information utile pour le décideur : investir dans le stockage ne rapporterait rien ici.

**« Pourquoi stocker les résultats en SQLite ? »**
> Pour garder l'historique des runs, comparer des scénarios lancés à des moments différents et assurer la traçabilité (empreinte des données enregistrée avec chaque run). L'export Excel reprend les KPI, le rapport du solveur, les tableaux de chaque module et les duaux.

---

## Récapitulatif du timing

| Section | Durée | Cumul |
|---|---|---|
| 1. Ouverture | 1 min | 1 min |
| 2. Le problème | 2 min | 3 min |
| 3. Architecture | 3 min | 6 min |
| 4. Les quatre modèles | 5 min | 11 min |
| 5. Démonstration | 5 min | 16 min |
| 6. Scénarios | 3 min | 19 min |
| 7. Limites | 1 min | 20 min |
| 8. Conclusion | 30 s | 20 min 30 |

💡 Si vous n'avez que 10 minutes : sections 1, 3 (sans le détail du double comptage), 4 en une phrase par modèle, puis 5.1, 5.6 et 6.
