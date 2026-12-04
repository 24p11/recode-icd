# Backlog — rebuild des lexiques R3

> Statut : **à faire dans un commit séparé**, hors chantier. Relevé le
> 2026-12-04 pendant le chantier « synonymes vérifiés » ; verdict RF du
> même jour : on laisse, on ne mélange pas deux changements de rendu
> dans un même rebuild.

## Le constat

Les trois lexiques committés (`lexique_rections.parquet`,
`lexique_casse.parquet`, `lexique_juxtaposition.parquet`) ne
correspondent plus au CSV maître committé. Reconstruits sur le CSV du
commit `70ff953` (avant SYN2026), ils passent de 6 764 / 26 928 /
12 568 lignes à 7 365 / 28 129 / 13 602. Ils n'ont vraisemblablement
pas été reconstruits depuis l'entrée des notes de la CIM-10 au CSV
(lignes `type=note`, 2026-09-14).

La dérive est **antérieure** au chantier synonymes vérifiés et
indépendante de lui : les familles VERIFIE et LLM sont tenues hors des
lexiques (`familles_hors_lexiques`).

## À faire

1. `uv run recode-icd build lexicons`, seul changement du commit.
2. Rapport d'effet propre : entrées de l'Index dont le rendu R3 change
   (retenues ↔ écartées, forme normalisée modifiée), par chapitre.
3. Garde-fous : les dorés v5 de la normalisation de l'Index
   (`VERSION_REGLE` du script de relecture de l'Index à incrémenter si
   le rendu change).
4. Rebuild des bibliothèques et nouvelle livraison seulement après
   lecture du rapport d'effet.

## Question annexe

Décider si les lignes `type=note` doivent alimenter les lexiques : ce
sont elles qui expliquent l'essentiel de l'écart mesuré.
