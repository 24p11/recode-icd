"""Loader du fichier « synonymes vérifiés » `synonymes_cim10_102026.csv`.

Fichier source : `data/synonymes_cim10_102026.csv` (committé tel quel,
205 162 lignes, SHA256 verrouillé dans
`referentials/curation/sources_brutes.yaml`). Colonnes : `code` (forme
compacte ATIH, `A000`), `libelle_officiel`, `synonyme`, `source`.

Cinq sous-sources (définitions de RF, 2026-12-04) :

| `source`  | Définition                                   | Sort          |
|-----------|----------------------------------------------|---------------|
| `gold`    | l'Index de la CIM                            | **ignoré**    |
| `aac`     | site d'aide au codage                        | `SYN2026_AAC` |
| `thesam`  | thésaurus AP-HP                              | `SYN2026_THESAM` |
| `mistral` | généré par Mistral, prompt spécifique        | `SYN2026_MISTRAL` |
| `cepidc`  | CépiDC                                       | `SYN2026_CEPIDC` |

**`gold` est ignoré** : c'est l'Index, que le pipeline possède déjà en
mieux (normalisé R3, filtré par le registre). Il porte 39 864 identités
synonyme = libellé officiel et les renvois « voir » ; le loader le
compte et ne le charge pas.

Toutes les lignes retenues sortent en `type=synonyme`. Le texte est
**la forme source** : `aac` et `thesam` sont livrés désaccentués, et le
restent ici — la restitution des accents est une transformation de
rendu (`recode_icd.accents`), jamais une réécriture du CSV maître.

**Invariant ATIH au chargement.** La conversion `code` compact →
écriture du maître passe par la table de notation (`notations.py`) —
jamais d'insertion de point « à la main » (`M62800` → `M62.8-00`). Tout
code inconnu du kit ou non codable en MCO part au rapport de rejets,
jamais au silence. Aujourd'hui : zéro, un test l'affirme sur le fichier
réel.
"""

from __future__ import annotations

import logging
from pathlib import Path

import pandera.polars as pa
import polars as pl

from recode_icd.loaders.external._constants import (
    EXTERNAL_NOTE_TYPES,
    SYN2026_IGNOREES,
    SYN2026_SOUS_SOURCES,
)
from recode_icd.notations import Notations, charge_notations

log = logging.getLogger(__name__)

_VERSION = "102026"

REJET_SOUS_SOURCE_INCONNUE = "sous_source_inconnue"
REJET_INCONNU_DU_KIT = "inconnu_du_kit"
REJET_NON_CODABLE = "non_codable_mco"
REJET_TEXTE_VIDE = "synonyme_vide"

_SCHEMA_REJETS = {
    "code_source": pl.String,
    "code": pl.String,
    "synonyme": pl.String,
    "sous_source": pl.String,
    "motif": pl.String,
}


class Synonymes2026Schema(pa.DataFrameModel):
    """Schéma de sortie — celui des loaders externes, au code près.

    Le motif de code des autres loaders (`A00.0`) ne convient pas : ce
    fichier adresse aussi les familles à notation inversée du maître
    (`M62.8-00`). Le code est validé contre le kit ATIH, ce qui est plus
    fort qu'un motif.
    """

    code: str = pa.Field(str_matches=r"^[A-Z]\d{2}")
    libelle: str = pa.Field(str_matches=r"\S")
    type: str = pa.Field(isin=sorted(EXTERNAL_NOTE_TYPES))
    source: str = pa.Field(isin=sorted(SYN2026_SOUS_SOURCES.values()))

    class Config:
        strict = False
        coerce = False


def load_synonymes_2026(
    csv_path: Path | str,
    atih: pl.DataFrame,
    notations: Notations | None = None,
) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Charge les sous-sources non-gold du fichier.

    Args :
        csv_path : `data/synonymes_cim10_102026.csv`.
        atih : `atih_codes.parquet` (`code`, `code_atih`, `codable_mco`).
        notations : table de notation (défaut : celle du dépôt).

    Returns :
        `(synonymes, rejets)`. `synonymes` : `(code, libelle, type,
        source, metadata)`, code en écriture du maître, trié.
        `rejets` : `(code_source, code, synonyme, sous_source, motif)` —
        toute ligne non-gold écartée, avec son motif.
    """
    csv_path = Path(csv_path)
    table = notations if notations is not None else charge_notations()
    brut = pl.read_csv(csv_path, infer_schema_length=0, encoding="utf8")

    n_ignorees = brut.filter(pl.col("source").is_in(sorted(SYN2026_IGNOREES))).height
    log.info("SYN2026 : %d lignes de sous-sources ignorées (%s)", n_ignorees, SYN2026_IGNOREES)
    df = brut.filter(~pl.col("source").is_in(sorted(SYN2026_IGNOREES))).select(
        pl.col("code").alias("code_source"),
        pl.col("synonyme"),
        pl.col("source").alias("sous_source"),
    )

    # Conversion par la table de notation, code par code (≈ 6 500 codes).
    traduction = {c: table.ecriture_maitre(c) for c in df["code_source"].unique().to_list()}
    df = df.with_columns(
        pl.col("code_source").replace_strict(traduction, return_dtype=pl.String).alias("code")
    ).join(
        atih.select("code", "codable_mco").unique(subset=["code"]),
        on="code",
        how="left",
    )

    motif = (
        pl.when(~pl.col("sous_source").is_in(sorted(SYN2026_SOUS_SOURCES)))
        .then(pl.lit(REJET_SOUS_SOURCE_INCONNUE))
        .when(pl.col("codable_mco").is_null())
        .then(pl.lit(REJET_INCONNU_DU_KIT))
        .when(~pl.col("codable_mco"))
        .then(pl.lit(REJET_NON_CODABLE))
        .when(pl.col("synonyme").is_null() | (pl.col("synonyme").str.strip_chars() == ""))
        .then(pl.lit(REJET_TEXTE_VIDE))
        .otherwise(pl.lit(None, dtype=pl.String))
        .alias("motif")
    )
    df = df.with_columns(motif)

    rejets = (
        df.filter(pl.col("motif").is_not_null())
        .select(list(_SCHEMA_REJETS))
        .sort(["motif", "code_source", "sous_source", "synonyme"])
    )
    if rejets.height:
        log.warning("SYN2026 : %d lignes rejetées — voir le rapport de rejets", rejets.height)

    synonymes = (
        df.filter(pl.col("motif").is_null())
        .select(
            pl.col("code"),
            pl.col("synonyme").str.strip_chars().alias("libelle"),
            pl.lit("synonyme").alias("type"),
            pl.col("sous_source")
            .replace_strict(SYN2026_SOUS_SOURCES, return_dtype=pl.String)
            .alias("source"),
            pl.struct(
                pl.lit(csv_path.name).alias("source_file"),
                pl.lit(_VERSION).alias("version"),
            ).alias("metadata"),
        )
        .unique(subset=["code", "libelle", "source"], keep="first")
        .sort(["code", "source", "libelle"])
    )
    Synonymes2026Schema.validate(synonymes)
    return synonymes, rejets


def rejets_vides() -> pl.DataFrame:
    """Rapport de rejets vide, au bon schéma."""
    return pl.DataFrame(schema=_SCHEMA_REJETS)


__all__ = (
    "REJET_INCONNU_DU_KIT",
    "REJET_NON_CODABLE",
    "REJET_SOUS_SOURCE_INCONNUE",
    "REJET_TEXTE_VIDE",
    "Synonymes2026Schema",
    "load_synonymes_2026",
    "rejets_vides",
)
