"""Loader du fichier « synonymes vérifiés » — sur données synthétiques.

Les invariants sur le fichier réel (zéro rejet, effectifs par
sous-source, SHA256) vivent dans
`tests/regression/test_synonymes_2026_witnesses.py`.
"""

from __future__ import annotations

from pathlib import Path

import polars as pl
import pytest

from recode_icd.loaders.external.synonymes_2026 import (
    REJET_INCONNU_DU_KIT,
    REJET_NON_CODABLE,
    REJET_SOUS_SOURCE_INCONNUE,
    REJET_TEXTE_VIDE,
    load_synonymes_2026,
)

pytestmark = pytest.mark.unit

_ATIH = pl.DataFrame(
    {
        "code": ["A00.0", "A00", "M62.8-00", "R51"],
        "code_atih": ["A000", "A00", "M62800", "R51"],
        "codable_mco": [True, False, True, True],
    }
)


def _csv(tmp_path: Path, lignes: list[tuple[str, str, str, str]]) -> Path:
    chemin = tmp_path / "synonymes.csv"
    pl.DataFrame(
        lignes, schema=["code", "libelle_officiel", "synonyme", "source"], orient="row"
    ).write_csv(chemin)
    return chemin


def test_gold_est_ignore_et_les_quatre_sous_sources_chargees(tmp_path: Path) -> None:
    chemin = _csv(
        tmp_path,
        [
            ("A000", "cholera", "cholera", "gold"),
            ("A000", "cholera", "cholera asiatique", "gold"),
            ("A000", "cholera", "cholera classique", "aac"),
            ("A000", "cholera", "cholera a vibrion", "thesam"),
            ("R51", "cephalee", "céphalée en casque", "mistral"),
            ("R51", "cephalee", "mal de tête", "cepidc"),
        ],
    )
    synonymes, rejets = load_synonymes_2026(chemin, _ATIH)
    assert rejets.is_empty()
    assert sorted(synonymes["source"].to_list()) == [
        "SYN2026_AAC",
        "SYN2026_CEPIDC",
        "SYN2026_MISTRAL",
        "SYN2026_THESAM",
    ]
    assert set(synonymes["type"].to_list()) == {"synonyme"}
    assert "cholera asiatique" not in synonymes["libelle"].to_list(), "gold n'est pas chargé"


def test_le_texte_reste_la_forme_source(tmp_path: Path) -> None:
    """Désaccentué en entrée, désaccentué en sortie : la restitution est
    une transformation de rendu, jamais une réécriture au chargement."""
    chemin = _csv(tmp_path, [("A000", "x", "stenose de l'epaule", "aac")])
    synonymes, _ = load_synonymes_2026(chemin, _ATIH)
    assert synonymes["libelle"].to_list() == ["stenose de l'epaule"]


def test_le_code_passe_par_la_table_de_notation(tmp_path: Path) -> None:
    """`M62800` est la feuille `M62.8-00` du maître — pas `M62.800`."""
    chemin = _csv(tmp_path, [("M62800", "x", "dechirure musculaire", "aac")])
    synonymes, rejets = load_synonymes_2026(chemin, _ATIH)
    assert rejets.is_empty()
    assert synonymes["code"].to_list() == ["M62.8-00"]


def test_invariant_atih_tout_rejet_part_au_rapport(tmp_path: Path) -> None:
    chemin = _csv(
        tmp_path,
        [
            ("Z999", "x", "code inventé", "aac"),
            ("A00", "x", "père interdit", "thesam"),
            ("A000", "x", "sous-source nouvelle", "wikipedia"),
            ("A000", "x", "  ", "aac"),
            ("A000", "x", "le seul bon", "aac"),
        ],
    )
    synonymes, rejets = load_synonymes_2026(chemin, _ATIH)
    assert synonymes["libelle"].to_list() == ["le seul bon"]
    motifs = dict(zip(rejets["code_source"].to_list(), rejets["motif"].to_list(), strict=True))
    assert motifs["Z999"] == REJET_INCONNU_DU_KIT
    assert motifs["A00"] == REJET_NON_CODABLE
    assert set(rejets["motif"].to_list()) == {
        REJET_INCONNU_DU_KIT,
        REJET_NON_CODABLE,
        REJET_SOUS_SOURCE_INCONNUE,
        REJET_TEXTE_VIDE,
    }
    assert rejets.height == 4, "aucune ligne écartée ne manque au rapport"


def test_sortie_triee_et_deterministe(tmp_path: Path) -> None:
    chemin = _csv(
        tmp_path,
        [("R51", "x", "b", "aac"), ("A000", "x", "z", "thesam"), ("A000", "x", "a", "aac")],
    )
    a, _ = load_synonymes_2026(chemin, _ATIH)
    b, _ = load_synonymes_2026(chemin, _ATIH)
    assert a.equals(b)
    assert a["code"].to_list() == ["A00.0", "A00.0", "R51"]
