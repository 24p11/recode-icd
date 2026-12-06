# Chantier « contrôle des fiches rendues et versionnage des générations » — 2026-12-06

Brief et verdicts RF : `2026-12-06_prompt_chantier_controle_fiches.md`.
Trois commits locaux sur `main`, **non poussés** (push sur accord RF) :
`956328b` (code et tests), `b04f3c1` (doc, contrat), `fb44a5d` (build :
index, rapports, note de nouveautés), puis ce récap.

## Ce qui est livré

1. **`recode-icd controle-fiches`** — les fiches RENDUES, lues par
   l'index, confrontées aux données (volets A et B, tampon).
2. **Version d'une génération** dérivée des intrants, tampon en
   attributs d'enveloppe, colonne `version` à l'index.
3. **Circuit** `cards tout` → rapport versionné → `preparer_livraison`
   qui refuse sans rapport vert ni description ; journal
   `GENERATIONS.md` amorcé avec les quatre livraisons connues.
4. **Un défaut du rendu trouvé et corrigé** (exclusions héritées).

Version courante : **`2026-12-06.b04f3c1`**, kit `atih-2025`. Premier
rapport qualité versionné : `reports/controle_fiches_2026-12-06.b04f3c1.md`
— **vert**.

## Volet A — provenance (bibliothèque `generation`)

| | |
|---|---|
| Fiches | 15 282 |
| Fiches avec section Formulations | 7 889 |
| Formulations rendues | 43 968 |
| **D'origine inconnue** | **0** |
| D'origine non admise (R1 ou registre) | 0 |

Étages : 29 971 exactes (68,2 %), 6 904 Index normalisé (15,7 %),
7 093 accents restitués (16,1 %), 0 tolérante. Les « ~4 753 non
retrouvées » de la mesure manuelle étaient donc des réécritures de
l'Index et des restitutions d'accents, toutes attribuées.

Familles : SYN2026:mistral 12 838 · SYN2026:aac 9 435 · CEPIDC_2015
9 472 · INDEX 7 385 · APHP 2 164 · SYN2026:thesam 2 164 ·
SYN2026:cepidc 510. Vagues : 1-relevés 12 109 · 1-mistral 12 838 ·
2-historique 19 021.

**Réconciliation avec la mesure manuelle (5 435 / 7 889, 361).** L'outil
trouve **5 426** fiches avec au moins une formulation de la vague 1
(68,8 %) et **370** fiches à section Formulations ayant des synonymes
vérifiés au CSV sans en rendre aucun. L'écart est de 9 fiches dans les
deux sens, et ce sont les mêmes : S30.2, S33.2, S40.0, S60.2, S63.0,
S63.1, S90.3, T63.0, Z49.1. Sur ces codes (chapitres XIX et XXI, où R1
exclut les sources externes), une entrée d'Index rendue coïncide, à la
clé tolérante, avec un synonyme SYN2026 écarté. La mesure manuelle,
faite par clé tolérante sans tenir compte de R1, l'avait créditée aux
synonymes vérifiés.

**Une cause par fiche** (fiches dont le code a des SYN2026 au CSV,
aucun rendu) — total réconcilié, **zéro inexpliquée** :

| Cause | Avec section Formulations | Sans section | Total |
|---|---|---|---|
| R1 — sources externes exclues (XIX : 182, XXI : 139 avec section) | 321 | 713 | 1 034 |
| R1 — génération LLM interdite (XVIII) | 49 | 20 | 69 |
| Registre des formulations écartées | 0 | 1 | 1 |

Ni la dédup inter-vagues ni le plafond n'expliquent une seule fiche :
la vague 1 passe en premier, elle ne peut être évincée.

**Codes sans aucun synonyme vérifié rendu** : 9 856 fiches sur 15 282.
Par chapitre (la commande du futur enrichissement) : XIII 2 750 ·
XIX 1 485 · XX 1 397 · V 972 · XXI 748 · I 352 · XV 291 · II 254 ·
XVIII 221 · XVII 208 · XVI 191 · XIV 152 · XII 150 · IV 124 · XI 116 ·
IX 107 · VII 96 · VI 63 · X 62 · VIII 50 · XXII 38 · III 29. XIX à XXI le sont
entièrement, par R1.

Bibliothèque `categories` : 2 097 fiches, 23 702 formulations, 0
d'origine inconnue. `controle` : 16 994 fiches, 44 007 formulations, 0.

## Volet B — écarts

Sur l'existant (rapport `…25df55d`, fiches d'avant chantier) :

| Contrôle | Écarts |
|---|---|
| Consignes (deux sens) | 0 |
| Statut MCO | 0 |
| Index (`has_*`, `nb_chars`, fichiers) | 0 |
| **Exclusions héritées — rendue sous un ancêtre qui ne la porte pas** | **4 667** (2 160 en `generation`, sur 1 278 fiches ; le reste en `controle`) |
| Exclusions héritées — manquante | 0 |

**Le défaut.** `_block_for_level` regroupait toutes les exclusions d'un
même niveau sous l'amorce du premier parent rencontré. Or un niveau
peut compter plusieurs ancêtres : blocs imbriqués (775 écarts),
catégorie puis sous-catégorie (1 385). Sur `E83.50`, la
chondrocalcinose portée par `E83.5` était annoncée « héritée de la
catégorie E83 ». Aucune exclusion n'était perdue ; l'attribution était
fausse. Corrigé dans `cards._section_exclusions` : une amorce par
ancêtre, du plus large au plus proche.

Après correction et rebuild (rapport `…b04f3c1`) : **zéro écart
partout**. Aucun arbitrage soumis ; le registre est vide.

## Deux constats hors périmètre, non traités

1. **Le Périmètre clinique a le même défaut.** `_perimeter_heritage_block`
   prend lui aussi le premier parent : 208 codes ont des inclusions
   héritées de plusieurs ancêtres d'un même niveau. Le brief ne
   demandait pas de contrôle sur cette section ; rien n'a été modifié.
2. **Les fiches catégories aussi** (`_category_section_exclusions`,
   même prise du premier parent). Le contrôle des exclusions ne couvre
   que les fiches feuilles, comme demandé.

## Écarts au plan annoncé

- **Consignes : centralité `exemple` incluse.** Le plan disait
  « centralité = sujet ». À la lecture du rendu, les associations
  `exemple` sont rendues en bloc cité : l'attendu du contrôle est donc
  `sujet` ou `exemple`, hors rôle `contexte`, hors `rendu_fiche=non`.
- **Le registre d'arbitrages est exclu des intrants**
  (`version.EXCLUES_DES_ENTREES`). Il vit sous `referentials/`, qui est
  un intrant ; sans cette exception, arbitrer un écart aurait changé la
  version et périmé la bibliothèque qu'on venait de contrôler.
- **Le rapport de l'existant a été reconstitué.** Le premier, produit
  avant tout changement, a été écrasé par un rebuild d'essai (même nom
  de fichier). Il a été refait proprement : fiches rebâties dans un
  worktree au commit `2670b18`, index vérifié identique à l'index
  committé, puis contrôlées par l'outil.
- **`controle_fiches_formulations.csv` n'exporte que `generation` et
  `categories`.** `controle` est contrôlée (invariants, chiffres) mais
  ses lignes redoublent celles de `generation` ; le fichier pèse déjà
  9 Mo.

## Ce qui n'a pas été exercé

- **`preparer_livraison.py` n'a pas été lancé jusqu'au bout** : il
  aurait ajouté une entrée au journal et produit une archive, ce qui est
  un acte de livraison. Vérifié en vrai : le refus sans `--description`
  (sans effet de bord). Vérifiés par tests unitaires : les refus (pas
  de rapport, rapport rouge, intrants modifiés), la dérogation, l'ajout
  au journal sans réécriture. L'assemblage de l'archive avec le journal
  et le rapport embarqués reste à constater à la prochaine livraison.
- L'étage `3-tolerante` et les causes « dédup » et « plafond » ne se
  produisent pas sur les données réelles (0 cas) ; ils ne sont couverts
  que par construction.

## Diffs significatifs

**Nouveaux**
- `src/recode_icd/version.py` — `Version`, `version_du_depot`,
  `ENTREES_BUILD` (la liste des intrants, à un seul endroit).
- `src/recode_icd/controle_fiches/` — `lecture.py` (parseur
  indépendant, lecture par l'index), `provenance.py` (volet A),
  `completude.py` (volet B, règles réécrites), `arbitrages.py`,
  `rapport.py` (synthèse, delta, Markdown), `__init__.py` (tampon,
  orchestration, écriture).
- `src/recode_icd/cli/controle.py` — commande `controle-fiches`.
- `referentials/curation/controle_fiches_arbitrages.yaml` — vide.
- `docs/livraison/GENERATIONS.md`, `nouveautes_fiches_2026-12-06.md`.
- `tests/unit/test_version.py` (10), `test_controle_fiches.py` (27),
  `test_livraison_verrou.py` (14).

**Modifiés**
- `src/recode_icd/cards.py` — tampon sur les trois enveloppes, colonne
  `version` à l'index, `_version_de_build`, une amorce par ancêtre dans
  les exclusions, commentaires croisés.
- `src/recode_icd/cli/cards.py` — `cards tout`, ligne Version.
- `src/recode_icd/livraison.py` — `verifie_livrable`, `redige_entree`,
  `ajoute_au_journal`.
- `scripts/preparer_livraison.py` — `--description`, `--deroger`,
  version dérivée, journal et rapport embarqués.
- `src/recode_icd/recommendations/rendu.py` — commentaire croisé.
- `tests/conftest.py` — tampon fixe (les tests ne dépendent pas de
  l'état de l'arbre) ; `test_cards.py`, `test_categories.py`,
  `test_contrat_index.py` — lecture de l'enveloppe par attribut, tampon
  sans date, double build identique, exclusions par ancêtre.
- `docs/livraison/CONTRAT.md`, `guide_usage_fiches.md`, `CLAUDE.md`.
- Index des trois bibliothèques (diff mécanique, 68 749 lignes).

Tests : **1 006 verts** (952 avant le chantier). ruff et mypy propres.
Durées : `cards tout` 11 min 14 s ; `controle-fiches` seul ≈ 1 min.

## À décider par RF

1. Push des commits locaux.
2. Corriger le Périmètre clinique et les fiches catégories (même défaut
   d'amorce), et étendre le contrôle à ces deux cas.
3. La note `nouveautes_fiches_2026-12-06.md` est datée du chantier ;
   à renommer si la livraison part un autre jour.
