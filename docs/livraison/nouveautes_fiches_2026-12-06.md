# Nouveautés de la livraison — 2026-12-06

> À l'attention des consommateurs : **GenProfile**, **GenReports** et
> **codeur**. Cumulatif depuis la livraison du 2026-10-18.
> `format_version` **1 — inchangée** : le noyau garanti d'`index.csv`
> (`code`, `fichier`, `statut_mco`, `format_version`) n'a pas bougé.
> **Une action peut être nécessaire de votre côté** : la balise
> d'enveloppe des fiches gagne deux attributs (voir « Ce que vous devez
> vérifier »).

Trois changements : les Formulations sont recomposées autour de
synonymes vérifiés, chaque fiche porte la version de sa génération, et
l'héritage des inclusions et des exclusions est corrigé.

## 1. Les Formulations se composent par vagues de priorité

Une nouvelle source entre dans les fiches : un fichier de **synonymes
vérifiés** (51 111 lignes sur 6 536 codes), en quatre sous-sources —
site d'aide au codage, thésaurus AP-HP, CépiDC, et synonymes générés
par Mistral avec un prompt spécifique. Elle devient la source
**prioritaire** de la section « Formulations cliniques alternatives » ;
ce que la section portait jusqu'ici (Index de la CIM-10 normalisé,
thésaurus métiers AP-HP, dictionnaire CepiDc 2015) passe en
**complément**.

- **Vague 1** — les synonymes vérifiés.
- **Vague 2** — les sources historiques, mêmes filtres qu'avant ; elle
  n'est appelée que si la vague 1 laisse la fiche sous son plafond, et
  ne fait que compléter.
- **Le plafond est celui de la fiche entière** : 10 formulations sur
  une fiche de code, 20 sur une fiche de catégorie. Avant, il
  s'appliquait à chaque famille de sources, et une fiche pouvait
  empiler plus de 20 formulations.
- Un même terme présent dans les deux vagues n'apparaît qu'une fois
  (comparaison insensible aux accents, à la casse et à la ponctuation).
- Les synonymes livrés sans accents (aide au codage, thésaurus) sont
  rendus **accentués** ; un mot dont l'accentuation n'est pas certaine
  reste sans accent plutôt que de recevoir un accent faux.
- Les filtres existants s'appliquent à la nouvelle source : registre
  des formulations archaïques, exclusion des synonymes générés au
  chapitre XVIII (symptômes), exclusion de toute source externe aux
  chapitres XIX, XX et XXI — **ces trois chapitres ne changent pas**.

En chiffres, sur les 15 282 fiches de code : 7 889 portent une section
Formulations, 43 968 formulations au total, et 5 426 fiches (68,8 %)
reçoivent au moins un synonyme vérifié. Le détail par chapitre, par
source et par vague est dans le rapport qualité joint.

## 2. Chaque fiche porte la version de sa génération

```
avant : <fiche_code code="I64">
après : <fiche_code code="I64" version="0715ee4" kit="atih-2025">
```

- `version` est un **hash court** de 7 caractères : le commit du dépôt
  `recode-icd` dont le code et les données ont produit la fiche. `kit`
  est le millésime du kit ATIH. Même chose sur `<fiche_category>` et
  `<fiche_node>`.
- La forme longue et datée (`2026-12-06.0715ee4`) se lit dans
  `index.csv` — nouvelle colonne **`version`**, ajoutée en dernière
  position —, dans `LIVRAISON.md` et dans le nouveau journal
  `GENERATIONS.md`.
- La date n'est volontairement **pas** dans la fiche : vos prompts
  génèrent des séjours datés.

Le hash de CETTE livraison est celui qu'indique `LIVRAISON.md`.

Deux fichiers nouveaux accompagnent le tampon :

- **`GENERATIONS.md`** — le journal des générations livrées : pour
  chaque livraison, ce qu'elle apporte, ses sources, ses chiffres.
- **`controle_fiches_<version>.md`** — le rapport qualité de la
  version. Chaque génération est désormais contrôlée après build, sur
  les fiches elles-mêmes : provenance de chaque formulation (aucune
  d'origine inconnue), conformité des consignes, du statut MCO, de
  l'héritage des inclusions et des exclusions, et de l'index. Une
  livraison ne part plus sans ce rapport au vert.

## 3. Corrections d'héritage

Ce premier contrôle des fiches rendues a relevé trois défauts, tous
corrigés dans cette livraison.

### Une amorce par ancêtre

Quand une fiche héritait de deux ancêtres de même niveau (une catégorie
et sa sous-catégorie, deux blocs imbriqués), leurs notes étaient
regroupées sous le nom du premier. Exemple, `E83.50` :

```
avant : Affections relevant d'autres codes (hérité de la catégorie E83) :
        … maladies de la glande parathyroïde (E20-E21)
        chondrocalcinose (M11.1-M11.2)          ← porté par E83.5, pas par E83

après : Affections relevant d'autres codes (hérité de la catégorie E83) :
        … maladies de la glande parathyroïde (E20-E21)

        Affections relevant d'autres codes (hérité de la catégorie E83.5) :
        chondrocalcinose (M11.1-M11.2)
```

Aucune note n'est ajoutée ni retirée : seule l'attribution à l'ancêtre
est corrigée. Sont concernées la section « À ne pas décrire » (1 278
fiches de code), la section « Périmètre clinique » (669 fiches de code)
et les deux sections de 219 fiches de catégorie.

### Inclusions de la CIM-10 qui manquaient au Périmètre clinique

Sur 438 fiches de code, des inclusions de la classification (édition
ANS) attachées au code lui-même n'étaient pas rendues. Le cas massif
est celui des troubles liés aux substances psychoactives : 363 fiches
de F10 à F19, dont 350 avaient perdu toutes les inclusions de leur
quatrième caractère. `F10.00` retrouve ainsi :

```
Au niveau du code :
- États de transe et de possession au cours d'une intoxication par une substance psychoactive
Intoxication pathologique
Ivresse :
 - SAI
 - (alcoolique) aigüe
« Mauvais voyages » (drogues)
```

Les 75 autres fiches sont réparties sur 18 chapitres, surtout des codes
récents (`C92.0`, `D68.5`, `Z51.30`…). Un bloc d'inclusion n'est ajouté
que s'il apporte au moins une ligne que la fiche ne disait pas déjà ;
il est alors rendu entier.

### Fiches de catégorie T08, T10 et T12

Ces trois fiches étaient vides de codes enfants et d'exclusions
héritées : leurs codes (`T08+0`, `T08+1`…) n'étaient pas reconnus comme
leurs descendants. Elles sont complètes.

## Ce que vous devez vérifier

- **Lecture de l'enveloppe.** Si votre code reconnaît une fiche par la
  chaîne exacte `<fiche_code code="I64">` (égalité, `startswith`,
  expression régulière ancrée sur `">`), il est rompu par cette
  livraison. Règle désormais inscrite au contrat et au guide d'usage :
  **l'enveloppe peut gagner des attributs — lisez-la par attribut,
  jamais par chaîne exacte.**

  ```python
  import re
  attributs = dict(re.findall(r'([\w-]+)="([^"]*)"', fiche.split("\n", 1)[0]))
  code, version = attributs["code"], attributs.get("version")
  ```

- **Sonde de fuite (GenReports, bancs de génération).** Après une
  campagne, recherchez le hash de version dans les CRH générés :

  ```python
  fuites = [crh for crh in crh_generes if version in crh]   # attendu : []
  ```

  Attendu : zéro. Le risque théorique qu'un modèle recopie le tampon
  devient un risque mesuré. Précédent rassurant : la balise
  `<fiche_code>` et son attribut `code` existent depuis l'origine, sans
  fuite signalée sur 100 000 CRH.

- **Tout ce qui est mis en cache par contenu de fiche est à
  régénérer** : toutes les fiches changent d'au moins une ligne
  (l'enveloppe).

- **Ne mélangez pas des fiches de deux paquets** : deux hash différents
  sont deux générations différentes.
