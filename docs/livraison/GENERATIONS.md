# Journal des générations livrées

Une entrée par **livraison** de la bibliothèque de fiches CIM-10 (pas
par build local : les rebuilds intermédiaires sont tracés par leurs
rapports qualité, `reports/controle_fiches_<version>.md`). La plus
récente en premier.

**Lire une version.** `2026-12-04.88e944a` = date du commit, point,
hash court. Les fiches ne portent que le hash, en attribut de leur
enveloppe (`<fiche_code code="I64" version="88e944a" kit="atih-2025">`) ;
la forme longue vit dans `index.csv` (colonne `version`), `LIVRAISON.md`
et ici. Retrouver le commit : `git show <hash>` ; retrouver l'archive :
`recode-icd_fiches_generation_<hash>_<kit>.tar.gz`. Détail dans
`guide_usage_fiches.md`, section « Version des fiches ».

**Ce que le hash désigne.** Depuis le 2026-12-06, la version est le
dernier commit qui a touché les *intrants* du build (code, référentiels,
données, contrat) — pas le commit qui emballe les index. Les quatre
entrées antérieures, amorcées rétroactivement, portent le hash du commit
de leur livraison (ancienne convention) ; leurs fiches ne portent pas de
tampon.

Chaque entrée est ajoutée par `scripts/preparer_livraison.py` au moment
de la livraison ; seule la description en gras est écrite par un humain
(`--description`), le reste est dérivé. Une entrée ne se réécrit jamais.

<!-- ENTREES — la plus récente en premier ; le script insère sous cette ligne -->

## 2026-12-08.7984ba9 — livrée le 2026-12-08

**Bibliothèque des catégories embarquée dans l'archive (consultation et contexte de la classification, jamais des codes à tirer) ; contenu des fiches inchangé depuis 0715ee4**

- Version : `2026-12-08.7984ba9` · kit `atih-2025` · archive `recode-icd_fiches_generation_7984ba9_atih-2025.tar.gz`
- Sources : `synonymes_cim10_102026.csv` (SHA `53c10d92779d`) — inchangée
- Chiffres : 15282 fiches · 43968 formulations · 5426 fiches servies par les synonymes vérifiés
- Rapport qualité : [reports/controle_fiches_2026-12-08.7984ba9.md](../../reports/controle_fiches_2026-12-08.7984ba9.md) — vert
- Note de nouveautés : aucune

<!-- sources: {"synonymes_cim10_102026.csv": "53c10d92779d"} -->

## 2026-12-06.0715ee4 — livrée le 2026-12-06

**Formulations recomposées par priorité aux synonymes vérifiés sur données hospitalières ; versionnage des fiches (tampon par génération) ; corrections d'héritage (attribution des ancêtres, inclusions ANS de niveau code)**

- Version : `2026-12-06.0715ee4` · kit `atih-2025` · archive `recode-icd_fiches_generation_0715ee4_atih-2025.tar.gz`
- Sources : `synonymes_cim10_102026.csv` (SHA `53c10d92779d`) — inchangée
- Chiffres : 15282 fiches · 43968 formulations · 5426 fiches servies par les synonymes vérifiés
- Rapport qualité : [reports/controle_fiches_2026-12-06.0715ee4.md](../../reports/controle_fiches_2026-12-06.0715ee4.md) — vert
- Note de nouveautés : [nouveautes_fiches_2026-12-06.md](nouveautes_fiches_2026-12-06.md)

<!-- sources: {"synonymes_cim10_102026.csv": "53c10d92779d"} -->

## 2026-12-04.88e944a — livrée le 2026-12-04

**Intégration des synonymes vérifiés : les Formulations se composent par vagues de priorité, registre des formulations écartées étendu.**

- Version : `2026-12-04.88e944a` · kit `atih-2025` · archive `recode-icd_fiches_generation_88e944a_atih-2025.tar.gz`
- Sources : `synonymes_cim10_102026.csv` (SHA `53c10d92779d`) — **nouvelle**
- Chiffres : 15282 fiches · 43968 formulations · 5426 fiches servies par les synonymes vérifiés (mesurés a posteriori par `controle-fiches`, le 2026-12-06)
- Rapport qualité : aucun (livraison antérieure au contrôle des fiches)
- Note de nouveautés : [nouveautes_fiches_2026-12-04.md](nouveautes_fiches_2026-12-04.md)

<!-- sources: {"synonymes_cim10_102026.csv": "53c10d92779d"} -->

## 2026-10-18.65701d6 — livrée le 2026-10-18

**Chantier codeur : quatre fichiers nouveaux dans le paquet (codes.csv, formulations.csv, descendants_codables.csv, préambule des extensions), colonnes has_* des notes à l'index.**

- Version : `2026-10-18.65701d6` · kit `atih-2025` · archive `recode-icd_fiches_generation_65701d6_atih-2025.tar.gz`
- Sources : non enregistrées (entrée rétroactive)
- Chiffres : 15282 fiches
- Rapport qualité : aucun (livraison antérieure au contrôle des fiches)
- Note de nouveautés : [nouveautes_fiches_2026-10-18.md](nouveautes_fiches_2026-10-18.md)

## 2026-09-13.33d89c0 — livrée le 2026-09-14

**Notes de la CIM-10 dans les fiches (définitions, descriptions cliniques OMS, notes), fiches de bloc et de chapitre, premier build sous contrat d'index.**

- Version : `2026-09-13.33d89c0` · kit `atih-2025` · archive `recode-icd_fiches_generation_33d89c0_atih-2025.tar.gz`
- Sources : non enregistrées (entrée rétroactive)
- Chiffres : 15282 fiches
- Rapport qualité : aucun (livraison antérieure au contrôle des fiches)
- Note de nouveautés : [nouveautes_fiches_2026-09-14.md](nouveautes_fiches_2026-09-14.md)

## 2026-09-12.5c73a22 — livrée le 2026-09-12

**Première livraison aux data scientists : bibliothèque du profil generation (codables MCO), registre des formulations archaïques appliqué, archive construite depuis l'index.**

- Version : `2026-09-12.5c73a22` · kit `atih-2025` · archive `recode-icd_fiches_generation_5c73a22_atih-2025.tar.gz`
- Sources : non enregistrées (entrée rétroactive)
- Chiffres : 15282 fiches
- Rapport qualité : aucun (livraison antérieure au contrôle des fiches)
- Note de nouveautés : aucune
