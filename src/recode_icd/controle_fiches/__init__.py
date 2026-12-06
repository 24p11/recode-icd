"""Contrôle des fiches RENDUES — l'étage obligé entre le build et la livraison.

Les tests vérifient la logique de construction ; cet outil contrôle les
artefacts eux-mêmes, en masse, après chaque rebuild :

- volet A (`provenance`) : chaque formulation rendue remonte à une ligne
  du CSV maître ;
- volet B (`completude`) : consignes, statut MCO, exclusions héritées et
  index sont conformes aux données ;
- tampon : chaque fiche porte la version des intrants courants.

Circuit : `cards build` → `controle-fiches` → rapport versionné →
`preparer_livraison.py`, qui REFUSE d'archiver sans rapport vert de la
version courante.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import polars as pl

from recode_icd.cards import PolitiqueFiches
from recode_icd.controle_fiches import arbitrages as arbitrages_module
from recode_icd.controle_fiches import completude, provenance, rapport
from recode_icd.controle_fiches.lecture import Bibliotheque, lit_bibliotheque
from recode_icd.version import Version

#: Bibliothèques contrôlées, dans l'ordre du rapport.
BIBLIOTHEQUES: dict[str, str] = {
    "generation": "outputs/cards_library",
    "controle": "outputs/cards_library_controle",
    "categories": "outputs/cards_library_categories",
}
#: Le CSV de provenance exporte ces bibliothèques ; `controle` est
#: contrôlée (invariants, chiffres) mais ses lignes, qui redoublent
#: celles de `generation`, ne sont pas exportées.
BIBLIOTHEQUES_EXPORTEES = ("generation", "categories")

_RE_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


@dataclass
class Resultat:
    version: Version
    bibliotheques: list[Bibliotheque]
    provenance: list[dict[str, Any]]
    causes: list[dict[str, Any]]
    ecarts: list[dict[str, Any]]
    synthese: dict[str, Any]
    precedent: dict[str, Any] | None = None
    fichiers: list[Path] = field(default_factory=list)

    @property
    def vert(self) -> bool:
        return bool(self.synthese["vert"])


def controle_tampon(bib: Bibliotheque, version: Version) -> list[completude.Ecart]:
    """Chaque fiche porte la version courante — hash seul, jamais de date.

    Une bibliothèque dont le tampon n'est pas celui des intrants
    courants est PÉRIMÉE : les bibliothèques sont des artefacts locaux,
    ce contrôle remplace le « rebuild si doute ».
    """
    ecarts: list[completude.Ecart] = []

    def _e(code: str, sens: str, objet: str, detail: str) -> None:
        ecarts.append(
            {
                "controle": "tampon",
                "bibliotheque": bib.nom,
                "code": code,
                "sens": sens,
                "objet": objet,
                "detail": detail,
                "identite": f"tampon|{bib.nom}|{code}|{sens}|{objet}",
            }
        )

    if "version" not in bib.index.columns:
        _e(
            "*",
            "absente",
            "index",
            "index sans colonne `version` — bibliothèque antérieure au tampon, fraîcheur non vérifiable",
        )
        return ecarts
    versions_index = set(bib.index["version"].to_list())
    if versions_index != {version.longue}:
        _e(
            "*",
            "divergente",
            "index",
            f"index {sorted(versions_index)} ≠ version courante {version.longue} — bibliothèque périmée, rebâtir",
        )
    for code, fiche in bib.fiches.items():
        tampon = fiche.attributs.get("version")
        if tampon is None:
            _e(code, "absente", "version", "enveloppe sans attribut version")
            continue
        if _RE_DATE.search(tampon):
            _e(code, "divergente", "date", f"l'attribut version porte une date : « {tampon} »")
        if tampon != version.courte:
            _e(code, "divergente", "version", f"fiche {tampon} ≠ courante {version.courte}")
        if fiche.attributs.get("kit") != version.kit:
            _e(code, "divergente", "kit", f"fiche {fiche.attributs.get('kit')} ≠ {version.kit}")
    return ecarts


def execute(
    *,
    version: Version,
    racine: Path,
    flat: pl.DataFrame,
    merged: pl.DataFrame,
    atih: pl.DataFrame,
    rec_codes: pl.DataFrame | None,
    recs: pl.DataFrame | None,
    outils: PolitiqueFiches,
    bibliotheques: dict[str, str] | None = None,
    arbitrages_path: Path | None = None,
    reports_dir: Path | None = None,
) -> Resultat:
    """Fait tourner tous les contrôles ; n'écrit rien (cf. `ecrit`)."""
    sources = provenance.lignes_source(flat, outils)
    codes_csv = frozenset(flat["code"].unique().to_list())
    bibs: list[Bibliotheque] = []
    lignes: list[dict[str, Any]] = []
    causes: list[dict[str, Any]] = []
    ecarts: list[dict[str, Any]] = []
    avertissements: list[str] = []
    for nom, dossier in (bibliotheques or BIBLIOTHEQUES).items():
        chemin = racine / dossier
        if not (chemin / "index.csv").is_file():
            avertissements.append(f"bibliothèque « {nom} » absente ({dossier}) — non contrôlée")
            continue
        bib = lit_bibliotheque(nom, chemin)
        bibs.append(bib)
        prov = provenance.controle_provenance(bib, sources, outils)
        lignes += prov
        ecarts += controle_tampon(bib, version)
        ecarts += completude.controle_index(bib)
        if bib.est_categories:
            ecarts += completude.controle_heritage_categories(bib, merged, codes_csv)
            continue
        causes += provenance.causes_sans_rendu(bib, prov, sources, outils)
        ecarts += completude.controle_statut(bib, atih)
        ecarts += completude.controle_exclusions(bib, merged)
        ecarts += completude.controle_perimetre(bib, merged)
        ecarts += completude.controle_perimetre_niveau_code(bib, flat)
        if rec_codes is not None and recs is not None:
            ecarts += completude.controle_consignes(bib, rec_codes, recs)
        else:
            avertissements.append("tables du guide MCO absentes — consignes non contrôlées")
    for p in lignes:
        if p["anomalie"]:
            ecarts.append(
                {
                    "controle": "provenance",
                    "bibliotheque": p["bibliotheque"],
                    "code": p["code"],
                    "sens": p["anomalie"],
                    "objet": p["formulation"],
                    "detail": p["source"],
                    "identite": f"provenance|{p['bibliotheque']}|{p['code']}|{p['anomalie']}|{p['formulation']}",
                }
            )
    avertissements += arbitrages_module.applique(
        ecarts, arbitrages_module.load_arbitrages(arbitrages_path)
    )
    synth = rapport.synthese(version, bibs, lignes, causes, ecarts, avertissements)
    precedent = rapport.rapport_precedent(reports_dir, synth) if reports_dir else None
    return Resultat(version, bibs, lignes, causes, ecarts, synth, precedent)


_COLONNES_PROVENANCE = [
    "bibliotheque",
    "code",
    "chapitre",
    "code_source",
    "formulation",
    "famille",
    "source",
    "vague",
    "etage",
    "texte_source",
    "n_autres_lignes",
    "anomalie",
]
_COLONNES_ECARTS = [
    "controle",
    "bibliotheque",
    "code",
    "sens",
    "objet",
    "detail",
    "arbitre",
    "identite",
]
_COLONNES_CAUSES = [
    "bibliotheque",
    "code",
    "chapitre",
    "a_section_formulations",
    "n_syn2026_csv",
    "cause",
]


def _csv(lignes: list[dict[str, Any]], colonnes: list[str], chemin: Path) -> Path:
    schema = {c: pl.String for c in colonnes}
    df = pl.DataFrame(
        [{c: str(ligne.get(c, "")) for c in colonnes} for ligne in lignes], schema=schema
    )
    df.write_csv(chemin)
    return chemin


def ecrit(resultat: Resultat, reports_dir: Path) -> list[Path]:
    """Écrit les trois CSV de détail et le rapport versionné (md + json)."""
    reports_dir.mkdir(parents=True, exist_ok=True)
    base = reports_dir / f"{rapport.PREFIXE_RAPPORT}{resultat.version.longue}"
    exportees = [p for p in resultat.provenance if p["bibliotheque"] in BIBLIOTHEQUES_EXPORTEES]
    fichiers = [
        _csv(exportees, _COLONNES_PROVENANCE, reports_dir / "controle_fiches_formulations.csv"),
        _csv(resultat.ecarts, _COLONNES_ECARTS, reports_dir / "controle_fiches_ecarts.csv"),
        _csv(resultat.causes, _COLONNES_CAUSES, reports_dir / "controle_fiches_sans_rendu.csv"),
    ]
    json_path = base.with_name(base.name + ".json")
    json_path.write_text(
        json.dumps(resultat.synthese, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    md_path = base.with_name(base.name + ".md")
    md_path.write_text(
        rapport.rend_markdown(resultat.synthese, resultat.precedent), encoding="utf-8"
    )
    resultat.fichiers = [*fichiers, json_path, md_path]
    return resultat.fichiers


__all__ = (
    "BIBLIOTHEQUES",
    "Resultat",
    "controle_tampon",
    "ecrit",
    "execute",
)
