# Évolution de la livraison : `cards_library_categories` dans l'archive — 2026-12-08

Brief RF : `2026-12-08_prompt_livraison_categories.md`. Trois commits
locaux sur `main`, **non poussés** (push sur accord RF) : `7984ba9`
(script, contrat, guide, tests), `8840fa9` (build, rapport vert),
`9dc2a4d` (CLAUDE.md), puis ce récap. L'entrée du journal est écrite
mais **non committée** (cf. « À décider »).

## Ce qui change

- **L'archive embarque deux bibliothèques** : `cards_library/` (15 282
  fiches) et `cards_library_categories/` (2 097 fiches : 2 054
  `<fiche_category>` et 43 `<fiche_node>` de bloc ou de chapitre),
  chacune avec `index.csv`, `_index.csv` et `CONTRAT.md`.
- **Garde-fou d'usage** écrit à trois endroits — CONTRAT.md (section
  « Périmètre de l'archive : deux bibliothèques, deux rôles »), guide
  d'usage (section dédiée + « à ne pas faire » n° 2), LIVRAISON.md
  (section « Deux bibliothèques, deux rôles ») : les fiches de
  catégories ne sont pas des codes émissibles. Signe matériel : l'index
  des catégories ne porte pas `classe_generation`.
- **Version** : `2026-12-08.7984ba9` (CONTRAT.md est un intrant).
  Rebuild complet, rapport **vert**, delta contre `2026-12-06.0715ee4` :
  « aucun chiffre n'a bougé ». Diff d'index mécanique (colonne
  `version` seule).

## Archive

`outputs/livraisons/recode-icd_fiches_generation_7984ba9_atih-2025.tar.gz`
— **4 913 314 octets (4,7 Mo)**, contre 4 069 789 (3,9 Mo) pour
`0715ee4` : **+20,7 %**. SHA256 `92d67204ec833654…`.

Vérifié dans l'archive : pour chaque bibliothèque, l'index énumère
exactement les fiches embarquées, porte le noyau garanti et la version
`2026-12-08.7984ba9` ; toutes les fiches sont tamponnées `7984ba9` ;
le rapport `controle_fiches_2026-12-08.7984ba9.md` est embarqué et
couvre `generation` et `categories`.

## Diffs significatifs

- `src/recode_icd/livraison.py` — `embarque_bibliotheque` (une
  bibliothèque → l'archive, depuis son index ; refus si index absent,
  périmé, ou fiche manquante), `BIBLIOTHEQUES_LIVREES`,
  `GARDE_FOU_CATEGORIES` (une seule rédaction).
- `scripts/preparer_livraison.py` — les deux bibliothèques vérifiées
  (index présent, version courante) AVANT l'écriture au journal, puis
  embarquées ; LIVRAISON.md retitrée, ligne et section des catégories.
- `docs/livraison/CONTRAT.md`, `guide_usage_fiches.md` — périmètre et
  garde-fou.
- `tests/unit/test_livraison_verrou.py` — 8 tests : archive à deux
  bibliothèques avec index conforme (résidu hors index non embarqué),
  trois refus, garde-fou présent aux trois endroits, rapport couvrant
  les deux bibliothèques. **1 030 tests verts**, ruff et mypy propres.
- `CLAUDE.md` — puce au « Contrat d'index ».

## Limite du test

L'assemblage complet (`main` du script) n'est pas sous test : les tests
exercent `embarque_bibliotheque` sur bibliothèques synthétiques, et
l'archive réelle a été vérifiée à la main ci-dessus.

## À décider par RF

1. **La description de l'entrée du journal est de ma main**, le brief
   n'en donnait pas : « Bibliothèque des catégories embarquée dans
   l'archive (consultation et contexte de la classification, jamais des
   codes à tirer) ; contenu des fiches inchangé depuis 0715ee4 ».
   L'entrée est dans `GENERATIONS.md`, non committée ; l'archive
   l'embarque. Une autre rédaction = restaurer le journal et relancer
   le script (≈ 1 min).
2. Push des huit commits locaux (cinq du 06/12, trois d'aujourd'hui),
   plus celui du journal une fois la description validée.
3. Toujours ouverts depuis le 06/12 : la note de nouveautés n'est pas
   embarquée dans l'archive, et le lien du rapport dans le journal
   embarqué (`../../reports/…`) y est cassé. Cette livraison n'a pas de
   note de nouveautés propre (« aucune » au journal).
