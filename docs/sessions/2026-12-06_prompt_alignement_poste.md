# Prompt — alignement du poste sur origin/main (2026-12-06)

> Archive du brief RF tel que reçu le 2026-12-06 (consigne n° 9).
> Constat de session, en tête parce qu'il corrige la prémisse du brief :
> l'arbre de travail était **propre** (aucune modification non
> committée). Le pull était bloqué par une divergence — un commit local
> jamais poussé (`afcd7a5`, équivalences phase 1, 2026-10-22) contre
> douze commits d'origin. Sauvegarde : branche locale
> `sauvegarde/poste-2026-12-06` (`b13aebb`). Le commit a été rejoué
> au-dessus d'origin/main (patch identique), non poussé.

---

Contexte : je travaille sur le dépôt 24p11/recode-icd depuis plusieurs postes. Le chantier « synonymes vérifiés » vient d'être clos et POUSSÉ sur origin/main depuis un autre ordinateur (2026-12-04 : nouvelle composition des Formulations par vagues de priorité depuis data/synonymes_cim10_102026.csv, registre étendu, bibliothèques rebâties, archive de livraison produite — le récap de session du 2026-12-04 dans docs/sessions/ fait foi de ce qui a été livré). Le poste ACTUEL porte un clone plus ancien, avec des modifications non committées qui entrent en conflit avec le pull. Ta mission : remettre ce clone au niveau d'origin/main SANS rien perdre silencieusement. origin/main est la référence — c'est l'état validé et poussé ; le local est soit du résidu, soit du travail oublié, et c'est l'inventaire qui le dira.

Étape 1 — diagnostic complet, AVANT toute action

git fetch origin, puis rapporte-moi, sans rien modifier :

git status complet : fichiers modifiés non committés, fichiers non suivis (hors artefacts ignorés).
La divergence de branches : git log --oneline main..origin/main (ce qui manque au poste) et git log --oneline origin/main..main (les éventuels commits locaux jamais poussés — s'il y en a, liste leur contenu : ils peuvent être du travail réel ou des doublons de ce qui a été poussé autrement depuis l'autre poste).
Le classement des fichiers en conflit ou modifiés, en trois familles :
(a) artefacts régénérables : parquets de referentials/processed/, CSV de reports/, bibliothèques et archives d'outputs/, index — tout ce qui se reconstruit par un build ;
(b) travail humain potentiel : fichiers de scripts/explore/relectures/ (xlsx/csv annotés), curation.yaml, tables curées de data/guide_mco/extraction/, YAML de referentials/curation/ — tout ce qui porte des verdicts ou des déclarations ;
(c) code et doc : src/, tests/, docs/.
Étape 2 — sauvegarde intégrale, puis résolution par famille

D'abord, quoi qu'il arrive : une branche de sauvegarde sauvegarde/poste-2026-12-06 portant un commit de TOUT l'état local (y compris non suivi, git add -A sur la sauvegarde uniquement) — réversibilité totale, cette branche reste locale et ne se pousse pas. Ensuite, sur main :

famille (a) : la version d'origin/main fait foi sans discussion — règle gravée : un conflit d'artefact se résout par rebuild, jamais à la main. Écarte les versions locales, et après alignement, rebuild ce qui doit l'être pour que le poste soit cohérent.
famille (b) : NE RIEN écraser sans verdict. Pour chaque fichier, diff contre la version d'origin/main et dis-moi ce que le local contient en plus ou en différent — je tranche (il peut s'agir de verdicts déjà versés depuis l'autre poste, donc obsolètes, ou d'un travail jamais intégré). Dans le doute, le fichier local est copié de côté (la branche de sauvegarde le porte déjà) et la version d'origin prime.
famille (c) : s'il y a des commits locaux jamais poussés avec du code ou de la doc réels, propose : déjà couvert par origin (on abandonne) ou à reporter (cherry-pick sur le nouveau main) — avec le diff à l'appui.
JAMAIS de push --force, jamais de résolution manuelle d'un fichier généré, jamais de suppression sans que la sauvegarde la couvre.
Étape 3 — vérification de l'état final

main aligné sur origin/main, arbre propre, uv sync, suite de tests complète (référence attendue : ~948 verts après le chantier synonymes — vérifie le compte exact contre le récap du 2026-12-04), et un rapport final : ce qui a été écarté (et pourquoi c'était régénérable), ce qui a été conservé ou reporté, ce qui attend mon verdict, et l'état des artefacts rebâtis sur ce poste (en signalant la durée des builds si tu les lances — generation ~10 min, controle ~13 min — je peux préférer les différer).

Consignes de session habituelles : commits par chemins explicites, jamais de git commit -a, prompt archivé (consigne n° 9), push sur mon accord uniquement.
