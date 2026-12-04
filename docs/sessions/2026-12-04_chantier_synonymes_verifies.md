# Chantier « synonymes vérifiés » — récap de session (2026-12-04)

> Brief : `2026-12-04_prompt_chantier_synonymes_verifies.md`. Mesures :
> `docs/analyses/2026-12-04_synonymes_verifies_mesures.md`.
>
> **État : STOP avant versement final.** Phases 1 et 2 implémentées et
> testées, CSV maître reconstruit, rapport d'effet et supports de
> relecture produits. **Non faits, en attente de la passe de RF** :
> rebuild des bibliothèques, archive de livraison, note « nouveautés ».
> Rien n'est poussé.

## Ce qui est fait

**Phase 1 — chargement.** `data/synonymes_cim10_102026.csv` est une
source du pipeline standard : `gold` ignoré, les quatre autres
sous-sources chargées (51 111 lignes, 6 536 codes), code converti par
la table de notation, invariant ATIH au rapport (0 rejet). 50 956
lignes entrent au CSV maître comme `type=synonyme` sous `SYN2026 aac`,
`SYN2026 thesam`, `SYN2026 mistral`, `SYN2026 cepidc` ; aucune ligne
existante ne bouge. Restitution des accents de `aac` et `thesam` au
rendu, par lexique dérivé du corpus + 85 déclarations ; aller-retour
sur mistral 98,70 %, sur cepidc 96,76 %.

**Phase 2 — vagues.** `vagues_formulations` dans le YAML : vague 1
`[VERIFIE, LLM]`, vague 2 `[INDEX, APHP, CEPIDC]` (l'existant, appelé
seulement sous le plafond, en complément). Dédup inter-vagues tolérante,
la vague 1 gagne. Effet sur les 15 282 fiches feuilles : 1 378 fiches
vides se remplissent, aucune ne se vide, 59,9 % des formulations
rendues viennent de la vague 1.

## Décisions prises en séance (à confirmer par RF)

| # | Décision | Pourquoi | Réversible par |
|---|---|---|---|
| D1 | Nommage : sources `SYN2026 <sous-source>` (préfixe filtrable), famille **VERIFIE** pour aac/thesam/cepidc, **LLM** pour mistral | le préfixe porte le millésime, la famille porte la nature | renommage YAML + map d'export |
| D2 | SYN2026 se déduplique contre OFS/ANS **seulement**, pas contre les autres externes | 23 886 lignes sur 51 111 ont un équivalent dans CepiDc 2015 / ORPHANET : la dédup ordinaire les aurait fait disparaître sous l'étiquette du complément | `_SANS_DEDUP_INTER_EXTERNES` |
| D3 | Lecture de « plafonds R2 inchangés » : plafond par famille dans chaque vague ; la vague 2 **complète jusqu'au plafond** (10 / 20) | seule lecture où « appelé seulement si sous le plafond » ne crée pas de discontinuité (9 synonymes → 39 formulations, 10 → 10) | logique `_compose_vagues` |
| D4 | VERIFIE est une famille **externe** : rien aux chapitres XIX, XX, XXI | R1 y exclut toutes les sources externes ; l'inverse aurait été un choix de périmètre non demandé | une ligne (`familles_externes`) ou une entrée de bloc |
| D5 | Le CSV maître garde la forme source désaccentuée ; restitution **au rendu** | invariant « ne jamais normaliser silencieusement un texte » ; le registre s'applique sur la forme source | — |
| D6 | Restitution appliquée à `aac` et `thesam` seulement (déclaré), pas à « tout désaccentué » | détecter « désaccentué » ligne à ligne serait une devinette ; mistral/cepidc servent de banc d'essai | `sources` du YAML |
| D7 | Seuil de dominance 20, ambigus non déclarés laissés désaccentués | les corpus portent des fautes d'accent isolées ; au-dessous, on déclare | `seuil_dominance` |
| D8 | Lexiques R3 tenus à l'écart des nouvelles sources ; `build accents` séparé de `build lexicons` | « vague 2 = l'existant tel quel » : R3 ne doit pas dériver | `familles_hors_lexiques` |
| D9 | `formulations.csv` partage désormais la sélection des fiches (`cards.vivier_formulations`) | une seule implémentation des vagues ; la provenance affichée est celle de la vague gagnante | — |

## Constats qui s'écartent du brief

1. **Les composés du chapitre XX ne viennent que de `gold`.** Les 6 536
   codes non-gold ont tous une fiche. Le point 3 de la phase 1 (sort
   des synonymes sans fiche dans `formulations.csv`) est sans objet
   pour cette version ; proposition gardée pour une version future.
2. **`cepidc` n'est pas hors dictionnaire** : 733 de ses 743 lignes
   sont dans CepiDc 2015. Et `aac` est à 75 % ce même dictionnaire.
3. **Les fiches E00.0, E00.2 restent vides, E00.1, E00.9, J31.1
   inchangées** : le fichier n'a aucune ligne non-gold pour elles. Le
   témoin « E00.0 vidée → remplie » ne peut pas exister ; il est
   remplacé par un témoin qui constate l'absence.
4. **`generation_llm: false` ne couvre que XVIII** au sens propre :
   en XIX-XXI c'est `sources_externes: false` qui filtre tout.
5. **Dérive antérieure des lexiques R3** : les trois parquets committés
   ne correspondent plus au CSV committé (non reconstruits depuis les
   notes de la CIM-10). Non touché ici, signalé.
6. **5 « synonymes » sont des exclusions OFS** du même code (absorbés,
   tracés aux overlaps).
7. **Le CSV maître passe à 82,5 Mo** (+ 9,7 Mo).

## Un test rouge, délibérément

`test_croup_ecarte_partout` (témoin du registre) échoue : `aac` apporte
« croup » sur J05.0, où RF a écarté ce terme le 2026-09-12. Le registre
identifie par `(code, source, texte)` exact : il ne voit pas l'archaïsme
arrivé sous une nouvelle source. Le témoin fait son travail ; il
repassera au vert quand le verdict de RF sur les 20 lignes à sonde
(`relecture_registre_syn2026_v1.csv`) entrera au registre. Rien n'a été
écarté sans relecture (sonde ≠ verdict). Suite complète au 2026-12-04 :
**946 tests verts, 1 rouge** (celui-ci) ; ruff et mypy propres ; double
build du CSV maître et du lexique d'accents identique à l'octet.

## Supports de relecture (scripts/explore/relectures/)

| Fichier | Contenu |
|---|---|
| `relecture_synonymes_verifies_v1_graine4242.csv` | **l'échantillon** : 100 lignes, 74 strates source × chapitre (aac 34, mistral 29, cepidc 19, thesam 18) — forme source, forme restituée, mots laissés tels quels, fiche cible, retenue ou non par R2 |
| `relecture_accents_mots_v1.csv` | 151 mots : 85 déclarations proposées, 66 ambigus laissés désaccentués, avec candidats du corpus et exemples |
| `relecture_accents_a_v1.csv` | les 231 formulations portant « a » (préposition ou lettre) |
| `relecture_accents_inconnus_v1.csv` | 648 mots absents du corpus accentué, laissés tels quels |
| `relecture_registre_syn2026_v1.csv` | 20 synonymes portant une sonde du registre archaïque |

## Diffs significatifs, fichier par fichier

**Nouveaux modules**

- `src/recode_icd/loaders/external/synonymes_2026.py` — chargeur :
  ignore `gold`, convertit le code par `notations.py`, rend
  `(synonymes, rejets)` ; schéma pandera propre (le motif de code des
  autres loaders refuse `M62.8-00`).
- `src/recode_icd/accents.py` — `compte_formes` (une capitale ne
  témoigne pas de son accent), `construit_lexique` (statuts nu / unique
  / dominant / ambigu), `LexiqueAccents.restitue` (casse conservée,
  sigles intouchés, déclarations et contextes d'exception),
  `valide_aller_retour`.

**Modules modifiés**

- `merge_external.py` — quatre sources en queue d'ordre ;
  `_SANS_DEDUP_INTER_EXTERNES` : dédup contre l'index OFS/ANS figé, pas
  d'alimentation de l'index courant ; `synonymes_2026_frames` ;
  `to_parquet_and_reports` écrit `syn2026_rejets.csv`.
- `exporters/flat_csv.py` — quatre libellés dans `_SOURCE_CSV_MAP`.
- `policy.py` — `vagues` (résolues et validées : chaque famille de la
  section dans exactement une vague), `familles_hors_lexiques`,
  `ORDRE_HISTORIQUE_FAMILLES` (vague unique quand rien n'est déclaré).
- `cards.py` — `_candidates_formulations` par vague, restitution des
  accents avant R3 et dédup ; `vivier_formulations` (sélection commune
  aux fiches et à `formulations.csv`) ; `_compose_vagues` (complément
  jusqu'au plafond) ; `PolitiqueFiches.accents`. Les constantes
  `_ORDRE_FAMILLES` disparaissent au profit du YAML.
- `livraison.py` — `construit_formulations_csv` délègue à
  `vivier_formulations` : plus de seconde implémentation de la
  sélection.
- `lexicons.py` — `to_parquet` retire `familles_hors_lexiques` du corpus.
- `cli/build.py` — `build external --synonymes-csv --atih` ; nouvelle
  commande `build accents`.
- `utils/loaders_dev.py` — `ctx.external` porte les quatre frames
  SYN2026 ; `syn2026_rejets.csv` parmi les rapports.

**Curation et données**

- `referentials/curation/chapter_policy.yaml` — famille VERIFIE,
  `SYN2026 mistral` → LLM, préfixe `SYN2026` → VERIFIE,
  `vagues_formulations`, `familles_hors_lexiques`.
- `referentials/curation/restitution_accents.yaml` — sources, seuil,
  85 déclarations (statut : proposé).
- `referentials/curation/sources_brutes.yaml` — manifeste SHA256.
- `referentials/processed/inclusions_exclusions_synonymes.csv` —
  + 50 956 lignes, 0 suppression ; `external_to_add.parquet` ;
  `lexique_accents.parquet` (nouveau). Lexiques R3 : inchangés à
  l'octet.
- `reports/` — `external_sources_summary.csv` (4 lignes),
  `external_overlaps.csv` (+ 181 lignes), `syn2026_rejets.csv` (vide).

**Tests**

- `tests/unit/test_accents.py` (15), `test_vagues_formulations.py` (15),
  `loaders/external/test_synonymes_2026.py` (5) ;
  `tests/integration/test_external_merge.py` (+ 3) ;
  `tests/regression/test_synonymes_2026_witnesses.py` (20 : manifeste,
  invariant ATIH, CSV, accents, I64, H65.9, F44.5, E00.0, N39.0, R51,
  Z23.0, double build, R3).
- `test_policy.py` — `test_famille_llm_declaree_sans_libelle` devient
  `test_famille_llm_a_pour_seule_source_mistral` ; `test_flat_csv.py` —
  quatre clés.

**Scripts et documentation**

- `scripts/explore/mesure_synonymes_verifies.py`,
  `scripts/explore/relectures/export_relecture_synonymes_verifies.py`.
- `CLAUDE.md` (section « Synonymes vérifiés (SYN2026) », structure,
  mapping des sources), `docs/source_mapping.md`, note d'analyse,
  prompt archivé, ce récap.

## Questions groupées pour RF

1. **Échantillon** (100 lignes) : la passe vaut validation.
2. **Accents** : valider ou corriger les 85 déclarations
   (`restitution_accents.yaml`, statut « proposé »), et la liste des
   exceptions de « a ».
3. **Registre** : verdict sur les 20 lignes à sonde (dont « croup » sur
   J05.0 et les 4 équivalents d'écartées).
4. **Plafond** (D3) : la vague 2 complète jusqu'à 10 — ou préfères-tu
   garder les plafonds par famille de la vague 2 en plus (fiches plus
   longues) ?
5. **Chapitres XIX-XXI** (D4) : VERIFIE y reste exclue (7 652 lignes
   hors fiches, dont 2 099 `aac` au chapitre XXI) — ou les ré-admettre,
   au moins au XXI ?
6. **Vague 2** : option large gardée (Index + AP-HP + CepiDc). La
   restreindre au seul Index ?
7. **Provenance du fichier** : origine exacte de `aac` et `thesam`,
   date, protocole de vérification, prompt Mistral — à compléter dans
   `sources_brutes.yaml`.
8. **Lexiques R3 périmés** : chantier à part ?
9. **Fiches E00.x et J31.1** : toujours vides ou maigres après ce
   chantier — complément ciblé ?

## Après la passe de RF

Verdicts versés (registre, déclarations) → `build accents` si le YAML
change → `cards build`, `cards build --profil controle`, `cards
build-categories` → note « nouveautés » pour GenProfile, GenReports,
codeur (format_version inchangée, contenu majeur) → archive de
livraison → push sur accord.

## Clôture — verdicts RF du 2026-12-04

Message archivé : `2026-12-04_verdicts_rf_stop_synonymes_verifies.md`.

| Verdict | Versement |
|---|---|
| Échantillon de 100 lignes validé | rien à corriger |
| 85 déclarations d'accents validées ; ambigus et inconnus restent désaccentués | `restitution_accents.yaml` : `statut: validé`, relecteur RF, 2026-12-04 (lexique inchangé, pas de `build accents`) |
| « croup » écarté partout, y compris `aac` sur J05.0 | entrée au `registre_formulations.yaml` avec son motif ; `test_croup_ecarte_partout` vert |
| Plafond 10 / 20 **au total de la fiche** | `cards._compose_vagues` : la vague 1 ne fournit elle aussi que ce qui manque (elle pouvait monter à 20 sur une feuille) ; drapeau `ChapterPolicy.plafond_total_fiche` (vrai dès que des vagues sont déclarées) ; test `test_le_plafond_borne_la_fiche_entiere_des_la_vague_1` ; CLAUDE.md et YAML documentés |
| Statu quo R1 aux chapitres XIX-XXI | backlog `assouplissement_r1_famille_verifiee_xix_xxi.md` ; échantillon de 30 lignes `relecture_r1_xix_xxi_syn2026_v1_graine4242.csv` (script `export_relecture_r1_xix_xxi.py`) |
| Vague 2 large confirmée | rien à changer |
| Provenance | `sources_brutes.yaml` : définitions des cinq sous-sources, millésime 10/2026, champs incertains « non documenté » |
| Lexiques R3 : on laisse | backlog `rebuild_lexiques_r3.md` |
| Vacuité de E00.0 / E00.2 acceptée | ligne à la note d'analyse (§ 4) |

**Chiffres révisés par le plafond total** (note d'analyse § 4) :
39 476 → **43 970** formulations (et non 47 440), vague 1 **56,8 %**
(et non 59,9 %), plus aucune fiche feuille au-dessus de 10 ; 1 378
fiches remplies, 0 vidée — inchangé. Choix d'implémentation à
connaître : quand la vague 1 dépasse le plafond, le tirage se fait sur
l'ensemble de la vague (VERIFIE et LLM de même rang), après le plafond
par famille.

**Registre** : les verdicts de RF étaient portés par la colonne
`proposition` du fichier annoté (les « à trancher » réécrits en
garder / ecarter), la colonne `verdict` restant vide — d'où un premier
arrêt à tort « fichier vide », levé par RF. Versés : 10 écartées (croup
compris), 10 gardées ; détail à la note d'analyse § 5.

## Versement final

- Bibliothèques rebâties sous contrat (`index.csv` canonique,
  `format_version` 1 inchangée) : génération 15 282 fiches, contrôle,
  catégories 2 097 fiches — 0 erreur.
- Constaté sur les fiches rebâties : **43 968 formulations** sur les
  fiches de codes, **7 393** sans formulation (8 770 avant), aucune
  au-dessus de 10 ; catégories : 23 702 formulations, aucune fiche
  au-dessus de 20 (931 au plafond).
- Note consommateurs : `docs/livraison/nouveautes_fiches_2026-12-04.md`.
- Archive de livraison : `outputs/livraisons/` (non committée), nommée
  sur le commit de fin.
- Push : sur accord de RF.
