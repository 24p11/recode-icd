"""Version d'une génération — dérivée des INTRANTS, sur de vrais dépôts git.

Les deux pièges du tampon ont chacun leur invariant absolu :

- auto-référence : un commit qui n'ajoute que des artefacts (index,
  rapports) ne change PAS la version ;
- `+dirty` : un index suivi modifié par le build ne salit PAS le tampon
  (sinon le second build différerait du premier).
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from recode_icd.version import (
    ENTREES_BUILD,
    EXCLUES_DES_ENTREES,
    LONGUEUR_HASH,
    Version,
    VersionIntrouvableError,
    version_du_depot,
)

pytestmark = pytest.mark.unit


def _git(racine: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(racine), "-c", "user.name=t", "-c", "user.email=t@t", *args],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


@pytest.fixture
def depot(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("x = 1\n")
    (tmp_path / "outputs").mkdir()
    (tmp_path / "outputs" / "index.csv").write_text("code\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "intrants")
    return tmp_path


def test_forme_du_tampon(depot: Path) -> None:
    v = version_du_depot("atih-2025", depot)
    complet = _git(depot, "rev-parse", "HEAD")
    assert v.hash == complet[:LONGUEUR_HASH] and len(v.hash) == 7
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}\.[0-9a-f]{7}", v.longue)
    assert v.attributs() == f' version="{v.hash}" kit="atih-2025"'
    assert not v.sale


def test_la_forme_courte_ne_porte_jamais_de_date() -> None:
    """Les fiches partent dans des prompts de génération de séjours datés."""
    for sale in (False, True):
        v = Version("2026-12-04", "88e944a", "atih-2025", sale)
        assert not re.search(r"\d{4}-\d{2}-\d{2}", v.courte)
        assert not re.search(r"\d{4}-\d{2}-\d{2}", v.attributs())
        assert "2026-12-04" in v.longue


def test_version_stable_apres_commit_d_artefacts_seuls(depot: Path) -> None:
    """Paradoxe d'auto-référence : l'index committé ne change pas la version."""
    avant = version_du_depot("atih-2025", depot)
    (depot / "outputs" / "index.csv").write_text(f"code,version\nA00,{avant.longue}\n")
    (depot / "reports").mkdir()
    (depot / "reports" / "controle.md").write_text("rapport\n")
    _git(depot, "add", "-A")
    _git(depot, "commit", "-q", "-m", "build: index et rapport")
    apres = version_du_depot("atih-2025", depot)
    assert apres == avant
    assert _git(depot, "rev-parse", "HEAD")[:LONGUEUR_HASH] != apres.hash


def test_pas_de_dirty_au_second_build(depot: Path) -> None:
    """Le premier build modifie l'index SUIVI : le tampon reste propre."""
    premier = version_du_depot("atih-2025", depot)
    (depot / "outputs" / "index.csv").write_text("code,version\nA00,x\n")  # effet du build
    second = version_du_depot("atih-2025", depot)
    assert not second.sale and second == premier


def test_intrant_modifie_tamponne_dirty(depot: Path) -> None:
    (depot / "src" / "a.py").write_text("x = 2\n")
    v = version_du_depot("atih-2025", depot)
    assert v.sale and v.courte.endswith("+dirty") and v.longue.endswith("+dirty")


def test_intrant_non_suivi_tamponne_dirty(depot: Path) -> None:
    (depot / "src" / "nouveau.py").write_text("y = 1\n")
    assert version_du_depot("atih-2025", depot).sale


def test_nouveau_commit_d_intrant_change_la_version(depot: Path) -> None:
    avant = version_du_depot("atih-2025", depot)
    (depot / "src" / "a.py").write_text("x = 3\n")
    _git(depot, "commit", "-q", "-am", "intrant")
    assert version_du_depot("atih-2025", depot).hash != avant.hash


def test_arbitrer_un_ecart_ne_change_pas_la_version(depot: Path) -> None:
    """Le registre d'arbitrages vit sous `referentials/` sans être un intrant."""
    (depot / "referentials" / "curation").mkdir(parents=True)
    (depot / "referentials" / "curation" / "chapter_policy.yaml").write_text("a: 1\n")
    _git(depot, "add", "-A")
    _git(depot, "commit", "-q", "-m", "politique")
    avant = version_du_depot("atih-2025", depot)
    registre = depot / EXCLUES_DES_ENTREES[0]
    registre.write_text("arbitrages: []\n")
    assert not version_du_depot("atih-2025", depot).sale  # non suivi, non committé
    _git(depot, "add", "-A")
    _git(depot, "commit", "-q", "-m", "arbitrage")
    assert version_du_depot("atih-2025", depot) == avant
    # … alors qu'un vrai fichier de curation, lui, la change.
    (depot / "referentials" / "curation" / "chapter_policy.yaml").write_text("a: 2\n")
    assert version_du_depot("atih-2025", depot).sale


def test_hors_depot_echec_bruyant(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    with pytest.raises(VersionIntrouvableError):
        version_du_depot("atih-2025", tmp_path)


def test_les_intrants_excluent_l_emballage() -> None:
    """Ni `outputs/`, ni `reports/`, ni le journal des générations."""
    for emballage in ("outputs", "reports", "docs", "docs/livraison", "tests", "scripts"):
        assert emballage not in ENTREES_BUILD
    assert "docs/livraison/CONTRAT.md" in ENTREES_BUILD
