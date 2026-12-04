# Backlog — assouplissement de R1 pour la famille VERIFIE aux chapitres XIX-XXI

> Statut : **à décider par RF**, hors chantier. Ouvert le 2026-12-04 à
> la clôture du chantier « synonymes vérifiés » (verdict RF : statu quo
> R1 pour ce chantier, décision ultérieure sur échantillon).

## Le constat

R1 exclut toutes les sources externes des fiches des chapitres XIX
(lésions), XX (causes externes) et XXI (facteurs Z). La famille VERIFIE
(`SYN2026 aac`, `SYN2026 thesam`, `SYN2026 cepidc`) est déclarée
externe : **7 652 lignes** du fichier SYN2026 restent au CSV maître sans
atteindre aucune fiche.

| Chapitre | aac | thesam | cepidc | mistral (LLM) |
|---|---:|---:|---:|---:|
| XIX | 2 454 | 379 | 54 | 1 041 |
| XX | 247 | 0 | 18 | 78 |
| XXI | 2 099 | 53 | 21 | 1 208 |

Soit 5 325 lignes VERIFIE et 2 327 lignes mistral.

## La question

Ré-admettre la famille VERIFIE — **jamais mistral / LLM** — sur tout ou
partie de ces chapitres. R1 y a été posée pour des sources sans
vérification (CepiDc télégraphique, Index) ; la question est de savoir
si des synonymes vérifiés y relèvent du même risque (élargir ou
brouiller le périmètre d'un code de lésion, de cause externe ou de
motif de recours).

## Support de décision

`scripts/explore/relectures/relecture_r1_xix_xxi_syn2026_v1_graine4242.csv`
— 30 lignes VERIFIE bloquées, 10 par chapitre, graine 4242, avec forme
source, forme restituée et section Formulations actuelle de la fiche
cible. Régénérable :

```bash
uv run python scripts/explore/relectures/export_relecture_r1_xix_xxi.py --graine 4242
```

## Si la décision est d'assouplir

- La résolution de `chapter_policy` est par **remplacement**, pas par
  fusion : l'entrée de chapitre (ou de bloc) doit redéclarer tout ce
  qu'elle garde. Admettre VERIFIE sans rouvrir INDEX / APHP / CEPIDC
  demande une liste de familles admises explicite, pas le seul flag
  `sources_externes`.
- `generation_llm: false` doit rester posé sur ces chapitres.
- Repasser les sondes du registre sur les lignes nouvellement rendues
  (sonde ≠ verdict), et produire un rapport d'effet par chapitre.
- Le chapitre XX n'a de fiches que pour ses troncs (composition, D5) :
  mesurer d'abord combien des 265 lignes VERIFIE y visent un code qui a
  une fiche.
