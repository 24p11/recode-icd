"""Lecture des fiches RENDUES — le parseur du contrôle.

Volontairement indépendant de `recode_icd.cards` : le contrôle relit
l'artefact comme le ferait un consommateur, sans rien emprunter au code
qui l'a écrit (leçon des défauts symétriques : un contrôle qui partage
le code du rendu en partage les défauts). Les titres de section sont
donc RÉÉCRITS ici ; si le rendu en renomme un, le contrôle casse — c'est
voulu, on met alors à jour les deux explicitement.

La liste des fiches est l'INDEX, jamais le répertoire (CONTRAT.md,
leçon des 1 709 fiches périmées du 2026-09-12).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import polars as pl

#: Titres de section tels qu'un lecteur les voit — clé = colonne `has_*`
#: de l'index. Fragments de regex (le titre des consignes porte le
#: millésime du guide).
TITRES_FEUILLE = {
    "has_perimetre": r"Périmètre clinique du code",
    "has_localisations": r"Localisations anatomiques",
    "has_exclusions": r"À ne pas décrire",
    "has_consignes": r"Consignes de codage \(guide méthodologique [^)]+\)",
    "has_formulations": r"Formulations cliniques alternatives",
    "has_definition": r"Définition \(CIM-10\)",
    "has_description_clinique": r"Description clinique \(OMS\)",
    "has_notes_cim": r"Notes de la CIM-10",
}
TITRES_CATEGORIE = {
    "has_perimetre": r"Périmètre clinique",
    "has_exclusions": r"À ne pas décrire",
    "has_formulations": r"Formulations cliniques alternatives",
}

_RE_ENVELOPPE = re.compile(r"\A<(fiche_\w+)((?:\s+[\w-]+=\"[^\"]*\")*)\s*>\n")
_RE_ATTRIBUT = re.compile(r"([\w-]+)=\"([^\"]*)\"")
_RE_TITRE_SECTION = re.compile(r"^## (.+)$", re.MULTILINE)
_RE_STATUT = re.compile(r"^Statut MCO \(kit ATIH ([^)]+)\) : (.+)\.$", re.MULTILINE)


@dataclass(frozen=True)
class Fiche:
    """Une fiche relue depuis le disque."""

    code_index: str
    fichier: str
    texte: str
    balise: str | None
    attributs: dict[str, str]
    #: `titre de section → corps` (sans la ligne de titre), dans l'ordre.
    sections: dict[str, str] = field(default_factory=dict)

    def section(self, motif: str) -> str | None:
        """Corps de la section dont le titre correspond à `motif` (regex)."""
        for titre, corps in self.sections.items():
            if re.fullmatch(motif, titre):
                return corps
        return None

    @property
    def statut_mco(self) -> tuple[str, str] | None:
        """`(millésime, libellé)` de la ligne de statut, ou None."""
        m = _RE_STATUT.search(self.texte)
        return (m.group(1), m.group(2)) if m else None


def parse_fiche(code: str, fichier: str, texte: str) -> Fiche:
    """Découpe une fiche en enveloppe et sections."""
    balise, attributs = None, {}
    m = _RE_ENVELOPPE.match(texte)
    if m:
        balise = m.group(1)
        attributs = dict(_RE_ATTRIBUT.findall(m.group(2)))
    corps = re.sub(r"\n</fiche_\w+>\n?\Z", "\n", texte)
    sections: dict[str, str] = {}
    titres = list(_RE_TITRE_SECTION.finditer(corps))
    for rang, titre in enumerate(titres):
        fin = titres[rang + 1].start() if rang + 1 < len(titres) else len(corps)
        sections[titre.group(1)] = corps[titre.end() : fin].strip("\n")
    return Fiche(code, fichier, texte, balise, attributs, sections)


@dataclass(frozen=True)
class Bibliotheque:
    """Une bibliothèque lue PAR SON INDEX."""

    nom: str
    dossier: Path
    index: pl.DataFrame
    fiches: dict[str, Fiche]
    #: Fichiers de l'index absents du disque.
    absentes: tuple[str, ...] = ()

    @property
    def est_categories(self) -> bool:
        return "n_enfants" in self.index.columns


def lit_bibliotheque(nom: str, dossier: Path) -> Bibliotheque:
    """Charge `index.csv` puis chaque fiche qu'il liste — rien d'autre."""
    chemin = dossier / "index.csv"
    if not chemin.is_file():
        raise FileNotFoundError(f"Index canonique absent : {chemin} — lancer le build d'abord.")
    index = pl.read_csv(chemin, infer_schema_length=0)
    fiches: dict[str, Fiche] = {}
    absentes: list[str] = []
    for code, fichier in index.select("code", "fichier").iter_rows():
        chemin_fiche = dossier / fichier
        if not chemin_fiche.is_file():
            absentes.append(fichier)
            continue
        fiches[code] = parse_fiche(code, fichier, chemin_fiche.read_text(encoding="utf-8"))
    return Bibliotheque(nom, dossier, index, fiches, tuple(absentes))


def puces(corps: str) -> list[str]:
    """Les puces `- …` d'un corps de section (sans le tiret)."""
    return [ligne[2:].strip() for ligne in corps.splitlines() if ligne.startswith("- ")]


__all__ = (
    "TITRES_CATEGORIE",
    "TITRES_FEUILLE",
    "Bibliotheque",
    "Fiche",
    "lit_bibliotheque",
    "parse_fiche",
    "puces",
)
