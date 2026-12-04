# Nouveautés de la livraison — 2026-12-04

> À l'attention des consommateurs : **GenProfile**, **GenReports** et
> **codeur**. Cumulatif depuis la livraison du 2026-10-18.
> `format_version` **1 — inchangée** : le noyau garanti d'`index.csv`
> (`code`, `fichier`, `statut_mco`, `format_version`) n'a pas bougé,
> aucune colonne n'est ajoutée ni retirée, aucun fichier ne change de
> nom. **Le format ne change pas ; le contenu des sections
> « Formulations cliniques alternatives » change en profondeur.**

## Ce qui change : les Formulations se composent par vagues de priorité

Une nouvelle source entre dans les fiches : un fichier de **synonymes
vérifiés** (51 111 lignes sur 6 536 codes), en quatre sous-sources —
site d'aide au codage, thésaurus AP-HP, CépiDC, et synonymes générés
par Mistral avec un prompt spécifique. Elle devient la source
**prioritaire** de la section ; ce que la section portait jusqu'ici
(Index de la CIM-10 normalisé, thésaurus métiers AP-HP, dictionnaire
CepiDc 2015) passe en **complément**.

- **Vague 1** — les synonymes vérifiés.
- **Vague 2** — les sources historiques, mêmes filtres qu'avant ; elle
  n'est appelée que si la vague 1 laisse la fiche sous son plafond, et
  ne fait que compléter.
- **Le plafond est désormais celui de la fiche entière** : 10
  formulations sur une fiche de code, 20 sur une fiche de catégorie.
  Avant, il s'appliquait à chaque famille de sources, et une fiche
  pouvait empiler plus de 20 formulations.
- Un même terme présent dans les deux vagues n'apparaît qu'une fois
  (comparaison insensible aux accents, à la casse et à la ponctuation).
- Les synonymes livrés sans accents (aide au codage, thésaurus) sont
  rendus **accentués** dans les fiches ; un mot dont l'accentuation
  n'est pas certaine reste sans accent plutôt que de recevoir un accent
  faux.
- Les filtres de qualité existants s'appliquent à la nouvelle source
  comme aux autres : le registre des formulations archaïques
  (10 écarts nouveaux, validés ligne à ligne), l'exclusion des
  synonymes générés au chapitre XVIII (symptômes), et l'exclusion de
  toute source externe aux chapitres XIX, XX et XXI — **ces trois
  chapitres ne changent pas**.

## Les chiffres (15 282 fiches de codes, profil génération)

| | Avant | Après |
|---|---:|---:|
| Formulations rendues | 39 476 | **43 968** |
| Fiches sans aucune formulation | 8 770 | **7 393** |
| Fiches portant plus de 10 formulations | 1 334 | **0** |
| Part des formulations venant de la vague 1 | — | **≈ 57 %** |

1 377 fiches jusque-là vides reçoivent des formulations. Les fiches
les plus longues raccourcissent : sur une fiche riche, la liste est
plus courte **et** différente — la plupart de ses termes viennent
maintenant de la source prioritaire.

## Un exemple : I64

| | Formulations |
|---|---|
| Avant | accident vasculaire cérébral SAI |
| Après | accident vasculaire cérébral · accident vasculaire cérébral SAI |

« accident vasculaire cérébral » vient du thésaurus (livré sans
accents, restitués) ; aucune des formulations archaïques écartées en
septembre (« apoplexie… ») ne revient par la nouvelle source. Autre
exemple, H65.9 : section vide avant, « otite séreuse » et « otite
séromuqueuse » après.

## Ce que cela implique pour vous

- **Rien à adapter au chargement** : mêmes fichiers, mêmes colonnes,
  même structure de fiche, même `format_version`.
- **Tout ce qui dépend du texte des Formulations est à régénérer** :
  prompts mis en cache, corpus générés, jeux d'évaluation qui
  comparent à une liste de synonymes attendue.
- **`formulations.csv`** (le vivier de recherche, sans plafond) suit la
  même composition : les synonymes vérifiés y figurent, et quand un
  terme existe dans les deux vagues, c'est la source prioritaire qui
  est indiquée.
- Certaines fiches restent sans formulation, et c'est voulu : quand
  aucun synonyme vivant n'existe (pathologies quasi disparues, E00.0),
  une section vide vaut mieux qu'un terme forcé.
