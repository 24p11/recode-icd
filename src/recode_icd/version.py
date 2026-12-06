"""Version d'une génération de fiches — DÉRIVÉE des intrants, jamais comptée.

La version d'une génération est `<date du commit>.<hash court>`
(`2026-12-04.88e944a`), plus le millésime du kit ATIH. Ni compteur
manuel (état à maintenir, collisions entre postes), ni horodatage de
build (le double build doit rester identique à l'octet).

**Le commit visé est le dernier qui a touché les INTRANTS du build**
(`ENTREES_BUILD`), pas `HEAD`. Raison — paradoxe d'auto-référence :
`index.csv` est suivi par git et committé avec le build ; il ne peut
pas contenir le hash du commit qui le contient. Avec `HEAD`, on
bâtirait sur X, l'index porterait X, le commit de l'index donnerait Y,
et un rebuild sur Y réécrirait Y partout — sans fin. La version
identifie donc les intrants, pas le commit d'emballage : un commit qui
n'ajoute que des index, des rapports, un récap ou le journal des
générations ne la change pas.

Même logique pour `+dirty` : l'arbre est jugé sale sur les seuls
intrants — sinon le premier build, qui modifie l'index suivi, ferait
tamponner `+dirty` au second.

La liste des intrants vit ICI et nulle part ailleurs.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

#: Chemins dont le contenu détermine les fiches. Tout le reste
#: (`outputs/`, `reports/`, `docs/` hors contrat, `tests/`, `scripts/`)
#: est emballage : le toucher ne change pas la version.
ENTREES_BUILD: tuple[str, ...] = (
    "src",
    "referentials",
    "data",
    "docs/livraison/CONTRAT.md",
    "pyproject.toml",
    "uv.lock",
)

#: Exceptions DANS les intrants : fichiers d'emballage rangés sous un
#: chemin d'intrant. Le registre d'arbitrages du contrôle ne change pas
#: une fiche — s'il changeait la version, arbitrer un écart périmerait
#: la bibliothèque qu'on vient de contrôler.
EXCLUES_DES_ENTREES: tuple[str, ...] = ("referentials/curation/controle_fiches_arbitrages.yaml",)

LONGUEUR_HASH = 7
SUFFIXE_SALE = "+dirty"

_RACINE = Path(__file__).resolve().parents[2]


class VersionIntrouvableError(RuntimeError):
    """Le dépôt git ne permet pas de dériver la version."""


@dataclass(frozen=True)
class Version:
    """Tampon d'une génération."""

    #: Date du commit des intrants (`AAAA-MM-JJ`).
    date: str
    #: Hash court — `LONGUEUR_HASH` caractères du hash complet (longueur
    #: FIXE : l'abréviation de git varie d'un clone à l'autre).
    hash: str
    #: Millésime du kit ATIH, forme `atih-2025`.
    kit: str
    #: Intrants modifiés et non committés au moment du build.
    sale: bool = False
    #: Horodatage ISO du commit — sert à ORDONNER les versions.
    horodatage: str = ""

    @property
    def courte(self) -> str:
        """Forme des fiches : le hash seul — JAMAIS de date (une date
        dans un prompt de génération de séjour risque une confusion
        clinique ; un hash hexadécimal n'a aucune affordance clinique)."""
        return self.hash + (SUFFIXE_SALE if self.sale else "")

    @property
    def longue(self) -> str:
        """Forme lue par des humains : index, LIVRAISON.md, rapports."""
        return f"{self.date}.{self.hash}" + (SUFFIXE_SALE if self.sale else "")

    def attributs(self) -> str:
        """Attributs d'enveloppe : ` version="88e944a" kit="atih-2025"`."""
        return f' version="{self.courte}" kit="{self.kit}"'


def _git(racine: Path, *args: str) -> str:
    try:
        return subprocess.run(
            ["git", "-C", str(racine), *args], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError) as err:
        raise VersionIntrouvableError(
            f"git indisponible sous {racine} — la version d'une génération se dérive "
            "du dépôt ; passer une `Version` explicite hors dépôt."
        ) from err


def kit_atih(millesime: str) -> str:
    return f"atih-{millesime}"


def version_du_depot(kit: str, racine: Path | None = None) -> Version:
    """Version courante : dernier commit des intrants, état de l'arbre."""
    racine = racine or _RACINE
    entrees = [e for e in ENTREES_BUILD if (racine / e).exists()]
    entrees += [f":(exclude){e}" for e in EXCLUES_DES_ENTREES]
    sortie = _git(racine, "log", "-1", "--format=%H%x09%cs%x09%cI", "--", *entrees)
    if not sortie:
        raise VersionIntrouvableError(
            f"Aucun commit ne touche les intrants du build sous {racine}."
        )
    complet, date, horodatage = sortie.split("\t")
    sale = bool(_git(racine, "status", "--porcelain", "--", *entrees))
    return Version(date, complet[:LONGUEUR_HASH], kit, sale, horodatage)


__all__ = (
    "ENTREES_BUILD",
    "EXCLUES_DES_ENTREES",
    "LONGUEUR_HASH",
    "SUFFIXE_SALE",
    "Version",
    "VersionIntrouvableError",
    "kit_atih",
    "version_du_depot",
)
