# Verdicts RF sur le STOP — chantier « synonymes vérifiés » (2026-12-04)

> Archive du message RF tel que reçu le 2026-12-04 (consigne n° 9), en
> réponse au STOP du chantier. Brief initial :
> `2026-12-04_prompt_chantier_synonymes_verifies.md` ; récap de session :
> `2026-12-04_chantier_synonymes_verifies.md`.

---

**Message CC — chantier synonymes vérifiés : verdicts RF sur le STOP, feu vert de clôture**

Ma passe de relecture est faite sur les cinq fichiers de scripts/explore/relectures/. Voici les verdicts, puis la séquence de clôture. Archive ce message (consigne n° 9).

## Verdicts

- **Échantillon des 100 lignes** (relecture_synonymes_verifies_v1_graine4242.csv) : validé, aucune correction.
- **Accents** : les 85 déclarations proposées sont validées (relecture_accents_mots_v1.csv relu, ainsi que les contextes de « a »). Les 66 ambigus et les 648 mots inconnus du lexique RESTENT désaccentués — doctrine « jamais deviné » : un mot sans accent est un défaut cosmétique, un accent faux serait une erreur. Les deux listes restent au rapport pour un enrichissement futur du lexique.
- **Registre** : mes verdicts ligne à ligne sont dans relecture_registre_syn2026_v1.csv (annoté). Sur croup : l'écart est MAINTENU partout, y compris la nouvelle occurrence aac sur J05.0 — motif à consigner au YAML : le registre juge pour la génération, et ce verbatim ne doit pas apparaître dans les CRH fictifs, quelle que soit sa vitalité clinique. Étends le registre aux occurrences nouvelles selon mes verdicts ; le test test_croup_ecarte_partout repasse au vert tel quel.
- **Plafond** : ta lecture est confirmée — 10 (feuilles) / 20 (catégories) au TOTAL de la fiche, les vagues de priorité décidant qui les occupe ; ce n'est plus « par famille ». Documente l'évolution de sémantique de R2 au CLAUDE.md avec mention datée (l'ancien plafond par famille servait à équilibrer des sources sans hiérarchie ; la priorité le remplace).
- **Chapitres XIX-XXI** : statu quo R1 pour ce chantier — les 7 652 lignes restent en base sans atteindre les fiches. NE bloque PAS le versement là-dessus : livre au rapport final un échantillon de 30 lignes bloquées, stratifié par chapitre (XIX / XX / XXI), et crée une entrée de backlog « assouplissement R1 pour la famille vérifiée (jamais pour mistral/LLM) sur XIX-XXI » — je déciderai sur cet échantillon, hors de ce chantier.
- **Vague 2** : option large confirmée — tout le pipeline historique (Index v5, AP-HP, CepiDc) en complément, filtres inchangés.
- **Provenance** (sources_brutes.yaml) : documente ce qui est connu — les définitions des cinq sous-sources telles que je les ai données (gold = Index CIM ; aac = site d'aide au codage ; thesam = thésaurus AP-HP ; mistral = généré par Mistral, prompt spécifique ; cepidc = CépiDC, vraisemblablement hors dictionnaire officiel), le SHA256, la date de réception (2026-12-04) et le millésime du nom de fichier (10/2026). Les champs incertains (protocole exact de constitution, auteur de la vérification) sont marqués « non documenté » — jamais inventés ; je les complèterai si je retrouve l'information.
- **Lexiques R3 périmés** : on laisse — entrée de backlog « rebuild des lexiques R3 », commit séparé futur avec son propre rapport d'effet, les dorés v5 en garde-fous. On ne mélange pas deux changements de rendu dans un même rebuild.
- **E00.0 et E00.2 vides** : vacuité acceptée — une ligne dans la note d'analyse : certaines pathologies quasi disparues n'ont pas de synonyme vivant, une fiche vide est honnête ; le chantier équivalences pourra les servir un jour, rien à forcer.

## Clôture

Dans l'ordre : versement des verdicts (registre étendu, test croup vert) → rebuild complet des bibliothèques SOUS CONTRAT (index.csv canonique, format_version inchangée) → note « nouveautés » pour les consommateurs (GenProfile, GenReports, codeur) : la nouvelle composition des Formulations par vagues de priorité, les chiffres avant/après (39 476 → ~47 440 formulations, 1 378 fiches remplies, part vague 1 ~60 %), I64 en exemple, et le rappel que le format ne change pas mais le contenu des sections Formulations change en profondeur → nouvelle archive de livraison nommée sur le commit de fin → récap de session, CLAUDE.md (la source SYN2026, la composition par vagues, le lexique d'accents, les backlogs ouverts) → rapport final avec l'échantillon XIX-XXI du point 5, et push sur mon accord.
