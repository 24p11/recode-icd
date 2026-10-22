"""Dictionnaire d'équivalences entre mots (chantier équivalences, 2026-10-22).

Des correspondances entre MOTS ou expressions, indépendantes des codes,
pour élargir la recherche des consommateurs (« hta » OU « hypertension
arterielle ») — verdicts RF du 2026-10-22 : CSV unique curé, formes
pliées, multiplicité sans contexte, lignes explicites pour la
latéralité, seules les lignes RELUES sont livrées.

- **Source de vérité** : `referentials/curation/equivalences_termes.csv`
  (patron `dagger_curation.csv`) — colonnes `terme`, `equivalent`,
  `type`, `sens`, `source`, `statut`, `commentaire`. Les candidats
  (`statut=propose`) y attendent la relecture ; **rien ne se livre en
  dessous de `relu`**.
- **Export livré** : `equivalences.csv` dans le paquet (lignes `relu`
  + `version_livraison`), construit par `preparer_livraison.py`.
- **Règle de pliage** (gravée au CONTRAT — `codeur` plie la saisie du
  testeur à l'identique) : `plie_terme`.

Circuit (strict, verdict RF) : `codeur` n'applique QUE les équivalences
livrées et enregistre la version du dictionnaire avec chaque
recherche ; ses journaux produisent des CANDIDATS (fichier de
fréquences, format § CONTRAT), relus ici, livrés au cycle suivant —
jamais deux dictionnaires qui divergent.
"""

from __future__ import annotations

from pathlib import Path

import polars as pl

from recode_icd._normalize import normalize_for_match

_RACINE_DEPOT = Path(__file__).resolve().parents[2]
DEFAULT_CURATED_PATH = _RACINE_DEPOT / "referentials/curation/equivalences_termes.csv"

TYPES = ("abreviation", "variante_morphologique", "variante_savante", "synonyme")
SENS = ("bidirectionnel", "vers_equivalent")
STATUTS = ("propose", "relu")
SOURCES = ("formulations", "manuel", "llm", "usage_codeur")

_LIGATURES = {"œ": "oe", "Œ": "oe", "æ": "ae", "Æ": "ae"}


class EquivalencesError(ValueError):
    """Incohérence de la table curée des équivalences."""


def plie_terme(terme: str) -> str:
    """La forme pliée du dictionnaire — règle exacte du CONTRAT.

    1. ligatures expansées : « œ » → « oe », « æ » → « ae » (NFKD ne
       les décompose pas) ;
    2. accents retirés (décomposition NFKD, marques combinantes ôtées) ;
    3. minuscules ;
    4. toute ponctuation interne → espace — traits d'union, apostrophes
       droites ou typographiques, points, barres… (« aorto-coronaire »
       → « aorto coronaire », « l'os » → « l os ») ;
    5. blancs consécutifs réduits à un espace, extrémités rognées.

    `codeur` applique LA MÊME règle à la saisie du testeur : deux
    formes pliées égales se rencontrent, rien d'autre.
    """
    pour_normalisation = terme
    for ligature, remplacement in _LIGATURES.items():
        pour_normalisation = pour_normalisation.replace(ligature, remplacement)
    return normalize_for_match(pour_normalisation) or ""


def load_equivalences(path: Path | None = None) -> pl.DataFrame:
    """Charge la table curée et vérifie sa cohérence — bruyamment.

    Refus : colonne manquante, `type`/`sens`/`statut`/`source` hors
    vocabulaire, terme ou équivalent NON PLIÉ (la table ne stocke que
    des formes pliées), auto-équivalence (terme == equivalent).
    """
    chemin = path if path is not None else DEFAULT_CURATED_PATH
    table = pl.read_csv(chemin)
    attendues = {"terme", "equivalent", "type", "sens", "source", "statut", "commentaire"}
    manquantes = attendues - set(table.columns)
    if manquantes:
        raise EquivalencesError(f"Colonnes manquantes : {sorted(manquantes)}")

    for colonne, admis in (
        ("type", TYPES),
        ("sens", SENS),
        ("statut", STATUTS),
        ("source", SOURCES),
    ):
        inconnues = set(table[colonne].unique().to_list()) - set(admis)
        if inconnues:
            raise EquivalencesError(
                f"`{colonne}` hors vocabulaire : {sorted(inconnues)} — admis : {admis}"
            )

    for r in table.iter_rows(named=True):
        for colonne in ("terme", "equivalent"):
            valeur = str(r[colonne])
            if valeur != plie_terme(valeur):
                raise EquivalencesError(
                    f"`{colonne}` non plié : {valeur!r} (attendu {plie_terme(valeur)!r}) — "
                    "la table ne stocke que des formes pliées (règle au CONTRAT)."
                )
        if r["terme"] == r["equivalent"]:
            raise EquivalencesError(f"Auto-équivalence : {r['terme']!r}")
    return table


def construit_equivalences_csv(curated: pl.DataFrame, version_livraison: str) -> pl.DataFrame:
    """`equivalences.csv` livré : les lignes RELUES seulement, versionnées."""
    return (
        curated.filter(pl.col("statut") == "relu")
        .select("terme", "equivalent", "type", "sens")
        .with_columns(pl.lit(version_livraison).alias("version_livraison"))
        .sort("terme", "equivalent")
    )


__all__ = (
    "DEFAULT_CURATED_PATH",
    "SENS",
    "SOURCES",
    "STATUTS",
    "TYPES",
    "EquivalencesError",
    "construit_equivalences_csv",
    "load_equivalences",
    "plie_terme",
)
