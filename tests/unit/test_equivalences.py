"""Témoins du dictionnaire d'équivalences (phase 1, verdicts RF 2026-10-22).

- la règle de PLIAGE du CONTRAT, lettre par lettre — dont les deux
  témoins demandés (trait d'union, apostrophe) et les ligatures ;
- le chargement refuse bruyamment ce qui n'est pas plié, hors
  vocabulaire ou auto-équivalent ;
- la multiplicité est admise (IRC → deux équivalents) ;
- seules les lignes RELUES sortent dans l'export livré.
"""

from __future__ import annotations

from pathlib import Path

import polars as pl
import pytest

from recode_icd.equivalences import (
    EquivalencesError,
    construit_equivalences_csv,
    load_equivalences,
    plie_terme,
)

pytestmark = pytest.mark.unit


def test_pliage_regle_du_contrat() -> None:
    assert plie_terme("Aorto-Coronaire") == "aorto coronaire", "témoin trait d'union"
    assert plie_terme("l'os") == "l os", "témoin apostrophe droite"
    assert plie_terme("l’os") == "l os", "apostrophe typographique"
    assert plie_terme("Œdème") == "oedeme", "ligature œ"
    assert plie_terme("nævus") == "naevus", "ligature æ"
    assert plie_terme("  Hypertension   ARTÉRIELLE ") == "hypertension arterielle"
    assert plie_terme("B.P.C.O.") == "b p c o"


def _table(lignes: list[dict[str, str]], tmp_path: Path) -> Path:
    chemin = tmp_path / "equivalences_termes.csv"
    pl.DataFrame(lignes).write_csv(chemin)
    return chemin


_OK = {
    "terme": "hta",
    "equivalent": "hypertension arterielle",
    "type": "abreviation",
    "sens": "bidirectionnel",
    "source": "manuel",
    "statut": "relu",
    "commentaire": "",
}


def test_chargement_valide_et_multiplicite(tmp_path: Path) -> None:
    lignes = [
        _OK,
        {**_OK, "terme": "irc", "equivalent": "insuffisance renale chronique"},
        {**_OK, "terme": "irc", "equivalent": "insuffisance respiratoire chronique"},
        {**_OK, "terme": "fa", "equivalent": "fibrillation auriculaire", "sens": "vers_equivalent"},
    ]
    table = load_equivalences(_table(lignes, tmp_path))
    assert table.height == 4
    assert table.filter(pl.col("terme") == "irc").height == 2, "l'ambiguïté EST la multiplicité"


def test_chargement_refuse_le_non_plie(tmp_path: Path) -> None:
    with pytest.raises(EquivalencesError, match="non plié"):
        load_equivalences(_table([{**_OK, "equivalent": "Hypertension Artérielle"}], tmp_path))
    with pytest.raises(EquivalencesError, match="hors vocabulaire"):
        load_equivalences(_table([{**_OK, "sens": "reciproque"}], tmp_path))
    with pytest.raises(EquivalencesError, match="Auto-équivalence"):
        load_equivalences(_table([{**_OK, "equivalent": "hta"}], tmp_path))


def test_export_livre_les_relues_seulement(tmp_path: Path) -> None:
    lignes = [
        _OK,
        {**_OK, "terme": "pac", "equivalent": "pontage aorto coronaire", "statut": "propose"},
    ]
    table = load_equivalences(_table(lignes, tmp_path))
    export = construit_equivalences_csv(table, "abc1234")
    assert export.height == 1 and export["terme"].to_list() == ["hta"]
    assert set(export.columns) == {"terme", "equivalent", "type", "sens", "version_livraison"}
    assert export["version_livraison"].to_list() == ["abc1234"]
