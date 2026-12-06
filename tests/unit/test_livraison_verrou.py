"""Verrou de livraison et journal des générations.

Le contrôle des fiches est un étage OBLIGÉ entre le build et la
livraison : pas d'archive sans rapport vert de la version courante, ni
sans description humaine. Le journal ne se réécrit jamais.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from recode_icd.livraison import (
    MARQUE_JOURNAL,
    LivraisonRefuseeError,
    ajoute_au_journal,
    chemin_rapport,
    redige_entree,
    sources_de_la_derniere_entree,
    sources_majeures,
    verifie_livrable,
)
from recode_icd.version import Version

pytestmark = pytest.mark.unit

VERSION = Version("2026-12-06", "abc1234", "atih-2025", False, "2026-12-06T10:00:00+01:00")
_SYNTHESE = {
    "version": VERSION.longue,
    "vert": True,
    "ecarts_non_arbitres": 0,
    "invariants": {"zero_ecart_non_arbitre": True},
    "bibliotheques": {
        "generation": {"fiches": 15282, "formulations": 43968, "fiches_avec_verifie_rendu": 5426}
    },
}


def _rapport(reports: Path, *, vert: bool = True, version: Version = VERSION) -> None:
    reports.mkdir(exist_ok=True)
    synthese = {**_SYNTHESE, "vert": vert, "ecarts_non_arbitres": 0 if vert else 3}
    if not vert:
        synthese["invariants"] = {"zero_ecart_non_arbitre": False}
    chemin_rapport(reports, version).write_text(json.dumps(synthese), encoding="utf-8")


# ----------------------------------------------------------------------
# Refus d'archiver
# ----------------------------------------------------------------------


def test_livrable_avec_rapport_vert_et_description(tmp_path: Path) -> None:
    _rapport(tmp_path)
    synthese = verifie_livrable(version=VERSION, description="synonymes", reports_dir=tmp_path)
    assert synthese["vert"] is True


@pytest.mark.parametrize("description", [None, "", "   "])
def test_refus_sans_description(tmp_path: Path, description: str | None) -> None:
    """Même avec un rapport vert : la description est la seule ligne humaine."""
    _rapport(tmp_path)
    with pytest.raises(LivraisonRefuseeError, match="Description obligatoire"):
        verifie_livrable(version=VERSION, description=description, reports_dir=tmp_path)


def test_refus_sans_rapport_de_la_version_courante(tmp_path: Path) -> None:
    """Un rapport vert d'une AUTRE version ne vaut rien."""
    autre = Version("2026-12-04", "88e944a", "atih-2025")
    _rapport(tmp_path, version=autre)
    with pytest.raises(LivraisonRefuseeError, match="Rapport qualité absent"):
        verifie_livrable(version=VERSION, description="d", reports_dir=tmp_path)
    # … et la dérogation ne couvre pas l'absence de contrôle.
    with pytest.raises(LivraisonRefuseeError, match="Rapport qualité absent"):
        verifie_livrable(version=VERSION, description="d", reports_dir=tmp_path, deroger="motif")


def test_refus_sur_rapport_rouge_sauf_derogation(tmp_path: Path) -> None:
    _rapport(tmp_path, vert=False)
    with pytest.raises(LivraisonRefuseeError, match="ROUGE"):
        verifie_livrable(version=VERSION, description="d", reports_dir=tmp_path)
    with pytest.raises(LivraisonRefuseeError, match="ROUGE"):
        verifie_livrable(version=VERSION, description="d", reports_dir=tmp_path, deroger="  ")
    synthese = verifie_livrable(
        version=VERSION, description="d", reports_dir=tmp_path, deroger="écart connu, verdict RF"
    )
    assert synthese["vert"] is False


def test_refus_sur_intrants_modifies(tmp_path: Path) -> None:
    sale = Version("2026-12-06", "abc1234", "atih-2025", True)
    _rapport(tmp_path, version=sale)
    with pytest.raises(LivraisonRefuseeError, match="Intrants du build modifiés"):
        verifie_livrable(version=sale, description="d", reports_dir=tmp_path, deroger="motif")


# ----------------------------------------------------------------------
# Journal des générations
# ----------------------------------------------------------------------

_PASSE = """\
## 2026-12-04.88e944a — livrée le 2026-12-04

**Synonymes vérifiés.**

- Version : `2026-12-04.88e944a`

<!-- sources: {"synonymes_cim10_102026.csv": "53c10d92779d"} -->

## 2026-10-18.65701d6 — livrée le 2026-10-18

**Chantier codeur.**
"""


def _journal(tmp_path: Path) -> Path:
    chemin = tmp_path / "GENERATIONS.md"
    chemin.write_text(f"# Journal\n\nIntro.\n\n{MARQUE_JOURNAL}\n\n{_PASSE}", encoding="utf-8")
    return chemin


def _entree(**kwargs: object) -> str:
    base: dict[str, object] = {
        "version": VERSION,
        "date_livraison": "2026-12-08",
        "description": "contrôle des fiches, tampon de version",
        "synthese": _SYNTHESE,
        "sources": {"synonymes_cim10_102026.csv": "53c10d92779d"},
        "sources_precedentes": {"synonymes_cim10_102026.csv": "53c10d92779d"},
        "nouveautes": "nouveautes_fiches_2026-12-08.md",
    }
    return redige_entree(**{**base, **kwargs})  # type: ignore[arg-type]


def test_la_livraison_ajoute_son_entree_sans_toucher_aux_precedentes(tmp_path: Path) -> None:
    journal = _journal(tmp_path)
    avant = journal.read_text(encoding="utf-8")
    assert ajoute_au_journal(journal, _entree(), VERSION) is True
    apres = journal.read_text(encoding="utf-8")

    # Les entrées passées : recopiées À L'OCTET, en fin de fichier.
    assert apres.endswith(_PASSE)
    # L'en-tête aussi, et la nouvelle entrée est la première sous la marque.
    assert apres.startswith(avant.split(MARQUE_JOURNAL)[0] + MARQUE_JOURNAL)
    titres = [ligne for ligne in apres.splitlines() if ligne.startswith("## ")]
    assert titres == [
        "## 2026-12-06.abc1234 — livrée le 2026-12-08",
        "## 2026-12-04.88e944a — livrée le 2026-12-04",
        "## 2026-10-18.65701d6 — livrée le 2026-10-18",
    ]
    assert apres.count(MARQUE_JOURNAL) == 1


def test_relivrer_la_meme_version_ne_reecrit_rien(tmp_path: Path) -> None:
    journal = _journal(tmp_path)
    ajoute_au_journal(journal, _entree(), VERSION)
    octets = journal.read_bytes()
    assert ajoute_au_journal(journal, _entree(description="autre texte"), VERSION) is False
    assert journal.read_bytes() == octets


def test_journal_sans_marque_refuse(tmp_path: Path) -> None:
    journal = tmp_path / "GENERATIONS.md"
    journal.write_text("# Journal\n", encoding="utf-8")
    with pytest.raises(LivraisonRefuseeError, match="marque"):
        ajoute_au_journal(journal, _entree(), VERSION)


def test_entree_derivee_sauf_la_description() -> None:
    entree = _entree()
    assert entree.startswith("## 2026-12-06.abc1234 — livrée le 2026-12-08\n")
    assert "**contrôle des fiches, tampon de version**" in entree
    assert "kit `atih-2025`" in entree
    assert "recode-icd_fiches_generation_abc1234_atih-2025.tar.gz" in entree
    assert "15282 fiches · 43968 formulations · 5426 fiches servies" in entree
    assert "reports/controle_fiches_2026-12-06.abc1234.md" in entree and "— vert" in entree
    assert "nouveautes_fiches_2026-12-08.md" in entree
    assert "Dérogation" not in entree


def test_sources_nouvelle_mise_a_jour_inchangee(tmp_path: Path) -> None:
    precedentes = sources_de_la_derniere_entree(_journal(tmp_path).read_text(encoding="utf-8"))
    assert precedentes == {"synonymes_cim10_102026.csv": "53c10d92779d"}
    manifeste = {
        "sources": [
            {"chemin": "data/synonymes_cim10_102026.csv", "sha256": "ffff" * 16},
            {"chemin": "data/nouvelle_source.csv", "sha256": "aaaa" * 16},
        ]
    }
    sources = sources_majeures(manifeste)
    assert sources == {
        "synonymes_cim10_102026.csv": "ffffffffffff",
        "nouvelle_source.csv": "aaaaaaaaaaaa",
    }
    entree = _entree(sources=sources, sources_precedentes=precedentes)
    assert "`nouvelle_source.csv` (SHA `aaaaaaaaaaaa`) — **nouvelle**" in entree
    assert "— **mise à jour** (était `53c10d92779d`)" in entree
    assert "inchangée" in _entree()
    # L'entrée enregistre ses sources pour la livraison suivante.
    assert sources_de_la_derniere_entree(entree) == sources


def test_derogation_tracee_au_journal() -> None:
    entree = _entree(synthese={**_SYNTHESE, "vert": False}, deroger="écart connu, verdict RF")
    assert "- **Dérogation** : écart connu, verdict RF" in entree and "**ROUGE**" in entree


def test_le_journal_du_depot_porte_la_marque_et_les_quatre_livraisons() -> None:
    journal = Path(__file__).resolve().parents[2] / "docs" / "livraison" / "GENERATIONS.md"
    contenu = journal.read_text(encoding="utf-8")
    assert contenu.count(MARQUE_JOURNAL) == 1
    for version in (
        "2026-12-04.88e944a",
        "2026-10-18.65701d6",
        "2026-09-13.33d89c0",
        "2026-09-12.5c73a22",
    ):
        assert f"\n## {version} — " in contenu
