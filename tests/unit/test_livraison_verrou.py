"""Verrou de livraison et journal des générations.

Le contrôle des fiches est un étage OBLIGÉ entre le build et la
livraison : pas d'archive sans rapport vert de la version courante, ni
sans description humaine. Le journal ne se réécrit jamais.
"""

from __future__ import annotations

import json
import tarfile
from pathlib import Path

import pytest

from recode_icd.livraison import (
    BIBLIOTHEQUES_LIVREES,
    GARDE_FOU_CATEGORIES,
    MARQUE_JOURNAL,
    LivraisonRefuseeError,
    ajoute_au_journal,
    chemin_rapport,
    embarque_bibliotheque,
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


# ----------------------------------------------------------------------
# Périmètre de l'archive : deux bibliothèques, chacune depuis son index
# ----------------------------------------------------------------------

_RACINE = Path(__file__).resolve().parents[2]
_NOYAU = {"code", "fichier", "statut_mco", "format_version"}


def _bibliotheque(
    racine: Path, fiches: dict[str, str], *, version: str = VERSION.longue, balise: str
) -> Path:
    """Une bibliothèque synthétique : fiches, index canonique et déprécié, contrat."""
    racine.mkdir(parents=True)
    lignes = ["code,fichier,statut_mco,format_version,version"]
    for code, fichier in fiches.items():
        (racine / fichier).parent.mkdir(exist_ok=True)
        (racine / fichier).write_text(f'<{balise} code="{code}">\n</{balise}>\n', encoding="utf-8")
        lignes.append(f"{code},{fichier},codable,1,{version}")
    (racine / "index.csv").write_text("\n".join(lignes) + "\n", encoding="utf-8")
    (racine / "_index.csv").write_text("code,filepath\n", encoding="utf-8")
    (racine / "CONTRAT.md").write_text("# CONTRAT\n", encoding="utf-8")
    return racine


def _archive(tmp_path: Path, bibliotheques: dict[str, Path]) -> tarfile.TarFile:
    chemin = tmp_path / "paquet.tar.gz"
    with tarfile.open(chemin, "w:gz") as tar:
        for dossier, racine in bibliotheques.items():
            embarque_bibliotheque(tar, racine, f"paquet/{dossier}", VERSION)
    return tarfile.open(chemin, "r:gz")


def test_l_archive_contient_les_deux_bibliotheques_avec_leur_index(tmp_path: Path) -> None:
    generation = _bibliotheque(
        tmp_path / "gen", {"I64": "IX/I64.md", "A00.0": "I/A00.0.md"}, balise="fiche_code"
    )
    categories = _bibliotheque(
        tmp_path / "cat", {"I63": "IX/I63.md", "F10-F19": "V/F10-F19.md"}, balise="fiche_category"
    )
    # Un résidu hors index : l'index fait foi, il ne part pas.
    (categories / "IX" / "I99.md").write_text("résidu", encoding="utf-8")

    with _archive(
        tmp_path, dict(zip(BIBLIOTHEQUES_LIVREES, (generation, categories), strict=True))
    ) as tar:
        noms = set(tar.getnames())
        for dossier, attendues in (
            ("cards_library", {"IX/I64.md", "I/A00.0.md"}),
            ("cards_library_categories", {"IX/I63.md", "V/F10-F19.md"}),
        ):
            prefixe = f"paquet/{dossier}/"
            contenu = {n.removeprefix(prefixe) for n in noms if n.startswith(prefixe)}
            assert contenu == attendues | {"index.csv", "_index.csv", "CONTRAT.md"}
            # L'index embarqué est conforme : noyau garanti, et il
            # énumère exactement les fiches embarquées.
            membre = tar.extractfile(f"{prefixe}index.csv")
            assert membre is not None
            entete, *lignes = membre.read().decode("utf-8").splitlines()
            assert set(entete.split(",")) >= _NOYAU
            assert {ligne.split(",")[1] for ligne in lignes} == attendues


def test_embarquement_refuse_une_bibliotheque_perimee(tmp_path: Path) -> None:
    perimee = _bibliotheque(
        tmp_path / "cat",
        {"I63": "IX/I63.md"},
        version="2026-12-06.0000000",
        balise="fiche_category",
    )
    with pytest.raises(LivraisonRefuseeError, match="périmée"):
        _archive(tmp_path, {"cards_library_categories": perimee})


def test_embarquement_refuse_une_fiche_a_l_index_absente_du_disque(tmp_path: Path) -> None:
    trouee = _bibliotheque(tmp_path / "cat", {"I63": "IX/I63.md"}, balise="fiche_category")
    (trouee / "IX" / "I63.md").unlink()
    with pytest.raises(LivraisonRefuseeError, match="absente"):
        _archive(tmp_path, {"cards_library_categories": trouee})


def test_embarquement_refuse_sans_index_canonique(tmp_path: Path) -> None:
    sans_index = _bibliotheque(tmp_path / "cat", {"I63": "IX/I63.md"}, balise="fiche_category")
    (sans_index / "index.csv").unlink()
    with pytest.raises(LivraisonRefuseeError, match="Index canonique absent"):
        _archive(tmp_path, {"cards_library_categories": sans_index})


def _a_plat(texte: str) -> str:
    """Le texte sans mise en forme : blocs cités, gras, retours à la ligne."""
    return " ".join(texte.replace(">", " ").replace("*", "").split())


@pytest.mark.parametrize(
    "document",
    [
        "docs/livraison/guide_usage_fiches.md",
        "docs/livraison/CONTRAT.md",
        "scripts/preparer_livraison.py",  # LIVRAISON.md y est rédigée
    ],
)
def test_le_garde_fou_des_categories_est_ecrit_partout(document: str) -> None:
    """Catégories ≠ codes émissibles : dit par le guide, le CONTRAT et LIVRAISON.md."""
    texte = (_RACINE / document).read_text(encoding="utf-8")
    if document.endswith(".py"):
        assert "{GARDE_FOU_CATEGORIES}" in texte
        assert "cards_library_categories" in texte
    else:
        assert _a_plat(GARDE_FOU_CATEGORIES) in _a_plat(texte)


def test_le_rapport_embarque_couvre_les_deux_bibliotheques() -> None:
    """Le dernier rapport qualité du dépôt contrôle `generation` ET `categories`."""
    rapports = sorted((_RACINE / "reports").glob("controle_fiches_20*.json"))
    assert rapports, "aucun rapport qualité versionné au dépôt"
    synthese = json.loads(rapports[-1].read_text(encoding="utf-8"))
    assert {"generation", "categories"} <= set(synthese["bibliotheques"])
