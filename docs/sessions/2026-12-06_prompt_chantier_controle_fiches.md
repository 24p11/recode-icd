# Prompt — chantier « contrôle des fiches rendues et versionnage des générations » (2026-12-06)

> Archive du brief RF tel que reçu le 2026-12-06 (consigne n° 9), suivi
> des verdicts RF sur le plan. Récap de session :
> `2026-12-06_chantier_controle_fiches.md`.

---

## Brief

Chantier en trois volets : un outil de contrôle qui lit les FICHES RENDUES et les confronte aux données (volets A et B), et le versionnage de chaque génération avec rapport qualité systématique (volet C). Jusqu'ici les tests vérifient la logique de construction ; cet outil contrôle les artefacts eux-mêmes, en masse, après chaque rebuild. Travail sur main (commits locaux libres, push sur accord RF), prompt archivé (consigne n° 9). Contexte : CLAUDE.md (chapter_policy, composition des Formulations par vagues du 2026-12-04, registre, consignes de session), CONTRAT.md.

Préalable obligatoire : les bibliothèques sur disque sont des artefacts locaux — vérifie qu'elles correspondent au commit courant (rebuild si doute) avant tout contrôle ; la liste des fiches est l'index, jamais le disque (leçon des 1 709 fiches périmées, 2026-09-12). Le contrôle couvre generation ET catégories (controle aussi si le coût est marginal).

Volet A — provenance des formulations rendues

Un outil pérenne (propose : script scripts/ ou commande CLI recode-icd controle-fiches — mon penchant : la CLI, pour qu'il vive sous les tests) qui :

Lit toutes les fiches de l'index, extrait la section « Formulations cliniques alternatives ».
Rapproche CHAQUE formulation rendue de sa ou ses lignes d'origine au CSV maître, en trois étages déclarés : (1) forme exacte ; (2) forme normalisée v5 — rejoue normalize_index sur les entrées Index pour attribuer les réécritures (le groupe des ~4 753 « non retrouvées » de la mesure manuelle de RF) ; (3) tolérance accents/casse (lexique de restitution du chantier synonymes). Chaque attribution porte son étage.
Invariant absolu : zéro formulation d'origine inconnue — toute formulation rendue remonte à une ligne source ; un résidu est un défaut du rendu ou du rapprochement, listé, jamais silencieux.
Exporte reports/controle_fiches_formulations.csv : code, formulation rendue, famille (SYN2026:aac / SYN2026:thesam / SYN2026:mistral / SYN2026:cepidc / INDEX / APHP / CEPIDC_2015 / OFS…), vague (1-relevés / 1-mistral / 2-historique), étage de rapprochement.
Statistiques (dans le rapport du volet C) : % de fiches à section Formulations avec ≥ 1 formulation vérifiée (attendu ≈ 5 435/7 889 d'après la mesure manuelle de RF — réconcilie tout écart) ; répartition par famille et par vague, global et par chapitre ; codes codables sans AUCUN synonyme vérifié rendu, par chapitre (la commande du futur enrichissement) ; explication des 361 fiches à synonymes vérifiés au CSV sans rendu — une cause par fiche (R1 chapitres XIX-XXI, dédup inter-vagues, plafond, registre), total réconcilié, reste inexpliqué = écart à instruire.
Volet B — complétude des consignes et des exclusions

Quatre contrôles fiches ↔ données, bidirectionnels quand ça a un sens, tout écart au rapport avec son identité complète :

Consignes du guide (ATIH) : chaque couple (rec_id, code) de recommendation_codes.parquet dont la consigne est rendu_fiche: oui et dont le code a une fiche → le rec_id figure dans la section « Consignes de codage » ; inversement, chaque rec_id affiché existe au parquet pour ce code.
Statut MCO : la ligne « Statut MCO (kit ATIH 2025) » de chaque fiche est conforme à atih_codes.parquet ; aucune fiche sans sa ligne.
Exclusions héritées — « tous les codes de la catégorie » : pour chaque fiche feuille, les exclusions (« À ne pas décrire ») portées par ses ancêtres (catégorie, bloc, chapitre) dans les données sont rendues sur la fiche, conformément aux règles d'héritage — aucune fiche d'un code d'une catégorie ne manque une exclusion que sa catégorie porte. Sens inverse : aucune exclusion rendue qui n'existe pas dans les données de l'ancêtre affiché.
Index véridique : les colonnes has_* d'index.csv correspondent au contenu réel de chaque fiche, dans les deux sens.
Volet C — versionnage des générations et rapport qualité
Identifiant de génération DÉRIVÉ, jamais compté : la version d'une génération est <date du commit>.<hash court> plus le millésime du kit (ex. 2026-12-04.88e944a, kit atih-2025) — AUCUN compteur manuel (état à maintenir, collisions entre postes), AUCUN timestamp de build (le tampon dérive du COMMIT seul : le double build byte-identique doit rester vrai — test). Build sur arbre sale : suffixe +dirty et avertissement (la livraison, elle, exige déjà l'arbre propre).
Dans chaque fiche : le HASH SEUL, en attribut de la balise d'enveloppe — <fiche_code code="I64" version="88e944a" kit="atih-2025"> — jamais en ligne de contenu, et SANS la date : les fiches partent dans des prompts de génération de séjours datés, et une date dans le contexte est le seul élément du tampon qui risque une confusion clinique (un CRH fictif daté de la date de version) ; le hash hexadécimal n'a aucune affordance clinique. La forme longue (2026-12-04.88e944a) vit partout où des humains lisent : colonne d'index.csv, LIVRAISON.md, rapport qualité, et le guide d'usage des fiches (docs/livraison/ guide_usage_fiches.md) qui gagne une section « Version des fiches » : le tampon, comment le lire, comment retrouver le commit et l'archive depuis un hash. Le CONTRAT.md documente l'attribut et la colonne (informatifs ; le noyau ne change pas, format_version reste 1).
Sonde de fuite, documentée pour les consommateurs : la note de nouveautés et le guide d'usage recommandent aux bancs de génération (GenReports) un contrôle trivial — rechercher le hash de version dans les CRH générés ; attendu zéro, et le risque théorique de fuite devient un risque mesuré. (Précédent rassurant à citer : la balise <fiche_code> et son attribut code existent depuis l'origine sans fuite signalée sur 100 000 CRH.)
Rapport qualité post-production systématique : après chaque build complet, l'outil de contrôle (volets A et B) tourne et produit reports/controle_fiches_<version>.md — synthèse datée : chiffres du build, statistiques du volet A, décomptes d'écarts du volet B, invariants, et le delta contre le rapport de la version précédente (évolution des formulations, des fiches servies, des écarts — la vue d'évolution du corpus génération après génération). Intégration au circuit : preparer_livraison.py REFUSE d'archiver si le rapport de la version courante est absent ou porte des écarts non arbitrés (dérogation explicite possible, tracée). Le contrôle cesse d'être un outil qu'on pense à lancer : c'est un étage obligé entre le build et la livraison.
Journal des générations : un fichier cumulatif unique, docs/livraison/GENERATIONS.md, une entrée par LIVRAISON (pas par build local — les rebuilds intermédiaires sont déjà tracés par leurs rapports qualité), chronologique, du plus récent au plus ancien. Chaque entrée porte : la version complète (2026-12-04.88e944a), la date de livraison, le millésime du kit ATIH, l'identité des sources majeures (le fichier de synonymes : nom + SHA court du manifeste ; toute source nouvelle ou mise à jour depuis l'entrée précédente), les chiffres clés (fiches, formulations, fiches servies par les synonymes vérifiés), les liens vers le rapport qualité et la note de nouveautés de la version, et une description en quelques mots — celle-ci est HUMAINE : preparer_livraison.py la prend en argument obligatoire (--description "intégration des synonymes vérifiés, registre étendu") et refuse de livrer sans ; tout le reste de l'entrée est dérivé automatiquement. Le script AJOUTE l'entrée au moment de la livraison, sans jamais réécrire les entrées passées. Amorce le journal rétroactivement avec les livraisons connues (2026-10-18 65701d6, 2026-12-04 88e944a — les récaps de session et notes de nouveautés donnent la matière des descriptions). Le journal est embarqué dans l'archive aux côtés du CONTRAT, et le guide d'usage le référence.
Livraison du chantier

Rapport final : statistiques du volet A, décompte d'écarts du volet B (attendu : zéro partout — tout écart est soit un bug du rendu à corriger ici, soit un arbitrage à me soumettre), le premier rapport qualité versionné produit sur l'état courant, la doc (une sous-section CLAUDE.md : l'outil, le tampon de version, le circuit build → contrôle → rapport → livraison ; le guide d'usage mis à jour), le récap de session. Tests : l'outil a des tests sur fixtures (une fiche synthétique avec écart injecté est DÉTECTÉE — le contrôle se contrôle, leçon des défauts symétriques) ; le tampon est couvert par le test de déterminisme (double build identique) ; un test vérifie le refus d'archiver sans rapport vert ET sans description ; un test vérifie que l'attribut version de la fiche ne contient PAS de date ; un test vérifie que la livraison ajoute son entrée au journal sans toucher aux entrées existantes. Note : l'ajout du tampon change toutes les fiches → rebuild complet attendu, diff d'index massif mais mécanique, à expliquer dans le message de commit. Push sur mon accord.

---

## Verdicts RF sur le plan (2026-12-06)

Les quatre verdicts, tous favorables :

Version = dernier commit touchant les entrées du build : retenu. La liste des chemins d'entrée (src/, referentials/, data/, CONTRAT.md, pyproject.toml, uv.lock) vit à UN endroit, documentée au CLAUDE.md avec sa raison (la version identifie les intrants, pas le commit d'emballage — paradoxe d'auto-référence de l'index committé). Tes deux tests (version stable après commit d'artefacts seuls, pas de +dirty au second build) sont exactement les bons. Effet de bord sur le nom d'archive : accepté.
Attendu recalculé indépendamment : retenu, et c'est la doctrine — un contrôle qui appellerait consignes_pour partagerait les défauts du rendu (leçon des défauts symétriques). Documente la duplication comme DÉLIBÉRÉE, avec un commentaire croisé dans les deux modules : si le rendu change ses règles de filtrage, le contrôle doit casser — c'est voulu, on met alors à jour les deux explicitement.
Registre d'arbitrages : retenu, avec une précision : une entrée n'entre dans controle_fiches_arbitrages.yaml que sur mon verdict — ajoute un champ decide_par/date (patron relu_par des curés). La dérogation --deroger tracée au journal, conforme.
cards tout + obligation au point de livraison : retenu — le vrai verrou est au point de sortie, le chapeau est le confort.

Ordre A/B avant C : retenu et apprécié — chiffrer l'existant avant d'ajouter le tampon, pour que le premier rapport distingue ce qui préexistait du chantier lui-même.

Les deux mineures : (1) oui, les quatre livraisons au journal rétroactif (12/09 5c73a22, 14/09 33d89c0, 18/10 65701d6, 04/12 88e944a), descriptions tirées des récaps ; (2) oui, signale la rupture de parsing dans la note de nouveautés, ET grave la règle au guide d'usage côté consommateurs : « l'enveloppe <fiche_code> peut gagner des attributs — parser par attribut, jamais par chaîne exacte » — c'est une règle d'évolution d'interface, elle évitera le prochain 9-septembre. Mets ton propre test startswith en conformité au passage.

Démarre.
