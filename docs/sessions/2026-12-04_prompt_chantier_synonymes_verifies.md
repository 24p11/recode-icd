# Prompt — chantier « synonymes vérifiés » (2026-12-04)

> Archive du brief RF tel que reçu le 2026-12-04 (consigne n° 9). Récap
> de session : `2026-12-04_chantier_synonymes_verifies.md` ; mesures :
> `docs/analyses/2026-12-04_synonymes_verifies_mesures.md`.

---

# Prompt CC — chantier « synonymes vérifiés » : nouvelle composition des Formulations

> Nouveau chantier : le fichier `data/synonymes_cim10_102026.csv` (committé,
> 205 163 lignes) devient la source PRIORITAIRE des « Formulations cliniques
> alternatives » ; l'existant passe en complément. Travail sur `main`
> (régime acté : commits locaux libres, push sur accord RF), prompt archivé
> (consigne n° 9). Contexte à lire : CLAUDE.md (chapter_policy R1/R2/R3,
> registre des formulations, familles de sources, consignes de session),
> CONTRAT.md. Le commit `70ff953` a ouvert un chantier « dictionnaire
> d'équivalences » : NE PAS le traiter ici, mais signale au rapport toute
> interaction entre les deux (même matière, décisions qui se recouvrent).
>
> ## Le fichier et ses cinq sous-sources (définitions de RF, à documenter)
>
> Colonnes : `code` (forme compacte ATIH : `A000`), `libelle_officiel`,
> `synonyme`, `source`. Sous-sources : `gold` = l'Index de la CIM
> (154 051 lignes) ; `aac` = site d'aide au codage (28 324) ; `thesam` =
> thésaurus AP-HP (3 897) ; `mistral` = généré par Mistral avec prompt
> spécifique (18 147) ; `cepidc` = CépiDC, vraisemblablement hors
> dictionnaire officiel (743).
>
> **Décision de périmètre : `gold` est IGNORÉ par le loader** (c'est
> l'Index, que le pipeline possède déjà en mieux — normalisé v5, filtré
> par le registre). Le fichier reste committé tel quel (source brute,
> SHA256 au manifeste) ; seules les quatre sous-sources non-gold entrent :
> 51 111 lignes. Mesures déjà faites (note d'analyse à committer avec ces
> chiffres, je les ai vérifiés) : 0 code inconnu du kit ATIH 2025, 0 code
> non codable, couverture 40 401/40 419 codes codables ; `gold` porte
> 39 864 identités synonyme=libellé, 11 204 renvois « voir », les
> archaïsmes du registre — autant de raisons de son exclusion, à
> documenter.
>
> ## Phase 1 — chargement et restitution des accents
>
> 1. **Loader** : nouvelle source du pipeline standard (extension de
>    loaders_dev, CSV maître, familles). Chaque ligne entre au CSV maître
>    comme `type=synonyme` avec sa sous-source tracée (`SYN2026:aac`,
>    `SYN2026:thesam`, `SYN2026:mistral`, `SYN2026:cepidc` — ou le patron
>    de nommage des sources en vigueur). Conversion `code` compact →
>    écriture maître par la table de notation existante (`notations.py`).
> 2. **Invariant ATIH au chargement** (pour les futures versions du
>    fichier) : tout code inconnu du kit ou non codable part au rapport,
>    jamais silencieux — aujourd'hui zéro, le test l'affirme.
> 3. **Codes sans fiche feuille** (les ~26 535 composés du chapitre XX,
>    cause_externe) : ils n'ont pas de fiche par construction
>    (composition). Leurs synonymes n'entrent pas dans les fiches ;
>    propose leur sort pour l'export `formulations.csv` destiné à
>    `codeur` (la recherche par mots-clés les voudra un jour) — rapport,
>    pas de décision unilatérale.
> 4. **Restitution des accents** (`aac`, `thesam` et tout désaccentué ;
>    `mistral`/`cepidc` sont déjà accentués) : lexique de restitution
>    `mot_désaccentué → mot_accentué` DÉRIVÉ des ressources accentuées du
>    dépôt (libellés ANS/OFS, Index, formulations actuelles, plus
>    mistral/cepidc du fichier). Mots à candidat accentué unique :
>    restitution automatique. Ambigus : liste déclarée en YAML pour les
>    mots grammaticaux et cas tranchés ; résidu laissé désaccentué et
>    listé au rapport. **Validation obligatoire du mécanisme** : sur
>    mistral + cepidc, désaccentuation puis restitution = identité au
>    caractère près — rapporte le taux exact ; tout écart est un défaut
>    du lexique à instruire avant application aux autres sources.
>
> ## Phase 2 — composition des Formulations par vagues
>
> Nouvel ordre d'assemblage de la section (remplace la composition
> actuelle, plafonds R2 inchangés : 10 feuilles / 20 catégories) :
>
> - **Vague 1 (priorité 1)** : les quatre sous-sources du fichier.
>   `mistral` relève de la famille LLM existante — le flag
>   `generation_llm: false` (chapitres XVIII-XXI) s'applique enfin à une
>   source réelle, les fixtures posées en août le vérifient ; `aac`,
>   `thesam`, `cepidc` forment une famille nouvelle (propose le nom —
>   VERIFIE ou SYN2026). Le registre des formulations s'applique à la
>   vague 1 comme au reste (R1 : OFS/ANS seuls exemptés).
> - **Vague 2 (priorité 2, complément)** : le pipeline Formulations
>   EXISTANT tel quel (Index normalisé v5, AP-HP, CepiDc historique,
>   filtres R1/R3/registre inchangés), appelé seulement si la vague 1
>   laisse la fiche sous le plafond. [Si RF préfère restreindre la
>   vague 2 au seul Index, c'est une ligne de config — le prompt prend
>   l'option large : « nos données », changement minimal de l'existant.]
> - **Dédup inter-vagues tolérante aux accents et à la casse** : un
>   synonyme vague 1 identique à une formulation vague 2 à
>   accents/casse/ponctuation près ne compte qu'une fois — la vague 1
>   gagne, la provenance affichée est la sienne.
>
> ## Rapport d'effet, témoins, STOP
>
> - Rapport avant/après par chapitre : formulations par fiche
>   (distribution), part vague 1 / vague 2, fiches encore vides.
>   Vérifie nommément les fiches à compléter du registre : I64, E00.0,
>   E00.1, E00.2, E00.9, H65.9, F44.5, J31.1 — avant/après.
> - Témoins de régression : I64 (doit gagner des synonymes vérifiés SANS
>   retour d'apoplexie — le registre tient), E00.0 (vidée → remplie),
>   H65.9, F44.5, une fiche déjà riche (la vague 2 recule), R51
>   (chapitre XVIII : mistral filtré par le flag LLM, aac/thesam
>   passent), Z23.0 (consignes inchangées), déterminisme double build.
> - **STOP avant versement final** : échantillon de relecture pour RF —
>   100 lignes tirées (graine fixée) stratifiées source × chapitre, avec
>   forme source / forme restituée (accents) / fiche cible, PLUS la
>   liste des mots à restitution d'accent ambiguë. Sa passe valide ;
>   ensuite rebuild complet des bibliothèques sous contrat, archive de
>   livraison nouvelle (les Formulations changent en profondeur :
>   note « nouveautés » pour les consommateurs — GenProfile, GenReports,
>   codeur — format_version inchangée, contenu majeur).
>
> ## Documentation
>
> CLAUDE.md (la source SYN2026 et ses cinq sous-sources avec les
> définitions de RF, l'exclusion de gold motivée, la composition par
> vagues, le lexique de restitution d'accents) ; note d'analyse datée
> avec toutes les mesures ; provenance du fichier documentée (origine,
> date, protocole de constitution — à compléter par RF s'il manque des
> éléments) ; récap de session.
>
> Questions groupées à la soumission, jamais de fil intermédiaire. La
> relecture de RF sur l'échantillon vaut validation ; push sur accord.
