# Nouveautés de la livraison — 2026-12-06

> À l'attention des consommateurs : **GenProfile**, **GenReports** et
> **codeur**. Cumulatif depuis la livraison du 2026-12-04.
> `format_version` **1 — inchangée** : le noyau garanti d'`index.csv`
> (`code`, `fichier`, `statut_mco`, `format_version`) n'a pas bougé.
> **Une action peut être nécessaire de votre côté** : la balise
> d'enveloppe des fiches gagne deux attributs (voir « Ce que vous devez
> vérifier »).

## Ce qui change

### 1. Chaque fiche porte la version de sa génération

```
avant : <fiche_code code="I64">
après : <fiche_code code="I64" version="b04f3c1" kit="atih-2025">
```

- `version` est un **hash court** de 7 caractères : le commit du dépôt
  `recode-icd` dont le code et les données ont produit la fiche. `kit`
  est le millésime du kit ATIH. Même chose sur `<fiche_category>` et
  `<fiche_node>`.
- La forme longue et datée (`2026-12-06.b04f3c1`) se lit dans
  `index.csv` — nouvelle colonne **`version`**, ajoutée en dernière
  position —, dans `LIVRAISON.md` et dans le nouveau journal
  `GENERATIONS.md`.
- La date n'est volontairement **pas** dans la fiche : vos prompts
  génèrent des séjours datés.

Le hash de CETTE livraison est celui qu'indique `LIVRAISON.md` ; le
`b04f3c1` ci-dessus est un exemple.

### 2. « À ne pas décrire » : une amorce par ancêtre

Sur 1 278 fiches, les exclusions héritées de deux ancêtres de même
niveau étaient regroupées sous le nom du premier. Exemple, `E83.50` :

```
avant : Affections relevant d'autres codes (hérité de la catégorie E83) :
        … maladies de la glande parathyroïde (E20-E21)
        chondrocalcinose (M11.1-M11.2)          ← porté par E83.5, pas par E83

après : Affections relevant d'autres codes (hérité de la catégorie E83) :
        … maladies de la glande parathyroïde (E20-E21)

        Affections relevant d'autres codes (hérité de la catégorie E83.5) :
        chondrocalcinose (M11.1-M11.2)
```

Aucune exclusion n'est ajoutée ni retirée : seule l'attribution à
l'ancêtre est corrigée. Même correction pour les blocs imbriqués
(chapitre XX notamment).

### 3. Deux fichiers nouveaux dans le paquet

- **`GENERATIONS.md`** — le journal des générations livrées : pour
  chaque livraison, ce qu'elle apporte, ses sources, ses chiffres.
- **`controle_fiches_<version>.md`** — le rapport qualité de la
  version. Chaque génération est désormais contrôlée après build, sur
  les fiches elles-mêmes : provenance de chaque formulation (aucune
  d'origine inconnue), conformité des consignes, du statut MCO, des
  exclusions héritées et de l'index. Une livraison ne part plus sans
  ce rapport au vert.

Le contenu des sections « Formulations cliniques alternatives » **ne
change pas** par rapport au 2026-12-04.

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
