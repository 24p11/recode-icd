# Contrôle des fiches — version 2026-12-06.b04f3c1

Kit **atih-2025** · commit des intrants `b04f3c1` (2026-12-06T12:45:08+01:00) · verdict : **ROUGE** (7248 écart(s) non arbitré(s)).

Produit par `recode-icd controle-fiches` : les fiches RENDUES, lues par l'index, confrontées aux données. Détail ligne à ligne : `controle_fiches_formulations.csv`, `controle_fiches_ecarts.csv`, `controle_fiches_sans_rendu.csv`.

## Invariants

| Invariant | État |
|---|---|
| zero formulation d origine inconnue | tenu |
| zero formulation d origine non admise | tenu |
| zero fiche sans rendu inexpliquee | tenu |
| zero ecart non arbitre | **VIOLÉ** |
| arbre propre | tenu |

## Avertissements

- rapport RE-PRODUIT le 2026-12-06 par l'outil étendu (contrôles du Périmètre clinique et des fiches catégories ajoutés après coup) : le rapport initial de cette version, vert, ne couvrait que les exclusions des fiches feuilles

## Chiffres des bibliothèques

| Bibliothèque | Fiches | Avec Formulations | Formulations | ≥ 1 vérifiée (vague 1) | ≥ 1 relevée | Sans vérifiée rendue |
|---|---|---|---|---|---|---|
| generation | 15282 | 7889 | 43968 | 5426 (68,8 %) | 3361 (42,6 %) | 9856 |
| controle | 16994 | 7896 | 44007 | 5426 (68,7 %) | 3361 (42,6 %) | 11568 |
| categories | 2097 | 1514 | 23702 | 1213 (80,1 %) | 1037 (68,5 %) | 884 |

## Volet A — provenance des formulations rendues

### generation

Origine inconnue : **0** · origine non admise (R1 ou registre) : **0**.

| Famille | Formulations | Part |
|---|---|---|
| APHP | 2164 | 4,9 % |
| CEPIDC_2015 | 9472 | 21,5 % |
| INDEX | 7385 | 16,8 % |
| SYN2026:aac | 9435 | 21,5 % |
| SYN2026:cepidc | 510 | 1,2 % |
| SYN2026:mistral | 12838 | 29,2 % |
| SYN2026:thesam | 2164 | 4,9 % |

| Vague | Formulations | Part |
|---|---|---|
| 1-mistral | 12838 | 29,2 % |
| 1-relevés | 12109 | 27,5 % |
| 2-historique | 19021 | 43,3 % |

| Étage de rapprochement | Formulations | Part |
|---|---|---|
| 1-exacte | 29971 | 68,2 % |
| 2-index-normalisee | 6904 | 15,7 % |
| 3-accents | 7093 | 16,1 % |

| Chapitre | Fiches | Avec Formulations | Formulations | 1-relevés | 1-mistral | 2-historique | Fiches sans vérifiée rendue |
|---|---|---|---|---|---|---|---|
| I | 795 | 708 | 4120 | 793 | 1187 | 2140 | 352 |
| II | 784 | 710 | 5364 | 1998 | 981 | 2385 | 254 |
| III | 165 | 157 | 1112 | 415 | 332 | 365 | 29 |
| IV | 396 | 349 | 2341 | 581 | 838 | 922 | 124 |
| V | 1291 | 409 | 1873 | 331 | 691 | 851 | 972 |
| VI | 359 | 329 | 2258 | 847 | 803 | 608 | 63 |
| VII | 264 | 240 | 1439 | 228 | 424 | 787 | 96 |
| VIII | 113 | 88 | 415 | 96 | 162 | 157 | 50 |
| IX | 422 | 363 | 2810 | 1188 | 906 | 716 | 107 |
| X | 252 | 232 | 1814 | 623 | 587 | 604 | 62 |
| XI | 454 | 413 | 2961 | 1129 | 1006 | 826 | 116 |
| XII | 343 | 307 | 1751 | 359 | 540 | 852 | 150 |
| XIII | 3714 | 1300 | 4616 | 960 | 2067 | 1589 | 2750 |
| XIV | 451 | 388 | 2324 | 508 | 821 | 995 | 152 |
| XV | 469 | 283 | 1077 | 133 | 400 | 544 | 291 |
| XVI | 349 | 264 | 1474 | 388 | 249 | 837 | 191 |
| XVII | 620 | 573 | 3328 | 868 | 756 | 1704 | 208 |
| XVIII | 352 | 263 | 1667 | 656 | 0 | 1011 | 221 |
| XIX | 1485 | 279 | 740 | 0 | 0 | 740 | 1485 |
| XX | 1397 | 0 | 0 | 0 | 0 | 0 | 1397 |
| XXI | 748 | 211 | 382 | 0 | 0 | 382 | 748 |
| XXII | 59 | 23 | 102 | 8 | 88 | 6 | 38 |

### controle

Origine inconnue : **0** · origine non admise (R1 ou registre) : **0**.

| Famille | Formulations | Part |
|---|---|---|
| APHP | 2168 | 4,9 % |
| CEPIDC_2015 | 9505 | 21,6 % |
| INDEX | 7387 | 16,8 % |
| SYN2026:aac | 9435 | 21,4 % |
| SYN2026:cepidc | 510 | 1,2 % |
| SYN2026:mistral | 12838 | 29,2 % |
| SYN2026:thesam | 2164 | 4,9 % |

| Vague | Formulations | Part |
|---|---|---|
| 1-mistral | 12838 | 29,2 % |
| 1-relevés | 12109 | 27,5 % |
| 2-historique | 19060 | 43,3 % |

| Étage de rapprochement | Formulations | Part |
|---|---|---|
| 1-exacte | 30008 | 68,2 % |
| 2-index-normalisee | 6906 | 15,7 % |
| 3-accents | 7093 | 16,1 % |

| Chapitre | Fiches | Avec Formulations | Formulations | 1-relevés | 1-mistral | 2-historique | Fiches sans vérifiée rendue |
|---|---|---|---|---|---|---|---|
| I | 795 | 708 | 4120 | 793 | 1187 | 2140 | 352 |
| II | 786 | 712 | 5384 | 1998 | 981 | 2405 | 256 |
| III | 165 | 157 | 1112 | 415 | 332 | 365 | 29 |
| IV | 396 | 349 | 2341 | 581 | 838 | 922 | 124 |
| V | 1291 | 409 | 1873 | 331 | 691 | 851 | 972 |
| VI | 359 | 329 | 2258 | 847 | 803 | 608 | 63 |
| VII | 264 | 240 | 1439 | 228 | 424 | 787 | 96 |
| VIII | 113 | 88 | 415 | 96 | 162 | 157 | 50 |
| IX | 426 | 363 | 2810 | 1188 | 906 | 716 | 111 |
| X | 253 | 232 | 1814 | 623 | 587 | 604 | 63 |
| XI | 454 | 413 | 2961 | 1129 | 1006 | 826 | 116 |
| XII | 343 | 307 | 1751 | 359 | 540 | 852 | 150 |
| XIII | 5405 | 1302 | 4628 | 960 | 2067 | 1601 | 4441 |
| XIV | 452 | 389 | 2325 | 508 | 821 | 996 | 153 |
| XV | 470 | 284 | 1082 | 133 | 400 | 549 | 292 |
| XVI | 349 | 264 | 1474 | 388 | 249 | 837 | 191 |
| XVII | 620 | 573 | 3328 | 868 | 756 | 1704 | 208 |
| XVIII | 353 | 264 | 1668 | 656 | 0 | 1012 | 222 |
| XIX | 1487 | 279 | 740 | 0 | 0 | 740 | 1487 |
| XX | 1397 | 0 | 0 | 0 | 0 | 0 | 1397 |
| XXI | 757 | 211 | 382 | 0 | 0 | 382 | 757 |
| XXII | 59 | 23 | 102 | 8 | 88 | 6 | 38 |

### categories

Origine inconnue : **0** · origine non admise (R1 ou registre) : **0**.

| Famille | Formulations | Part |
|---|---|---|
| APHP | 935 | 3,9 % |
| CEPIDC_2015 | 3627 | 15,3 % |
| INDEX | 3831 | 16,2 % |
| SYN2026:aac | 5546 | 23,4 % |
| SYN2026:cepidc | 399 | 1,7 % |
| SYN2026:mistral | 7923 | 33,4 % |
| SYN2026:thesam | 1441 | 6,1 % |

| Vague | Formulations | Part |
|---|---|---|
| 1-mistral | 7923 | 33,4 % |
| 1-relevés | 7386 | 31,2 % |
| 2-historique | 8393 | 35,4 % |

| Étage de rapprochement | Formulations | Part |
|---|---|---|
| 1-exacte | 15874 | 67,0 % |
| 2-index-normalisee | 3606 | 15,2 % |
| 3-accents | 4222 | 17,8 % |

| Chapitre | Fiches | Avec Formulations | Formulations | 1-relevés | 1-mistral | 2-historique | Fiches sans vérifiée rendue |
|---|---|---|---|---|---|---|---|
| I | 173 | 167 | 2524 | 492 | 836 | 1196 | 39 |
| II | 140 | 136 | 2596 | 1162 | 701 | 733 | 7 |
| III | 34 | 33 | 598 | 250 | 234 | 114 | 1 |
| IV | 75 | 72 | 1129 | 362 | 471 | 296 | 14 |
| V | 86 | 74 | 1136 | 261 | 414 | 461 | 25 |
| VI | 68 | 66 | 1131 | 472 | 480 | 179 | 5 |
| VII | 47 | 45 | 752 | 162 | 340 | 250 | 4 |
| VIII | 24 | 20 | 288 | 75 | 131 | 82 | 6 |
| IX | 77 | 75 | 1338 | 621 | 537 | 180 | 6 |
| X | 65 | 64 | 1183 | 380 | 387 | 416 | 6 |
| XI | 73 | 72 | 1312 | 503 | 569 | 240 | 4 |
| XII | 73 | 69 | 1121 | 227 | 434 | 460 | 10 |
| XIII | 82 | 79 | 1436 | 514 | 619 | 303 | 9 |
| XIV | 82 | 82 | 1350 | 387 | 571 | 392 | 8 |
| XV | 81 | 71 | 900 | 118 | 354 | 428 | 23 |
| XVI | 59 | 57 | 853 | 278 | 206 | 369 | 11 |
| XVII | 87 | 87 | 1623 | 566 | 574 | 483 | 3 |
| XVIII | 92 | 85 | 1299 | 549 | 0 | 750 | 32 |
| XIX | 198 | 92 | 681 | 0 | 0 | 681 | 198 |
| XX | 380 | 0 | 0 | 0 | 0 | 0 | 380 |
| XXI | 87 | 59 | 374 | 0 | 0 | 374 | 87 |
| XXII | 14 | 9 | 78 | 7 | 65 | 6 | 6 |

### Fiches à synonymes vérifiés au CSV, aucun rendu — une cause par fiche

| Bibliothèque | Cause | Fiches avec section Formulations | Sans section | Total |
|---|---|---|---|---|
| generation | R1 — génération LLM interdite sur la plage | 49 | 20 | 69 |
| generation | R1 — sources externes exclues de la plage | 321 | 713 | 1034 |
| generation | registre des formulations écartées | 0 | 1 | 1 |
| controle | R1 — génération LLM interdite sur la plage | 49 | 20 | 69 |
| controle | R1 — sources externes exclues de la plage | 321 | 713 | 1034 |
| controle | registre des formulations écartées | 0 | 1 | 1 |

## Volet B — écarts fiches ↔ données

| Contrôle / sens | Écarts | Arbitrés | Non arbitrés |
|---|---|---|---|
| exclusions/en_trop | 357 | 0 | 357 |
| exclusions/manquante | 39 | 0 | 39 |
| perimetre/en_trop | 3072 | 0 | 3072 |
| perimetre/manquante | 3780 | 0 | 3780 |

## Delta contre la version précédente

Version précédente : **2026-12-06.25df55d**.

| Indicateur | Avant | Après | Δ |
|---|---|---|---|
| ecarts.exclusions/en_trop.total | 4667 | 357 | -4310 |
| ecarts.exclusions/manquante.total | 0 | 39 | +39 |
| ecarts.perimetre/en_trop.total | 0 | 3072 | +3072 |
| ecarts.perimetre/manquante.total | 0 | 3780 | +3780 |
| ecarts.tampon/absente.total | 3 | 0 | -3 |
| ecarts_non_arbitres | 4670 | 7248 | +2578 |
