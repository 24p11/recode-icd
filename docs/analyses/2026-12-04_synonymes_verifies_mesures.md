# Synonymes vérifiés (SYN2026) — mesures du chantier (2026-12-04)

> Chantier « synonymes vérifiés » : le fichier
> `data/synonymes_cim10_102026.csv` devient la source prioritaire de la
> section « Formulations cliniques alternatives ». Brief archivé :
> `docs/sessions/2026-12-04_prompt_chantier_synonymes_verifies.md`.
> Récap de session : `docs/sessions/2026-12-04_chantier_synonymes_verifies.md`.
>
> Toutes les mesures sont reproductibles :
> `scripts/explore/mesure_synonymes_verifies.py` (effet sur les fiches),
> `scripts/explore/relectures/export_relecture_synonymes_verifies.py`
> (supports de relecture), `reports/external_sources_summary.csv` et
> `reports/external_overlaps.csv` (chargement), et les témoins de
> `tests/regression/test_synonymes_2026_witnesses.py`.

## 1. Le fichier

`data/synonymes_cim10_102026.csv` — 205 162 lignes hors en-tête, SHA256
`53c10d92…bbd0f284` (manifeste : `referentials/curation/sources_brutes.yaml`).
Colonnes : `code` (compacte ATIH), `libelle_officiel`, `synonyme`, `source`.

| Sous-source | Définition (RF) | Lignes | Codes | Accents | Sort |
|---|---|---:|---:|---|---|
| `gold` | l'Index de la CIM | 154 051 | 40 372 | aucun | **ignoré** |
| `aac` | site d'aide au codage | 28 324 | 3 213 | aucun, tout en minuscules | chargé |
| `thesam` | thésaurus AP-HP | 3 897 | 1 846 | aucun, tout en minuscules | chargé |
| `mistral` | généré par Mistral, prompt spécifique | 18 147 | 5 348 | accentué | chargé |
| `cepidc` | CépiDC | 743 | 538 | accentué | chargé |

Non-gold : **51 111 lignes sur 6 536 codes**. Longueur médiane 22 à
24 caractères, 2 à 3 mots — le format télégraphique des CRH.

### Invariant ATIH

Sur le fichier entier : **0 code inconnu du kit ATIH 2025, 0 code non
codable**, 40 401 codes codables couverts sur 40 419. La conversion
compacte → maître par `notations.py` coïncide avec `atih_codes.parquet`
sur tous les codes non-gold ; deux codes relèvent d'une famille inversée
(`M62800` → `M62.8-00`, `M62808` → `M62.8-80`) — une insertion de point
« à la main » les aurait perdus.

### Pourquoi `gold` est ignoré

C'est l'Index, que le pipeline possède déjà normalisé (R3) et filtré par
le registre : 39 864 identités synonyme = libellé officiel, 11 203
renvois « voir », et les archaïsmes du registre. Il n'apporte donc aucun
synonyme, et réintroduirait ce que R3 et le registre écartent.

> **Constat qui corrige une hypothèse du brief.** Les ≈ 26 535 codes
> composés du chapitre XX « sans fiche feuille » ne viennent **que de
> `gold`** : 25 348 lignes gold portent sur des codes absents du maître
> (une ligne par code composé). **Les 6 536 codes non-gold ont tous une
> ligne au CSV maître et une fiche au profil `generation`** — aucun
> synonyme chargé n'est orphelin de fiche. La question du sort des
> composés dans `formulations.csv` (point 3 de la phase 1) ne se pose
> donc pas pour cette version du fichier ; cf. § 6.

## 2. Chargement au CSV maître

| Sous-source | Chargées | Absorbées par OFS/ANS | Ajoutées au CSV |
|---|---:|---:|---:|
| `SYN2026 aac` | 28 324 | 66 | 28 258 |
| `SYN2026 thesam` | 3 897 | 27 | 3 870 |
| `SYN2026 mistral` | 18 147 | 59 | 18 088 |
| `SYN2026 cepidc` | 743 | 3 | 740 |
| **Total** | **51 111** | **155** | **50 956** |

0 rejet (`reports/syn2026_rejets.csv` vide), 0 orphelin, 0 non terminal.
Le CSV maître passe de 574 757 à 625 713 lignes — **72,8 Mo → 82,5 Mo**
(seuil GitHub d'avertissement à 50 Mo, de refus à 100 Mo : cf. le
backlog `taille_csv_maitre.md`, qui se rapproche). `git diff --numstat` :
50 956 insertions, **0 suppression** — aucune ligne existante ne bouge.

### Recouvrement avec l'existant — et la décision qu'il impose

Recouvrement tolérant (NFKD, casse, ponctuation), par code :

| Déjà au CSV sous… | aac | thesam | mistral | cepidc |
|---|---:|---:|---:|---:|
| CepiDc 2015 | 21 325 | 770 | 238 | 733 |
| ORPHANET | 576 | 35 | 35 | 7 |
| CIM-10 (OFS) | 40 | 19 | 30 | 1 |
| ANS | 27 | 8 | 28 | 2 |
| AP-HP | 2 | — | 2 | — |
| CIM-10 index | 2 | 3 | 4 | — |
| **Lignes ayant un équivalent** | **21 971** | **835** | **337** | **743** |
| **Lignes nouvelles** | **6 353** | **3 062** | **17 810** | **0** |

Deux lectures :

- **`aac` est à 75 % le dictionnaire CepiDc 2015** (21 325 de ses 28 324
  lignes y ont un équivalent sur le même code), et **`cepidc` y est à
  98,7 %** (733 sur 743). L'hypothèse du brief — `cepidc`
  « vraisemblablement hors dictionnaire officiel » — n'est pas vérifiée
  par les données : ces 743 lignes sont dans le dictionnaire 2015. À
  documenter par RF (provenance réelle de `aac`).
- **23 886 lignes sur 51 111 ont déjà un équivalent au CSV.** La dédup
  ordinaire des sources externes (la première arrivée gagne) les aurait
  absorbées sous l'étiquette « CepiDc 2015 » : la fiche aurait perdu ses
  synonymes vérifiés au profit de la source de complément.

D'où la règle retenue : **les sous-sources SYN2026 ne se dédupliquent
que contre OFS/ANS**, pas contre les autres externes, et n'absorbent
personne. Les deux lignes coexistent au CSV, chacune sous sa `source` ;
la dédup se fait à l'assemblage (la vague 1 gagne). Les placer en tête
d'ordre aurait retiré du CSV 23 000 lignes CepiDc/ORPHANET existantes,
sur lesquelles le registre et les témoins sont ancrés.

### Signal de qualité : 5 « synonymes » qui sont des exclusions

Cinq lignes donnent comme synonyme d'un code ce que la classification
**exclut** de ce code (absorbées, tracées aux overlaps avec
`type_divergence`, donc hors fiches) : `G93.1` « anoxie neonatale »
(aac), `K65.9` « peritonite aseptique » (aac), `N13.6` « pyelonephrite
obstructive » (thesam), `K82.8` « vésicule biliaire exclue » (mistral),
`Q25.3` « sténose aortique congénitale » (mistral). À regarder par RF :
c'est le seul contrôle de périmètre que la machine sache faire sur ce
fichier.

## 3. Restitution des accents

`aac` et `thesam` (32 128 lignes au CSV, 90 298 mots) sont désaccentués.
Lexique dérivé du corpus accentué du CSV (`lexique_accents.parquet`) :
29 686 clés — 19 388 `nu`, 9 731 `unique`, 205 `dominant`, 362 `ambigu`.

| Statut du mot | Occurrences (aac + thesam) | Part | Traitement |
|---|---:|---:|---|
| `nu` (pas d'accent attesté) | 58 014 | 64,2 % | inchangé |
| `unique` | 22 793 | 25,2 % | restitué |
| `dominant` (≥ 20 × les autres formes) | 5 474 | 6,1 % | restitué |
| `déclaré` (YAML, 85 mots) | 2 322 | 2,6 % | selon déclaration |
| `inconnu` du corpus (648 formes) | 1 552 | 1,7 % | laissé tel quel |
| `ambigu` non déclaré (66 formes) | 143 | 0,2 % | laissé désaccentué |

### Validation du mécanisme (mistral + cepidc)

Désaccentuation puis restitution, comparaison au caractère près :

| Source | Textes | Rendus à l'identique | Taux |
|---|---:|---:|---:|
| `SYN2026 mistral` | 18 088 | 17 853 | **98,70 %** |
| `SYN2026 cepidc` | 740 | 716 | **96,76 %** |

Identique en casse d'origine et en minuscules. Nature des 260 mots en
écart (sur les 259 textes non identiques) :

| Classe | mistral | cepidc | Lecture |
|---|---:|---:|---|
| accent **manquant** (rendu moins accentué) | 185 | 3 | mot ambigu ou participe laissé tel quel (« né », « greffé », « équilibré ») — jamais faux, incomplet |
| **variante** (deux graphies accentuées) | 31 | 21 | tréma : « aigüe » de la source rendu « aiguë » (30 des 52) ; participe rendu en nom (« contrôlé » → « contrôle », 17) ; divers (5) |
| **sur-restitution** (accent ajouté) | 20 | 0 | la source avait omis l'accent (« herpes », « reaction », « aigue ») ; vrais contre-sens : 3 « a » → « à », 1 « ferme » → « fermé » |

Le défaut réel du mécanisme est donc **le participe passé rendu comme
le nom homographe** (≈ 20 cas sur 18 828 textes, 0,1 %) : « genou
ankylosé » désaccentué en « genou ankylose » reste « ankylose ». Le
lexique est par mot, sans contexte ; ces mots ne sont pas déclarés et
partent au résidu. Sur `aac`/`thesam`, les formes concernées sont
listées dans `relecture_accents_mots_v1.csv`.

### Deux défauts du lexique instruits en cours de route

1. **Une majuscule ne témoigne pas de son accent.** Les corpus écrivent
   « Etat », « Epilepsie » en tête d'entrée : comptées telles quelles,
   ces formes rendaient ambigus des centaines de mots sans ambiguïté
   (« etat » 138 fois contre 2 743 « état »). Un mot à initiale capitale
   crédite la forme minuscule qui n'en diffère que par l'accent de
   l'initiale ; un mot tout en capitales n'est pas compté. Ambigus du
   corpus : 435 → 362.
2. **« a » est une préposition ou une lettre.** Déclaré `à`, sauf en fin
   de formulation (« cirrhose child a », « cmt1a »), en tête, ou après
   un mot qui appelle une lettre (« hepatite a recente », « ig a
   kappa », « port-a-cath »). Les 231 formulations concernées sont
   listées une à une (`relecture_accents_a_v1.csv`).

Hors champ, délibérément : la casse (sigles et noms propres restent en
minuscules : « bauhin », « hta ») et les ligatures (« coeliaque »).

## 4. Effet sur les fiches (15 282 fiches feuilles, profil `generation`)

« Avant » : politique du commit `70ff953` (sans vagues), même CSV, mêmes
lexiques R3, même registre. « Après » : composition par vagues.

| Chapitre | Fiches | Vides avant → après | Moyenne avant → après | Médiane avant → après | Fiches avec vague 1 | Part vague 1 |
|---|---:|---:|---:|---:|---:|---:|
| I | 795 | 129 → 87 | 4,61 → 5,18 | 3 → 4 | 443 | 48,1 % |
| II | 784 | 114 → 74 | 6,90 → 6,84 | 10 → 10 | 530 | 55,5 % |
| III | 165 | 21 → 8 | 7,44 → 6,74 | 5 → 9 | 136 | 67,2 % |
| IV | 396 | 108 → 47 | 5,73 → 5,91 | 3 → 6 | 272 | 60,6 % |
| V | 1 291 | 1 035 → 881 | 1,09 → 1,45 | 0 → 0 | 320 | 54,8 % |
| VI | 359 | 82 → 30 | 5,76 → 6,29 | 4 → 7 | 296 | 73,1 % |
| VII | 264 | 30 → 24 | 4,36 → 5,45 | 3 → 5 | 168 | 45,3 % |
| VIII | 113 | 39 → 25 | 2,43 → 3,67 | 1 → 3 | 63 | 62,2 % |
| IX | 422 | 101 → 59 | 6,65 → 6,66 | 7 → 10 | 315 | 74,5 % |
| X | 252 | 34 → 20 | 6,98 → 7,20 | 7 → 10 | 190 | 66,7 % |
| XI | 454 | 81 → 41 | 6,65 → 6,52 | 5 → 9 | 338 | 72,1 % |
| XII | 343 | 44 → 36 | 4,68 → 5,10 | 3 → 4 | 193 | 51,3 % |
| XIII | 3 714 | 3 100 → 2 414 | 0,74 → 1,24 | 0 → 0 | 964 | 65,6 % |
| XIV | 451 | 109 → 63 | 4,57 → 5,15 | 2 → 4 | 299 | 57,2 % |
| XV | 469 | 254 → 186 | 1,41 → 2,30 | 0 → 1 | 178 | 49,5 % |
| XVI | 349 | 108 → 85 | 3,90 → 4,22 | 2 → 3 | 158 | 43,2 % |
| XVII | 620 | 94 → 47 | 4,74 → 5,37 | 3 → 5 | 412 | 48,8 % |
| XVIII | 352 | 91 → 89 | 5,45 → 4,74 | 3 → 3 | 131 | 39,4 % |
| XIX | 1 485 | 1 206 → 1 206 | 0,50 → 0,50 | 0 → 0 | 0 | 0 % |
| XX | 1 397 | 1 397 → 1 397 | 0 → 0 | 0 → 0 | 0 | 0 % |
| XXI | 748 | 537 → 537 | 0,51 → 0,51 | 0 → 0 | 0 | 0 % |
| XXII | 59 | 56 → 36 | 0,12 → 1,73 | 0 → 0 | 21 | 94,1 % |
| **Tous** | **15 282** | **8 770 → 7 392** | **2,58 → 2,88** | **0 → 1** | **5 427** | **56,8 %** |

Distribution du nombre de formulations par fiche :

| Formulations | Avant | Après |
|---|---:|---:|
| 0 | 8 770 | 7 392 |
| 1 à 4 | 3 379 | 3 751 |
| 5 à 9 | 1 149 | 1 557 |
| 10 | 650 | 2 582 |
| 11 à 20 | 1 265 | 0 |
| plus de 20 | 69 | 0 |

- **1 378 fiches vides se remplissent, aucune ne se vide.**
- 39 476 formulations rendues avant, **43 970** après : 24 953 de la
  vague 1 (56,8 %), 19 017 de la vague 2.
- **Plus aucune fiche ne dépasse 10 formulations** (1 334 en portaient
  de 11 à plus de 20). Le plafond R2 est le **total de la fiche**
  (verdict RF du 2026-12-04) : une vague ne fournit que ce qui manque
  pour l'atteindre, la vague 1 comprise. Le chapitre XVIII baisse en
  moyenne (5,45 → 4,74) pour cette raison : mistral y est filtré, la
  vague 1 y est courte, le complément s'arrête à 10 ; les chapitres II,
  III et XI aussi, légèrement, leurs fiches riches étant ramenées à 10.
- **Chapitres XIX, XX, XXI inchangés** : VERIFIE est une famille
  externe, R1 l'y exclut. **7 652 lignes** du fichier y restent en base,
  hors fiches (dont 2 099 `aac` au chapitre XXI — « angioplastie
  coronarienne » pour Z95.5, par exemple). 1 041 lignes `mistral` sont
  filtrées au chapitre XVIII par le flag `generation_llm`.

> **Révision du 2026-12-04 (après verdicts RF).** La première mesure de
> cette note, soumise au STOP, donnait 47 440 formulations et 59,9 % de
> vague 1 : la vague 1 y appliquait encore le plafond *par famille*
> (VERIFIE ≤ 10 + LLM ≤ 10), et 838 fiches dépassaient 10. Le verdict
> « 10 / 20 au total de la fiche » a aligné la vague 1 sur la règle ;
> les chiffres ci-dessus sont ceux du code livré. Le nombre de fiches
> remplies (1 378) et vidées (0) ne change pas.

Les fiches catégories (plafond 20 au total, même mécanisme) ne sont pas
mesurées ici.

### Fiches nommées

| Fiche | Avant | Après | Constat |
|---|---:|---:|---|
| I64 | 1 | 2 | gagne « accident vasculaire cérébral » (thesam, accents restitués) ; aucune apoplexie — le registre tient sur la vague 2 |
| E00.0 | 0 | 0 | **reste vide** : aucune ligne non-gold dans le fichier |
| E00.1 | 1 | 1 | inchangée (« myxoedème congénital », Index) |
| E00.2 | 0 | 0 | **reste vide** : aucune ligne non-gold |
| E00.9 | 1 | 1 | inchangée |
| H65.9 | 0 | 2 | « otite séreuse » (thesam), « otite séromuqueuse » (mistral) |
| F44.5 | 2 | 6 | + 4 mistral (« crises non épileptiques »…), les 2 Index complètent |
| J31.1 | 2 | 2 | inchangée : aucune ligne non-gold |
| R51 | 11 | 10 | mistral filtré (flag LLM) ; « mal de tête », « céphalées post-traumatiques » (thesam), 2 cepidc, 6 de complément |
| Z23.0 | 0 | 0 | chapitre XXI : rien, consignes inchangées |

Le chantier ne remplit donc **pas** les fiches E00.x et J31.1 vidées
par le registre : le fichier ne les couvre pas.

**Vacuité acceptée (verdict RF, 2026-12-04).** Certaines pathologies
quasi disparues (E00.0, E00.2) n'ont pas de synonyme vivant : une fiche
à section Formulations vide est honnête. Le chantier « dictionnaire
d'équivalences » pourra les servir un jour ; rien n'est à forcer.

## 5. Registre des formulations : 20 lignes à trancher

Le registre identifie une formulation par `(code, source, texte)` exact.
Les mêmes archaïsmes arrivent sous une nouvelle source : le registre ne
les voit pas. Les sondes du registre, appliquées aux synonymes qui
atteignent une fiche, relèvent **20 lignes**
(`relecture_registre_syn2026_v1.csv`) :

- 4 sont l'équivalent tolérant d'une formulation **déjà écartée** sur le
  même code : `F44.9` « nevrose hysterique » (aac), « conversion
  hysterique », « hysterie » (thesam), `J38.7` « ictus larynge »
  (thesam) ;
- `J05.0` « croup » (aac) : RF a écarté « croup » sur J05.0 le
  2026-09-12 — **le témoin `test_croup_ecarte_partout` échoue**, et il a
  raison d'échouer ;
- les autres portent une sonde sans verdict antérieur (« apoplexie
  hypophysaire », « ramollissement cérébral », « ictus mnésique »,
  « névrose hystérique » sur F44.88…) ou un terme déjà jugé vivant
  (« muguet », « hébéphrénie », « engorgement mammaire »).

Sonde ≠ verdict : rien n'a été écarté sans relecture. Le verdict de RF
ligne à ligne entre au registre, et le témoin repasse au vert.

**Verdicts versés le 2026-12-04** (fichier annoté par RF, colonne
`proposition`) : **10 écartées, 10 gardées.**

- Écartées : `J05.0` « croup » (aac — écart maintenu partout : le
  registre juge pour la génération, ce verbatim ne doit pas apparaître
  dans les CRH fictifs, quelle que soit sa vitalité clinique) ;
  `F44.88` « névrose hystérique » (mistral) ; `F44.9` « nevrose
  hysterique » (aac), « symptomatologie hystérique » (mistral),
  « conversion hysterique », « hysterie » (thesam) ; `G45.4` « ictus
  mnésique » (mistral) ; `I63.9` « ramollissement cerebral »,
  « ramollissement sylvien » (thesam) ; `J38.7` « ictus larynge »
  (thesam).
- Gardées : « muguet » (3), « hébéphrénie » (4), `E23.0` « apoplexie
  hypophysaire », `G45.4` « ictus amnésique typique », `O92.2`
  « engorgement mammaire ».

Le témoin croup est vert. Effet sur la bibliothèque rebâtie : 43 968
formulations (2 de moins que la mesure du § 4, faite avant ces
écarts), 7 393 fiches sans formulation (une de plus : une fiche dont
la seule formulation nouvelle était écartée).

## 6. Points ouverts et interactions

### Composés du chapitre XX et `formulations.csv`

Sans objet aujourd'hui (§ 1). Proposition pour une version future du
fichier qui porterait des synonymes non-gold sur des codes composés :
ils n'ont pas de ligne au CSV maître (composition, D5) et y seraient
classés orphelins au rapport ; le bon réceptacle est `formulations.csv`
(clé `code_atih`, le seul livrable qui adresse les composés), alimenté
directement depuis le chargeur, sans passer par le CSV maître. À
décider quand le cas se présentera — rien n'est construit.

### Lexiques R3 : une dérive antérieure au chantier

> Verdict RF du 2026-12-04 : on laisse — backlog
> `docs/backlog/rebuild_lexiques_r3.md`, commit séparé avec son propre
> rapport d'effet.

En vérifiant que R3 ne bougeait pas, constat : **les trois lexiques
committés (`lexique_rections`, `lexique_casse`, `lexique_juxtaposition`)
ne correspondent plus au CSV maître committé** — reconstruits sur le CSV
du commit `70ff953`, ils passent de 6 764 / 26 928 / 12 568 lignes à
7 365 / 28 129 / 13 602. Ils n'ont vraisemblablement pas été reconstruits
depuis l'entrée des notes de la CIM-10 au CSV (lignes `type=note`,
2026-09-14). Ce chantier n'y touche pas : les lexiques committés sont
conservés à l'octet (R3 « tel quel »), et les nouvelles sources en sont
tenues à l'écart (`familles_hors_lexiques`). La question — reconstruire
R3 sur le corpus courant, ou en exclure les notes — est à trancher à
part, avec relecture (`VERSION_REGLE`).

### Chantier « dictionnaire d'équivalences » (commit `70ff953`)

Non traité ici. Quatre recouvrements à connaître :

1. **Les mesures de son analyse d'ouverture sont à refaire** : le vivier
   (172 049 formulations, 109 987 livrées) gagne 50 956 lignes, et
   `formulations.csv` change de composition (vagues, provenance).
2. **`aac` et `thesam` sont une mine d'abréviations invisible à son
   heuristique** : tout y est en minuscules (« hta », « avc », « llc »,
   « cmt1a »), le filtre « tokens tout-majuscules » ne les voit pas.
3. **Le lexique d'accents est déjà une table de variantes entre mots**,
   indépendante des codes (`stenose ↔ sténose`, `aigue ↔ aiguë`) — même
   nature que le dictionnaire visé. Deux tables de variantes divergeraient ;
   le dictionnaire devrait s'appuyer sur celle-ci pour la dimension
   graphique plutôt que la refaire.
4. **Même problème d'ambiguïté, même réponse** : les homographes laissés
   au résidu ici (ne/né, gene, jeune) sont l'analogue des sigles ambigus
   (IRC, IC) du point P2 de l'analyse — déclaration ligne à ligne, jamais
   de règle.

### Lignes identiques au libellé du code

132 lignes non-gold sont, à la tolérance près, le libellé officiel de
leur code (118 `aac`). Elles entrent au CSV et peuvent atteindre une
fiche — comme toute source de la section, qui ne filtre pas les
identités au titre. Non traité : ce serait un nouveau filtre de rendu,
donc une décision.
