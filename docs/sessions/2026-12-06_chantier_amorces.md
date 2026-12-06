# Chantier court « amorces ailleurs » — 2026-12-06

Brief RF : `2026-12-06_prompt_chantier_amorces.md`. Suite du chantier
contrôle des fiches (`2026-12-06_chantier_controle_fiches.md`).
Commits locaux sur `main`, **non poussés** : `c7e1ef8` (correctif,
contrôle, tests), `3a6457a` (build, rapports), puis ce récap.

Version courante : **`2026-12-06.c7e1ef8`**, kit `atih-2025`. Rapport
`reports/controle_fiches_2026-12-06.c7e1ef8.md` — **ROUGE**, sur un
constat qui n'est pas un défaut d'amorce (cf. « À décider »).

## Le delta contre b04f3c1

| Contrôle | b04f3c1 | c7e1ef8 |
|---|---|---|
| Périmètre — inclusion sous un ancêtre qui ne la porte pas | 3 072 | **0** |
| Exclusions (catégories) — sous un ancêtre qui ne la porte pas | 357 | **0** |
| Exclusions (catégories) — manquante | 39 | **0** |
| Périmètre — inclusion d'ancêtre manquante | 3 780 | 3 780 |

Détail des 3 072 : 1 197 en `generation`, 1 344 en `controle`, 531 en
`categories`. Fiches touchées avant correctif : 669 / 718 / 219.

**Deux précisions de lecture.**

1. Le « 4 667 → 0 (exclusions) » attendu au brief ne figure pas dans ce
   delta : il est dans le précédent (`25df55d` → `b04f3c1`), puisque les
   exclusions des feuilles étaient déjà corrigées en `b04f3c1`. Ce
   delta-ci porte les seuls « N → 0 ».
2. Le rapport `…b04f3c1` a été **re-produit** par l'outil étendu sur
   les fiches `b04f3c1` encore sur disque, avec un avertissement en
   tête. Sans cela le delta aurait comparé un contrôle à son absence.
   Le rapport initial de cette version, vert, reste dans l'historique
   git (`fb44a5d`).

Volet A inchangé : 43 968 formulations en `generation`, 0 d'origine
inconnue. Le correctif ne touche que des amorces.

## Ce qui a été corrigé

- **`cards._par_ancetre`** : découpe les lignes héritées d'un niveau
  par `inherited_from_code`, du plus large au plus proche. Il sert les
  quatre rendus — exclusions et périmètre, feuilles et catégories.
  Témoins : `E11.00` (E11 puis E11.0), catégorie `E83` (E83 puis E83.5).
- **Fiches catégories T08, T10, T12 vides** — trouvé par le contrôle
  étendu (les 39 exclusions manquantes). Leurs feuilles sont des
  extensions collées (`T08+0`), que le préfixe `T08.` ne reconnaissait
  pas. `_category_leaf_codes` et `_category_direct_children` acceptent
  les deux préfixes ; F03 et M45 y gagnent leurs enfants « + ».

## Le contrôle étendu

- `controle_perimetre` (feuilles) : chaque inclusion propre à un
  ancêtre est rendue ; chaque inclusion rendue sous une amorce
  appartient au nœud affiché. Toutes sources.
- `controle_heritage_categories` : périmètre et exclusions des fiches
  catégories. Nœuds légitimes : ancêtres, la catégorie, ses nœuds
  internes ayant des feuilles au CSV. Exclusions : ANS primaire par
  niveau, repli OFS. Le niveau « codes » agrégé n'affiche pas de
  provenance d'héritage, il est hors contrôle.
- Attendu tiré des notes propres de `merged_codes`, jamais des lignes
  propagées. Les fiches de bloc et de chapitre ne sont pas contrôlées
  sur ce point (elles ne portent que des notes).

Tests : **1 015 verts** (1 006 avant). Neuf témoins nouveaux : trois
écarts injectés sur le Périmètre d'une feuille (mauvais ancêtre,
manquante, nœud étranger), trois sur une fiche catégorie (saine,
amorce fusionnée dans les deux sections, note de nœud interne
manquante), trois de rendu (E11.00, catégorie E83, T08). ruff et mypy
propres. `cards tout` : 11 min 10 s.

## À décider par RF

1. **Les 350 fiches F10–F19** (35 par catégorie ; 1 890 lignes en
   `generation`, autant en `controle`). Sur `F10.00`, les inclusions
   de `F10.0` — « Intoxication pathologique », « Ivresse », « Mauvais
   voyages »… — n'apparaissent nulle part. Trace : le ClaML déploie la
   rubrique du 4ᵉ caractère sur chaque code concret, la même inclusion
   existe donc en ANS sur `F10.0` et sur `F10.00` ; la dédup de
   l'export garde la ligne de niveau code ; le Périmètre ne rend au
   niveau code que les inclusions OFS. Deux issues :
   - **corriger le rendu** : rendre les inclusions ANS de niveau code
     quand OFS n'en a pas — à mesurer d'abord sur toute la
     bibliothèque, l'effet dépasse sans doute F10–F19 ;
   - **arbitrer la classe** au registre (`n_attendu` 3 780), si
     l'absence est acceptée.
   Tant que ce n'est pas tranché, le rapport est rouge et
   `preparer_livraison.py` refuse.
2. Push de `c7e1ef8`, `3a6457a` et du commit de doc.
3. La description de la livraison (`--description`).

## Diffs significatifs

- `src/recode_icd/cards.py` — `_par_ancetre`, `_profondeur_des_noeuds` ;
  `_perimeter_heritage_block`, `_agg_heritage_block`,
  `_section_exclusions`, `_category_section_exclusions` par ancêtre ;
  préfixe « + » des feuilles et enfants de catégorie.
- `src/recode_icd/controle_fiches/completude.py` — `blocs_perimetre`,
  `_notes_propres`, `_compare_blocs`, `controle_perimetre`,
  `controle_heritage_categories`.
- `src/recode_icd/controle_fiches/__init__.py` — branchement.
- `tests/unit/test_controle_fiches.py`, `test_cards.py`,
  `test_categories.py` — les neuf témoins.
- `CLAUDE.md` — volet B étendu, pitfalls 6 à 8 de la section contrôle.
- Index des trois bibliothèques (colonne `version`, `nb_chars`,
  `has_*` des fiches T08/T10/T12), rapports `…b04f3c1` (re-produit) et
  `…c7e1ef8`.
