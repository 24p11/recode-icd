# CONTRAT — index des bibliothèques de fiches CIM-10

> Ce fichier est le contrat entre le build des bibliothèques et leurs
> consommateurs. Il vit à la racine de chaque bibliothèque ET dans le
> paquet de livraison. Source canonique : `docs/livraison/CONTRAT.md`
> du dépôt `recode-icd`.

## `format_version` : 1

## L'index fait foi

Le fichier **`index.csv`** à la racine de la bibliothèque est la seule
énumération valide des fiches. **Un fichier `.md` présent sur disque
mais absent de l'index n'existe pas** : le build nettoie son répertoire
des résidus (fiches d'anciens builds dont le code est sorti du profil)
et rapporte le compte ; toute consommation passe par l'index, jamais
par un parcours du répertoire.

Leçon fondatrice (2026-09-12, commit `5c73a22`) : 1 709 fiches
résiduelles antérieures aux profils traînaient sur disque — codes
pères interdits, codes inconnus du kit ATIH — et une archive de
livraison construite par parcours du répertoire les aurait embarquées,
en violation de l'invariant « aucun code non codable présenté comme
émissible ».

## Nom canonique et transition

- **`index.csv`** est le nom canonique.
- `_index.csv` est **déprécié** : double écriture maintenue (contenu
  identique au schéma historique près). **Le retrait est déclenché par
  la confirmation de bascule des consommateurs connus** (fictomed,
  Stream, codeur), pas par un numéro de cycle — la note « nouveautés »
  du 2026-10-18 vaut préavis formel. Le retrait fera l'objet d'un
  petit chantier dédié (écriture, repli du résolveur, tests).
  Nouveaux consommateurs : `index.csv` uniquement.

## Noyau garanti (stable sous `format_version` 1)

| Colonne | Contenu |
|---|---|
| `code` | code CIM-10 de la fiche |
| `fichier` | chemin relatif de la fiche depuis la racine de la bibliothèque |
| `statut_mco` | statut d'autorisation au kit ATIH (`codable`, `pere_interdit`, `supprime`, `inconnu_atih`…) |
| `format_version` | version du présent contrat, constante sur toutes les lignes |

Toute rupture sur ces quatre colonnes (nom, sémantique, disparition)
incrémente `format_version` et s'annonce aux consommateurs. Les autres
colonnes (`chapter`, `libelle`, `has_*`, `type_mco`,
`source_existence`, `classe_generation`, `nb_chars`, `n_enfants`…)
sont informatives et peuvent évoluer sans incrément — s'y coupler,
c'est accepter de suivre les évolutions du dépôt.

## Version d'une génération (2026-12-06) — informative

Chaque génération porte une version DÉRIVÉE du dépôt, jamais comptée :
`<date du commit>.<hash court>` (ex. `2026-12-04.88e944a`), plus le
millésime du kit ATIH. Le commit visé est le dernier qui a touché les
*intrants* du build (code, référentiels, données, présent contrat) —
un commit qui n'emballe que des index ou des rapports ne change pas la
version.

- **Dans chaque fiche** : le hash SEUL, en attributs de la balise
  d'enveloppe — `<fiche_code code="I64" version="88e944a"
  kit="atih-2025">` (idem `<fiche_category>`, `<fiche_node>`). Jamais
  en ligne de contenu, et jamais la date : les fiches partent dans des
  prompts de génération de séjours datés.
- **Dans `index.csv`** : colonne `version`, forme longue, constante sur
  toutes les lignes, ajoutée en DERNIÈRE position (aucune colonne
  existante ne bouge). `_index.csv` (déprécié) ne la porte pas.
- Suffixe `+dirty` : intrants modifiés et non committés au moment du
  build — une telle bibliothèque n'est jamais livrée.

L'attribut et la colonne sont **informatifs** : le noyau garanti ne
change pas, `format_version` reste **1**.

**Règle d'évolution de l'enveloppe.** La balise d'enveloppe peut gagner
des attributs sans préavis ni incrément de `format_version` : la lire
**par attribut** (`code="…"`), jamais par chaîne exacte ni par position.
Un consommateur qui teste `startswith('<fiche_code code="I64">')` est
rompu par cette version.

## Sémantique `tronc_composition` (bibliothèque `generation`)

`classe_generation` vaut `emissible` ou `tronc_composition`. Un tronc
de composition est une catégorie du chapitre XX (`W00`…) **non codable
seule** : le code émis se compose du tronc, du lieu (4ᵉ caractère) et
de l'activité (5ᵉ caractère), et la fiche du tronc porte la table de
composition. **Pour tirer un code à générer, filtrer
`classe_generation == "emissible"`** ; pour résoudre un code composé
(`W0009`), passer par `recode-icd resoudre`, jamais par une jointure
manuelle.

## Périmètre de l'archive : deux bibliothèques, deux rôles (2026-12-08)

Le paquet de livraison embarque deux bibliothèques, chacune autoportée
(son `index.csv`, son `_index.csv` tant que la transition court, son
`CONTRAT.md`) :

| Dossier | Contenu | Rôle |
|---|---|---|
| `cards_library/` | une fiche par code codable en MCO, plus les troncs de composition du chapitre XX | **les codes à générer** — `index.csv`, filtre `classe_generation == "emissible"` |
| `cards_library_categories/` | une fiche par catégorie à trois caractères, plus des fiches de bloc et de chapitre | **consultation et contexte de la classification** |

**Les fiches de `cards_library_categories/` ne sont PAS des codes
émissibles : consultation et contexte de la classification ; ne jamais
tirer un code de cet index pour la génération — la liste des émissibles
est `cards_library/index.csv`, classe `emissible`.**

Une catégorie, un bloc ou un chapitre n'est pas un code de RUM : la
plupart sont des pères interdits au kit ATIH
(`statut_mco=pere_interdit`), et une catégorie codable telle quelle
(`I64`) a de toute façon sa fiche de code dans `cards_library/`. L'index des catégories respecte le noyau
garanti (`code`, `fichier`, `statut_mco`, `format_version`) mais **ne
porte pas** `classe_generation` : l'absence de cette colonne est le
signe qu'on ne tire rien de cet index. C'est le pendant du piège des
troncs du chapitre XX (ci-dessus) : une fiche présente dans l'archive
n'est pas, de ce seul fait, un code à émettre.

Les deux bibliothèques sortent du même build et portent la même
version ; le rapport qualité embarqué les contrôle toutes les deux
(`generation`, `categories`).

## Canal officiel des consommateurs externes

Le canal officiel est le **paquet de livraison versionné**
(`scripts/preparer_livraison.py` — archive nommée
`<commit court>_<millésime kit>`, construite depuis l'index), **pas le
répertoire `outputs/` du dépôt**, qui est un espace de travail sans
garantie de stabilité entre deux commits.

Consommateurs connus : **fictomed** (CHU Brest), **Stream** (AP-HP),
**codeur** (24p11/codeur — outil de codage assisté, inscrit le
2026-10-18). Tout nouveau consommateur se déclare ici.

## Livrables additifs du paquet (2026-10-18, chantier codeur)

Trois fichiers accompagnent la bibliothèque dans l'archive — additifs,
le noyau garanti d'`index.csv` est inchangé :

- **`codes.csv`** — TOUS les codes du kit ATIH (42 897), une ligne par
  code : `code_atih` (sans point, extension PMSI collée : `Z992+0` —
  **la clé des consommateurs**), `code` (forme pointée), `libelle`,
  `codable_mco` (la règle gravée : type ≠ 3 et non supprimé),
  `statut_mco`, `interdit_dp/dr/das`, `millesime_kit`,
  `version_livraison`. recode-icd est **la seule source de la liste
  des codes** : ne retraitez pas le fichier ATIH vous-mêmes. Un code
  codable peut avoir des descendants codables plus précis (ex.
  `Z992` ET `Z992+0`) : proposer le moins précis n'est pas une erreur
  de RUM — l'affinage se propose, la correction n'est obligatoire que
  pour un code `codable_mco=false`.
- **`formulations.csv`** — le vivier de recherche par mots-clés :
  formulations RENDUES (après les filtres de qualité R1/R3/registre
  archaïque) et SANS le plafond R2 (le plafond contient les fiches ;
  pour la recherche, c'est le rappel qui compte). Colonnes :
  `code_atih`, `formulation`, `source`, `version_livraison`.
- **`extensions_preambule.md`** — les extensions PMSI expliquées,
  généré du kit. À retenir : pas de sémantique transversale des « + »
  (le sens est dans le libellé de chaque extension) ; « ni » n'existe
  pas au kit.
- **`descendants_codables.csv`** (phase B, 2026-10-18) — une ligne par
  couple (nœud du kit, descendant codable avec fiche) : `noeud_atih`,
  `noeud_libelle`, **`noeud_codable`** (bool), `code_atih`, `libelle`,
  `ordre_kit` (l'ordre du fichier du kit), `version_livraison`.
  Périmètre : tout nœud du kit à descendants codables, et
  `noeud_codable` porte le régime sans re-jointure —
  **`false` = correction OBLIGATOIRE** (le nœud ne se code pas : E11,
  R521), **`true` = affinage PROPOSÉ, jamais imposé** (le nœud est un
  code valide, ses descendants sont plus précis : Z992 ; politique DIM
  éventuelle à déclarer côté consommateur). Calculé par la même logique que le
  résolveur (`couverture`), invariant testé : pour tout nœud non
  codable, l'export égale `resoudre_code(...).codes_avec_fiche`. Un
  nœud absent du fichier n'a AUCUN descendant codable au kit (cas
  M142 : les M14.2x sont inconnus du kit 2025).

## `equivalences.csv` — dictionnaire d'équivalences entre mots (2026-10-22)

Correspondances entre mots ou expressions, INDÉPENDANTES des codes,
pour élargir la recherche (« hta » OU « hypertension arterielle »).
Colonnes : `terme`, `equivalent`, `type` (abreviation |
variante_morphologique | variante_savante | synonyme), `sens`
(`bidirectionnel`, ou `vers_equivalent` : « fa » déclenche
« fibrillation auriculaire », jamais l'inverse), `version_livraison`.
**Seules les équivalences RELUES sont livrées** (source de vérité :
`referentials/curation/equivalences_termes.csv`, relecture ligne à
ligne) ; les consommateurs n'appliquent QUE les équivalences livrées
et enregistrent la version du dictionnaire avec chaque usage (régime
strict — jamais deux dictionnaires qui divergent).

**Règle de pliage** (les deux colonnes sont stockées PLIÉES ; le
consommateur plie la saisie de l'utilisateur À L'IDENTIQUE —
`recode_icd.equivalences.plie_terme`) :

1. ligatures expansées : « œ » → « oe », « æ » → « ae » ;
2. accents retirés (décomposition NFKD, marques combinantes ôtées) ;
3. minuscules ;
4. toute ponctuation interne remplacée par un espace — traits d'union,
   apostrophes droites `'` ou typographiques `’`, points, virgules,
   barres, parenthèses (« aorto-coronaire » → « aorto coronaire »,
   « l'os » → « l os ») ;
5. blancs consécutifs réduits à un seul espace, extrémités rognées.

**Remontée des candidats** : les consommateurs proposent, recode-icd
reste la seule source. Format d'import du fichier de fréquences de
`codeur` (CSV, sans aucun texte de document) :
`abreviation,occurrences_parhaf,occurrences_crh_synthetiques` — il
déclenche la passe LLM d'amorce (200 abréviations les plus fréquentes
en CRH), toujours relue. Les associations « texte tapé → code choisi »
des journaux s'exportent de même comme candidats, jamais comme
équivalences actives.

Colonnes informatives ajoutées à `index.csv` (generation/contrôle, sans
incrément de `format_version`) : `has_definition`,
`has_description_clinique`, `has_notes_cim` — avec les `has_*`
existantes, elles permettent au consommateur d'arbitrer quelles fiches
valent leur coût en tokens. Une fiche reste TOUJOURS présente pour un
code de l'index, même peu informative.

## Historique (confirmé contre le git log)

- 2026-12-08 : l'archive embarque `cards_library_categories/` aux côtés
  de `cards_library/` (consultation et contexte, jamais des codes à
  tirer) — `format_version` inchangée ;
- 2026-12-06 : version dérivée des intrants, attributs `version` / `kit`
  sur l'enveloppe, colonne `version` à l'index, journal
  `GENERATIONS.md`, rapport qualité `controle_fiches_<version>.md`
  embarqué — `format_version` inchangée ;

- `_index.csv` existe depuis le 2026-06-07 (`2edf6c5`) ;
- la décision D4 (profils, `4a35d67` du 2026-09-05, mergée le
  2026-09-06) a établi **un index PAR bibliothèque** (autoportance) ;
- le piège des résidus hors index a été attrapé à la livraison du
  2026-09-12 (`5c73a22`) — d'où le présent contrat : nom canonique,
  noyau garanti, nettoyage par le build, canal officiel.
