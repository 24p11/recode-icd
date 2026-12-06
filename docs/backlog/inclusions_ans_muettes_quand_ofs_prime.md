# Backlog — inclusions ANS muettes quand OFS prime au niveau du code

> Ouvert le 2026-12-06 (chantier amorces, verdict RF : « à qualifier
> hors de ce chantier »). Mesure :
> `scripts/explore/mesure_inclusions_ans_niveau_code.py`.

## Le constat

Le bloc « Au niveau du code » du Périmètre clinique rend OFS d'abord
(synonymes et inclusions). Le repli ANS — synonymes, puis inclusions
par bloc entier (CLAUDE.md, section contrôle des fiches, pitfall 9) —
ne s'exerce que si OFS n'apporte **rien** à ce niveau.

Sur **1 503 fiches** (bibliothèque `controle`), OFS apporte au moins
une ligne et le code porte en ANS une inclusion de niveau code dont au
moins une ligne n'a pas d'équivalent tolérant parmi les lignes OFS.
Cette inclusion n'est rendue nulle part.

## Ce qui n'est pas qualifié

Le chiffre est un majorant, pas un défaut établi. Hypothèse
principale : le même effet bloc/atomes que celui traité le 2026-12-06 —
OFS atomise (« Ivresse SAI », « Ivresse alcoolique aigüe ») là où l'ANS
livre un bloc à puces (« Ivresse : / - SAI / - (alcoolique) aigüe ») :
les lignes diffèrent à la clé tolérante alors que le contenu est le
même (pitfall n° 8 du domaine, atomicité OFS vs blocs ANS). Il peut
aussi rester des inclusions ANS réellement absentes d'OFS (ajouts
postérieurs à 2006 sur des codes antérieurs).

## À faire le jour où on l'ouvre

1. Qualifier sur échantillon : part de l'effet bloc/atomes, part de
   contenu réellement nouveau, par chapitre.
2. Décider de la règle de rendu (extension du repli par bloc entier au
   cas « OFS présent » ? avec quelle absorption ?) — verdict RF.
3. **Combler l'angle mort du contrôle** : `controle_perimetre_niveau_code`
   saute les fiches où OFS prime. Tant que la règle n'est pas décidée,
   le contrôle ne peut rien y attendre ; il devra la réécrire le même
   jour.
